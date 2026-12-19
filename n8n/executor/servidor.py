"""Executor do pipeline para o n8n.

Recebe POST /executar, roda src/pipeline.py com o código montado em /projeto e devolve o
resultado em JSON. Aceita um pipeline por vez. Usa só a biblioteca padrão do Python.

Fica acessível apenas na rede interna do docker compose (sem porta publicada na máquina).
"""

import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PASTA_PROJETO = Path(os.getenv("PASTA_PROJETO", "/projeto"))
PORTA = int(os.getenv("PORTA", "8000"))
TEMPO_MAXIMO_SEGUNDOS = int(os.getenv("TEMPO_MAXIMO_SEGUNDOS", "3600"))

MODOS = {"incremental", "completo"}
CAMADAS = {"bronze", "silver", "gold"}
ORIGEM_ID_VALIDO = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
LINHAS_DE_LOG = 40

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s executor | %(message)s"
)
logger = logging.getLogger("executor")

trava = threading.Lock()  # garante um pipeline por vez


def montar_comando(pedido: dict) -> list[str]:
    """Valida o pedido do n8n e monta a lista de argumentos (sem shell: nada é interpolado)."""
    modo = pedido.get("modo", "incremental")
    camadas = [
        c.strip()
        for c in str(pedido.get("camadas", "bronze,silver,gold")).split(",")
        if c.strip()
    ]
    origem_id = str(pedido.get("origem_id", "")).strip()

    if modo not in MODOS:
        raise ValueError(f"modo inválido: {modo!r} (use {sorted(MODOS)})")
    if not camadas or set(camadas) - CAMADAS:
        raise ValueError(f"camadas inválidas: {camadas} (use {sorted(CAMADAS)})")
    if origem_id and not ORIGEM_ID_VALIDO.match(origem_id):
        raise ValueError("origem_id inválido")

    comando = [
        sys.executable,
        "src/pipeline.py",
        "--modo",
        modo,
        "--camadas",
        ",".join(camadas),
        "--origem",
        "n8n",
    ]
    if origem_id:
        comando += ["--origem-id", origem_id]

    return comando


def resumir(log: str) -> dict:
    """Separa as linhas-resumo que o pipeline já escreve no log."""
    resumo: dict = {
        "bronze": None,
        "silver": None,
        "gold": None,
        "final": None,
        "erros": [],
    }

    for linha in log.splitlines():
        texto = linha.split(" | ", 1)[-1].strip()
        if "Bronze:" in texto:
            resumo["bronze"] = texto
        elif "Validações da silver" in texto:
            resumo["silver"] = texto
        elif (texto.startswith("Gold:") and "meses de contexto" in texto) or (
            "Gold não recalculada" in texto
        ):
            resumo["gold"] = texto
        elif "finalizada:" in texto:
            resumo["final"] = texto
        if " ERROR " in linha and len(resumo["erros"]) < 10:
            resumo["erros"].append(texto)

    return resumo


def executar(comando: list[str]) -> dict:
    """Roda o pipeline e devolve código de saída, duração, resumo e o fim do log."""
    inicio = time.monotonic()
    logger.info("Iniciando: %s", " ".join(comando[1:]))

    try:
        processo = subprocess.run(
            comando,
            cwd=PASTA_PROJETO,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TEMPO_MAXIMO_SEGUNDOS,
            check=False,  # o código de saída é devolvido ao n8n, não vira exceção aqui
        )
        codigo, log = processo.returncode, processo.stdout + processo.stderr
    except subprocess.TimeoutExpired as erro:
        codigo = -1
        log = f"{erro.stdout or ''}{erro.stderr or ''}\nTempo máximo de {TEMPO_MAXIMO_SEGUNDOS} s excedido"

    print(log, flush=True)  # aparece em `docker compose logs pipeline`
    duracao = round(time.monotonic() - inicio, 1)
    logger.info("Terminou com código %s em %s s", codigo, duracao)

    return {
        "sucesso": codigo == 0,
        "exit_code": codigo,
        "duracao_segundos": duracao,
        "comando": " ".join(comando[1:]),
        "resumo": resumir(log),
        "log_final": log.strip().splitlines()[-LINHAS_DE_LOG:],
    }


class Manipulador(BaseHTTPRequestHandler):
    def _responder(self, status: int, corpo: dict) -> None:
        dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def do_GET(self) -> None:  # nome exigido pela biblioteca
        if self.path == "/saude":
            self._responder(200, {"ok": True, "executando": trava.locked()})
        else:
            self._responder(404, {"erro": "rota não encontrada"})

    def do_POST(self) -> None:
        if self.path != "/executar":
            self._responder(404, {"erro": "rota não encontrada"})
            return

        try:
            tamanho = int(self.headers.get("Content-Length") or 0)
            pedido = json.loads(self.rfile.read(tamanho) or b"{}") if tamanho else {}
            comando = montar_comando(pedido)
        except (ValueError, json.JSONDecodeError) as erro:
            self._responder(400, {"erro": str(erro)})
            return

        if not trava.acquire(blocking=False):
            self._responder(409, {"erro": "já existe um pipeline em execução"})
            return

        try:
            self._responder(200, executar(comando))
        finally:
            trava.release()

    def log_message(self, formato: str, *args) -> None:
        logger.info("%s %s", self.address_string(), formato % args)


if __name__ == "__main__":
    logger.info("Executor ouvindo na porta %i | projeto em %s", PORTA, PASTA_PROJETO)
    ThreadingHTTPServer(
        ("0.0.0.0", PORTA), Manipulador
    ).serve_forever()  # só na rede interna
