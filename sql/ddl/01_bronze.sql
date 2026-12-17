-- Camada bronze (spec §6.1): resposta das APIs exatamente como veio.
-- Idempotente: pode rodar mais de uma vez sem apagar nada.

create table if not exists bronze.api_respostas (
    id            bigint      generated always as identity primary key,
    execucao_id   uuid        not null,
    fonte         text        not null check (fonte in ('IBGE', 'BCB')),
    recurso       text        not null check (recurso in ('localidades', 'agregados', 'sgs')),
    endpoint      text        not null,
    parametros    jsonb       not null,
    url           text        not null,
    status_http   smallint    not null,
    payload       jsonb       not null,
    hash_payload  text        not null,
    ingerido_em   timestamptz not null default now(),
    constraint uq_api_respostas_url_hash unique (url, hash_payload)
);

create index if not exists ix_api_respostas_fonte_recurso
    on bronze.api_respostas (fonte, recurso);

create index if not exists ix_api_respostas_execucao
    on bronze.api_respostas (execucao_id);

create table if not exists bronze.execucoes (
    execucao_id          uuid        primary key,
    origem               text        not null check (origem in ('manual', 'github_actions', 'n8n')),
    origem_id            text,
    modo                 text        not null,
    status               text        not null check (status in ('sucesso', 'falha', 'sem_novidades')),
    iniciada_em          timestamptz not null,
    finalizada_em        timestamptz not null default now(),
    qtd_chamadas         integer     not null default 0,
    qtd_respostas_novas  integer     not null default 0,
    qtd_lotes_falhos     integer     not null default 0,
    erro                 text
);

-- Append-only garantido pelo banco: bloqueia UPDATE, DELETE e TRUNCATE.
create or replace function bronze.bloquear_alteracao() returns trigger
language plpgsql as $$
begin
    raise exception using
        message = 'bronze é append-only: ' || tg_op || ' não permitido em '
                  || tg_table_schema || '.' || tg_table_name;
end
$$;

create or replace trigger trg_api_respostas_append_only
    before update or delete on bronze.api_respostas
    for each row execute function bronze.bloquear_alteracao();

create or replace trigger trg_api_respostas_sem_truncate
    before truncate on bronze.api_respostas
    for each statement execute function bronze.bloquear_alteracao();

create or replace trigger trg_execucoes_append_only
    before update or delete on bronze.execucoes
    for each row execute function bronze.bloquear_alteracao();

create or replace trigger trg_execucoes_sem_truncate
    before truncate on bronze.execucoes
    for each statement execute function bronze.bloquear_alteracao();
