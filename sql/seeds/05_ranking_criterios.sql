-- Critérios e pesos do ranking: espelho do PRD §6.2. Os pesos precisam somar 1,00 (validação Q5).
-- Mudar um peso aqui exige atualizar o PRD no mesmo commit (agents.md §5).
insert into gold.ranking_criterios (cod_criterio, nome_criterio, coluna_indicador, peso, justificativa)
values
    ('C1_RENDA',       'Poder de compra',          'pib_per_capita_reais',      0.35,
     'Academia de rede vive de mensalidade recorrente: sem renda local não há base de alunos que pague todo mês.'),
    ('C2_MERCADO',     'Tamanho de mercado',       'populacao',                 0.25,
     'Mais habitantes, mais alunos potenciais. A concorrência já é tratada pelo filtro de porte.'),
    ('C3_CRESCIMENTO', 'Crescimento populacional', 'tx_cresc_pop_censo_aa_pct', 0.25,
     'Cidade que cresce recebe gente nova e costuma ter oferta de serviços atrasada em relação à demanda.'),
    ('C4_DINAMISMO',   'Dinamismo econômico',      'cagr_pib_5a_pct',           0.15,
     'Economia local em expansão sustenta a unidade no médio prazo. Peso menor: o PIB sai com ~2 anos de atraso.')
on conflict (cod_criterio) do update set
    nome_criterio    = excluded.nome_criterio,
    coluna_indicador = excluded.coluna_indicador,
    peso             = excluded.peso,
    justificativa    = excluded.justificativa;
