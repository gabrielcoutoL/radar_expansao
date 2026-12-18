-- Parâmetros do ranking e do termômetro macro: espelho do PRD §6 e da spec §6.3.
-- Mudar um valor aqui exige atualizar o PRD no mesmo commit (agents.md §5).
insert into gold.parametros (parametro, valor, grupo, descricao)
values
    ('pop_min',              '50000',  'ranking', 'População mínima para entrar no ranking'),
    ('pop_max',              '500000', 'ranking', 'População máxima para entrar no ranking'),
    ('excluir_capitais',     'true',   'ranking', 'Capitais ficam fora do ranking'),
    ('top_n',                '10',     'ranking', 'Tamanho da lista curta por UF'),
    ('cobertura_minima',     '0.99',   'ranking', 'Fração mínima de municípios com valor para um ano contar como completo'),
    ('janela_cagr_pib_anos', '5',      'ranking', 'Janela do crescimento do PIB (critério C4)'),
    ('ano_base_pop_recente', '2024',   'ranking', 'Ano-base do crescimento recente informativo (estimativas pós-Censo)'),
    ('limiar_selic_pp',      '0.25',   'macro',   'Variação da Selic em 12 meses, em p.p., para o sinal sair de neutro'),
    ('limiar_dolar_pct',     '5',      'macro',   'Variação do dólar em 12 meses, em %, para o sinal sair de neutro'),
    ('limiar_ipca_pp',       '0.30',   'macro',   'Variação do IPCA 12m em 3 meses, em p.p., para o sinal sair de neutro')
on conflict (parametro) do update set
    valor     = excluded.valor,
    grupo     = excluded.grupo,
    descricao = excluded.descricao;
