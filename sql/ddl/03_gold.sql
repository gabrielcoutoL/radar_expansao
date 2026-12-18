-- Camada gold (spec §6.3): tabelas de consumo do dashboard. Cada uma responde a perguntas do PRD.
-- Idempotente. O conteúdo é recalculado pelos scripts de sql/gold/ a cada execução.

-- Configuração do ranking (preenchida pelos seeds; espelho do PRD §6)
create table if not exists gold.parametros (
    parametro  text primary key,
    valor      text not null,
    grupo      text not null check (grupo in ('ranking', 'macro')),
    descricao  text not null
);

create table if not exists gold.ranking_criterios (
    cod_criterio      text         primary key,
    nome_criterio     text         not null,
    coluna_indicador  text         not null,
    peso              numeric(4,2) not null check (peso > 0 and peso <= 1),
    direcao           text         not null default 'maior_melhor' check (direcao = 'maior_melhor'),
    justificativa     text         not null
);

-- P3, P4 e base do ranking: uma linha por município
create table if not exists gold.indicadores_municipio (
    cod_municipio                integer       primary key,
    nome_municipio               text          not null,
    sigla_uf                     char(2)       not null,
    nome_uf                      text          not null,
    nome_regiao                  text          not null,
    is_capital                   boolean       not null,
    populacao                    integer,
    ano_populacao                smallint,
    faixa_porte                  text,
    pib_mil_reais                numeric,
    ano_pib                      smallint,
    ano_pop_per_capita           smallint,
    pib_per_capita_reais         numeric(14,2),
    pib_per_capita_uf_reais      numeric(14,2),
    is_acima_media_uf            boolean,
    tx_cresc_pop_censo_aa_pct    numeric(8,3),
    tx_cresc_pop_recente_aa_pct  numeric(8,3),
    cagr_pib_5a_pct              numeric(8,3),
    atualizado_em                timestamptz   not null default now()
);

-- P1, P2 e P5: uma linha por município elegível e recorte (UF ou BR)
create table if not exists gold.ranking_expansao (
    escopo                     text          not null check (escopo in ('UF', 'BR')),
    cod_municipio              integer       not null,
    nome_municipio             text          not null,
    sigla_uf                   char(2)       not null,
    nome_regiao                text          not null,
    posicao                    integer       not null,
    nota_final                 numeric(5,2)  not null,
    nota_renda                 numeric(5,2)  not null,
    nota_mercado               numeric(5,2)  not null,
    nota_crescimento           numeric(5,2)  not null,
    nota_dinamismo             numeric(5,2)  not null,
    populacao                  integer       not null,
    pib_per_capita_reais       numeric(14,2) not null,
    tx_cresc_pop_censo_aa_pct  numeric(8,3)  not null,
    cagr_pib_5a_pct            numeric(8,3)  not null,
    qtd_elegiveis_escopo       integer       not null,
    calculado_em               timestamptz   not null default now(),
    primary key (escopo, cod_municipio)
);

-- P6 a P9: uma linha por mês fechado
create table if not exists gold.contexto_macro (
    mes                  date         primary key,
    selic_meta_aa_pct    numeric(6,2),
    dolar_medio_reais    numeric(8,4),
    dolar_fim_mes_reais  numeric(8,4),
    ipca_mensal_pct      numeric(6,2),
    ipca_12m_pct         numeric(6,2),
    var_selic_12m_pp     numeric(6,2),
    var_dolar_12m_pct    numeric(6,2),
    var_ipca_12m_3m_pp   numeric(6,2),
    sinal_selic          text check (sinal_selic in ('favoravel', 'neutro', 'desfavoravel')),
    sinal_cambio         text check (sinal_cambio in ('favoravel', 'neutro', 'desfavoravel')),
    sinal_ipca           text check (sinal_ipca in ('favoravel', 'neutro', 'desfavoravel')),
    leitura_geral        text check (leitura_geral in ('favoravel', 'neutro', 'cautela')),
    atualizado_em        timestamptz  not null default now()
);
