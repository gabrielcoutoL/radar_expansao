"""Gravação na camada bronze: monta o registro de cada chamada e insere sem transformar o payload."""

import hashlib
import json
import logging
from typing import Any
from urllib.parse import unquote, urlsplit

from sqlalchemy import Engine, text

logger = logging.getLogger(__name__)

SQL_INSERIR_RESPOSTA = text(
    """
    insert into bronze.api_respostas
        (execucao_id, fonte, recurso, endpoint, parametros,
         url, status_http, payload, hash_payload)
    values
        (:execucao_id, :fonte, :recurso, :endpoint, cast(:parametros as jsonb),
         :url, :status_http, cast(:payload as jsonb), :hash_payload)
    on conflict (url, hash_payload) do nothing
    returning id
    """
)

SQL_BUSCAR_ID_EXISTENTE = text(
    """
    select id
    from bronze.api_respostas
    where url = :url
      and hash_payload = :hash_payload
    """
)

SQL_INSERIR_EXECUCAO = text(
    """
    insert into bronze.execucoes
        (execucao_id, origem, origem_id, modo, status, iniciada_em,
         qtd_chamadas, qtd_respostas_novas, qtd_lotes_falhos, erro)
    values
        (:execucao_id, :origem, :origem_id, :modo, :status, :iniciada_em,
         :qtd_chamadas, :qtd_respostas_novas, :qtd_lotes_falhos, :erro)
    """
)


def montar_registro(
    execucao_id: str,
    fonte: str,
    recurso: str,
    resposta: dict[str, Any],
    parametros: dict[str, Any],
) -> dict[str, Any]:
    """Junta a resposta do cliente HTTP com os metadados no formato de bronze.api_respostas."""
    return {
        "execucao_id": execucao_id,
        "fonte": fonte,
        "recurso": recurso,
        "endpoint": unquote(urlsplit(resposta["url"]).path),
        "parametros": parametros,
        "url": resposta["url"],
        "status_http": resposta["status_http"],
        "payload": resposta["payload"],
    }


def calcular_hash(payload: Any) -> str:
    """MD5 do JSON com chaves ordenadas: a mesma resposta gera sempre o mesmo hash."""
    serializado = json.dumps(payload, sort_keys=True, ensure_ascii=False)

    return hashlib.md5(serializado.encode("utf-8")).hexdigest()


def salvar_resposta(engine: Engine, registro: dict[str, Any]) -> tuple[int, bool]:
    """Insere o registro na bronze. Devolve (id, nova); se a resposta já existia, devolve o id existente."""
    hash_payload = calcular_hash(registro["payload"])

    valores = {
        **registro,
        "parametros": json.dumps(registro["parametros"], ensure_ascii=False),
        "payload": json.dumps(registro["payload"], ensure_ascii=False),
        "hash_payload": hash_payload,
    }

    with engine.begin() as conexao:
        bronze_id = conexao.execute(SQL_INSERIR_RESPOSTA, valores).scalar()

        if bronze_id is not None:
            return bronze_id, True

        bronze_id = conexao.execute(
            SQL_BUSCAR_ID_EXISTENTE,
            {"url": registro["url"], "hash_payload": hash_payload},
        ).scalar_one()

    logger.debug(
        "Resposta já existia na bronze (id %i): %s", bronze_id, registro["url"]
    )

    return bronze_id, False


def registrar_execucao(engine: Engine, execucao: dict[str, Any]) -> None:
    """Grava uma linha em bronze.execucoes ao final do pipeline (sucesso ou falha)."""
    with engine.begin() as conexao:
        conexao.execute(SQL_INSERIR_EXECUCAO, execucao)
