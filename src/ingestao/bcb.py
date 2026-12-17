"""Extração da API SGS do Banco Central. Só busca e devolve registros: não grava nem transforma."""

import logging
from datetime import date, timedelta
from typing import Any

import requests

from ingestao.bronze import montar_registro
from ingestao.cliente_http import buscar_json
from ingestao.config import JANELA_BCB_ANOS, URL_BCB_SGS

logger = logging.getLogger(__name__)


def _somar_anos(data: date, anos: int) -> date:
    """Soma anos a uma data; 29/02 vira 01/03 quando o ano de destino não é bissexto."""
    try:
        return data.replace(year=data.year + anos)
    except ValueError:
        return data.replace(year=data.year + anos, month=3, day=1)


def gerar_janelas(
    data_inicial: date, data_final: date, anos: int = JANELA_BCB_ANOS
) -> list[tuple[date, date]]:
    """Quebra o intervalo em janelas de até `anos` anos (limite da API para séries diárias)."""
    janelas = []
    inicio = data_inicial

    while inicio <= data_final:
        fim = min(_somar_anos(inicio, anos) - timedelta(days=1), data_final)
        janelas.append((inicio, fim))
        inicio = fim + timedelta(days=1)

    return janelas


def extrair_serie(
    sessao: requests.Session,
    execucao_id: str,
    codigo: str,
    data_inicial: date,
    data_final: date,
) -> dict[str, Any]:
    """Busca uma série do SGS numa janela de datas e devolve o registro da bronze."""
    url = f"{URL_BCB_SGS}bcdata.sgs.{codigo}/dados"
    query = {
        "formato": "json",
        "dataInicial": data_inicial.strftime("%d/%m/%Y"),
        "dataFinal": data_final.strftime("%d/%m/%Y"),
    }

    resposta = buscar_json(sessao=sessao, url_api=url, parametros=query)

    logger.info(
        "SGS %s | %s a %s: %i registros",
        codigo,
        query["dataInicial"],
        query["dataFinal"],
        len(resposta["payload"]),
    )

    return montar_registro(
        execucao_id=execucao_id,
        fonte="BCB",
        recurso="sgs",
        resposta=resposta,
        parametros={"codigo": codigo, **query},
    )
