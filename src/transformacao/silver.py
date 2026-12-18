"""Carga da silver a partir da bronze (spec §7.1).

Roda sozinha, sem chamar as APIs: lê a resposta mais recente de cada URL da bronze, achata,
tipa e grava com upsert. Rodar de novo não duplica nada (chaves primárias + on conflict).
"""

import logging
from datetime import date
from typing import Any

import pandas as pd
from sqlalchemy import Connection, Engine, text

from transformacao import parsers

logger = logging.getLogger(__name__)

SQL_RESPOSTAS_MAIS_RECENTES = text(
    """
    select distinct on (url) id, parametros, payload
    from bronze.api_respostas
    where recurso = :recurso
    order by url, id desc
    """
)

SQL_INDICADORES = text(
    """
    select cod_indicador, fonte, codigo_tabela, codigo_variavel, periodicidade, nivel
    from silver.dim_indicador
    """
)

SQL_UPSERT_REGIAO = text(
    """
    insert into silver.dim_regiao as d (cod_regiao, sigla_regiao, nome_regiao, bronze_id)
    values (:cod_regiao, :sigla_regiao, :nome_regiao, :bronze_id)
    on conflict (cod_regiao) do update set
        sigla_regiao = excluded.sigla_regiao,
        nome_regiao  = excluded.nome_regiao,
        bronze_id    = excluded.bronze_id,
        carregado_em = now()
    where d.bronze_id < excluded.bronze_id
    """
)

SQL_UPSERT_UF = text(
    """
    insert into silver.dim_uf as d (cod_uf, sigla_uf, nome_uf, cod_regiao, bronze_id)
    values (:cod_uf, :sigla_uf, :nome_uf, :cod_regiao, :bronze_id)
    on conflict (cod_uf) do update set
        sigla_uf     = excluded.sigla_uf,
        nome_uf      = excluded.nome_uf,
        cod_regiao   = excluded.cod_regiao,
        bronze_id    = excluded.bronze_id,
        carregado_em = now()
    where d.bronze_id < excluded.bronze_id
    """
)

SQL_UPSERT_MUNICIPIO = text(
    """
    insert into silver.dim_municipio as d
        (cod_municipio, nome_municipio, cod_uf, cod_regiao_imediata, nome_regiao_imediata, bronze_id)
    values
        (:cod_municipio, :nome_municipio, :cod_uf, :cod_regiao_imediata, :nome_regiao_imediata, :bronze_id)
    on conflict (cod_municipio) do update set
        nome_municipio       = excluded.nome_municipio,
        cod_uf               = excluded.cod_uf,
        cod_regiao_imediata  = excluded.cod_regiao_imediata,
        nome_regiao_imediata = excluded.nome_regiao_imediata,
        bronze_id            = excluded.bronze_id,
        carregado_em         = now()
    where d.bronze_id < excluded.bronze_id
    """
)

SQL_MARCAR_CAPITAIS = text(
    """
    update silver.dim_municipio m
    set is_capital = exists (select 1 from silver.ref_capitais c where c.cod_municipio = m.cod_municipio)
    where m.is_capital is distinct from
          exists (select 1 from silver.ref_capitais c where c.cod_municipio = m.cod_municipio)
    """
)

SQL_UPSERT_FATO_MUNICIPAL = text(
    """
    insert into silver.fato_indicador_municipal as f
        (cod_municipio, cod_indicador, ano, valor, bronze_id)
    values
        (:cod_municipio, :cod_indicador, :ano, :valor, :bronze_id)
    on conflict (cod_municipio, cod_indicador, ano) do update set
        valor        = excluded.valor,
        bronze_id    = excluded.bronze_id,
        carregado_em = now()
    where f.bronze_id < excluded.bronze_id
    """
)

SQL_UPSERT_FATO_MACRO = text(
    """
    insert into silver.fato_indicador_macro as f (data, cod_indicador, valor, bronze_id)
    values (:data, :cod_indicador, :valor, :bronze_id)
    on conflict (data, cod_indicador) do update set
        valor        = excluded.valor,
        bronze_id    = excluded.bronze_id,
        carregado_em = now()
    where f.bronze_id < excluded.bronze_id
    """
)

NIVEL_API = {"municipio": "N6", "brasil": "N1"}


def _ler_respostas(conexao: Connection, recurso: str) -> list[dict[str, Any]]:
    linhas = conexao.execute(
        SQL_RESPOSTAS_MAIS_RECENTES, {"recurso": recurso}
    ).mappings()
    return [dict(linha) for linha in linhas]


def _para_registros(df: pd.DataFrame) -> list[dict[str, Any]]:
    """DataFrame -> lista de dicts com tipos Python (int, Decimal, date, None) para o driver."""
    return df.astype(object).where(df.notna(), None).to_dict("records")


def _deduplicar(linhas: list[dict], chave: list[str]) -> pd.DataFrame:
    """Mantém, para cada chave, a linha da resposta mais nova da bronze (maior bronze_id)."""
    df = pd.DataFrame(linhas)
    if df.empty:
        return df

    return df.sort_values("bronze_id").drop_duplicates(subset=chave, keep="last")


def ler_mapa_indicadores(conexao: Connection) -> dict[str, dict]:
    """Lê a dim_indicador e monta os mapas de código de origem -> cod_indicador."""
    ibge: dict[tuple[str, str, str], dict] = {}
    bcb: dict[str, dict] = {}

    for linha in conexao.execute(SQL_INDICADORES).mappings():
        if linha["fonte"] == "IBGE":
            chave = (
                linha["codigo_tabela"],
                linha["codigo_variavel"],
                NIVEL_API[linha["nivel"]],
            )
            ibge[chave] = dict(linha)
        else:
            bcb[linha["codigo_tabela"]] = dict(linha)

    if not ibge or not bcb:
        raise RuntimeError(
            "silver.dim_indicador vazia. Rode: src/db.py --criar-estrutura"
        )

    return {"ibge": ibge, "bcb": bcb}


def carregar_dimensoes(engine: Engine) -> int:
    """Carrega região, UF e município a partir das Localidades. Devolve a quantidade de municípios da API."""
    with engine.begin() as conexao:
        respostas = {
            r["parametros"]["localidade"]: r
            for r in _ler_respostas(conexao, "localidades")
        }

        faltando = {"regioes", "estados", "municipios"} - respostas.keys()
        if faltando:
            raise RuntimeError(
                f"Bronze sem Localidades/{sorted(faltando)}. Rode a bronze antes."
            )

        def com_bronze_id(linhas: list[dict], recurso: str) -> list[dict]:
            return [
                {**linha, "bronze_id": respostas[recurso]["id"]} for linha in linhas
            ]

        regioes = com_bronze_id(
            parsers.achatar_regioes(respostas["regioes"]["payload"]), "regioes"
        )
        estados = com_bronze_id(
            parsers.achatar_estados(respostas["estados"]["payload"]), "estados"
        )
        municipios = com_bronze_id(
            parsers.achatar_municipios(respostas["municipios"]["payload"]), "municipios"
        )

        conexao.execute(SQL_UPSERT_REGIAO, regioes)
        conexao.execute(SQL_UPSERT_UF, estados)
        conexao.execute(SQL_UPSERT_MUNICIPIO, municipios)
        conexao.execute(SQL_MARCAR_CAPITAIS)

    logger.info(
        "Dimensões: %i regiões, %i UFs, %i municípios",
        len(regioes),
        len(estados),
        len(municipios),
    )

    return len(municipios)


def _periodo_para_data(periodo: str, periodicidade: str) -> date:
    """Fato macro guarda data: mês -> dia 1; ano -> 1º de janeiro."""
    if periodicidade == "mensal":
        return parsers.converter_mes(periodo)

    return date(parsers.converter_ano(periodo), 1, 1)


def carregar_fatos_ibge(engine: Engine, mapa: dict[str, dict]) -> dict[str, int]:
    """Achata as respostas dos Agregados: nível N6 vai para o fato municipal; N1 para o fato macro."""
    municipais: list[dict] = []
    macro: list[dict] = []

    with engine.begin() as conexao:
        for resposta in _ler_respostas(conexao, "agregados"):
            tabela = resposta["parametros"]["tabela"]

            for linha in parsers.achatar_agregado(resposta["payload"]):
                indicador = mapa["ibge"].get(
                    (tabela, linha["cod_variavel"], linha["nivel"])
                )
                if indicador is None:
                    raise ValueError(
                        f"Sem indicador na dim_indicador para tabela {tabela}, "
                        f"variável {linha['cod_variavel']}, nível {linha['nivel']} "
                        f"(bronze id {resposta['id']})"
                    )

                if linha["nivel"] == "N6":
                    municipais.append(
                        {
                            "cod_municipio": linha["cod_localidade"],
                            "cod_indicador": indicador["cod_indicador"],
                            "ano": parsers.converter_ano(linha["periodo"]),
                            "valor": linha["valor"],
                            "bronze_id": resposta["id"],
                        }
                    )
                else:
                    macro.append(
                        {
                            "data": _periodo_para_data(
                                linha["periodo"], indicador["periodicidade"]
                            ),
                            "cod_indicador": indicador["cod_indicador"],
                            "valor": linha["valor"],
                            "bronze_id": resposta["id"],
                        }
                    )

        df_municipal = _deduplicar(
            municipais, ["cod_municipio", "cod_indicador", "ano"]
        )
        df_macro = _deduplicar(macro, ["data", "cod_indicador"])

        if not df_municipal.empty:
            conexao.execute(SQL_UPSERT_FATO_MUNICIPAL, _para_registros(df_municipal))
        if not df_macro.empty:
            conexao.execute(SQL_UPSERT_FATO_MACRO, _para_registros(df_macro))

    logger.info(
        "Fatos IBGE: %i linhas municipais (%i sem valor), %i linhas nacionais (%i sem valor)",
        len(df_municipal),
        int(df_municipal["valor"].isna().sum()) if not df_municipal.empty else 0,
        len(df_macro),
        int(df_macro["valor"].isna().sum()) if not df_macro.empty else 0,
    )

    return {"municipal": len(df_municipal), "macro_ibge": len(df_macro)}


def carregar_fatos_bcb(engine: Engine, mapa: dict[str, dict]) -> dict[str, int]:
    """Achata as séries do SGS e grava no fato macro (uma linha por dia)."""
    macro: list[dict] = []

    with engine.begin() as conexao:
        for resposta in _ler_respostas(conexao, "sgs"):
            codigo = resposta["parametros"]["codigo"]
            indicador = mapa["bcb"].get(codigo)
            if indicador is None:
                raise ValueError(f"Série SGS {codigo} sem indicador na dim_indicador")

            for linha in parsers.achatar_sgs(resposta["payload"]):
                macro.append(
                    {
                        **linha,
                        "cod_indicador": indicador["cod_indicador"],
                        "bronze_id": resposta["id"],
                    }
                )

        df_macro = _deduplicar(macro, ["data", "cod_indicador"])
        if not df_macro.empty:
            conexao.execute(SQL_UPSERT_FATO_MACRO, _para_registros(df_macro))

    logger.info("Fatos BCB: %i linhas diárias", len(df_macro))

    return {"macro_bcb": len(df_macro)}


def executar_silver(engine: Engine) -> dict[str, int]:
    """Carrega dimensões e fatos da silver a partir do que já está na bronze."""
    with engine.connect() as conexao:
        mapa = ler_mapa_indicadores(conexao)

    resumo = {"qtd_municipios_api": carregar_dimensoes(engine)}
    resumo |= carregar_fatos_ibge(engine, mapa)
    resumo |= carregar_fatos_bcb(engine, mapa)

    return resumo
