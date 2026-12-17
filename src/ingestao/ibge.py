"""Extração das APIs do IBGE (Localidades e Agregados). Só busca e devolve registros: não grava nem transforma."""

import logging
import time
from collections import defaultdict
from typing import Any

import requests

from ingestao.bronze import montar_registro
from ingestao.cliente_http import buscar_json
from ingestao.config import (
    IBGE_PAUSA_SEGUNDOS,
    URL_IBGE_AGREGADOS,
    URL_IBGE_LOCALIDADES,
)

logger = logging.getLogger(__name__)


def extrair_localidades(
    localidade: str, sessao: requests.Session, execucao_id: str
) -> dict[str, Any]:
    """Busca um recurso de Localidades (regioes, estados, municipios) e devolve o registro da bronze."""
    url = f"{URL_IBGE_LOCALIDADES}{localidade}"
    resposta = buscar_json(sessao=sessao, url_api=url)

    logger.info(
        "Localidades/%s extraído com %i linhas", localidade, len(resposta["payload"])
    )

    return montar_registro(
        execucao_id=execucao_id,
        fonte="IBGE",
        recurso="localidades",
        resposta=resposta,
        parametros={"localidade": localidade},
    )


def listar_periodos(
    sessao: requests.Session, tabela: str, periodo_inicial: int
) -> list[str]:
    """Devolve os períodos disponíveis de uma tabela, a partir de periodo_inicial (ano ou AAAAMM).

    Consulta de controle: não é gravada na bronze.
    """
    url = f"{URL_IBGE_AGREGADOS}{tabela}/periodos"
    resposta = buscar_json(sessao=sessao, url_api=url)
    time.sleep(IBGE_PAUSA_SEGUNDOS)

    periodos = sorted(
        item["id"] for item in resposta["payload"] if int(item["id"]) >= periodo_inicial
    )

    logger.info(
        "Tabela %s: %i períodos a partir de %s", tabela, len(periodos), periodo_inicial
    )

    return periodos


def extrair_agregado(
    sessao: requests.Session,
    execucao_id: str,
    tabela: str,
    periodo: str,
    variaveis: str,
    localidades: str,
    classificacao: str | None = None,
) -> dict[str, Any]:
    """Busca um lote de Agregados (tabela × período × localidades) e devolve o registro da bronze.

    `periodo` aceita vários períodos separados por "|" (usado no IPCA).
    """
    url = f"{URL_IBGE_AGREGADOS}{tabela}/periodos/{periodo}/variaveis/{variaveis}"

    query = {"localidades": localidades}
    if classificacao is not None:
        query["classificacao"] = classificacao

    resposta = buscar_json(sessao=sessao, url_api=url, parametros=query)
    time.sleep(IBGE_PAUSA_SEGUNDOS)

    qtd_series = sum(
        len(resultado["series"])
        for variavel in resposta["payload"]
        for resultado in variavel["resultados"]
    )
    logger.info(
        "Agregado %s | período %s | %s: %i séries",
        tabela,
        periodo,
        localidades,
        qtd_series,
    )

    return montar_registro(
        execucao_id=execucao_id,
        fonte="IBGE",
        recurso="agregados",
        resposta=resposta,
        parametros={
            "tabela": tabela,
            "periodo": periodo,
            "variaveis": variaveis,
            **query,
        },
    )


def ids_das_ufs(registro_estados: dict[str, Any]) -> list[int]:
    """Lê os códigos das UFs do registro de Localidades/estados (sem alterar o payload)."""
    return sorted(uf["id"] for uf in registro_estados["payload"])


def agrupar_periodos_por_ano(periodos: list[str]) -> dict[str, list[str]]:
    """Agrupa períodos AAAAMM por ano: {"2025": ["202501", ..., "202512"]}."""
    grupos: dict[str, list[str]] = defaultdict(list)

    for periodo in periodos:
        grupos[periodo[:4]].append(periodo)

    return dict(grupos)
