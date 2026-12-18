"""Validações de qualidade (spec §8). Cada função devolve a lista de problemas encontrados.

- validar_silver: Q1, Q2, Q3 e Q8, depois da carga da silver.
- validar_gold: Q5, Q6 e Q7, dentro da transação da gold (falhou, nada é gravado).
"""

import logging

from sqlalchemy import Connection, Engine, text

logger = logging.getLogger(__name__)

# Fração mínima de municípios com valor para um ano contar como completo.
# Quando a gold existir, este valor passa a vir de gold.parametros (cobertura_minima).
COBERTURA_MINIMA = 0.99
INDICADORES_COBERTURA = ("POP_EST", "PIB")

SQL_QTD_MUNICIPIOS = text("select count(*) from silver.dim_municipio")

SQL_SOMA_X_TOTAL_BRASIL = text(
    """
    with municipios as (
        select ano, sum(valor) as soma
        from silver.fato_indicador_municipal
        where cod_indicador = 'POP_EST'
        group by ano
    ),
    brasil as (
        select extract(year from data)::int as ano, valor as total
        from silver.fato_indicador_macro
        where cod_indicador = 'POP_EST_BR'
    )
    select coalesce(m.ano, b.ano) as ano, m.soma, b.total
    from municipios m
    full join brasil b on b.ano = m.ano
    order by 1
    """
)

SQL_COBERTURA = text(
    """
    select cod_indicador, ano, count(valor) as com_valor
    from silver.fato_indicador_municipal
    where cod_indicador = any(:indicadores)
    group by cod_indicador, ano
    order by cod_indicador, ano
    """
)

SQL_NULOS = text(
    """
    select 'municipal' as fato, cod_indicador, ano::text as periodo, count(*) as sem_valor
    from silver.fato_indicador_municipal
    where valor is null
    group by cod_indicador, ano
    union all
    select 'macro', cod_indicador, to_char(min(data), 'YYYY-MM') || ' a ' || to_char(max(data), 'YYYY-MM'),
           count(*)
    from silver.fato_indicador_macro
    where valor is null
    group by cod_indicador
    order by 1, 2, 3
    """
)


def validar_silver(engine: Engine, qtd_municipios_api: int) -> list[str]:
    """Q1 municípios, Q2 soma × total Brasil, Q3 cobertura e Q8 nulos (só registra)."""
    problemas: list[str] = []

    with engine.connect() as conexao:
        # Q1: todos os municípios da API viraram dimensão
        qtd_dim = conexao.execute(SQL_QTD_MUNICIPIOS).scalar_one()
        if qtd_dim != qtd_municipios_api:
            problemas.append(
                f"Q1: dim_municipio tem {qtd_dim}, a API tem {qtd_municipios_api}"
            )

        # Q2: soma da população dos municípios = total Brasil da mesma tabela, ano a ano
        for linha in conexao.execute(SQL_SOMA_X_TOTAL_BRASIL).mappings():
            if (
                linha["soma"] is None
                or linha["total"] is None
                or linha["soma"] != linha["total"]
            ):
                problemas.append(
                    f"Q2: população {linha['ano']}: soma dos municípios {linha['soma']} "
                    f"≠ total Brasil {linha['total']}"
                )

        # Q3: último ano de cada indicador com cobertura mínima
        ultimos: dict[str, tuple[int, int]] = {}
        for linha in conexao.execute(
            SQL_COBERTURA, {"indicadores": list(INDICADORES_COBERTURA)}
        ).mappings():
            ultimos[linha["cod_indicador"]] = (linha["ano"], linha["com_valor"])

        for indicador in INDICADORES_COBERTURA:
            if indicador not in ultimos:
                problemas.append(f"Q3: {indicador} sem nenhum ano na silver")
                continue

            ano, com_valor = ultimos[indicador]
            cobertura = com_valor / qtd_dim if qtd_dim else 0
            if cobertura < COBERTURA_MINIMA:
                problemas.append(
                    f"Q3: {indicador} {ano} com {com_valor}/{qtd_dim} municípios ({cobertura:.1%})"
                )

        # Q8: nulos por indicador (informativo)
        for linha in conexao.execute(SQL_NULOS).mappings():
            logger.info(
                "Q8: %s %s %s: %i sem valor na fonte",
                linha["fato"],
                linha["cod_indicador"],
                linha["periodo"],
                linha["sem_valor"],
            )

    for problema in problemas:
        logger.error("Validação falhou | %s", problema)
    if not problemas:
        logger.info("Validações da silver OK (Q1, Q2, Q3)")

    return problemas


SQL_SOMA_PESOS = text("select coalesce(sum(peso), 0) from gold.ranking_criterios")

SQL_FORA_DE_FAIXA = text(
    """
    select
        (select count(*)
         from gold.ranking_expansao
         where nota_final not between 0 and 100
            or nota_renda not between 0 and 100
            or nota_mercado not between 0 and 100
            or nota_crescimento not between 0 and 100
            or nota_dinamismo not between 0 and 100)          as notas_fora,
        (select count(*)
         from gold.indicadores_municipio
         where pib_per_capita_reais <= 0)                    as pib_per_capita_invalido,
        (select count(*) from gold.ranking_expansao)          as linhas_ranking
    """
)

SQL_POSICOES_REPETIDAS = text(
    """
    select escopo,
           case when escopo = 'UF' then sigla_uf else 'BR' end as recorte,
           posicao,
           count(*) as qtd
    from gold.ranking_expansao
    group by 1, 2, 3
    having count(*) > 1
    """
)


def validar_gold(conexao: Connection) -> list[str]:
    """Q5 pesos, Q6 faixas e Q7 posições. Recebe a conexão da transação da gold."""
    problemas: list[str] = []

    # Q5: pesos somam 1,00
    soma_pesos = conexao.execute(SQL_SOMA_PESOS).scalar_one()
    if soma_pesos != 1:
        problemas.append(
            f"Q5: pesos de gold.ranking_criterios somam {soma_pesos}, deveriam somar 1,00"
        )

    # Q6: notas entre 0 e 100, PIB per capita positivo e ranking não vazio
    faixa = conexao.execute(SQL_FORA_DE_FAIXA).mappings().one()
    if faixa["notas_fora"]:
        problemas.append(
            f"Q6: {faixa['notas_fora']} linhas do ranking com nota fora de 0 a 100"
        )
    if faixa["pib_per_capita_invalido"]:
        problemas.append(
            f"Q6: {faixa['pib_per_capita_invalido']} municípios com PIB per capita ≤ 0"
        )
    if not faixa["linhas_ranking"]:
        problemas.append("Q6: ranking vazio: nenhum município elegível")

    # Q7: no máximo um município por posição em cada recorte
    for linha in conexao.execute(SQL_POSICOES_REPETIDAS).mappings():
        problemas.append(
            f"Q7: posição {linha['posicao']} repetida {linha['qtd']}x em {linha['escopo']}/{linha['recorte']}"
        )

    for problema in problemas:
        logger.error("Validação falhou | %s", problema)
    if not problemas:
        logger.info("Validações da gold OK (Q5, Q6, Q7)")

    return problemas
