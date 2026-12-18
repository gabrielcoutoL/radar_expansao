-- gold.contexto_macro (spec §7.2, PRD §6.4): responde P6 a P9. Uma linha por mês fechado.
-- O termômetro orienta o momento de investir; não entra na nota do ranking.

delete from gold.contexto_macro;

insert into gold.contexto_macro (
    mes, selic_meta_aa_pct, dolar_medio_reais, dolar_fim_mes_reais, ipca_mensal_pct, ipca_12m_pct,
    var_selic_12m_pp, var_dolar_12m_pct, var_ipca_12m_3m_pp,
    sinal_selic, sinal_cambio, sinal_ipca, leitura_geral
)
with parametros as (
    select
        (max(valor) filter (where parametro = 'limiar_selic_pp'))::numeric  as limiar_selic,
        (max(valor) filter (where parametro = 'limiar_dolar_pct'))::numeric as limiar_dolar,
        (max(valor) filter (where parametro = 'limiar_ipca_pp'))::numeric   as limiar_ipca
    from gold.parametros
),

-- Meses fechados, sem buracos (o lag de 12 meses depende disso)
meses as (
    select distinct c.inicio_mes as mes
    from silver.dim_calendario c
    where c.data >= (select min(data) from silver.fato_indicador_macro
                     where cod_indicador in ('SELIC_META', 'DOLAR', 'IPCA_MES'))
      and c.inicio_mes < date_trunc('month', current_date)::date
),

-- Selic: meta vigente no último dia do mês (série em dias corridos)
selic as (
    select distinct on (date_trunc('month', data))
        date_trunc('month', data)::date as mes,
        valor                           as selic
    from silver.fato_indicador_macro
    where cod_indicador = 'SELIC_META'
      and valor is not null
    order by date_trunc('month', data), data desc
),

-- Dólar: média dos dias úteis e último valor do mês
dolar as (
    select
        date_trunc('month', data)::date        as mes,
        avg(valor)                             as dolar_medio,
        (array_agg(valor order by data desc))[1] as dolar_fim
    from silver.fato_indicador_macro
    where cod_indicador = 'DOLAR'
      and valor is not null
    group by 1
),

ipca as (
    select
        data                                                     as mes,
        max(valor) filter (where cod_indicador = 'IPCA_MES')     as ipca_mensal,
        max(valor) filter (where cod_indicador = 'IPCA_12M')     as ipca_12m
    from silver.fato_indicador_macro
    where cod_indicador in ('IPCA_MES', 'IPCA_12M')
    group by data
),

base as (
    select m.mes, s.selic, d.dolar_medio, d.dolar_fim, i.ipca_mensal, i.ipca_12m
    from meses m
    left join selic s on s.mes = m.mes
    left join dolar d on d.mes = m.mes
    left join ipca  i on i.mes = m.mes
),

variacoes as (
    select
        b.*,
        b.selic - lag(b.selic, 12) over (order by b.mes)                             as var_selic,
        (b.dolar_medio / nullif(lag(b.dolar_medio, 12) over (order by b.mes), 0) - 1) * 100
                                                                                      as var_dolar,
        b.ipca_12m - lag(b.ipca_12m, 3) over (order by b.mes)                        as var_ipca
    from base b
),

-- O sinal do IPCA usa o último mês com IPCA divulgado (o mês mais recente pode ainda não ter)
com_referencia_ipca as (
    select
        v.*,
        (select v2.var_ipca
         from variacoes v2
         where v2.mes <= v.mes
           and v2.var_ipca is not null
         order by v2.mes desc
         limit 1) as var_ipca_referencia
    from variacoes v
),

sinais as (
    select
        c.*,
        case
            when c.var_selic is null                then null
            when c.var_selic <= -p.limiar_selic     then 'favoravel'
            when c.var_selic >=  p.limiar_selic     then 'desfavoravel'
            else 'neutro'
        end as sinal_selic,
        case
            when c.var_dolar is null                then null
            when c.var_dolar <= -p.limiar_dolar     then 'favoravel'
            when c.var_dolar >=  p.limiar_dolar     then 'desfavoravel'
            else 'neutro'
        end as sinal_cambio,
        case
            when c.var_ipca_referencia is null              then null
            when c.var_ipca_referencia <= -p.limiar_ipca    then 'favoravel'
            when c.var_ipca_referencia >=  p.limiar_ipca    then 'desfavoravel'
            else 'neutro'
        end as sinal_ipca
    from com_referencia_ipca c
    cross join parametros p
)

select
    mes,
    round(selic, 2),
    round(dolar_medio, 4),
    round(dolar_fim, 4),
    round(ipca_mensal, 2),
    round(ipca_12m, 2),
    round(var_selic, 2),
    round(var_dolar, 2),
    round(var_ipca, 2),
    sinal_selic,
    sinal_cambio,
    sinal_ipca,
    case
        when sinal_selic is null or sinal_cambio is null or sinal_ipca is null then null
        when (sinal_selic = 'favoravel')::int + (sinal_cambio = 'favoravel')::int
             + (sinal_ipca = 'favoravel')::int >= 2 then 'favoravel'
        when (sinal_selic = 'desfavoravel')::int + (sinal_cambio = 'desfavoravel')::int
             + (sinal_ipca = 'desfavoravel')::int >= 2 then 'cautela'
        else 'neutro'
    end
from sinais;
