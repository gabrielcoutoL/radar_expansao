-- Camada silver (spec §6.2): modelo estrela com dado tipado, limpo e rastreável até a bronze.
-- Idempotente: pode rodar mais de uma vez.

-- Referências fixas (preenchidas pelos seeds)
create table if not exists silver.dim_calendario (
    data              date        primary key,
    ano               smallint    not null,
    mes               smallint    not null,
    trimestre         smallint    not null,
    ano_mes           integer     not null,   -- AAAAMM
    inicio_mes        date        not null,
    nome_mes          text        not null,
    is_fim_de_semana  boolean     not null
);

create table if not exists silver.dim_indicador (
    cod_indicador    varchar(20) primary key,
    nome_indicador   text        not null,
    fonte            text        not null check (fonte in ('IBGE', 'BCB')),
    codigo_tabela    text        not null,   -- agregado do IBGE ou série do SGS
    codigo_variavel  text,                   -- só IBGE
    classificacao    text,                   -- só IPCA
    unidade          text        not null,
    periodicidade    text        not null check (periodicidade in ('anual', 'censo', 'mensal', 'diaria')),
    nivel            text        not null check (nivel in ('municipio', 'brasil'))
);

create table if not exists silver.ref_capitais (
    cod_municipio   integer primary key,
    nome_municipio  text    not null,
    sigla_uf        char(2) not null
);

-- Dimensões vindas da API de Localidades
create table if not exists silver.dim_regiao (
    cod_regiao    smallint    primary key,
    sigla_regiao  varchar(2)  not null,
    nome_regiao   text        not null,
    bronze_id     bigint      not null references bronze.api_respostas (id),
    carregado_em  timestamptz not null default now()
);

create table if not exists silver.dim_uf (
    cod_uf        smallint    primary key,
    sigla_uf      char(2)     not null unique,
    nome_uf       text        not null,
    cod_regiao    smallint    not null references silver.dim_regiao (cod_regiao),
    bronze_id     bigint      not null references bronze.api_respostas (id),
    carregado_em  timestamptz not null default now()
);

create table if not exists silver.dim_municipio (
    cod_municipio         integer     primary key,   -- 7 dígitos; os 2 primeiros são a UF
    nome_municipio        text        not null,
    cod_uf                smallint    not null references silver.dim_uf (cod_uf),
    cod_regiao_imediata   integer,
    nome_regiao_imediata  text,
    is_capital            boolean     not null default false,
    bronze_id             bigint      not null references bronze.api_respostas (id),
    carregado_em          timestamptz not null default now()
);

-- Fatos (formato longo: um indicador por linha)
create table if not exists silver.fato_indicador_municipal (
    cod_municipio  integer     not null references silver.dim_municipio (cod_municipio),
    cod_indicador  varchar(20) not null references silver.dim_indicador (cod_indicador),
    ano            smallint    not null,
    valor          numeric,                -- nulo quando a fonte publica "...", "-" etc.
    bronze_id      bigint      not null references bronze.api_respostas (id),
    carregado_em   timestamptz not null default now(),
    primary key (cod_municipio, cod_indicador, ano)
);

create table if not exists silver.fato_indicador_macro (
    data           date        not null references silver.dim_calendario (data),
    cod_indicador  varchar(20) not null references silver.dim_indicador (cod_indicador),
    valor          numeric,                -- mensal: dia 1 do mês; anual: 1º de janeiro
    bronze_id      bigint      not null references bronze.api_respostas (id),
    carregado_em   timestamptz not null default now(),
    primary key (data, cod_indicador)
);

create index if not exists ix_fato_municipal_indicador_ano
    on silver.fato_indicador_municipal (cod_indicador, ano);

-- Último período com valor, por indicador (usada pelo modo incremental e pelo n8n)
create or replace view silver.vw_ultimo_periodo as
select cod_indicador,
       max(ano)        as ultimo_ano,
       null::date      as ultima_data
from silver.fato_indicador_municipal
where valor is not null
group by cod_indicador
union all
select cod_indicador,
       null::smallint  as ultimo_ano,
       max(data)       as ultima_data
from silver.fato_indicador_macro
where valor is not null
group by cod_indicador;
