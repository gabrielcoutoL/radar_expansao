# SPEC — Radar de Expansão · Especificação Técnica

| | |
|---|---|
| **Versão** | 0.5 — 19/12/2026 |
| **Responsável** | Gabriel Lauar |
| **Documentos relacionados** | [prd.md](prd.md) (o quê e por quê) · [agents.md](agents.md) (regras para a IA) |

> O PRD define **o que** o produto entrega. Este documento define **como** é construído. Toda mudança no modelo de dados, nos endpoints ou nas regras de transformação precisa ser registrada aqui antes (ou junto) da mudança no código.

---

## 1. Visão geral

Pipeline em Python que lê duas APIs públicas (IBGE e Banco Central), grava a resposta bruta num PostgreSQL (Supabase), transforma em camadas **bronze → silver → gold** e serve a gold num dashboard Streamlit. O n8n, rodando em Docker na máquina do desenvolvedor, agenda e dispara a atualização semanal.

> O enunciado chama a solução de *Lakehouse*. Na prática é uma arquitetura **medallion sobre PostgreSQL**: não há object storage nem formato de tabela aberto (Delta/Iceberg). A separação em camadas e as regras entre elas são as mesmas.

---

## 2. Arquitetura

```mermaid
flowchart LR
    subgraph Fontes
        IBGE["API IBGE<br/>Localidades + Agregados"]
        BCB["API Banco Central<br/>SGS"]
    end

    subgraph Docker["Docker Compose · máquina local"]
        N8N["n8n<br/>agendamento semanal"]
        EXE["executor<br/>python src/pipeline.py"]
    end

    subgraph Supabase["Supabase · PostgreSQL"]
        B[("bronze<br/>JSON original")]
        S[("silver<br/>modelo estrela")]
        G[("gold<br/>tabelas de consumo")]
    end

    APP["Streamlit Cloud<br/>dashboard"]

    N8N -- "1. POST /executar (HTTP interno)" --> EXE
    EXE -- "2. compara com o último período da silver" --> S
    EXE -- "3. busca só o que é novo" --> IBGE
    EXE -- "3. busca só o que é novo" --> BCB
    EXE -- "4. grava" --> B
    B -- "5. achata, tipa, limpa" --> S
    S -- "6. regras de negócio" --> G
    G -- "leitura" --> APP
```

| Camada | Responsabilidade | Ferramenta |
|---|---|---|
| Ingestão | Chamar as APIs em lotes, tratar erros e gravar a resposta **exatamente como veio** | Python + `requests` |
| Bronze | Cofre de dados brutos, somente inserção (append-only) | PostgreSQL `jsonb` |
| Silver | Achatar JSON, tipar, tratar nulos, padronizar códigos, deduplicar, modelo estrela | Python + `pandas` |
| Gold | Tabelas de consumo que respondem às perguntas do PRD | SQL (scripts em `sql/gold/`) |
| Consumo | Dashboard | Streamlit + Plotly |
| Orquestração | Agendamento, disparo e acompanhamento; a checagem de novidade é o modo incremental do pipeline | n8n + executor (Docker Compose) |

---

## 3. Stack

| Item | Escolha |
|---|---|
| Linguagem | Python 3.12 |
| Bibliotecas | `requests`, `pandas`, `SQLAlchemy`, `psycopg[binary]` (driver psycopg 3, explícito na URL do engine), `python-dotenv`, `streamlit`, `plotly`, `pytest` |
| Dependências | `uv` (`pyproject.toml` + `uv.lock`) para desenvolvimento e executor; `src/app/requirements.txt` só com o necessário para o dashboard no Streamlit Cloud |
| Banco | Supabase (PostgreSQL gerenciado, plano gratuito), schemas `bronze`, `silver`, `gold` |
| Execução agendada | Container `pipeline` (executor HTTP) no mesmo Docker Compose do n8n (`n8n/docker-compose.yml`) |
| Orquestração | n8n 3.x self-hosted em Docker (`docker.n8n.io/n8nio/n8n`, versão fixada no compose) |
| Dashboard | Streamlit Community Cloud |
| Versionamento | GitHub, commits no padrão do [agents.md](agents.md#7-padrão-de-commits) |

---

## 4. Fontes de dados

### 4.1 Indicadores (fonte da verdade dos códigos)

Esta tabela é replicada no seed `sql/seeds/02_dim_indicador.sql`, e é de lá que a silver lê o mapeamento. **Nenhum código de agregado, variável ou série pode ser usado no código sem estar aqui.**

| `cod_indicador` | Descrição | Fonte | Tabela / série | Variável · classificação | Unidade | Periodicidade | Nível |
|---|---|---|---|---|---|---|---|
| `POP_EST` | População residente estimada | IBGE Agregados | 6579 | 9324 | pessoas | anual | município |
| `POP_EST_BR` | População residente estimada (total Brasil, para a validação Q2) | IBGE Agregados | 6579 | 9324 | pessoas | anual | Brasil |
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
| O IBGE não informa quais municípios são capitais. | Seed `sql/seeds/03_ref_capitais.sql` (tabela `silver.ref_capitais`) com os 27 códigos, conferidos na bronze pelo par nome + UF. |
| O código da localidade vem como **texto** nos Agregados (`"1100015"`) e como **inteiro** nas Localidades. | Converter tudo para `integer` na silver; é a chave que conecta as fontes. |
| 232 nomes de município se repetem entre UFs (ex.: Rio Branco-AC e Rio Branco-MT). | Join sempre por código, nunca por nome. O nome do Agregado (`"Cacoal - RO"`) não é usado: vem da `dim_municipio`. |
| Boa Esperança do Norte (MT, 5101837) foi criado depois do Censo: sem `microrregiao`, sem Censo, sem PIB e com `"..."` na população de 2024. | Hierarquia pela `regiao-imediata`; fica fora do ranking por falta de dados (5.571 municípios na população × 5.570 no Censo e no PIB). |
| O IPCA acumulado em 12 meses (variável 2265) vem `"..."` de jan a nov/2020, porque a tabela 7060 começa em jan/2020. | Valor nulo na silver; as variações de 12 meses do contexto macro ficam completas a partir de 2021. |
| A unidade da variável 2265 vem vazia no payload. | A unidade vem sempre da `dim_indicador`, nunca do payload. |
| Uma `serie` pode ter vários períodos (IPCA: 12) e uma resposta pode ter várias variáveis (Censo: 2). | O achatamento percorre todas as variáveis e todos os pares período/valor. |
| A conexão direta do Supabase usa IPv6, e containers Docker e o Streamlit Cloud saem por IPv4. | Usar a connection string do **pooler** (Supavisor, *Session pooler*) do Supabase no `.env`. |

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
- `salvar_resposta()` retorna o `id` gravado ou, se a resposta já existia, o `id` existente.
- A bronze **não é apagada nem zerada** em nenhum modo: o modo completo chama todas as APIs de novo, mas uma resposta idêntica a uma já gravada não gera linha nova; uma resposta diferente (dado revisado) gera uma linha nova, e a silver passa a usar a mais recente.
- A bronze é **append-only**: triggers no banco bloqueiam `UPDATE`, `DELETE` e `TRUNCATE` (§6.1).

### 5.4 Carga completa × incremental

| Modo | Comando | O que busca |
|---|---|---|
| Incremental (padrão) | `python src/pipeline.py` | Apenas lotes pendentes, comparando com a silver |
| Completa | `python src/pipeline.py --modo completo` | Todos os lotes da §5.1 |
| Só silver | `python src/pipeline.py --camadas silver` | Nada: reconstrói a silver a partir da bronze (registrada como `reprocessar`) |

Algoritmo do modo incremental (a unidade de controle é o **lote**, não o ano, para que uma carga interrompida no meio seja completada na execução seguinte):

```
IBGE municipal (POP_EST, PIB, POP_CENSO):
    periodos_api  = GET /agregados/{tabela}/periodos, filtrado pelo ano inicial
    lotes_api     = periodos_api × 27 UFs
    lotes_banco   = pares (ano, cod_uf) que já têm linhas na silver para o indicador de controle
    total Brasil  = anos de POP_EST_BR que faltam na silver
    pendentes     = lotes_api − lotes_banco

IPCA:
    meses_api     = GET /agregados/7060/periodos (≥ 202001)
    pendentes     = meses_api − meses na silver, agrupados por ano (1 chamada por ano)

BCB:
    data_inicial  = última data com valor na silver − 7 dias  (ou DATA_INICIAL_MACRO se vazio)
                    a sobreposição evita pedir um intervalo sem dado (fim de semana, feriado)
                    e captura revisões; o upsert da silver absorve a repetição
    data_final    = hoje
    janelas       = intervalos de até 5 anos

Localidades:
    sempre (3 chamadas); se o payload não mudou, a bronze não grava de novo
```

Revisões do IBGE: rodar `--modo completo` busca tudo de novo. Se algum conteúdo mudou, o hash é diferente, a bronze guarda a nova versão e a silver atualiza.

### 5.5 Registro de execuções

Cada execução grava **uma linha ao final** (sucesso ou falha) em `bronze.execucoes`, também append-only. Se qualquer lote falhar após as tentativas, ou se a silver não passar em Q1–Q3, a execução termina com status `falha`, a gold **não** é recalculada (a versão anterior continua no ar) e o processo sai com código ≠ 0.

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

DDL em `sql/ddl/02_silver.sql`; referências fixas em `sql/seeds/`. Toda tabela carregada da bronze tem `bronze_id bigint not null` (FK para `bronze.api_respostas`) e `carregado_em timestamptz`.

**Dimensões**

| Tabela | Colunas | Chave |
|---|---|---|
| `silver.dim_regiao` | `cod_regiao smallint`, `sigla_regiao varchar(2)`, `nome_regiao text` | PK `cod_regiao` |
| `silver.dim_uf` | `cod_uf smallint`, `sigla_uf char(2)` unique, `nome_uf text`, `cod_regiao smallint` FK | PK `cod_uf` |
| `silver.dim_municipio` | `cod_municipio integer` (7 dígitos), `nome_municipio text`, `cod_uf smallint` FK, `cod_regiao_imediata integer`, `nome_regiao_imediata text`, `is_capital boolean` | PK `cod_municipio` |
| `silver.dim_calendario` | `data date`, `ano smallint`, `mes smallint`, `trimestre smallint`, `ano_mes integer` (AAAAMM), `inicio_mes date`, `nome_mes text`, `is_fim_de_semana boolean` | PK `data` (gerada de 2000-01-01 a 2035-12-31) |
| `silver.dim_indicador` | `cod_indicador varchar(20)`, `nome_indicador text`, `fonte text`, `codigo_tabela text`, `codigo_variavel text`, `classificacao text`, `unidade text`, `periodicidade text` (`anual`, `censo`, `mensal`, `diaria`), `nivel text` (`municipio`, `brasil`) | PK `cod_indicador` (seed da §4.1) |
| `silver.ref_capitais` | `cod_municipio integer`, `nome_municipio text`, `sigla_uf char(2)` | PK `cod_municipio` (seed com as 27 capitais) |

**Fatos**

| Tabela | Colunas | Chave |
|---|---|---|
| `silver.fato_indicador_municipal` | `cod_municipio integer` FK, `cod_indicador varchar(20)` FK, `ano smallint`, `valor numeric`, `bronze_id bigint` FK → `bronze.api_respostas(id)`, `carregado_em timestamptz` | PK `(cod_municipio, cod_indicador, ano)` |
| `silver.fato_indicador_macro` | `data date` FK → `dim_calendario`, `cod_indicador varchar(20)` FK, `valor numeric`, `bronze_id bigint` FK, `carregado_em timestamptz` | PK `(data, cod_indicador)` |

- Nível N6 (município) vai para o fato municipal; nível N1 (Brasil) vai para o fato macro.
- No fato macro, indicadores mensais usam `data` = dia 1 do mês; anuais (`POP_EST_BR`), 1º de janeiro.
- Valor ausente na fonte vira linha com `valor` nulo (não é descartada): fica registrado que a fonte não publicou o dado.

**View de controle**

`silver.vw_ultimo_periodo` — último período **com valor** por indicador (`cod_indicador`, `ultimo_ano`, `ultima_data`). Usada pelo n8n.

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
| `faixa_porte` | `text` | `< 50 mil`, `50 a 100 mil`, `100 a 500 mil`, `> 500 mil` |
| `pib_mil_reais` | `numeric` | `PIB` do último ano completo |
| `ano_pib` | `smallint` | Ano do PIB |
| `ano_pop_per_capita` | `smallint` | Ano da população usada no denominador |
| `pib_per_capita_reais` | `numeric(14,2)` | PIB per capita |
| `pib_per_capita_uf_reais` | `numeric(14,2)` | PIB per capita do estado (soma PIB ÷ soma população) |
| `is_acima_media_uf` | `boolean` | PIB per capita do município > o do estado |
| `tx_cresc_pop_censo_aa_pct` | `numeric(8,3)` | Crescimento anual 2010–2022 (Censo) |
| `tx_cresc_pop_recente_aa_pct` | `numeric(8,3)` | Crescimento anual entre a primeira estimativa pós-Censo (2024) e a mais recente — informativo |
| `cagr_pib_5a_pct` | `numeric(8,3)` | Crescimento anual composto do PIB em 5 anos |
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

**`gold.ranking_criterios`** (seed `sql/seeds/05_ranking_criterios.sql`, espelho do PRD §6.2)

| `cod_criterio` | `nome_criterio` | `coluna_indicador` | `peso` |
|---|---|---|---|
| `C1_RENDA` | Poder de compra | `pib_per_capita_reais` | 0.35 |
| `C2_MERCADO` | Tamanho de mercado | `populacao` | 0.25 |
| `C3_CRESCIMENTO` | Crescimento populacional | `tx_cresc_pop_censo_aa_pct` | 0.25 |
| `C4_DINAMISMO` | Dinamismo econômico | `cagr_pib_5a_pct` | 0.15 |

Colunas extras: `direcao` (`maior_melhor`), `justificativa text`. Restrição: soma dos pesos = 1,00 (validada no pipeline).

**`gold.parametros`** (seed `sql/seeds/04_parametros.sql`)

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
| Entrada | A resposta mais recente de cada `url` da bronze inteira (`distinct on (url) … order by id desc`). Por isso a silver roda sozinha, sem depender da execução da bronze. |
| Achatamento IBGE | Para cada `variavel → resultados → series`, gera uma linha por `localidade.id` + período (cada chave de `serie`) + valor. |
| Mapeamento | `(tabela, variavel, nível)` → `cod_indicador` via `silver.dim_indicador`. Combinação sem indicador cadastrado interrompe a carga com erro. |
| Nulos | `"-"`, `"..."`, `".."`, `"X"`, `""` → `NULL`. Qualquer outro texto não numérico interrompe a carga com erro (formato novo na fonte). |
| Tipos | Códigos de município → `integer` (7 dígitos); valores → `numeric`; ano → `smallint`; período `AAAAMM` → `date` (dia 1); datas BCB `dd/MM/aaaa` → `date`. |
| Padronização | `cod_uf = cod_municipio // 100000`; siglas em maiúsculas; nomes com espaços aparados. |
| Localidades | Upsert nas dimensões; `is_capital` vem de `silver.ref_capitais`. |
| Deduplicação | Entre respostas (ex.: janelas do BCB que se sobrepõem), mantém a linha do maior `bronze_id`. No banco, `insert … on conflict (chave) do update … where atual.bronze_id < novo.bronze_id`: só atualiza quando a resposta é mais nova, então rodar de novo não regrava nada. |
| Linhagem | Toda linha carrega `bronze_id`. |
| Transação | Cada etapa (dimensões, fato municipal, fato macro) roda numa transação; erro desfaz a etapa inteira. |

Funções puras em `src/transformacao/parsers.py` (testáveis sem banco): `limpar_valor`, `converter_ano`, `converter_mes`, `converter_data_br`, `achatar_regioes`, `achatar_estados`, `achatar_municipios`, `achatar_agregado`, `achatar_sgs`. A carga fica em `silver.py`.

### 7.2 Silver → gold

Scripts em `sql/gold/`, executados em ordem por `src/transformacao/gold.py`, todos numa única transação. Cada script faz `delete` + `insert` na sua tabela, e as validações Q5–Q7 rodam **antes do commit**: se alguma falhar, a transação é desfeita e a gold anterior continua no ar.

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
4. `nota_final = Σ peso × nota`, com os pesos lidos de `gold.ranking_criterios` (nunca fixos no SQL), **arredondada a 2 casas antes de ordenar**.
5. `posicao = row_number()` por partição, ordenando por `nota_final desc, populacao desc`.

O arredondamento antes de ordenar é necessário porque `percent_rank()` devolve ponto flutuante: duas notas matematicamente iguais podiam diferir na 14ª casa decimal e furar o desempate por população. Foi encontrado ao conferir o ranking contra um recálculo independente em pandas.

Trecho de referência (versão completa em `sql/gold/02_ranking_expansao.sql`):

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
-- depois: row_number() over (partition by escopo, particao order by nota_final desc, populacao desc)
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
| `leitura_geral` | 2 ou mais sinais favoráveis → `favoravel`; 2 ou mais desfavoráveis → `cautela`; senão `neutro`. Nula enquanto algum sinal for nulo: com os dados atuais, a primeira leitura completa é de mar/2021 (12 meses de Selic e dólar e 3 meses de IPCA 12m, que só existe a partir de dez/2020). |

O termômetro é uma heurística para orientar a conversa sobre o momento de investir; não altera o ranking.

---

## 8. Qualidade de dados

Q1–Q3 e Q8 rodam ao final da silver; Q5–Q7 rodam dentro da transação da gold, antes do commit (`src/transformacao/qualidade.py`). Qualquer falha marca a execução como `falha`; na gold, também desfaz a gravação.

| # | Validação | Regra |
|---|---|---|
| Q1 | Municípios | `count(dim_municipio)` = quantidade retornada pela API de Localidades |
| Q2 | População total | Para cada ano, soma de `POP_EST` dos municípios = `POP_EST_BR`, com diferença zero (conferido nos dados reais: 2024, 2025 e 2026 batem exatamente) |
| Q3 | Cobertura | Último ano de `POP_EST` e `PIB` com ≥ `cobertura_minima` dos municípios |
| Q4 | Linhagem | Garantida pelo banco: `bronze_id` é `not null` com FK para a bronze |
| Q5 | Pesos | Soma dos pesos em `gold.ranking_criterios` = 1,00 |
| Q6 | Faixas | `nota_*` entre 0 e 100; `pib_per_capita_reais > 0`; ranking não vazio |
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

### 10.1 Desenho

O enunciado não exige deploy em nuvem: o n8n roda em Docker na máquina do desenvolvedor e aciona o pipeline ali mesmo. Um único `docker compose` sobe dois serviços:

| Serviço | Imagem | Papel |
|---|---|---|
| `n8n` | Oficial (`docker.n8n.io/n8nio/n8n`, versão fixada) | Agenda, dispara e mostra o histórico de execuções |
| `pipeline` | `n8n/executor/Dockerfile` (Python 3.12 + `uv`) | Endpoint HTTP interno que roda `src/pipeline.py` |

Por que não rodar o Python dentro do container do n8n:
- **Imagem sem gerenciador de pacotes:** a imagem oficial do n8n (2.x em diante) é *hardened*, sem `apk`, então não dá para instalar Python nela de forma limpa.
- **Execute Command roda no container:** o nó vem desabilitado por padrão e, mesmo habilitado, executa dentro do container do n8n, não na máquina.

Com um executor separado, a imagem do n8n fica intacta, o Execute Command continua desligado e o mesmo `src/pipeline.py` roda manualmente ou agendado.

Detalhes do executor (`n8n/executor/servidor.py`, só biblioteca padrão):
- **Rotas:** `POST /executar` recebe `{"modo", "camadas", "origem_id"}` e valida cada campo por lista de valores permitidos. O comando é montado como lista de argumentos, sem shell. `GET /saude` responde ao *healthcheck*.
- **Um pipeline por vez:** um pedido feito enquanto outro roda recebe `409`.
- **Resposta:** `sucesso`, `exit_code`, duração, um resumo por camada (linhas `Bronze:`, `Validações da silver`, `Gold:`, `finalizada:` e erros) e as últimas 40 linhas do log.
- **Acesso ao código:** o projeto é montado em `/projeto` como **somente leitura**, e o ambiente virtual fica em `/opt/venv`, dentro da imagem. O `.venv` do Windows não é tocado, e uma mudança de código vale na execução seguinte. Só é preciso reconstruir a imagem quando mudarem as dependências.
- **Rede:** o executor só é acessível pela rede interna do compose (`expose`, sem porta publicada). O editor do n8n é publicado apenas em `127.0.0.1:5678`.

A checagem "há dados novos?" é o **modo incremental** do pipeline (§5.4): ele compara os períodos das APIs com os lotes já presentes na silver e busca só o que falta. O resultado aparece no resumo devolvido ao n8n (`Bronze: N lotes buscados, … M lotes já carregados (pulados)`).

### 10.2 Workflow n8n (`n8n/radar_expansao.json`)

| # | Nó | Configuração |
|---|---|---|
| 1 | Schedule Trigger "Toda segunda às 9h" | Cron `0 9 * * 1`, fuso `America/Sao_Paulo` (`GENERIC_TIMEZONE` e configuração do workflow) |
| 2 | Manual Trigger "Executar manualmente" | Para testes e para o print da execução |
| 3 | HTTP Request "Rodar pipeline" | `POST http://pipeline:8000/executar` com `{"modo": "incremental", "camadas": "bronze,silver,gold", "origem_id": "{{ $execution.id }}"}`; timeout de 1 h |
| 4 | IF "Pipeline OK?" | `$json.sucesso` é verdadeiro |
| 5 | No Op "Radar atualizado" | Fim do caminho de sucesso |
| 6 | Stop and Error "Falha no pipeline" | Marca a execução como erro no n8n, com o código de saída e as mensagens de erro do pipeline |

O `origem_id` é o id da execução do n8n e fica gravado em `bronze.execucoes`. Isso liga cada execução do n8n à linha correspondente no banco.

### 10.3 Como subir

Na raiz do repositório, com o Docker Desktop aberto e o `.env` apontando para o **pooler** do Supabase (§4.4):

```bash
docker compose -f n8n/docker-compose.yml up -d --build
```

1. Abrir `http://localhost:5678` e criar o usuário dono da instância (fica só no volume local).
2. Menu do workflow > *Import from File* > `n8n/radar_expansao.json`.
3. *Execute workflow* para testar e tirar o print da execução bem-sucedida (`n8n/prints/`).
4. Publicar ou ativar o workflow para o agendamento valer.

Operação:
- **Logs do pipeline:** `docker compose -f n8n/docker-compose.yml logs -f pipeline`.
- **Mudou dependência:** rodar o mesmo `up -d --build`.
- **Agendamento:** só dispara com a máquina ligada e o Docker Desktop aberto. Os dois serviços têm `restart: unless-stopped` e sobem junto com o Docker.

Alternativa descartada: GitHub Actions disparado pelo n8n (versão 0.1 deste spec). Ela volta a fazer sentido se o projeto precisar rodar sem a máquina local ligada.

---

## 11. Dashboard (Streamlit)

Lê **somente** tabelas da gold, com o usuário `leitor_dashboard`. Multipágina com `st.navigation`; gráficos em Plotly.

### 11.1 Estrutura (`src/app/`)

| Arquivo | Papel |
|---|---|
| `streamlit_app.py` | Ponto de entrada: configuração da página, navegação e barra lateral com a data da última atualização |
| `consultas.py` | Conexão (`st.connection("radar", type="sql")`) e as seis consultas à gold, com cache de 1 hora (`ttl="1h"`) |
| `formatacao.py` | Números no padrão brasileiro (`1.234,5`), reais compactos (`R$ 2,3 bi`), mês/ano (`nov/2026`) |
| `graficos.py` | Figuras Plotly com a paleta do projeto (seção 11.3) |
| `paginas/ranking.py` · `municipio.py` · `macro.py` · `metodologia.py` | Uma página cada (seção 11.2) |
| `requirements.txt` | Dependências do dashboard no Streamlit Cloud (seção 11.4) |

Configuração na raiz: `.streamlit/config.toml` (tema) e `.streamlit/secrets.toml.example` (modelo, sem senha).

Conexão: o app procura a URL em `[connections.radar] url` (secrets do Streamlit) e, se não achar, em `DATABASE_URL_LEITURA` do `.env`. Uma URL `postgresql://` vira `postgresql+psycopg://`, como no pipeline. Sem nenhuma das duas, a página mostra uma mensagem de configuração e para, sem traceback. Colunas `numeric` chegam como `Decimal` e são convertidas para `float`.

### 11.2 Páginas

| Página | Conteúdo | Perguntas |
|---|---|---|
| **Ranking** (início) | Filtros numa linha: recorte (Por estado/Brasil), região, estado e tamanho da lista (padrão `top_n` de `gold.parametros`). Frase-resposta: *"Em MG, as cidades prioritárias são A, B e C"* + quantidade de elegíveis + leitura macro do último mês. Barras empilhadas com a contribuição de cada critério (nota × peso) e a nota final no fim da barra. Tabela com nota final em barra de progresso, indicadores e as quatro notas. Download da lista curta em CSV (`;` e vírgula decimal, abre direto no Excel). No recorte Brasil sem filtros: quantas das 100 primeiras ficam em cada região | P1, P2, P5 |
| **Município** | Busca por nome (padrão: 1º do ranking nacional). Cartões: população, PIB, PIB per capita com a diferença para a média da UF, crescimento pelo Censo, crescimento recente (informativo) e CAGR do PIB. Posição na UF e no Brasil e barras com as quatro notas; se estiver fora do ranking, o motivo (porte, capital ou dado faltante). Abas com as cidades de 50–500 mil acima da média do estado e as que mais cresceram | P3, P4 |
| **Cenário macro** | Faixa com a leitura geral e os três sinais (cor + ícone + texto). Cartões de Selic, dólar e IPCA 12m com a variação que gera cada sinal (seta vermelha = desfavorável). Três gráficos de linha separados, um eixo cada, com período de 12 meses, 3 anos ou desde 2020. Tabela mês a mês e explicação dos limiares | P6–P9 |
| **Metodologia** | Filtros e critérios com peso, indicador e justificativa (lidos de `gold.parametros` e `gold.ranking_criterios`), cálculo com o exemplo do PRD (74,0), fontes, limitações e data do último cálculo | RF06 |

Meta de usabilidade: o diretor entende quais cidades priorizar e por quê em até 30 segundos na página inicial.

### 11.3 Visual

- Cores dos critérios em ordem fixa, iguais em todos os gráficos: renda azul `#257de0`, mercado laranja `#f47230`, crescimento verde-água `#00b894`, dinamismo amarelo `#f2a600` (no tema escuro, os passos `#338ced`, `#e76624`, `#00a888`, `#d28e05`). Uma série só usa o azul.
- Tema claro e escuro seguem o sistema de quem abre (`[theme.light]` e `[theme.dark]` no `config.toml`); textos, grade e eixos ficam com o tema do Streamlit.
- Barras com cantos de 4 px e 2 px de espaço entre segmentos; linhas de 2 px; tooltip em todos os gráficos; nunca dois eixos Y no mesmo gráfico.
- Legenda sempre que houver mais de uma série; toda informação de um gráfico também aparece numa tabela.
- Verde, amarelo e vermelho ficam reservados para os sinais do termômetro e sempre vêm com ícone e texto.

### 11.4 Deploy (Streamlit Community Cloud)

| Campo | Valor |
|---|---|
| Repositório / branch | o do projeto / `main` |
| Main file path | `src/app/streamlit_app.py` |
| Python | 3.12 (em *Advanced settings*) |
| Secrets | bloco `[connections.radar]` com a URL do `leitor_dashboard` pelo *Session pooler* (modelo em `.streamlit/secrets.toml.example`) |

O Cloud procura o arquivo de dependências primeiro na pasta do arquivo principal: usa `src/app/requirements.txt`, não o `uv.lock` da raiz (que traz também as dependências do pipeline). O `config.toml` precisa ficar na raiz do repositório, mesmo com o app em `src/app/`. O link público entra no README.

---

## 12. Segurança e configuração

| Ambiente | Onde ficam os segredos |
|---|---|
| Local | `.env` (no `.gitignore`); modelo em `.env.example` só com placeholders |
| n8n (Docker) | Nenhuma credencial: o n8n só chama o executor pela rede interna. O executor lê o `.env` do projeto montado (somente leitura) |
| Streamlit Cloud | *App settings > Secrets*: `[connections.radar]` com `url` do `leitor_dashboard` (pooler). Localmente o app também lê `DATABASE_URL_LEITURA` do `.env` |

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

- Papel `leitor_dashboard` com `usage` no schema `gold` e `select` nas suas tabelas, sem acesso a bronze e silver. Criado pelo SQL Editor do Supabase; a senha **não** fica em `04_permissoes.sql`. Esse script só aplica os `grant` se o papel já existir; senão, apenas avisa e segue.
- Os schemas `bronze`, `silver` e `gold` não são expostos na API REST do Supabase.
- O plano gratuito do Supabase tem limite de armazenamento e pode pausar projetos inativos (conferir as regras atuais). O volume estimado do projeto fica bem abaixo do limite.

`.gitignore` mínimo: `.env`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `.streamlit/secrets.toml`, `*.log`.

---

## 13. Como rodar

```bash
git clone https://github.com/<usuario>/radar-expansao.git
cd radar-expansao
uv sync                                      # cria o .venv com as dependências do uv.lock (inclui o grupo dev)
cp .env.example .env                         # preencher as connection strings

uv run src/db.py --criar-estrutura           # executa sql/ddl/ e depois sql/seeds/
uv run src/pipeline.py --modo completo       # primeira carga: bronze + silver + gold
uv run src/pipeline.py                       # dia a dia: bronze incremental + silver + gold
uv run src/pipeline.py --camadas silver,gold # recalcula silver e gold sem chamar as APIs
uv run src/pipeline.py --camadas gold        # só a gold, a partir da silver existente
uv run streamlit run src/app/streamlit_app.py  # dashboard em http://localhost:8501

uv run pytest                                # testes
```

Opções do `src/pipeline.py`:

| Opção | Valores | Padrão |
|---|---|---|
| `--modo` | `incremental`, `completo` (vale para a bronze) | `incremental` |
| `--camadas` | combinação de `bronze,silver,gold` | `bronze,silver,gold` |
| `--origem` | `manual`, `github_actions`, `n8n` | `manual` |
| `--origem-id` | texto | vazio |

---

## 14. Testes

| Arquivo | O que cobre |
|---|---|
| `tests/test_parsers.py` | Funções puras da silver com trechos reais da bronze: marcadores de ausência, IPCA com 12 períodos e 11 `"..."`, Censo com 2 variáveis e taxa negativa, município sem `microrregiao`, datas do BCB e janelas ≤ 5 anos |
| `tests/test_cliente_http.py` (a fazer) | Repetição com espera em timeout e 5xx (com `requests` simulado) |
| `tests/test_regras_gold.py` (a fazer) | Nota final do exemplo do PRD (74,0) e desempate por população |

O dashboard foi testado com o `AppTest` do Streamlit (as quatro páginas, os filtros e os casos de borda da ficha do município: fora da faixa, capital, sem PIB) e conferido visualmente nos temas claro e escuro, conectado com um papel equivalente ao `leitor_dashboard`.

A gold foi conferida contra um recálculo independente em pandas, sobre uma silver sintética com casos de borda (capital dentro da faixa, UF com um único elegível, UF sem elegíveis, município sem PIB): ranking, notas, PIB per capita, CAGR e sinais macro idênticos (diferença máxima de 0,01 por arredondamento).

`tests/conftest.py` coloca `src/` no caminho de importação.

Os testes não chamam as APIs reais nem o banco de produção.

---

## 15. Decisões de arquitetura

| # | Decisão | Motivo |
|---|---|---|
| D1 | Bronze → silver em Python/pandas; silver → gold em SQL | Achatar JSON aninhado é mais legível em Python; regras de ranking com funções de janela ficam mais claras e auditáveis em SQL. |
| D2 | Fatos em formato longo + `dim_indicador` | Novo indicador entra sem mudar o DDL; o código de origem fica documentado no banco. |
| D3 | Crescimento populacional pelo Censo (4709), não pela série 6579 | A série de estimativas mudou de base em 2022; a janela pós-Censo tem só 2 anos de projeção. |
| D4 | Notas por percentil dentro do recorte | Robusto a valores extremos de PIB per capita, fácil de explicar e dispensa deflacionar o PIB. |
| D5 | n8n em Docker chama um executor HTTP no mesmo compose (substitui o GitHub Actions da v0.1) | Roda na máquina local, como pede o projeto; mantém a imagem oficial do n8n intacta e o Execute Command desligado; o mesmo `src/pipeline.py` roda manual ou agendado. |
| D6 | Gold como tabelas recalculadas a cada execução, numa transação | Volume pequeno; o dashboard lê tabelas prontas e nunca vê um estado intermediário. |
| D7 | Bronze append-only com deduplicação por hash e bloqueio por trigger | A regra "nunca apagar a bronze" fica garantida pelo banco, não só por convenção. |
| D8 | Silver reconstruída a cada execução a partir da última resposta de cada URL, com upsert condicionado ao `bronze_id` | Roda sozinha, é idempotente e o volume é pequeno (~65 mil linhas). Evita controlar quais respostas já foram processadas. |
| D9 | Nível N1 (Brasil) no fato macro, inclusive o total da população (`POP_EST_BR`) | Mantém o fato municipal só com municípios (FK para `dim_municipio`) e deixa a validação Q2 em SQL simples. |
| D10 | Incremental do BCB com 7 dias de sobreposição | Nunca pede intervalo vazio (fim de semana, feriado, dado ainda não publicado) e captura revisões; o upsert absorve a repetição. |
| D11 | Validações da gold dentro da transação, antes do commit | Uma gold inválida nunca chega ao dashboard; a versão anterior continua no ar. |
| D12 | Desempate pela nota exibida (2 casas) | Evita que resíduos de ponto flutuante decidam a ordem; o diretor vê notas iguais e entende o desempate por população. |
| D13 | Dashboard com `requirements.txt` próprio em `src/app/`; `streamlit` e `plotly` no grupo `dev` do uv | O Cloud instala só o que o app usa (sem `requests` e afins do pipeline); localmente o `uv run` já traz o grupo `dev`, e o executor do n8n (`uv sync --no-dev`) continua sem o Streamlit. |
| D14 | Contribuição de cada critério em barras empilhadas, não em radar | Barras somam até a nota final e se comparam numa régua comum; gráfico de radar distorce áreas e é mais difícil de ler em 30 segundos. |

---

## 16. Histórico de versões

| Versão | Data | Mudança |
|---|---|---|
| 0.1 | 16/12/2026 | Primeira versão |
| 0.2 | 18/12/2026 | Driver psycopg 3 e `uv`; comandos `python src/...`; achados da exploração da bronze (§4.4); `POP_EST_BR` e `ref_capitais`; silver implementada (§6.2, §7.1); modo incremental com sobreposição no BCB; validações Q1–Q3 |
| 0.3 | 18/12/2026 | Gold implementada (§6.3, §7.2): três tabelas de consumo, seeds de parâmetros e critérios, validações Q5–Q7 antes do commit, desempate pela nota arredondada, `04_permissoes.sql` condicional; camada `gold` no pipeline |
| 0.4 | 18/12/2026 | Automação (§10): n8n em Docker Compose na máquina local + executor HTTP do pipeline, no lugar do GitHub Actions; workflow `n8n/radar_expansao.json` |
| 0.5 | 19/12/2026 | Dashboard implementado (§11): quatro páginas, conexão por `st.connection` com fallback para o `.env`, visual (§11.3) e deploy no Streamlit Community Cloud (§11.4); D13 e D14 |
