-- Indicadores do projeto: espelho da spec §4.1. É daqui que a silver lê o mapeamento
-- (tabela, variável, nível) -> cod_indicador. Idempotente: alterações aqui atualizam o banco.
insert into silver.dim_indicador
    (cod_indicador, nome_indicador, fonte, codigo_tabela, codigo_variavel, classificacao,
     unidade, periodicidade, nivel)
values
    ('POP_EST',        'População residente estimada',                    'IBGE', '6579',  '9324',  null,        'pessoas', 'anual',  'municipio'),
    ('POP_EST_BR',     'População residente estimada (total Brasil)',     'IBGE', '6579',  '9324',  null,        'pessoas', 'anual',  'brasil'),
    ('POP_CENSO',      'População residente (Censo 2022)',                'IBGE', '4709',  '93',    null,        'pessoas', 'censo',  'municipio'),
    ('TX_CRESC_CENSO', 'Taxa de crescimento geométrico anual 2010-2022',  'IBGE', '4709',  '10605', null,        '% a.a.',  'censo',  'municipio'),
    ('PIB',            'PIB a preços correntes',                          'IBGE', '5938',  '37',    null,        'mil R$',  'anual',  'municipio'),
    ('IPCA_MES',       'IPCA - variação mensal',                          'IBGE', '7060',  '63',    '315[7169]', '%',       'mensal', 'brasil'),
    ('IPCA_12M',       'IPCA - acumulado em 12 meses',                    'IBGE', '7060',  '2265',  '315[7169]', '%',       'mensal', 'brasil'),
    ('SELIC_META',     'Meta da taxa Selic',                              'BCB',  '432',   null,    null,        '% a.a.',  'diaria', 'brasil'),
    ('DOLAR',          'Taxa de câmbio livre - dólar (compra)',           'BCB',  '10813', null,    null,        'R$/US$',  'diaria', 'brasil')
on conflict (cod_indicador) do update set
    nome_indicador  = excluded.nome_indicador,
    fonte           = excluded.fonte,
    codigo_tabela   = excluded.codigo_tabela,
    codigo_variavel = excluded.codigo_variavel,
    classificacao   = excluded.classificacao,
    unidade         = excluded.unidade,
    periodicidade   = excluded.periodicidade,
    nivel           = excluded.nivel;
