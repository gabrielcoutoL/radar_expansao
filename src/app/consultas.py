"""Leitura da camada gold para o dashboard.

O app só lê a gold, com o usuário somente leitura (spec §11 e §12). A URL vem de
`[connections.radar]` nos secrets do Streamlit ou, no desenvolvimento local, da variável
de ambiente DATABASE_URL_LEITURA. Os resultados ficam em cache por 1 hora.
"""

import os
from decimal import Decimal

import pandas as pd
import streamlit as st
from sqlalchemy.engine import Connection

TTL = "1h"


def _url_leitura() -> str | None:
    """URL do usuário de leitura: secrets do Streamlit primeiro, DATABASE_URL_LEITURA do .env depois."""
    try:
        url = st.secrets["connections"]["radar"]["url"]
    except Exception:  # noqa: BLE001 — sem secrets.toml ou sem a seção: tenta o .env
        # python-dotenv só existe no ambiente local (uv); no Cloud vale o secrets
        try:
            from dotenv import load_dotenv

            load_dotenv()
        except ImportError:
            pass
        url = os.getenv("DATABASE_URL_LEITURA")

    if url and url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)  # driver psycopg 3, como no pipeline

    return url


def conexao() -> Connection:
    url = _url_leitura()
    if not url:
        st.error(
            "Conexão com o banco não configurada. Defina `[connections.radar] url` em "
            "`.streamlit/secrets.toml` (ou nos Secrets do Streamlit Cloud) com o usuário "
            "`leitor_dashboard`."
        )
        st.stop()

    return st.connection("radar", type="sql", url=url)


def _para_float(df: pd.DataFrame) -> pd.DataFrame:
    """Colunas numeric do Postgres chegam como Decimal; o pandas e o Plotly preferem float."""
    for coluna in df.columns:
        amostra = df[coluna].dropna()
        if not amostra.empty and isinstance(amostra.iloc[0], Decimal):
            df[coluna] = pd.to_numeric(df[coluna], errors="coerce")
    return df


def _consultar(sql: str) -> pd.DataFrame:
    return _para_float(conexao().query(sql, ttl=TTL))


def ranking() -> pd.DataFrame:
    """gold.ranking_expansao: recortes UF e BR (P1, P2, P5)."""
    return _consultar(
        """
        select escopo, posicao, cod_municipio, nome_municipio, sigla_uf, nome_regiao,
               nota_final, nota_renda, nota_mercado, nota_crescimento, nota_dinamismo,
               populacao, pib_per_capita_reais, tx_cresc_pop_censo_aa_pct, cagr_pib_5a_pct,
               qtd_elegiveis_escopo, calculado_em
        from gold.ranking_expansao
        order by escopo, sigla_uf, posicao
        """
    )


def indicadores() -> pd.DataFrame:
    """gold.indicadores_municipio: uma linha por município (P3, P4)."""
    return _consultar("select * from gold.indicadores_municipio order by nome_municipio")


def contexto_macro() -> pd.DataFrame:
    """gold.contexto_macro: um mês fechado por linha (P6 a P9)."""
    df = _consultar("select * from gold.contexto_macro order by mes")
    df["mes"] = pd.to_datetime(df["mes"])
    return df


def criterios() -> pd.DataFrame:
    return _consultar(
        "select cod_criterio, nome_criterio, coluna_indicador, peso, justificativa "
        "from gold.ranking_criterios order by cod_criterio"
    )


def parametros() -> dict[str, str]:
    df = _consultar("select parametro, valor from gold.parametros")
    return dict(zip(df["parametro"], df["valor"], strict=True))


def ultima_atualizacao() -> pd.Timestamp | None:
    df = _consultar("select max(calculado_em) as quando from gold.ranking_expansao")
    quando = df["quando"].iloc[0] if not df.empty else None
    if quando is None or pd.isna(quando):
        return None

    quando = pd.Timestamp(quando)
    if quando.tzinfo is None:
        quando = quando.tz_localize("UTC")
    return quando.tz_convert("America/Sao_Paulo")
