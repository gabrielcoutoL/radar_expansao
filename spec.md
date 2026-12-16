# SPEC — Radar de Expansão · Especificação Técnica

| | |
|---|---|
| **Versão** | 0.1 — 16/12/2026 |
| **Documentos relacionados** | [prd.md](prd.md) (o quê e por quê) · [agents.md](agents.md) (regras para a IA) |

> O PRD define **o que** o produto entrega. Este documento define **como** é construído. Toda mudança no modelo de dados, nos endpoints ou nas regras de transformação precisa ser registrada aqui antes (ou junto) da mudança no código.

---

## 1. Visão geral

Pipeline em Python que lê duas APIs públicas (IBGE e Banco Central), grava a resposta bruta num PostgreSQL (Supabase), transforma em camadas **bronze → silver → gold** e serve a gold num dashboard Streamlit. O n8n agenda e dispara a atualização semanal.

---

## 2. Arquitetura

```mermaid
flowchart LR
    subgraph Fontes
        IBGE["API IBGE<br/>Localidades + Agregados"]
        BCB["API Banco Central<br/>SGS"]
    end

    subgraph Orquestracao["Orquestração"]
        N8N["n8n<br/>agendamento semanal"]
        GHA["GitHub Actions<br/>python -m src.pipeline"]
    end

    subgraph Supabase["Supabase · PostgreSQL"]
        B[("bronze<br/>JSON original")]
        S[("silver<br/>modelo estrela")]
        G[("gold<br/>tabelas de consumo")]
    end

    APP["Streamlit Cloud<br/>dashboard"]

    N8N -- "1. consulta último período" --> S
    N8N -- "2. consulta períodos nas APIs" --> IBGE
    N8N -- "2. consulta períodos nas APIs" --> BCB
    N8N -- "3. dispara (workflow_dispatch)" --> GHA
    GHA -- "4. busca só o que é novo" --> IBGE
    GHA -- "4. busca só o que é novo" --> BCB
    GHA -- "5. grava" --> B
    B -- "6. achata, tipa, limpa" --> S
    S -- "7. regras de negócio" --> G
    G -- "leitura" --> APP
```

| Camada | Responsabilidade | Ferramenta |
|---|---|---|
| Ingestão | Chamar as APIs em lotes, tratar erros e gravar a resposta **exatamente como veio** | Python + `requests` |
| Bronze | Cofre de dados brutos, somente inserção (append-only) | PostgreSQL `jsonb` |
| Silver | Achatar JSON, tipar, tratar nulos, padronizar códigos, deduplicar, modelo estrela | Python + `pandas` |
| Gold | Tabelas de consumo que respondem às perguntas do PRD | SQL (scripts em `sql/gold/`) |
| Consumo | Dashboard | Streamlit + Plotly |
| Orquestração | Agendamento, checagem de novidade, disparo e acompanhamento | n8n + GitHub Actions |

---

## 3. Stack

| Item | Escolha |
|---|---|
| Linguagem | Python 3.12 |
| Bibliotecas | `requests`, `pandas`, `SQLAlchemy`, `psycopg2-binary`, `python-dotenv`, `streamlit`, `plotly`, `pytest` (versões fixadas no `requirements.txt`) |
| Banco | Supabase (PostgreSQL gerenciado, plano gratuito), schemas `bronze`, `silver`, `gold` |
| Execução agendada | GitHub Actions (`.github/workflows/pipeline.yml`), disparado pelo n8n |
| Orquestração | n8n (self-hosted via Docker ou n8n Cloud — o workflow é o mesmo) |
| Dashboard | Streamlit Community Cloud |
| Versionamento | GitHub, commits no padrão do [agents.md](agents.md#7-padrão-de-commits) |

---

## 4. Fontes de dados

### 4.1 Indicadores (fonte da verdade dos códigos)

Esta tabela é replicada no seed `sql/seeds/dim_indicador.sql`. **Nenhum código de agregado, variável ou série pode ser usado no código sem estar aqui.**

| `cod_indicador` | Descrição | Fonte | Tabela / série | Variável · classificação | Unidade | Periodicidade | Nível |
|---|---|---|---|---|---|---|---|
| `POP_EST` | População residente estimada | IBGE Agregados | 6579 | 9324 | pessoas | anual | município |
| `POP_CENSO` | População residente (Censo 2022) | IBGE Agregados | 4709 | 93 | pessoas | censo (2022) | município |
| `TX_CRESC_CENSO` | Taxa de crescimento geométrico anual 2010–2022 | IBGE Agregados | 4709 | 10605 | % a.a. | censo (2022) | município |
| `PIB` | PIB a preços correntes | IBGE Agregados | 5938 | 37 | mil R$ | anual | município |
| `IPCA_MES` | IPCA — variação mensal | IBGE Agregados | 7060 | 63 · `315[7169]` (índice geral) | % | mensal | Brasil |
| `IPCA_12M` | IPCA — acumulado em 12 meses | IBGE Agregados | 7060 | 2265 · `315[7169]` | % | mensal | Brasil |
| `SELIC_META` | Meta da taxa Selic | BCB SGS | 432 | — | % a.a. | diária | Brasil |
| `DOLAR` | Taxa de câmbio livre — dólar (compra) | BCB SGS | 10813 | — | R$/US$ | diária (dias úteis) | Brasil |

Períodos disponíveis consultados em 16/12/2026 (**não fixar no código**; sempre consultar `/periodos`):

| Tabela | Períodos |
|---|---|
| 6579 (população estimada) | 2001–2021 (sem 2007 e 2010), 2024, 2025, 2026 |
| 5938 (PIB) | 2002–2023 |
| 4709 (Censo) | 2022 |
| 7060 (IPCA) | 202001 em diante, mensal |

### 4.2 Endpoints do IBGE

Base: `https://servicodados.ibge.gov.br`

| Uso | Endpoint | Parâmetros |
|---|---|---|
| Regiões | `GET /api/v1/localidades/regioes` | — |
| UFs | `GET /api/v1/localidades/estados` | — |
| Municípios | `GET /api/v1/localidades/municipios` | — |
| Períodos de uma tabela | `GET /api/v3/agregados/{tabela}/periodos` | — |
| Metadados (conferência) | `GET /api/v3/agregados/{tabela}/metadados` | — |
| Indicador municipal | `GET /api/v3/agregados/{tabela}/periodos/{ano}/variaveis/{var}` | `localidades=N6[N3[{cod_uf}]]` |
| IPCA | `GET /api/v3/agregados/7060/periodos/{p1}\|{p2}\|…/variaveis/63\|2265` | `localidades=N1[all]`, `classificacao=315[7169]` |
| Validação (total Brasil) | `GET /api/v3/agregados/6579/periodos/{ano}/variaveis/9324` | `localidades=N1[all]` |

Exemplos:

```
/api/v3/agregados/6579/periodos/2026/variaveis/9324?localidades=N6[N3[31]]
/api/v3/agregados/5938/periodos/2023/variaveis/37?localidades=N6[N3[31]]
/api/v3/agregados/4709/periodos/2022/variaveis/93|10605?localidades=N6[N3[31]]
/api/v3/agregados/7060/periodos/202501|202502|202503/variaveis/63|2265?localidades=N1[all]&classificacao=315[7169]
```

Formato da resposta dos Agregados (ilustrativo):

```json
[
  {
    "id": "9324",
    "variavel": "População residente estimada",
    "unidade": "Pessoas",
    "resultados": [
      {
        "classificacoes": [],
        "series": [
          {
            "localidade": { "id": "3100104", "nivel": { "id": "N6", "nome": "Município" }, "nome": "Abadia dos Dourados - MG" },
            "serie": { "2026": "12345" }
          }
        ]
      }
    ]
  }
]
```

### 4.3 Endpoints do Banco Central (SGS)

Base: `https://api.bcb.gov.br`

| Uso | Endpoint | Parâmetros |
|---|---|---|
| Série por intervalo | `GET /dados/serie/bcdata.sgs.{codigo}/dados` | `formato=json`, `dataInicial=dd/MM/aaaa`, `dataFinal=dd/MM/aaaa` |
| Último valor (checagem do n8n) | `GET /dados/serie/bcdata.sgs.{codigo}/dados/ultimos/1` | `formato=json` |

Resposta: `[{"data": "02/01/2025", "valor": "12.25"}, ...]` — data em `dd/MM/aaaa`, valor como texto com ponto decimal.

### 4.4 Pegadinhas conhecidas e tratamento

| Pegadinha | Tratamento |
|---|---|
| O IBGE recusa chamadas muito grandes (muitos municípios × anos × variáveis). | Lote = 1 tabela × 1 período × 1 UF (§5.1). |
| A estimativa de população não existe para todos os anos. | Descobrir os anos via `/periodos`; nunca fixar anos. |
| As estimativas até 2021 partem do Censo 2010; as de 2024 em diante, do Censo 2022. | Não calcular crescimento atravessando 2022 com a tabela 6579. O crescimento do ranking vem da tabela 4709. |
| O PIB sai com ~2 anos de atraso e não bate com o ano da população. | Regra de população de referência para o PIB per capita (§7.2). |
| Valores ausentes chegam como `"-"`, `"..."`, `".."` ou `"X"`. | Converter para `NULL`. Obs.: na convenção do SIDRA, `"-"` significa zero absoluto; para população e PIB isso não ocorre, então seguimos o enunciado e tratamos como nulo. A contagem de nulos é registrada nas validações. |
| Números chegam como texto. | Converter para `numeric` na silver (ponto como separador decimal nas duas APIs). |
| Séries diárias do BCB exigem datas e aceitam no máximo 10 anos por chamada. | Sempre enviar datas; quebrar em janelas de até 5 anos. |
| Municípios criados recentemente podem vir com campos hierárquicos nulos (ex.: `microrregiao`). | Acessar campos aninhados com segurança; a UF é derivada dos 2 primeiros dígitos do código do município. |
| O IBGE não informa quais municípios são capitais. | Seed `sql/seeds/capitais.sql` com os 27 códigos, conferidos na API de Localidades. |
| A conexão direta do Supabase usa IPv6, e GitHub Actions/Streamlit Cloud só têm IPv4. | Usar a connection string do **pooler** (Supavisor) do Supabase. |

---

## 5. Ingestão (bronze)

### 5.1 Lotes

| Indicador | Lote | Chamadas na carga completa (aprox.) |
|---|---|---|
| Localidades | 1 chamada por recurso | 3 |
| `POP_EST` | 1 ano × 1 UF, anos ≥ `ANO_INICIAL_POP` (2024) | 3 anos × 27 = 81 |
| `POP_CENSO` + `TX_CRESC_CENSO` | 2022 × 1 UF, as duas variáveis juntas | 27 |
| `PIB` | 1 ano × 1 UF, anos ≥ `ANO_INICIAL_PIB` (2018) | 6 anos × 27 = 162 |
| `IPCA_MES` + `IPCA_12M` | 1 ano (até 12 meses), Brasil | 7 |
| `SELIC_META`, `DOLAR` | janela de até 5 anos, desde `DATA_INICIAL_MACRO` (2020-01-01) | 2 séries × 2 janelas = 4 |
| Validação total Brasil | 1 por ano de `POP_EST` | 3 |

Total: ~290 chamadas, alguns minutos com a pausa entre chamadas.

### 5.2 Cliente HTTP (`src/ingestao/cliente_http.py`)

- `timeout` de 60 s por chamada.
- Até 4 tentativas com espera exponencial (1 s, 2 s, 4 s, 8 s) em timeout, erro de conexão, HTTP 429 e 5xx.
- HTTP 4xx (exceto 429) não é repetido: registra o erro e marca o lote como falho.
- Pausa de 0,5 s entre chamadas ao IBGE.
- Cada chamada é logada com URL, lote, tentativa, status e tempo.
- Todo `requests.get` fica dentro de `try/except`; nenhuma exceção de rede derruba o processo sem registrar o lote.

### 5.3 Regras de gravação

- A resposta é gravada **exatamente como veio** em `bronze.api_respostas.payload`. Nenhum filtro, renomeação ou conversão antes de gravar.
- `hash_payload` = MD5 do JSON serializado com chaves ordenadas. A restrição `unique (url, hash_payload)` evita guardar de novo uma resposta idêntica.
- `salvar_resposta()` retorna o `id` gravado ou, se a resposta já existia, o `id` existente. A silver processa todos os ids tocados na execução (assim, se uma execução anterior falhou na silver, a próxima corrige).
- A bronze é **append-only**: triggers no banco bloqueiam `UPDATE`, `DELETE` e `TRUNCATE` (§6.1).

### 5.4 Carga completa × incremental

| Modo | Comando | O que busca |
|---|---|---|
| Completa | `python -m src.pipeline --modo completo` | Todos os lotes da §5.1 |
| Incremental (padrão do agendamento) | `python -m src.pipeline --modo incremental` | Apenas lotes pendentes |
| Reprocessar | `python -m src.pipeline --camadas silver,gold --reprocessar` | Nada: reconstrói silver e gold a partir da bronze |

Algoritmo do modo incremental (a unidade de controle é o **lote**, não o ano, para que uma carga interrompida no meio seja completada na execução seguinte):

```
IBGE municipal (POP_EST, PIB, POP_CENSO):
    periodos_api  = GET /agregados/{tabela}/periodos, filtrado pelo ano inicial
    lotes_api     = periodos_api × 27 UFs
    lotes_banco   = pares (ano, cod_uf) com pelo menos um valor na silver para o indicador
    pendentes     = lotes_api − lotes_banco

IPCA:
    meses_api     = GET /agregados/7060/periodos (≥ 202001)
    pendentes     = meses_api − meses na silver, agrupados por ano (1 chamada por ano)

BCB:
    data_inicial  = última data na silver + 1 dia  (ou DATA_INICIAL_MACRO se vazio)
    data_final    = hoje
    janelas       = intervalos de até 5 anos

Localidades:
    sempre (3 chamadas); se o payload não mudou, a bronze não grava de novo
```

Opção `--revisar-ultimo-periodo`: busca de novo o último período de cada indicador do IBGE para capturar revisões. Se o conteúdo mudou, o hash é diferente, a bronze guarda a nova versão e a silver atualiza.

### 5.5 Registro de execuções

Cada execução grava **uma linha ao final** (sucesso ou falha) em `bronze.execucoes`, também append-only. Se qualquer lote falhar após as tentativas, a execução termina com status `falha`, a gold **não** é recalculada (a versão anterior continua no ar) e o processo sai com código ≠ 0.

---

## 6. Modelo de dados

DDL em `sql/ddl/` (`00_schemas.sql`, `01_bronze.sql`, `02_silver.sql`, `03_gold.sql`, `04_permissoes.sql`) e seeds em `sql/seeds/`.

Convenções de nomes: ver [agents.md §3](agents.md#3-convenções-de-nomes).

### 6.1 Bronze

**`bronze.api_respostas`** — uma linha por resposta de API.

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | `bigint identity` PK | Identificador da resposta (usado na rastreabilidade) |
| `execucao_id` | `uuid` not null | Execução do pipeline que fez a chamada |
| `fonte` | `text` not null, check `('IBGE','BCB')` | Fonte |
| `recurso` | `text` not null | `localidades`, `agregados` ou `sgs` |
| `endpoint` | `text` not null | Caminho sem querystring |
| `parametros` | `jsonb` not null | Parâmetros de caminho e de query, ex.: `{"tabela":"6579","periodo":"2026","variaveis":"9324","localidades":"N6[N3[31]]"}` |
| `url` | `text` not null | URL completa chamada |
| `status_http` | `smallint` not null | Status HTTP |
| `payload` | `jsonb` not null | Resposta original, sem transformação |
| `hash_payload` | `text` not null | MD5 do payload |
| `ingerido_em` | `timestamptz` not null default `now()` | Data e hora da ingestão |

Restrições: `unique (url, hash_payload)`. Índice em `(fonte, recurso)`.

**`bronze.execucoes`** — uma linha por execução.

| Coluna | Tipo | Descrição |
|---|---|---|
| `execucao_id` | `uuid` PK | Mesmo id usado em `api_respostas` |
| `origem` | `text` | `manual`, `github_actions` ou `n8n` |
| `origem_id` | `text` | Id externo (ex.: id da execução no n8n), usado pelo n8n para achar o resultado |
| `modo` | `text` | `completo`, `incremental` ou `reprocessar` |
| `status` | `text` | `sucesso`, `falha` ou `sem_novidades` |
| `iniciada_em`, `finalizada_em` | `timestamptz` | Duração |
| `qtd_chamadas`, `qtd_respostas_novas`, `qtd_lotes_falhos` | `integer` | Contadores |
| `erro` | `text` | Resumo do erro, sem credenciais |

Proteção append-only (em `01_bronze.sql`):

```sql
create or replace function bronze.bloquear_alteracao() returns trigger
language plpgsql as $$
begin
    raise exception 'bronze é append-only: % não permitido em %', tg_op, tg_table_name;
end $$;

create trigger trg_api_respostas_append_only
    before update or delete on bronze.api_respostas
    for each row execute function bronze.bloquear_alteracao();

create trigger trg_api_respostas_sem_truncate
    before truncate on bronze.api_respostas
    for each statement execute function bronze.bloquear_alteracao();
-- idem para bronze.execucoes
```

### 6.2 Silver (modelo estrela)

```mermaid
erDiagram
    dim_regiao ||--o{ dim_uf : contem
    dim_uf ||--o{ dim_municipio : contem
    dim_municipio ||--o{ fato_indicador_municipal : mede
    dim_indicador ||--o{ fato_indicador_municipal : define
    dim_indicador ||--o{ fato_indicador_macro : define
    dim_calendario ||--o{ fato_indicador_macro : data
```

**Dimensões**

| Tabela | Colunas | Chave |
|---|---|---|
| `silver.dim_regiao` | `cod_regiao smallint`, `sigla_regiao varchar(2)`, `nome_regiao text`, `bronze_id bigint` | PK `cod_regiao` |
| `silver.dim_uf` | `cod_uf smallint`, `sigla_uf char(2)` unique, `nome_uf text`, `cod_regiao smallint` FK, `bronze_id bigint` | PK `cod_uf` |
| `silver.dim_municipio` | `cod_municipio integer` (7 dígitos), `nome_municipio text`, `cod_uf smallint` FK, `nome_regiao_imediata text`, `is_capital boolean`, `bronze_id bigint` | PK `cod_municipio` |
| `silver.dim_calendario` | `data date`, `ano smallint`, `mes smallint`, `trimestre smallint`, `ano_mes integer` (AAAAMM), `inicio_mes date`, `nome_mes text`, `is_fim_de_semana boolean` | PK `data` (gerada de 2000-01-01 a 2035-12-31) |
| `silver.dim_indicador` | `cod_indicador varchar(20)`, `nome_indicador text`, `fonte text`, `codigo_tabela text`, `codigo_variavel text`, `classificacao text`, `unidade text`, `periodicidade text`, `nivel text` | PK `cod_indicador` (seed da §4.1) |

**Fatos**

| Tabela | Colunas | Chave |
|---|---|---|
| `silver.fato_indicador_municipal` | `cod_municipio integer` FK, `cod_indicador varchar(20)` FK, `ano smallint`, `valor numeric`, `bronze_id bigint` FK → `bronze.api_respostas(id)`, `carregado_em timestamptz` | PK `(cod_municipio, cod_indicador, ano)` |
| `silver.fato_indicador_macro` | `data date` FK → `dim_calendario`, `cod_indicador varchar(20)` FK, `valor numeric`, `bronze_id bigint` FK, `carregado_em timestamptz` | PK `(data, cod_indicador)` |

Indicadores mensais (IPCA) usam `data` = primeiro dia do mês.

**View de controle**

`silver.vw_ultimo_periodo` — último período salvo por indicador (`cod_indicador`, `ultimo_ano`, `ultima_data`). Usada pelo n8n e pelo modo incremental.

### 6.3 Gold

Cada tabela responde a perguntas do PRD:

| Tabela | Perguntas do PRD |
|---|---|
| `gold.indicadores_municipio` | P3, P4 (e base do ranking) |
| `gold.ranking_expansao` | P1, P2, P5 |
| `gold.contexto_macro` | P6, P7, P8, P9 |
| `gold.ranking_criterios`, `gold.parametros` | Explicação do ranking no dashboard (RF06) |

**`gold.indicadores_municipio`** — uma linha por município. PK `cod_municipio`.

| Coluna | Tipo | Descrição |
|---|---|---|
| `cod_municipio`, `nome_municipio`, `sigla_uf`, `nome_uf`, `nome_regiao`, `is_capital` | — | Atributos das dimensões |
| `populacao` | `integer` | `POP_EST` do último ano completo |
| `ano_populacao` | `smallint` | Ano da população |
| `faixa_porte` | `text` | `< 50 mil`, `50–100 mil`, `100–500 mil`, `> 500 mil` |
| `pib_mil_reais` | `numeric` | `PIB` do último ano completo |
| `ano_pib` | `smallint` | Ano do PIB |
| `ano_pop_per_capita` | `smallint` | Ano da população usada no denominador |
| `pib_per_capita_reais` | `numeric(14,2)` | PIB per capita |
| `pib_per_capita_uf_reais` | `numeric(14,2)` | PIB per capita do estado (soma PIB ÷ soma população) |
| `is_acima_media_uf` | `boolean` | PIB per capita do município > o do estado |
| `tx_cresc_pop_censo_aa_pct` | `numeric(6,3)` | Crescimento anual 2010–2022 (Censo) |
| `tx_cresc_pop_recente_aa_pct` | `numeric(6,3)` | Crescimento anual entre a primeira estimativa pós-Censo (2024) e a mais recente — informativo |
| `cagr_pib_5a_pct` | `numeric(6,3)` | Crescimento anual composto do PIB em 5 anos |
| `atualizado_em` | `timestamptz` | Data do cálculo |

**`gold.ranking_expansao`** — uma linha por município elegível e recorte. PK `(escopo, cod_municipio)`.

| Coluna | Tipo | Descrição |
|---|---|---|
| `escopo` | `text` | `UF` ou `BR` |
| `cod_municipio`, `nome_municipio`, `sigla_uf`, `nome_regiao` | — | Identificação |
| `posicao` | `integer` | Posição no recorte (por UF ou no Brasil) |
| `nota_final` | `numeric(5,2)` | 0 a 100 |
| `nota_renda`, `nota_mercado`, `nota_crescimento`, `nota_dinamismo` | `numeric(5,2)` | Notas por critério, 0 a 100 |
| `populacao`, `pib_per_capita_reais`, `tx_cresc_pop_censo_aa_pct`, `cagr_pib_5a_pct` | — | Valores que geraram as notas |
| `qtd_elegiveis_escopo` | `integer` | Quantos municípios disputaram no recorte |
| `calculado_em` | `timestamptz` | Data do cálculo |

**`gold.contexto_macro`** — uma linha por mês fechado. PK `mes`.

| Coluna | Tipo | Descrição |
|---|---|---|
| `mes` | `date` | Primeiro dia do mês |
| `selic_meta_aa_pct` | `numeric(6,2)` | Meta Selic no último dia do mês |
| `dolar_medio_reais`, `dolar_fim_mes_reais` | `numeric(8,4)` | Média dos dias úteis e último valor do mês |
| `ipca_mensal_pct`, `ipca_12m_pct` | `numeric(6,2)` | IPCA do mês e acumulado em 12 meses (pode ser nulo no último mês até a divulgação) |
| `var_selic_12m_pp` | `numeric(6,2)` | Selic do mês − Selic 12 meses antes |
| `var_dolar_12m_pct` | `numeric(6,2)` | Variação do dólar médio em 12 meses |
| `var_ipca_12m_3m_pp` | `numeric(6,2)` | IPCA 12 meses agora − 3 meses antes |
| `sinal_selic`, `sinal_cambio`, `sinal_ipca` | `text` | `favoravel`, `neutro` ou `desfavoravel` |
| `leitura_geral` | `text` | `favoravel`, `neutro` ou `cautela` |
| `atualizado_em` | `timestamptz` | Data do cálculo |

**`gold.ranking_criterios`** (seed `sql/seeds/ranking_criterios.sql`, espelho do PRD §6.2)

| `cod_criterio` | `nome_criterio` | `coluna_indicador` | `peso` |
|---|---|---|---|
| `C1_RENDA` | Poder de compra | `pib_per_capita_reais` | 0.35 |
| `C2_MERCADO` | Tamanho de mercado | `populacao` | 0.25 |
| `C3_CRESCIMENTO` | Crescimento populacional | `tx_cresc_pop_censo_aa_pct` | 0.25 |
| `C4_DINAMISMO` | Dinamismo econômico | `cagr_pib_5a_pct` | 0.15 |

Colunas extras: `direcao` (`maior_melhor`), `justificativa text`. Restrição: soma dos pesos = 1,00 (validada no pipeline).

**`gold.parametros`** (seed `sql/seeds/parametros.sql`)

| `parametro` | `valor` | `grupo` | Uso |
|---|---|---|---|
| `pop_min` | 50000 | ranking | Filtro de porte |
| `pop_max` | 500000 | ranking | Filtro de porte |
| `excluir_capitais` | true | ranking | Filtro de capitais |
| `top_n` | 10 | ranking | Tamanho da lista curta por UF |
| `cobertura_minima` | 0.99 | ranking | Fração mínima de municípios para um ano contar como completo |
| `janela_cagr_pib_anos` | 5 | ranking | Janela do C4 |
| `ano_base_pop_recente` | 2024 | ranking | Base do crescimento recente informativo |
| `limiar_selic_pp` | 0.25 | macro | Sinal da Selic |
| `limiar_dolar_pct` | 5 | macro | Sinal do câmbio |
| `limiar_ipca_pp` | 0.30 | macro | Sinal do IPCA |

Colunas: `parametro text` PK, `valor text`, `grupo text`, `descricao text`.

---

## 7. Regras de transformação

### 7.1 Bronze → silver (Python + pandas, `src/transformacao/`)

| Regra | Detalhe |
|---|---|
| Entrada | Respostas tocadas na execução (`execucao_id`). Com `--reprocessar`: a resposta mais recente de cada `url` da bronze inteira. |
| Achatamento IBGE | Para cada `variavel → resultados → series`, gera uma linha por `localidade.id` + período (chave de `serie`) + valor. |
| Mapeamento | `(tabela, variavel)` → `cod_indicador` via `silver.dim_indicador`. |
| Nulos | `"-"`, `"..."`, `".."`, `"X"`, `""` → `NULL`. |
| Tipos | Códigos de município → `integer` (7 dígitos); valores → `numeric`; ano → `smallint`; período `AAAAMM` → `date` (dia 1); datas BCB `dd/MM/aaaa` → `date`. |
| Padronização | `cod_uf = cod_municipio // 100000`; siglas em maiúsculas; nomes com espaços aparados. |
| Localidades | Upsert nas dimensões; `is_capital` vem do seed de capitais. |
| Deduplicação | Dentro do lote, mantém a última ocorrência por chave; no banco, `insert … on conflict (chave) do update` processando as respostas em ordem crescente de `id` (a versão mais nova vence). |
| Linhagem | Toda linha carrega `bronze_id`. |
| Transação | Cada etapa (dimensões, fato municipal, fato macro) roda numa transação; erro desfaz a etapa inteira. |

Funções puras (testáveis sem banco): `achatar_agregado(payload) -> DataFrame`, `limpar_valor(texto) -> Decimal | None`, `converter_periodo(texto) -> date`, `achatar_sgs(payload) -> DataFrame`.

### 7.2 Silver → gold

Scripts em `sql/gold/`, executados em ordem por `src/transformacao/gold.py`, todos numa única transação (a gold anterior só é substituída se tudo der certo):

1. `01_indicadores_municipio.sql`
2. `02_ranking_expansao.sql`
3. `03_contexto_macro.sql`

**Indicadores do município**

| Campo | Regra |
|---|---|
| Ano completo | Ano em que o indicador tem valor para ≥ `cobertura_minima` dos municípios da `dim_municipio`. Usa-se sempre o último ano completo. |
| `populacao` | `POP_EST` do último ano completo. |
| População de referência do PIB per capita | `POP_EST` ou `POP_CENSO` do mesmo ano do PIB; se não houver, o ano anterior mais próximo; se não houver, o mais próximo. Hoje: PIB 2023 ÷ Censo 2022. |
| `pib_per_capita_reais` | `pib_mil_reais × 1000 ÷ população de referência`. |
| `pib_per_capita_uf_reais` | Soma do PIB da UF × 1000 ÷ soma da população de referência da UF. |
| `tx_cresc_pop_censo_aa_pct` | `TX_CRESC_CENSO` (já vem em % a.a.). |
| `tx_cresc_pop_recente_aa_pct` | `((pop_último / pop_ano_base)^(1/(último − ano_base)) − 1) × 100`, só se último > ano_base. |
| `cagr_pib_5a_pct` | `((PIB_t / PIB_{t−5})^(1/5) − 1) × 100`; nulo se faltar um dos anos ou se algum valor for ≤ 0. |

**Ranking**

1. Elegíveis: `populacao` entre `pop_min` e `pop_max`; `is_capital = false` (se `excluir_capitais`); os quatro indicadores não nulos.
2. Cada elegível é replicado nos dois recortes: `UF` (partição = `sigla_uf`) e `BR` (partição única).
3. Nota de cada critério = `100 × percent_rank()` na partição, ordenando do pior para o melhor. Se a partição tiver um único município, a nota é 100.
4. `nota_final = Σ peso × nota`, com os pesos lidos de `gold.ranking_criterios` (nunca fixos no SQL).
5. `posicao = row_number()` por partição, ordenando por `nota_final desc, populacao desc`.

Trecho de referência:

```sql
-- "elegiveis" é uma CTE anterior com os filtros do passo 1 aplicados sobre gold.indicadores_municipio
with pesos as (
    select max(peso) filter (where cod_criterio = 'C1_RENDA')       as p_renda,
           max(peso) filter (where cod_criterio = 'C2_MERCADO')     as p_mercado,
           max(peso) filter (where cod_criterio = 'C3_CRESCIMENTO') as p_crescimento,
           max(peso) filter (where cod_criterio = 'C4_DINAMISMO')   as p_dinamismo
    from gold.ranking_criterios
),
base as (
    select e.escopo,
           case when e.escopo = 'UF' then m.sigla_uf else 'BR' end as particao,
           m.*
    from elegiveis m
    cross join (values ('UF'), ('BR')) as e(escopo)
),
notas as (
    select b.*,
           count(*) over w as qtd_elegiveis_escopo,
           100 * percent_rank() over (partition by escopo, particao order by pib_per_capita_reais) as nota_renda
           -- idem para nota_mercado, nota_crescimento e nota_dinamismo
    from base b
    window w as (partition by escopo, particao)
)
select n.*,
       round((p.p_renda * nota_renda + p.p_mercado * nota_mercado
            + p.p_crescimento * nota_crescimento + p.p_dinamismo * nota_dinamismo)::numeric, 2) as nota_final
from notas n cross join pesos p;
```

**Contexto macro**

| Campo | Regra |
|---|---|
| Meses | Somente meses fechados (até o mês anterior ao atual), a partir de 2020-01. |
| `selic_meta_aa_pct` | Último valor de `SELIC_META` no mês. |
| `dolar_medio_reais` / `dolar_fim_mes_reais` | Média e último valor de `DOLAR` no mês. |
| `sinal_selic` | `var_selic_12m_pp ≤ −limiar_selic_pp` → favorável; `≥ +limiar` → desfavorável; senão neutro. |
| `sinal_cambio` | `var_dolar_12m_pct ≤ −limiar_dolar_pct` → favorável; `≥ +limiar` → desfavorável; senão neutro. |
| `sinal_ipca` | `var_ipca_12m_3m_pp ≤ −limiar_ipca_pp` → favorável; `≥ +limiar` → desfavorável; senão neutro. Usa o último mês com IPCA divulgado. |
| `leitura_geral` | 2 ou mais sinais favoráveis → `favoravel`; 2 ou mais desfavoráveis → `cautela`; senão `neutro`. |

O termômetro é uma heurística para orientar a conversa sobre o momento de investir; não altera o ranking.

---

## 8. Qualidade de dados

Executadas ao final de cada execução (`src/transformacao/qualidade.py`). Qualquer falha marca a execução como `falha`.

| # | Validação | Regra |
|---|---|---|
| Q1 | Municípios | `count(dim_municipio)` = quantidade retornada pela API de Localidades |
| Q2 | População total | Soma de `POP_EST` dos municípios no último ano = total Brasil (N1) da mesma tabela |
| Q3 | Cobertura | Último ano de `POP_EST` e `PIB` com ≥ `cobertura_minima` dos municípios |
| Q4 | Linhagem | Zero linhas na silver com `bronze_id` nulo |
| Q5 | Pesos | Soma dos pesos em `gold.ranking_criterios` = 1,00 |
| Q6 | Faixas | `nota_*` entre 0 e 100; `pib_per_capita_reais > 0` |
| Q7 | Ranking | No recorte UF, no máximo um município por posição em cada UF |
| Q8 | Nulos | Quantidade de nulos por indicador e ano registrada no log (alerta, não bloqueia) |

---

## 9. Rastreabilidade (gold → bronze)

Qualquer linha da gold pode ser seguida até o JSON original:

```sql
select r.nome_municipio, r.sigla_uf, r.posicao,
       f.cod_indicador, f.ano, f.valor,
       b.id as bronze_id, b.url, b.ingerido_em
from gold.ranking_expansao r
join gold.indicadores_municipio g using (cod_municipio)
join silver.fato_indicador_municipal f
  on f.cod_municipio = r.cod_municipio
 and (   (f.cod_indicador = 'POP_EST' and f.ano = g.ano_populacao)
      or (f.cod_indicador = 'PIB'     and f.ano = g.ano_pib))
join bronze.api_respostas b on b.id = f.bronze_id
where r.escopo = 'UF' and r.sigla_uf = 'MG' and r.posicao = 1;
```

---

## 10. Automação

### 10.1 Por que n8n + GitHub Actions

O n8n decide **se** e **quando** rodar; o GitHub Actions roda o **mesmo** código Python usado localmente. Assim o workflow do n8n funciona tanto no n8n Cloud quanto self-hosted, sem precisar instalar Python no container do n8n, e não existe uma segunda implementação da ingestão dentro do n8n.

Alternativa documentada: n8n self-hosted com Python no mesmo container, usando o nó *Execute Command* para chamar `python -m src.pipeline`.

### 10.2 Workflow n8n (`n8n/radar_expansao.json`)

| # | Nó | Configuração |
|---|---|---|
| 1 | Schedule Trigger | Toda segunda-feira, 07:00, fuso `America/Sao_Paulo` |
| 2 | Postgres — último período | `select * from silver.vw_ultimo_periodo;` |
| 3 | HTTP Request — períodos IBGE | `/api/v3/agregados/{6579,5938,7060}/periodos` |
| 4 | HTTP Request — último valor BCB | `/dados/serie/bcdata.sgs.{432,10813}/dados/ultimos/1?formato=json` |
| 5 | Code — compara | Gera a lista de indicadores com período ou data mais novos que o banco |
| 6 | IF — tem novidade? | Não → Postgres insere em `bronze.execucoes` com status `sem_novidades` e encerra |
| 7 | HTTP Request — dispara pipeline | `POST https://api.github.com/repos/{owner}/radar-expansao/actions/workflows/pipeline.yml/dispatches`, corpo `{"ref":"main","inputs":{"modo":"incremental","origem_id":"{{$execution.id}}"}}` |
| 8 | Wait + Postgres (laço) | Espera 3 min e consulta `bronze.execucoes where origem_id = '{{$execution.id}}'`; repete até achar a linha ou até 10 tentativas |
| 9 | Postgres — resumo | `select max(calculado_em), count(*) from gold.ranking_expansao;` |
| 10 | Notificação (opcional) | E-mail ou Telegram com status, novidades e horário |

Credenciais ficam no cofre de credenciais do n8n: Postgres (connection string do pooler) e token do GitHub com escopo mínimo (fine-grained, só este repositório, permissão de Actions). Antes de exportar o JSON, conferir que não há segredo no arquivo. Prints de execuções bem-sucedidas em `n8n/prints/`.

### 10.3 GitHub Actions (`.github/workflows/pipeline.yml`)

```yaml
name: pipeline
on:
  workflow_dispatch:
    inputs:
      modo:
        description: "completo ou incremental"
        required: true
        default: incremental
      origem_id:
        description: "id da execução no n8n"
        required: false
concurrency:
  group: pipeline
  cancel-in-progress: false
jobs:
  executar:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
      - run: pip install -r requirements.txt
      - run: >
          python -m src.pipeline
          --modo ${{ inputs.modo }}
          --origem github_actions
          --origem-id "${{ inputs.origem_id }}"
        env:
          DATABASE_URL: ${{ secrets.DATABASE_URL }}
```

---

## 11. Dashboard (Streamlit)

Arquivo principal: `src/app/streamlit_app.py`. Lê **somente** tabelas da gold, com o usuário de leitura, e usa `st.cache_data(ttl=3600)`.

| Página | Conteúdo | Perguntas |
|---|---|---|
| **Ranking** (início) | Frase-resumo no topo (*"Em MG, as 3 cidades prioritárias são…"* + leitura macro); filtros de recorte (UF/Brasil), região e UF; tabela do top N; gráfico de barras empilhadas com a contribuição de cada critério na nota final; botão de download CSV | P1, P2, P5 |
| **Município** | Busca por nome; cartões de população, PIB, PIB per capita e crescimento; comparação com o estado; notas por critério | P3, P4 |
| **Cenário macro** | Linhas de Selic, dólar e IPCA 12m; cartões com os três sinais e a leitura geral | P6–P9 |
| **Metodologia** | Critérios, pesos e filtros (lidos de `gold.ranking_criterios` e `gold.parametros`), fontes, limitações e data da última atualização | RF06 |

Meta de usabilidade: o diretor entende quais cidades priorizar e por quê em até 30 segundos na página inicial.

Deploy: Streamlit Community Cloud apontando para `src/app/streamlit_app.py`; segredo `DATABASE_URL_LEITURA` configurado no painel do Streamlit (nunca no repositório).

---

## 12. Segurança e configuração

| Ambiente | Onde ficam os segredos |
|---|---|
| Local | `.env` (no `.gitignore`); modelo em `.env.example` só com placeholders |
| GitHub Actions | Repository secrets: `DATABASE_URL` |
| n8n | Credentials: Postgres e token do GitHub |
| Streamlit Cloud | Secrets: `DATABASE_URL_LEITURA` |

`.env.example`:

```dotenv
# Supabase — usar a connection string do pooler (IPv4)
DATABASE_URL=postgresql://postgres.<project-ref>:<senha>@<host-do-pooler>:5432/postgres
DATABASE_URL_LEITURA=postgresql://leitor_dashboard.<project-ref>:<senha>@<host-do-pooler>:5432/postgres

# Ingestão
ANO_INICIAL_POP=2024
ANO_INICIAL_PIB=2018
DATA_INICIAL_MACRO=2020-01-01
HTTP_TIMEOUT_SEGUNDOS=60
HTTP_MAX_TENTATIVAS=4
IBGE_PAUSA_SEGUNDOS=0.5
LOG_LEVEL=INFO
```

Banco:

- Papel `leitor_dashboard` com `usage` no schema `gold` e `select` nas suas tabelas, sem acesso a bronze e silver. Criado pelo SQL Editor do Supabase; a senha **não** fica em `04_permissoes.sql`.
- Os schemas `bronze`, `silver` e `gold` não são expostos na API REST do Supabase.
- O plano gratuito do Supabase tem limite de armazenamento e pode pausar projetos inativos (conferir as regras atuais). O volume estimado do projeto fica bem abaixo do limite.

`.gitignore` mínimo: `.env`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `.streamlit/secrets.toml`, `*.log`.

---

## 13. Como rodar

```bash
git clone https://github.com/<usuario>/radar-expansao.git
cd radar-expansao
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # preencher as connection strings

python -m src.db --criar-estrutura          # executa sql/ddl/ e sql/seeds/
python -m src.pipeline --modo completo      # carga inicial
streamlit run src/app/streamlit_app.py      # dashboard local

pytest                                      # testes
```

Opções do `src.pipeline`:

| Opção | Valores | Padrão |
|---|---|---|
| `--modo` | `completo`, `incremental` | `incremental` |
| `--camadas` | combinação de `bronze,silver,gold` | todas |
| `--reprocessar` | flag: reconstrói silver e gold a partir da bronze | desligado |
| `--revisar-ultimo-periodo` | flag: busca de novo o último período do IBGE | desligado |
| `--origem` | `manual`, `github_actions`, `n8n` | `manual` |
| `--origem-id` | texto | vazio |

---

## 14. Testes

| Arquivo | O que cobre |
|---|---|
| `tests/test_ibge_parser.py` | Achatamento com fixtures reais (`tests/fixtures/*.json`), incluindo valores `"-"` e `"..."` |
| `tests/test_bcb_parser.py` | Conversão de datas e valores; geração de janelas ≤ 5 anos |
| `tests/test_lotes.py` | Cálculo de lotes pendentes no modo incremental |
| `tests/test_cliente_http.py` | Repetição com espera em timeout e 5xx (com `requests` simulado) |
| `tests/test_regras_gold.py` | Nota final do exemplo do PRD (74,0) e desempate por população |

Os testes não chamam as APIs reais nem o banco de produção.

---

## 15. Decisões de arquitetura

| # | Decisão | Motivo |
|---|---|---|
| D1 | Bronze → silver em Python/pandas; silver → gold em SQL | Achatar JSON aninhado é mais legível em Python; regras de ranking com funções de janela ficam mais claras e auditáveis em SQL. |
| D2 | Fatos em formato longo + `dim_indicador` | Novo indicador entra sem mudar o DDL; o código de origem fica documentado no banco. |
| D3 | Crescimento populacional pelo Censo (4709), não pela série 6579 | A série de estimativas mudou de base em 2022; a janela pós-Censo tem só 2 anos de projeção. |
| D4 | Notas por percentil dentro do recorte | Robusto a valores extremos de PIB per capita, fácil de explicar e dispensa deflacionar o PIB. |
| D5 | n8n orquestra, GitHub Actions executa | Mesmo código em execução manual e agendada; funciona com n8n Cloud ou self-hosted. |
| D6 | Gold como tabelas recalculadas a cada execução, numa transação | Volume pequeno; o dashboard lê tabelas prontas e nunca vê um estado intermediário. |
| D7 | Bronze append-only com deduplicação por hash e bloqueio por trigger | A regra "nunca apagar a bronze" fica garantida pelo banco, não só por convenção. |

---

## 16. Histórico de versões

| Versão | Data | Mudança |
|---|---|---|
| 0.1 | 16/12/2026 | Primeira versão |
