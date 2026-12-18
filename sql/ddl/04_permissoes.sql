-- Leitura da gold para o dashboard (spec §12). O papel leitor_dashboard é criado à mão no
-- SQL Editor do Supabase (a senha nunca fica no repositório). Se ele ainda não existir,
-- este script não faz nada e a criação da estrutura segue normalmente.
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'leitor_dashboard') then
        grant usage on schema gold to leitor_dashboard;
        grant select on all tables in schema gold to leitor_dashboard;
        alter default privileges in schema gold grant select on tables to leitor_dashboard;
    else
        raise notice 'Papel leitor_dashboard não existe: permissões da gold não aplicadas';
    end if;
end
$$;
