"""Conexão com o banco e criação da estrutura (schemas e tabelas).

Uso: python src/db.py --criar-estrutura
"""

import argparse
import logging
from pathlib import Path

from sqlalchemy import Engine, create_engine, text

from ingestao.config import DATABASE_URL, LOG_LEVEL

logger = logging.getLogger(__name__)

PASTA_SQL = Path(__file__).resolve().parents[1] / "sql"
PASTAS_ESTRUTURA = ("ddl", "seeds")  # nesta ordem: tabelas primeiro, dados fixos depois


def criar_engine() -> Engine:
    """Cria o engine do SQLAlchemy a partir do DATABASE_URL do .env.

    O Supabase entrega a URL como "postgresql://..."; aqui o driver psycopg (v3) fica explícito
    para não depender do padrão de cada versão do SQLAlchemy.
    """
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL não definida. Confira o arquivo .env.")

    url = DATABASE_URL
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)

    return create_engine(url, pool_pre_ping=True)


def testar_conexao(engine: Engine) -> None:
    """Falha cedo se o banco estiver inacessível, antes de chamar as APIs."""
    with engine.connect() as conexao:
        conexao.execute(text("select 1"))


def criar_estrutura(engine: Engine) -> None:
    """Executa sql/ddl e depois sql/seeds, cada pasta em ordem alfabética. Os scripts são idempotentes."""
    for pasta in PASTAS_ESTRUTURA:
        for arquivo in sorted((PASTA_SQL / pasta).glob("*.sql")):
            sql = arquivo.read_text(encoding="utf-8")

            with engine.begin() as conexao:
                # no_parameters: o SQL vai direto ao driver, sem tratar ":" e "%" como parâmetros
                conexao.execution_options(no_parameters=True).exec_driver_sql(sql)

            logger.info("Executado %s/%s", pasta, arquivo.name)


if __name__ == "__main__":
    logging.basicConfig(
        level=LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s | %(message)s"
    )

    parser = argparse.ArgumentParser(
        description="Utilitários do banco do Radar de Expansão"
    )
    parser.add_argument(
        "--criar-estrutura",
        action="store_true",
        help="executa sql/ddl/*.sql e depois sql/seeds/*.sql",
    )
    args = parser.parse_args()

    if args.criar_estrutura:
        criar_estrutura(criar_engine())
    else:
        parser.print_help()
