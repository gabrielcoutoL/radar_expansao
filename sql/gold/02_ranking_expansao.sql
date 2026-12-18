-- gold.ranking_expansao (spec §7.2, PRD §6): responde P1 (top 10 por UF), P2 e P5 (recorte Brasil).
-- Filtros e pesos vêm de gold.parametros e gold.ranking_criterios: nada fixo neste script.

delete from gold.ranking_expansao;

insert into gold.ranking_expansao (
    escopo, cod_municipio, nome_municipio, sigla_uf, nome_regiao,
    posicao, nota_final, nota_renda, nota_mercado, nota_crescimento, nota_dinamismo,
    populacao, pib_per_capita_reais, tx_cresc_pop_censo_aa_pct, cagr_pib_5a_pct,
    qtd_elegiveis_escopo
)
with parametros as (
    select
        (max(valor) filter (where parametro = 'pop_min'))::integer          as pop_min,
        (max(valor) filter (where parametro = 'pop_max'))::integer          as pop_max,
        (max(valor) filter (where parametro = 'excluir_capitais'))::boolean as excluir_capitais
    from gold.parametros
),

pesos as (
    select
        max(peso) filter (where cod_criterio = 'C1_RENDA')       as p_renda,
        max(peso) filter (where cod_criterio = 'C2_MERCADO')     as p_mercado,
        max(peso) filter (where cod_criterio = 'C3_CRESCIMENTO') as p_crescimento,
        max(peso) filter (where cod_criterio = 'C4_DINAMISMO')   as p_dinamismo
    from gold.ranking_criterios
),

-- PRD §6.1: porte, capitais e dados completos
elegiveis as (
    select i.*
    from gold.indicadores_municipio i
    cross join parametros p
    where i.populacao between p.pop_min and p.pop_max
      and not (p.excluir_capitais and i.is_capital)
      and i.pib_per_capita_reais is not null
      and i.tx_cresc_pop_censo_aa_pct is not null
      and i.cagr_pib_5a_pct is not null
),

-- Cada elegível entra nos dois recortes
recortes as (
    select
        e.escopo,
        case when e.escopo = 'UF' then m.sigla_uf else 'BR' end as particao,
        m.*
    from elegiveis m
    cross join (values ('UF'), ('BR')) as e (escopo)
),

-- PRD §6.3: nota = posição percentual dentro do recorte (0 = pior, 100 = melhor)
percentis as (
    select
        r.*,
        count(*) over w                                                 as qtd_elegiveis_escopo,
        percent_rank() over (w order by r.pib_per_capita_reais)         as pr_renda,
        percent_rank() over (w order by r.populacao)                    as pr_mercado,
        percent_rank() over (w order by r.tx_cresc_pop_censo_aa_pct)    as pr_crescimento,
        percent_rank() over (w order by r.cagr_pib_5a_pct)              as pr_dinamismo
    from recortes r
    window w as (partition by r.escopo, r.particao)
),

notas as (
    select
        pc.*,
        -- recorte com um único município (ex.: UF com 1 elegível): não há com quem comparar
        case when qtd_elegiveis_escopo = 1 then 100 else 100 * pr_renda end::numeric       as nota_renda,
        case when qtd_elegiveis_escopo = 1 then 100 else 100 * pr_mercado end::numeric     as nota_mercado,
        case when qtd_elegiveis_escopo = 1 then 100 else 100 * pr_crescimento end::numeric as nota_crescimento,
        case when qtd_elegiveis_escopo = 1 then 100 else 100 * pr_dinamismo end::numeric   as nota_dinamismo
    from percentis pc
),

-- A nota é arredondada ANTES de ordenar: percent_rank() é ponto flutuante, e duas notas iguais
-- podiam diferir na 14ª casa e "furar" o desempate por população. Ordena-se pela nota exibida.
final as (
    select
        n.*,
        round(
            p.p_renda * n.nota_renda
            + p.p_mercado * n.nota_mercado
            + p.p_crescimento * n.nota_crescimento
            + p.p_dinamismo * n.nota_dinamismo,
            2
        ) as nota_final
    from notas n
    cross join pesos p
)

select
    escopo,
    cod_municipio,
    nome_municipio,
    sigla_uf,
    nome_regiao,
    row_number() over (
        partition by escopo, particao
        order by nota_final desc, populacao desc   -- empate na nota exibida: maior população
    ),
    nota_final,
    round(nota_renda, 2),
    round(nota_mercado, 2),
    round(nota_crescimento, 2),
    round(nota_dinamismo, 2),
    populacao,
    pib_per_capita_reais,
    tx_cresc_pop_censo_aa_pct,
    cagr_pib_5a_pct,
    qtd_elegiveis_escopo
from final;
