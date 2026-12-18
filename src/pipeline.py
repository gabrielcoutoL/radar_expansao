"""Orquestrador do Radar de Expansão: bronze (extração + carga), silver e gold.

Exemplos:
    python src/pipeline.py                          # bronze incremental + silver + gold
    python src/pipeline.py --modo completo          # busca todos os lotes de novo
    python src/pipeline.py --camadas silver,gold    # recalcula a partir da bronze existente
    python src/pipeline.py --camadas gold           # só a gold, a partir da silver existente
"""

import argparse
import logging
import sys
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Any

import requests
from sqlalchemy import Engine

import incremental
from db import criar_engine, testar_conexao
from ingestao import bcb, ibge
from ingestao.bronze import registrar_execucao, salvar_resposta
from ingestao.cliente_http import criar_sessao
from ingestao.config import (
    AGREGADOS_MUNICIPAIS,
    BCB_SOBREPOSICAO_DIAS,
    DATA_INICIAL_MACRO,
    INDICADOR_TOTAL_BRASIL,
    IPCA,
    LOG_LEVEL,
    RECURSOS_LOCALIDADES,
    SERIES_BCB,
)
from transformacao.gold import GoldInvalida, executar_gold
from transformacao.qualidade import validar_silver
from transformacao.silver import executar_silver

logger = logging.getLogger("pipeline")

CAMADAS_VALIDAS = ("bronze", "silver", "gold")


@dataclass
class Execucao:
    """Estado de uma execução: identificação e contadores para bronze.execucoes."""

    execucao_id: str
    origem: str
    origem_id: str | None
    modo: str
    incremental: bool
    iniciada_em: datetime
    qtd_chamadas: int = 0
    qtd_respostas_novas: int = 0
    qtd_lotes_pulados: int = 0
    falhas: list[str] = field(default_factory=list)  # lotes da bronze que falharam
    problemas_qualidade: list[str] = field(
        default_factory=list
    )  # validações da silver e da gold


# ---------------------------------------------------------------- bronze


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
    """Carrega regiões, estados e municípios (sempre: são 3 chamadas e a bronze não duplica)."""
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
    """População, Censo e PIB em lotes de 1 tabela × 1 período × 1 UF.

    No modo incremental, pula os lotes (ano, UF) que já estão na silver.
    """
    anos_total_brasil = (
        incremental.anos_carregados(engine, INDICADOR_TOTAL_BRASIL)
        if execucao.incremental
        else set()
    )

    for agregado in AGREGADOS_MUNICIPAIS:
        periodos = listar_periodos_seguro(
            sessao, agregado["tabela"], agregado["periodo_inicial"], execucao
        )
        ja_carregados = (
            incremental.lotes_carregados(engine, agregado["indicador_controle"])
            if execucao.incremental
            else set()
        )

        for periodo in periodos:
            for uf in ufs:
                if (periodo, uf) in ja_carregados:
                    execucao.qtd_lotes_pulados += 1
                    continue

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
                if periodo in anos_total_brasil:
                    execucao.qtd_lotes_pulados += 1
                    continue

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
    """IPCA em lotes de 1 ano. No incremental, busca só os meses que faltam na silver."""
    periodos = listar_periodos_seguro(
        sessao, IPCA["tabela"], IPCA["periodo_inicial"], execucao
    )

    if execucao.incremental:
        ja_carregados = incremental.meses_carregados(engine, IPCA["indicador_controle"])
        execucao.qtd_lotes_pulados += len(set(periodos) & ja_carregados)
        periodos = [p for p in periodos if p not in ja_carregados]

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
    """Selic e dólar em janelas de até 5 anos.

    No incremental, começa BCB_SOBREPOSICAO_DIAS antes da última data da silver, para nunca
    pedir um intervalo vazio (fim de semana, feriado) e para pegar eventuais revisões.
    """
    hoje = datetime.now(UTC).date()

    for codigo, indicador in SERIES_BCB.items():
        inicio = DATA_INICIAL_MACRO

        if execucao.incremental:
            ultima = incremental.ultima_data(engine, indicador)
            if ultima is not None:
                inicio = max(
                    ultima - timedelta(days=BCB_SOBREPOSICAO_DIAS), DATA_INICIAL_MACRO
                )

        for janela_inicio, janela_fim in bcb.gerar_janelas(inicio, hoje):
            processar_lote(
                descricao=f"{indicador} {janela_inicio:%d/%m/%Y} a {janela_fim:%d/%m/%Y}",
                extrair=partial(
                    bcb.extrair_serie,
                    sessao,
                    execucao.execucao_id,
                    codigo,
                    janela_inicio,
                    janela_fim,
                ),
                engine=engine,
                execucao=execucao,
            )


def carregar_bronze(engine: Engine, execucao: Execucao) -> None:
    """Executa as extrações na ordem e grava cada resposta na bronze."""
    with criar_sessao() as sessao:
        ufs = carregar_localidades(sessao, engine, execucao)
        logger.info("%i UFs encontradas; iniciando agregados municipais", len(ufs))

        carregar_agregados_municipais(sessao, engine, execucao, ufs)
        carregar_ipca(sessao, engine, execucao)
        carregar_series_bcb(sessao, engine, execucao)

    logger.info(
        "Bronze: %i lotes buscados, %i respostas novas, %i lotes já carregados (pulados), %i falhas",
        execucao.qtd_chamadas,
        execucao.qtd_respostas_novas,
        execucao.qtd_lotes_pulados,
        len(execucao.falhas),
    )


# ---------------------------------------------------------------- silver


def carregar_silver(engine: Engine, execucao: Execucao) -> None:
    """Transforma a bronze em silver e roda as validações de qualidade."""
    resumo = executar_silver(engine)
    execucao.problemas_qualidade.extend(
        validar_silver(engine, resumo["qtd_municipios_api"])
    )


# ---------------------------------------------------------------- gold


def carregar_gold(engine: Engine, execucao: Execucao) -> None:
    """Recalcula a gold, a menos que a bronze ou a silver desta execução tenham falhado (spec §5.5).

    Nesse caso a gold anterior continua no ar, consistente com a última carga boa.
    """
    if execucao.falhas or execucao.problemas_qualidade:
        logger.warning(
            "Gold não recalculada: há %i falhas de lote e %i problemas de qualidade nesta execução",
            len(execucao.falhas),
            len(execucao.problemas_qualidade),
        )
        return

    try:
        executar_gold(engine)
    except GoldInvalida as erro:
        execucao.problemas_qualidade.append(f"gold não gravada: {erro}")


# ---------------------------------------------------------------- execução


def ler_argumentos(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pipeline do Radar de Expansão")
    parser.add_argument(
        "--modo",
        choices=["incremental", "completo"],
        default="incremental",
        help="bronze: incremental busca só os lotes que faltam na silver; completo busca todos",
    )
    parser.add_argument(
        "--camadas",
        default="bronze,silver,gold",
        help="camadas a executar, separadas por vírgula (ex.: silver,gold)",
    )
    parser.add_argument(
        "--origem", choices=["manual", "github_actions", "n8n"], default="manual"
    )
    parser.add_argument("--origem-id", default=None)

    args = parser.parse_args(argv)

    args.camadas = [c.strip() for c in args.camadas.split(",") if c.strip()]
    invalidas = set(args.camadas) - set(CAMADAS_VALIDAS)
    if invalidas or not args.camadas:
        parser.error(f"--camadas aceita: {', '.join(CAMADAS_VALIDAS)}")

    return args


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s | %(message)s"
    )
    args = ler_argumentos(argv)

    roda_bronze = "bronze" in args.camadas
    execucao = Execucao(
        execucao_id=str(uuid.uuid4()),
        origem=args.origem,
        origem_id=args.origem_id or None,
        modo=args.modo if roda_bronze else "reprocessar",
        incremental=args.modo == "incremental",
        iniciada_em=datetime.now(UTC),
    )
    logger.info(
        "Execução %s iniciada | camadas: %s | modo: %s",
        execucao.execucao_id,
        ", ".join(args.camadas),
        execucao.modo,
    )

    engine = criar_engine()
    testar_conexao(engine)

    erro_geral = None
    try:
        if roda_bronze:
            carregar_bronze(engine, execucao)
        if "silver" in args.camadas:
            carregar_silver(engine, execucao)
        if "gold" in args.camadas:
            carregar_gold(engine, execucao)
    except Exception as erro:
        erro_geral = f"{type(erro).__name__}: {erro}"
        logger.exception("Execução interrompida")
    finally:
        problemas = (
            ([erro_geral] if erro_geral else [])
            + execucao.falhas
            + execucao.problemas_qualidade
        )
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
            "Execução %s finalizada: %s | %i lotes | %i respostas novas | %i falhas de lote | "
            "%i problemas de qualidade",
            execucao.execucao_id,
            status,
            execucao.qtd_chamadas,
            execucao.qtd_respostas_novas,
            len(execucao.falhas),
            len(execucao.problemas_qualidade),
        )

    return 0 if status == "sucesso" else 1


if __name__ == "__main__":
    sys.exit(main())
