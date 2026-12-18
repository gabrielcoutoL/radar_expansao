-- gold.indicadores_municipio (spec §7.2): uma linha por município. Responde P3 e P4 e é a base do ranking.
-- Executado dentro da transação da gold: o dashboard só vê o resultado depois do commit.

delete from gold.indicadores_municipio;

insert into gold.indicadores_municipio (
    cod_municipio, nome_municipio, sigla_uf, nome_uf, nome_regiao, is_capital,
    populacao, ano_populacao, faixa_porte,
    pib_mil_reais, ano_pib, ano_pop_per_capita, pib_per_capita_reais,
    pib_per_capita_uf_reais, is_acima_media_uf,
    tx_cresc_pop_censo_aa_pct, tx_cresc_pop_recente_aa_pct, cagr_pib_5a_pct
)
with parametros as (
    select
        (max(valor) filter (where parametro = 'cobertura_minima'))::numeric      as cobertura_minima,
        (max(valor) filter (where parametro = 'janela_cagr_pib_anos'))::int      as janela_pib,
        (max(valor) filter (where parametro = 'ano_base_pop_recente'))::smallint as ano_base_pop
    from gold.parametros
),

-- Ano "completo": tem valor para pelo menos cobertura_minima dos municípios
anos_completos as (
    select f.cod_indicador, f.ano
    from silver.fato_indicador_municipal f
    group by f.cod_indicador, f.ano
    having count(f.valor) >= (select cobertura_minima from parametros)
                             * (select count(*) from silver.dim_municipio)
),

ano_ref as (
    select
        max(ano) filter (where cod_indicador = 'POP_EST') as ano_pop,
        max(ano) filter (where cod_indicador = 'PIB')     as ano_pib
    from anos_completos
),

-- Valores pontuais de cada município nos anos de referência
valores as (
    select
        f.cod_municipio,
        max(f.valor) filter (where f.cod_indicador = 'POP_EST' and f.ano = a.ano_pop)                as populacao,
        max(f.valor) filter (where f.cod_indicador = 'POP_EST' and f.ano = p.ano_base_pop)           as populacao_base,
        max(f.valor) filter (where f.cod_indicador = 'PIB'     and f.ano = a.ano_pib)                as pib,
        max(f.valor) filter (where f.cod_indicador = 'PIB'     and f.ano = a.ano_pib - p.janela_pib) as pib_inicio_janela,
        max(f.valor) filter (where f.cod_indicador = 'TX_CRESC_CENSO')                               as tx_cresc_censo
    from silver.fato_indicador_municipal f
    cross join ano_ref a
    cross join parametros p
    group by f.cod_municipio
),

-- População de referência do PIB per capita: mesmo ano do PIB; senão o ano anterior mais
-- próximo; senão o mais próximo. Hoje: PIB 2023 ÷ Censo 2022.
populacao_referencia as (
    select distinct on (f.cod_municipio)
        f.cod_municipio,
        f.ano   as ano_pop_per_capita,
        f.valor as populacao_ref
    from silver.fato_indicador_municipal f
    cross join ano_ref a
    where f.cod_indicador in ('POP_EST', 'POP_CENSO')
      and f.valor is not null
    order by
        f.cod_municipio,
        (f.ano = a.ano_pib) desc,
        (f.ano < a.ano_pib) desc,
        abs(f.ano - a.ano_pib),
        (f.cod_indicador = 'POP_CENSO') desc   -- empate: contagem do Censo vence a estimativa
),

base as (
    select
        m.cod_municipio,
        m.nome_municipio,
        m.cod_uf,
        u.sigla_uf,
        u.nome_uf,
        r.nome_regiao,
        m.is_capital,
        v.populacao,
        v.populacao_base,
        v.pib,
        v.pib_inicio_janela,
        v.tx_cresc_censo,
        pr.ano_pop_per_capita,
        pr.populacao_ref,
        a.ano_pop,
        a.ano_pib,
        p.janela_pib,
        p.ano_base_pop
    from silver.dim_municipio m
    join silver.dim_uf u on u.cod_uf = m.cod_uf
    join silver.dim_regiao r on r.cod_regiao = u.cod_regiao
    left join valores v on v.cod_municipio = m.cod_municipio
    left join populacao_referencia pr on pr.cod_municipio = m.cod_municipio
    cross join ano_ref a
    cross join parametros p
),

-- PIB per capita do estado: soma do PIB ÷ soma da população de referência
uf as (
    select
        cod_uf,
        sum(pib) * 1000 / nullif(sum(populacao_ref), 0) as pib_per_capita_uf
    from base
    where pib is not null
      and populacao_ref is not null
    group by cod_uf
),

calculado as (
    select
        b.*,
        b.pib * 1000 / nullif(b.populacao_ref, 0) as pib_per_capita,
        uf.pib_per_capita_uf
    from base b
    left join uf on uf.cod_uf = b.cod_uf
)

select
    cod_municipio,
    nome_municipio,
    sigla_uf,
    nome_uf,
    nome_regiao,
    is_capital,
    populacao::integer,
    case when populacao is not null then ano_pop end,
    case
        when populacao is null    then null
        when populacao < 50000    then '< 50 mil'
        when populacao < 100000   then '50 a 100 mil'
        when populacao <= 500000  then '100 a 500 mil'
        else '> 500 mil'
    end,
    pib,
    case when pib is not null then ano_pib end,
    case when pib is not null then ano_pop_per_capita end,
    round(pib_per_capita, 2),
    round(pib_per_capita_uf, 2),
    pib_per_capita > pib_per_capita_uf,
    round(tx_cresc_censo, 3),
    case
        when ano_pop > ano_base_pop and populacao_base > 0 and populacao > 0
        then round((power(populacao / populacao_base, 1.0 / (ano_pop - ano_base_pop)) - 1) * 100, 3)
    end,
    case
        when pib > 0 and pib_inicio_janela > 0
        then round((power(pib / pib_inicio_janela, 1.0 / janela_pib) - 1) * 100, 3)
    end
from calculado;
