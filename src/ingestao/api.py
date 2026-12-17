import logging
import time
from typing import Any
from urllib.parse import urlsplit

import requests

from ingestao.config import URL_IBGE_LOCALIDADES

logger = logging.getLogger(__name__)

TIMEOUT = (5, 60)
MAX_TENTATIVAS = 4
ESPERA_BASE_SEGUNDOS = 1.0


class RetriableError(Exception):
    def __init__(self, motivo: str, espera: float | None = None) -> None:
        super().__init__(motivo)
        self.espera = espera


def criar_sessao() -> requests.Session:
    s = requests.Session()
    s.headers.update({"Accept": "application/json"})

    return s


def _ler_retry_after(response: requests.Response) -> float | None:
    """Devolve os segundos do header Retry-After, quando vier como número."""
    valor = response.headers.get("Retry-After")

    return float(valor) if valor and valor.isdigit() else None


def _requisitar(
    sessao: requests.Session, url_api: str, parametros: dict | None
) -> dict[str, Any]:
    """Faz uma única chamada GET e devolve payload, URL final e status."""
    response = sessao.get(url=url_api, params=parametros, timeout=TIMEOUT)

    if response.status_code == 429:
        raise RetriableError(
            "429: limite de requisições", espera=_ler_retry_after(response)
        )

    if response.status_code >= 500:
        raise RetriableError(f"{response.status_code}: erro no servidor")

    response.raise_for_status()

    return {
        "url": response.url,
        "status_http": response.status_code,
        "payload": response.json(),
    }


def buscar_json(
    sessao: requests.Session, url_api: str, parametros: dict | None = None
) -> dict[str, Any]:
    """GET com nova tentativa e espera crescente em 429, 5xx, timeout e falha de conexão."""
    tentativa = 1

    while True:
        try:
            return _requisitar(sessao, url_api, parametros)
        except (RetriableError, requests.Timeout, requests.ConnectionError) as erro:
            if tentativa >= MAX_TENTATIVAS:
                logger.error(
                    "Falha definitiva em %s após %i tentativas: %s",
                    url_api,
                    tentativa,
                    erro,
                )
                raise

            espera = getattr(erro, "espera", None)
            if espera is None:
                espera = ESPERA_BASE_SEGUNDOS * 2 ** (tentativa - 1)

            logger.warning(
                "Tentativa %i/%i falhou em %s: %s. Nova tentativa em %.0f s",
                tentativa,
                MAX_TENTATIVAS,
                url_api,
                erro,
                espera,
            )
            time.sleep(espera)
            tentativa += 1


def extrair_localidades(
    localidade: str, sessao: requests.Session, execucao_id: str
) -> dict[str, Any]:
    """Busca um recurso de Localidades (regioes, estados, municipios) e devolve o registro da bronze."""
    url = f"{URL_IBGE_LOCALIDADES}{localidade}"
    resposta = buscar_json(sessao=sessao, url_api=url)

    logger.info("%s extraído com %i linhas", localidade, len(resposta["payload"]))

    return {
        "execucao_id": execucao_id,
        "fonte": "IBGE",
        "recurso": "localidades",
        "endpoint": urlsplit(resposta["url"]).path,
        "parametros": {"localidade": localidade},
        "url": resposta["url"],
        "status_http": resposta["status_http"],
        "payload": resposta["payload"],
    }
