"""Funções puras da silver: recebem o JSON da bronze e devolvem linhas planas, sem acessar banco nem rede.

Regras (spec §7.1), confirmadas na exploração da bronze:
- códigos de localidade chegam como texto nos Agregados e como inteiro nas Localidades: tudo vira int;
- marcadores de ausência ("...", "-", "..", "X", "") viram None; qualquer outro texto não numérico é erro;
- uma série pode ter vários períodos (IPCA) e uma resposta pode ter várias variáveis (Censo);
- municípios novos podem vir com níveis da hierarquia nulos (ex.: microrregiao).
"""

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

MARCADORES_AUSENTES = frozenset({"-", "...", "..", "X", ""})


def limpar_valor(texto: Any) -> Decimal | None:
    """Converte o valor textual das APIs em Decimal; marcadores de ausência viram None."""
    if texto is None:
        return None

    limpo = str(texto).strip()
    if limpo in MARCADORES_AUSENTES:
        return None

    try:
        return Decimal(limpo)
    except InvalidOperation as erro:
        raise ValueError(f"Valor inesperado na fonte: {texto!r}") from erro


def converter_mes(periodo: str) -> date:
    """'202401' -> date(2024, 1, 1)."""
    if len(periodo) != 6 or not periodo.isdigit():
        raise ValueError(f"Período mensal inválido: {periodo!r}")

    return date(int(periodo[:4]), int(periodo[4:]), 1)


def converter_data_br(texto: str) -> date:
    """'17/12/2026' -> date(2026, 12, 17)."""
    dia, mes, ano = texto.split("/")

    return date(int(ano), int(mes), int(dia))


def converter_ano(periodo: str) -> int:
    """'2024' -> 2024."""
    if len(periodo) != 4 or not periodo.isdigit():
        raise ValueError(f"Período anual inválido: {periodo!r}")

    return int(periodo)


def achatar_regioes(payload: list[dict]) -> list[dict]:
    return [
        {
            "cod_regiao": int(item["id"]),
            "sigla_regiao": item["sigla"].strip().upper(),
            "nome_regiao": item["nome"].strip(),
        }
        for item in payload
    ]


def achatar_estados(payload: list[dict]) -> list[dict]:
    return [
        {
            "cod_uf": int(item["id"]),
            "sigla_uf": item["sigla"].strip().upper(),
            "nome_uf": item["nome"].strip(),
            "cod_regiao": int(item["regiao"]["id"]),
        }
        for item in payload
    ]


def achatar_municipios(payload: list[dict]) -> list[dict]:
    """UF sai dos 2 primeiros dígitos do código; a região imediata é lida sem assumir que existe."""
    linhas = []

    for item in payload:
        cod_municipio = int(item["id"])
        regiao_imediata = item.get("regiao-imediata") or {}

        linhas.append(
            {
                "cod_municipio": cod_municipio,
                "nome_municipio": item["nome"].strip(),
                "cod_uf": cod_municipio // 100000,
                "cod_regiao_imediata": regiao_imediata.get("id"),
                "nome_regiao_imediata": regiao_imediata.get("nome"),
            }
        )

    return linhas


def achatar_agregado(payload: list[dict]) -> list[dict]:
    """Uma linha por variável × localidade × período.

    Devolve: cod_variavel, nivel (N1, N6...), cod_localidade (int), periodo (texto), valor (Decimal|None).
    """
    linhas = []

    for variavel in payload:
        for resultado in variavel["resultados"]:
            for serie in resultado["series"]:
                localidade = serie["localidade"]

                for periodo, valor in serie["serie"].items():
                    linhas.append(
                        {
                            "cod_variavel": str(variavel["id"]),
                            "nivel": localidade["nivel"]["id"],
                            "cod_localidade": int(localidade["id"]),
                            "periodo": periodo,
                            "valor": limpar_valor(valor),
                        }
                    )

    return linhas


def achatar_sgs(payload: list[dict]) -> list[dict]:
    """Uma linha por dia: data (date) e valor (Decimal|None)."""
    return [
        {
            "data": converter_data_br(item["data"]),
            "valor": limpar_valor(item["valor"]),
        }
        for item in payload
    ]
