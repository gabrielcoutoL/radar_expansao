"""Recalcula a gold a partir da silver (spec §7.2).

Os scripts de sql/gold/ rodam em ordem, numa única transação, e as validações Q5–Q7 rodam
antes do commit: se alguma falhar, a transação é desfeita e o dashboard continua vendo a
versão anterior da gold.
"""

import logging
from pathlib import Path

from sqlalchemy import Engine, text

from transformacao.qualidade import validar_gold

logger = logging.getLogger(__name__)

PASTA_GOLD = Path(__file__).resolve().parents[2] / "sql" / "gold"

SQL_RESUMO = text(
    """
    select
        (select count(*) from gold.indicadores_municipio)                      as municipios,
        (select count(*) from gold.ranking_expansao where escopo = 'UF')       as ranqueados,
        (select count(distinct sigla_uf) from gold.ranking_expansao)           as ufs_com_ranking,
        (select count(*) from gold.contexto_macro)                             as meses
    """
)


class GoldInvalida(Exception):
    """A gold recalculada não passou nas validações; nada foi gravado."""


def executar_gold(engine: Engine) -> dict[str, int]:
    """Roda sql/gold/*.sql e as validações numa transação. Devolve um resumo das tabelas."""
    scripts = sorted(PASTA_GOLD.glob("*.sql"))
    if not scripts:
        raise RuntimeError(f"Nenhum script encontrado em {PASTA_GOLD}")

    with engine.begin() as conexao:
        for script in scripts:
            # no_parameters: o SQL vai direto ao driver, sem tratar ":" e "%" como parâmetros
            conexao.exec_driver_sql(
                script.read_text(encoding="utf-8"),
                execution_options={"no_parameters": True},
            )
            logger.info("Gold: executado %s", script.name)

        problemas = validar_gold(conexao)
        if problemas:
            raise GoldInvalida("; ".join(problemas))  # desfaz a transação inteira

        resumo = dict(conexao.execute(SQL_RESUMO).mappings().one())

    logger.info(
        "Gold: %i municípios, %i no ranking por UF (%i UFs), %i meses de contexto macro",
        resumo["municipios"],
        resumo["ranqueados"],
        resumo["ufs_com_ranking"],
        resumo["meses"],
    )

    return resumo
