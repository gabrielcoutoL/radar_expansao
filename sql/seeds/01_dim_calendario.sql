-- Calendário de 2000-01-01 a 2035-12-31. Idempotente.
insert into silver.dim_calendario
    (data, ano, mes, trimestre, ano_mes, inicio_mes, nome_mes, is_fim_de_semana)
select d::date,
       extract(year from d)::smallint,
       extract(month from d)::smallint,
       extract(quarter from d)::smallint,
       (extract(year from d) * 100 + extract(month from d))::integer,
       date_trunc('month', d)::date,
       (array['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho',
              'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'])[extract(month from d)::int],
       extract(isodow from d) in (6, 7)
from generate_series('2000-01-01'::date, '2035-12-31'::date, interval '1 day') as d
on conflict (data) do nothing;
