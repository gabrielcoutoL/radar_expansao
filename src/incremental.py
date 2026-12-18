"""Consultas à silver usadas pelo modo incremental da bronze (spec §5.4).

A unidade de controle é o lote (ano × UF), não o ano: se uma carga parar no meio,
a próxima execução busca só os lotes que ficaram faltando.
"""

from datetime import date

from sqlalchemy import Engine, text

SQL_LOTES_MUNICIPAIS = text(
    """
    select distinct ano::text as ano, (cod_municipio / 100000)::int as cod_uf
    from silver.fato_indicador_municipal
    where cod_indicador = :indicador
    """
)

SQL_ANOS_MACRO = text(
    """
    select distinct extract(year from data)::int::text as ano
    from silver.fato_indicador_macro
    where cod_indicador = :indicador
    """
)

SQL_MESES_MACRO = text(
    """
    select distinct to_char(data, 'YYYYMM') as mes
    from silver.fato_indicador_macro
    where cod_indicador = :indicador
    """
)

SQL_ULTIMA_DATA = text(
    """
    select max(data)
    from silver.fato_indicador_macro
    where cod_indicador = :indicador
      and valor is not null
    """
)


def lotes_carregados(engine: Engine, indicador: str) -> set[tuple[str, int]]:
    """Pares (ano, cod_uf) que já têm linhas na silver para o indicador."""
    with engine.connect() as conexao:
        linhas = conexao.execute(SQL_LOTES_MUNICIPAIS, {"indicador": indicador})
        return {(linha.ano, linha.cod_uf) for linha in linhas}


def anos_carregados(engine: Engine, indicador: str) -> set[str]:
    """Anos que já têm linha no fato macro (ex.: POP_EST_BR)."""
    with engine.connect() as conexao:
        return {
            linha.ano
            for linha in conexao.execute(SQL_ANOS_MACRO, {"indicador": indicador})
        }


def meses_carregados(engine: Engine, indicador: str) -> set[str]:
    """Meses AAAAMM que já têm linha no fato macro (ex.: IPCA_MES)."""
    with engine.connect() as conexao:
        return {
            linha.mes
            for linha in conexao.execute(SQL_MESES_MACRO, {"indicador": indicador})
        }


def ultima_data(engine: Engine, indicador: str) -> date | None:
    """Última data com valor no fato macro (séries do BCB)."""
    with engine.connect() as conexao:
        return conexao.execute(SQL_ULTIMA_DATA, {"indicador": indicador}).scalar()
