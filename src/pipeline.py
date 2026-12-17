"""Orquestrador do Radar de Expansão.

Etapa atual: extração das APIs + carga da bronze (modo completo).
O modo incremental entra junto com a silver, porque compara com o último período salvo lá (spec §5.4).

Uso: python src/pipeline.py --modo completo
"""

import argparse
import logging
import sys
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import partial
from typing import Any

import requests
from sqlalchemy import Engine

from db import criar_engine, testar_conexao
from ingestao import bcb, ibge
from ingestao.bronze import registrar_execucao, salvar_resposta
from ingestao.cliente_http import criar_sessao
from ingestao.config import (
    AGREGADOS_MUNICIPAIS,
    DATA_INICIAL_MACRO,
    IPCA,
    LOG_LEVEL,
    RECURSOS_LOCALIDADES,
    SERIES_BCB,
)

logger = logging.getLogger("pipeline")


@dataclass
class Execucao:
    """Estado de uma execução: identificação e contadores para bronze.execucoes."""

    execucao_id: str
    origem: str
    origem_id: str | None
    modo: str
    iniciada_em: datetime
    qtd_chamadas: int = 0
    qtd_respostas_novas: int = 0
    falhas: list[str] = field(default_factory=list)


def processar_lote(
    descricao: str,
    extrair: Callable[[], dict[str, Any]],
    engine: Engine,
    execucao: Execucao,
) -> dict[str, Any] | None:
    """Extrai um lote e grava na bronze. Se falhar, registra e segue para o próximo lote."""
    execucao.qtd_chamadas += 1

    try:
        registro = extrair()
        _, nova = salvar_resposta(engine, registro)
    except Exception as erro:  # noqa: BLE001 — um lote com problema não derruba os demais
        execucao.falhas.append(f"{descricao}: {erro}")
        logger.error("Lote falhou (%s): %s", descricao, erro)
        return None

    if nova:
        execucao.qtd_respostas_novas += 1

    return registro


def listar_periodos_seguro(
    sessao: requests.Session, tabela: str, periodo_inicial: int, execucao: Execucao
) -> list[str]:
    """Lista períodos; se a consulta falhar, registra a falha e devolve lista vazia."""
    try:
        return ibge.listar_periodos(sessao, tabela, periodo_inicial)
    except Exception as erro:  # noqa: BLE001 — registra e segue
        execucao.falhas.append(f"períodos da tabela {tabela}: {erro}")
        logger.error(
            "Não foi possível listar os períodos da tabela %s: %s", tabela, erro
        )
        return []


def carregar_localidades(
    sessao: requests.Session, engine: Engine, execucao: Execucao
) -> list[int]:
    """Carrega regiões, estados e municípios. Devolve os códigos das UFs, usados nos lotes seguintes."""
    registros = {}

    for recurso in RECURSOS_LOCALIDADES:
        registros[recurso] = processar_lote(
            descricao=f"localidades/{recurso}",
            extrair=partial(
                ibge.extrair_localidades, recurso, sessao, execucao.execucao_id
            ),
            engine=engine,
            execucao=execucao,
        )

    if registros["estados"] is None:
        raise RuntimeError("Sem a lista de estados não dá para montar os lotes por UF.")

    return ibge.ids_das_ufs(registros["estados"])


def carregar_agregados_municipais(
    sessao: requests.Session, engine: Engine, execucao: Execucao, ufs: list[int]
) -> None:
    """Carrega população, Censo e PIB em lotes de 1 tabela × 1 período × 1 UF."""
    for agregado in AGREGADOS_MUNICIPAIS:
        periodos = listar_periodos_seguro(
            sessao, agregado["tabela"], agregado["periodo_inicial"], execucao
        )

        for periodo in periodos:
            for uf in ufs:
                processar_lote(
                    descricao=f"{agregado['nome']} {periodo} UF {uf}",
                    extrair=partial(
                        ibge.extrair_agregado,
                        sessao,
                        execucao.execucao_id,
                        agregado["tabela"],
                        periodo,
                        agregado["variaveis"],
                        f"N6[N3[{uf}]]",
                    ),
                    engine=engine,
                    execucao=execucao,
                )

            if agregado["validar_total_brasil"]:
                processar_lote(
                    descricao=f"{agregado['nome']} {periodo} total Brasil",
                    extrair=partial(
                        ibge.extrair_agregado,
                        sessao,
                        execucao.execucao_id,
                        agregado["tabela"],
                        periodo,
                        agregado["variaveis"],
                        "N1[all]",
                    ),
                    engine=engine,
                    execucao=execucao,
                )


def carregar_ipca(sessao: requests.Session, engine: Engine, execucao: Execucao) -> None:
    """Carrega o IPCA (variação mensal e acumulado 12 meses) em lotes de 1 ano."""
    periodos = listar_periodos_seguro(
        sessao, IPCA["tabela"], IPCA["periodo_inicial"], execucao
    )

    for ano, meses in ibge.agrupar_periodos_por_ano(periodos).items():
        processar_lote(
            descricao=f"{IPCA['nome']} {ano}",
            extrair=partial(
                ibge.extrair_agregado,
                sessao,
                execucao.execucao_id,
                IPCA["tabela"],
                "|".join(meses),
                IPCA["variaveis"],
                "N1[all]",
                IPCA["classificacao"],
            ),
            engine=engine,
            execucao=execucao,
        )


def carregar_series_bcb(
    sessao: requests.Session, engine: Engine, execucao: Execucao
) -> None:
    """Carrega Selic e dólar em janelas de até 5 anos, de DATA_INICIAL_MACRO até hoje."""
    janelas = bcb.gerar_janelas(DATA_INICIAL_MACRO, datetime.now(UTC).date())

    for codigo, indicador in SERIES_BCB.items():
        for inicio, fim in janelas:
            processar_lote(
                descricao=f"{indicador} {inicio:%d/%m/%Y} a {fim:%d/%m/%Y}",
                extrair=partial(
                    bcb.extrair_serie, sessao, execucao.execucao_id, codigo, inicio, fim
                ),
                engine=engine,
                execucao=execucao,
            )


def carregar_bronze(engine: Engine, execucao: Execucao) -> None:
    """Executa todas as extrações na ordem e grava cada resposta na bronze."""
    with criar_sessao() as sessao:
        ufs = carregar_localidades(sessao, engine, execucao)
        logger.info("%i UFs encontradas; iniciando agregados municipais", len(ufs))

        carregar_agregados_municipais(sessao, engine, execucao, ufs)
        carregar_ipca(sessao, engine, execucao)
        carregar_series_bcb(sessao, engine, execucao)


def ler_argumentos(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pipeline do Radar de Expansão")
    parser.add_argument(
        "--modo",
        choices=["completo"],
        default="completo",
        help="completo: busca todos os lotes (incremental entra com a silver)",
    )
    parser.add_argument(
        "--origem", choices=["manual", "github_actions", "n8n"], default="manual"
    )
    parser.add_argument("--origem-id", default=None)

    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s | %(message)s"
    )
    args = ler_argumentos(argv)

    execucao = Execucao(
        execucao_id=str(uuid.uuid4()),
        origem=args.origem,
        origem_id=args.origem_id or None,
        modo=args.modo,
        iniciada_em=datetime.now(UTC),
    )
    logger.info("Execução %s iniciada (modo %s)", execucao.execucao_id, execucao.modo)

    engine = criar_engine()
    testar_conexao(engine)

    erro_geral = None
    try:
        carregar_bronze(engine, execucao)
    except Exception as erro:
        erro_geral = f"{type(erro).__name__}: {erro}"
        logger.exception("Execução interrompida")
    finally:
        problemas = ([erro_geral] if erro_geral else []) + execucao.falhas
        status = "falha" if problemas else "sucesso"

        registrar_execucao(
            engine,
            {
                "execucao_id": execucao.execucao_id,
                "origem": execucao.origem,
                "origem_id": execucao.origem_id,
                "modo": execucao.modo,
                "status": status,
                "iniciada_em": execucao.iniciada_em,
                "qtd_chamadas": execucao.qtd_chamadas,
                "qtd_respostas_novas": execucao.qtd_respostas_novas,
                "qtd_lotes_falhos": len(execucao.falhas),
                "erro": "; ".join(problemas)[:4000] or None,
            },
        )

        logger.info(
            "Execução %s finalizada: %s | %i lotes | %i respostas novas | %i falhas",
            execucao.execucao_id,
            status,
            execucao.qtd_chamadas,
            execucao.qtd_respostas_novas,
            len(execucao.falhas),
        )

    return 0 if status == "sucesso" else 1


if __name__ == "__main__":
    sys.exit(main())
