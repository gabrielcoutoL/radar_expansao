# agents.md — Regras da casa para a IA

Este arquivo diz **como** qualquer assistente de IA (Claude, ChatGPT, Cursor, Claude Code ou outro) deve trabalhar neste repositório. Ele vale para toda tarefa, do primeiro prompt ao último commit.

---

## 1. Contexto em 30 segundos

- **Projeto:** Radar de Expansão — ranking de municípios para uma rede de academias decidir onde abrir novas unidades.
- **Fontes:** API do IBGE (Localidades e Agregados) e API do Banco Central (SGS).
- **Arquitetura:** Python → Supabase (PostgreSQL) em camadas `bronze` → `silver` → `gold` → dashboard Streamlit. Atualização semanal: n8n (Docker, na máquina local) dispara o pipeline.
- **Pergunta principal:** quais são os 10 municípios de cada estado com maior potencial para uma nova academia?

### Leitura obrigatória antes de qualquer tarefa

1. [`prd.md`](prd.md) — o que o cliente quer, critérios e pesos do ranking.
2. [`spec.md`](spec.md) — como construir: endpoints, modelo das tabelas, regras de transformação.
3. Este arquivo.

Ao propor uma mudança, cite a seção do PRD ou do spec que a justifica (ex.: *"conforme spec §5.4"*). Se o pedido conflitar com esses documentos, **aponte o conflito e pergunte** antes de codar.

---

## 2. Estrutura de pastas

```
radar-expansao/
├── README.md                  # visão geral, prints, link do app, "Como eu usei IA"
├── prd.md                     # requisitos de produto (o quê e por quê)
├── spec.md                    # especificação técnica (como)
├── agents.md                  # este arquivo
├── prompts/                   # registro dos prompts usados, um arquivo por prompt relevante
├── sql/
│   ├── ddl/                   # criação de schemas, tabelas, triggers e permissões (00_ a 04_)
│   ├── seeds/                 # dados fixos, executados depois do ddl: calendário, dim_indicador, capitais, parâmetros e critérios do ranking
│   └── gold/                  # scripts que recalculam a gold (delete + insert), executados em ordem numa transação
├── src/
│   ├── db.py                  # conexão com o banco e criação da estrutura (ddl + seeds)
│   ├── pipeline.py            # ponto de entrada (CLI): orquestra bronze → silver → gold
│   ├── incremental.py         # consultas à silver que decidem quais lotes a bronze ainda precisa buscar
│   ├── ingestao/              # SÓ busca nas APIs e grava na bronze
│   │   ├── config.py          # URLs, códigos dos indicadores e variáveis do .env
│   │   ├── cliente_http.py    # GET com timeout e retry
│   │   ├── ibge.py / bcb.py   # extração por fonte
│   │   └── bronze.py          # montagem do registro e gravação
│   ├── transformacao/         # bronze → silver → gold
│   │   ├── parsers.py         # funções puras (sem banco): achatar, limpar, converter
│   │   ├── silver.py          # leitura da bronze e upsert na silver
│   │   ├── gold.py            # executa sql/gold/ numa transação e valida antes do commit
│   │   └── qualidade.py       # validações Q1–Q3 e Q8 (silver) e Q5–Q7 (gold)
│   └── app/                   # Streamlit: SÓ lê a gold
│       ├── streamlit_app.py   # ponto de entrada e navegação
│       ├── consultas.py       # conexão de leitura e consultas à gold (cache de 1 h)
│       ├── formatacao.py      # números no padrão brasileiro
│       ├── graficos.py        # figuras Plotly com a paleta do projeto
│       ├── paginas/           # ranking, municipio, macro, metodologia
│       └── requirements.txt   # dependências do app no Streamlit Cloud
├── n8n/
│   ├── docker-compose.yml     # sobe o n8n e o executor do pipeline
│   ├── executor/              # Dockerfile + servidor.py: endpoint interno que roda src/pipeline.py
│   ├── radar_expansao.json    # workflow exportado (sem segredos)
│   └── prints/                # evidências de execuções bem-sucedidas
├── tests/
│   ├── conftest.py            # coloca src/ no caminho de importação
│   └── test_*.py              # usam trechos reais da bronze como fixtures
├── docs/img/                  # prints do dashboard para o README
├── pyproject.toml / uv.lock   # dependências (uv)
├── requirements.txt           # exportado do uv.lock (referência; o Cloud usa src/app/requirements.txt)
├── .streamlit/                # config.toml (tema) e secrets.toml.example; o secrets.toml real nunca vai pro Git
├── .env.example               # só placeholders
├── .dockerignore              # mantém .env e .venv fora do build do executor
└── .gitignore
```

Regra de fronteira entre pastas:

| Pasta | Pode | Não pode |
|---|---|---|
| `src/ingestao/` | Chamar APIs, tratar erros de rede, gravar na bronze | Transformar, filtrar ou renomear o conteúdo da resposta |
| `src/transformacao/` | Ler bronze, escrever silver, executar SQL da gold | Chamar APIs |
| `sql/gold/` | Regras de negócio (ranking, sinais macro) | Ler a bronze diretamente |
| `src/app/` | Ler a gold | Escrever no banco; ler bronze ou silver |

---

## 3. Convenções de nomes

Idioma: **português, sem acentos e sem cedilha** em identificadores (tabelas, colunas, funções, variáveis, arquivos). Comentários, docstrings, logs e mensagens podem ter acento.

| Item | Padrão | Exemplo |
|---|---|---|
| Schemas | nome da camada | `bronze`, `silver`, `gold` |
| Tabelas da bronze | conteúdo bruto | `bronze.api_respostas`, `bronze.execucoes` |
| Dimensões | `dim_<entidade>` no singular | `silver.dim_municipio` |
| Fatos | `fato_<assunto>` | `silver.fato_indicador_municipal` |
| Views | `vw_<assunto>` | `silver.vw_ultimo_periodo` |
| Referências fixas (seed) | `ref_<assunto>` | `silver.ref_capitais` |
| Tabelas da gold | nome de negócio | `gold.ranking_expansao` |
| Colunas | `snake_case` | `nome_municipio` |
| Códigos | `cod_` | `cod_municipio` (7 dígitos), `cod_uf` (2 dígitos) |
| Siglas e nomes | `sigla_`, `nome_` | `sigla_uf`, `nome_regiao` |
| Booleanos | `is_` | `is_capital` |
| Datas / timestamps | `data`, `mes`, `ano` / sufixo `_em` | `ingerido_em`, `calculado_em` |
| Percentual | sufixo `_pct` (número em pontos percentuais: 1,5 = 1,5%) | `ipca_12m_pct` |
| Variação em pontos percentuais | sufixo `_pp` | `var_selic_12m_pp` |
| Taxa anual | sufixo `_aa_pct` | `tx_cresc_pop_censo_aa_pct` |
| Valores monetários | sufixo com a unidade | `pib_mil_reais`, `pib_per_capita_reais` |
| Notas do ranking | `nota_` | `nota_renda`, `nota_final` |
| Códigos de indicador | MAIÚSCULAS | `POP_EST`, `SELIC_META` |
| Arquivos Python | `snake_case.py` | `cliente_http.py` |
| Arquivos SQL | `NN_descricao.sql` (ordem de execução) | `02_ranking_expansao.sql` |
| Funções | verbo no infinitivo + objeto | `buscar_agregado()`, `achatar_agregado()`, `salvar_resposta()` |
| Constantes | `MAIUSCULAS_COM_UNDERSCORE` | `TABELA_POPULACAO = 6579` |
| Branches | `tipo/descricao-curta` | `feat/ingestao-bcb` |
| Prompts | `NN-etapa-assunto.md` | `03-bronze-cliente-http.md` |

Estilo de código:

- Python 3.12, PEP 8, type hints em funções públicas, docstring curta explicando o que a função faz.
- `logging` em vez de `print` (exceto no Streamlit).
- Funções de parsing **puras** (recebem JSON, devolvem DataFrame), separadas das funções que fazem I/O — assim são testáveis sem rede e sem banco.
- SQL: palavras-chave em minúsculas, uma coluna por linha em `select` longos, CTEs com nomes que dizem o que fazem.

---

## 4. O que a IA SEMPRE deve fazer

1. **Ler `prd.md`, `spec.md` e este arquivo** antes de qualquer tarefa.
2. **Apresentar um plano curto antes de mudanças não triviais**: arquivos que vai criar ou alterar, o que muda no banco, riscos. Esperar o OK.
3. **Respeitar as camadas**: ingestão só busca e grava; transformação na silver; regra de negócio na gold.
4. **Manter a linhagem**: toda linha da silver carrega `bronze_id`.
5. **Escrever código idempotente**: rodar duas vezes não duplica nada (chaves primárias + `on conflict`).
6. **Dividir as chamadas ao IBGE em lotes** (1 tabela × 1 período × 1 UF) e **quebrar as séries do BCB em janelas de até 5 anos**.
7. **Descobrir períodos pela API** (`/periodos`), nunca por ano fixo no código.
8. **Tratar erros de rede** com `try/except`, repetição com espera e log com URL, lote e tentativa.
9. **Usar transações** nas cargas da silver e da gold (tudo ou nada por etapa).
10. **Ler segredos só de variáveis de ambiente** (`os.getenv` / `.env`).
11. **Escrever ou atualizar testes** (`pytest`) para parsers e regras, usando fixtures em `tests/fixtures/`.
12. **Rodar os testes e as validações de qualidade** (spec §8) antes de dizer que terminou, e mostrar o resultado.
13. **Atualizar a documentação no mesmo commit** quando mudar comportamento: modelo ou regra → `spec.md`; critério ou peso → `prd.md` + `sql/seeds/`; como rodar → `README.md`.
14. **Sugerir a mensagem de commit** no padrão da §7.
15. **Ao final de cada tarefa relevante, gerar o rascunho do registro em `prompts/`** (§8), deixando a parte "o que eu ajustei" para o humano preencher.
16. **Dizer quando não tem certeza** de um código de tabela, variável, série ou formato de resposta, e propor como verificar (`/metadados`, `/periodos`, chamada de teste).
17. Responder e comentar em **português**.

---

## 5. O que a IA NUNCA deve fazer

1. **Nunca executar `UPDATE`, `DELETE`, `TRUNCATE` ou `DROP` na bronze.** Ela é append-only (e os triggers do banco vão barrar).
2. **Nunca transformar, filtrar ou "limpar" a resposta antes de gravar na bronze.**
3. **Nunca colocar credenciais** (senha, connection string, token) em código, SQL, testes, notebooks, prompts, logs, mensagens de commit ou no `.env.example`.
4. **Nunca alterar o modelo de dados** (tabela, coluna, tipo, chave) **sem atualizar o `spec.md`** no mesmo commit.
5. **Nunca alterar critérios, pesos ou filtros do ranking sem atualizar o `prd.md` e o seed** correspondente no mesmo commit. Pesos nunca ficam fixos no SQL nem no Python.
6. **Nunca pedir ao IBGE todos os municípios, vários anos e várias variáveis numa chamada só.**
7. **Nunca inventar códigos** de tabela, variável, classificação ou série. Usar a tabela da spec §4.1; um código novo precisa ser conferido em `/metadados` e registrado no spec antes de ser usado.
8. **Nunca criar tabela na gold sem uma pergunta do PRD** que ela responda.
9. **Nunca rodar comando destrutivo no banco** (`DROP SCHEMA`, `DROP TABLE`, `TRUNCATE` em qualquer camada) sem pedido explícito do humano na conversa. As únicas exceções são os fluxos já implementados no pipeline: o recálculo da gold a cada execução e o `--reprocessar` da silver.
10. **Nunca desativar, apagar ou afrouxar testes e validações** para o pipeline "passar".
11. **Nunca adicionar dependência** sem incluir no `requirements.txt` e justificar.
12. **Nunca conectar o Streamlit com o usuário administrador**; usar só o papel de leitura.
13. **Nunca alterar arquivos fora do escopo da tarefa** (refatorações "de brinde", reformatação geral).
14. **Nunca commitar** `.env`, `.streamlit/secrets.toml`, dumps do banco ou dados baixados.
15. **Nunca afirmar que algo funciona sem ter rodado.** Se não deu para testar, dizer isso.
16. **Nunca publicar a porta do executor do pipeline nem habilitar o Execute Command no n8n.** O n8n chama o executor só pela rede interna do compose (spec §10.1).

---

## 6. Fluxo de trabalho de uma tarefa

```
1. Ler prd.md, spec.md, agents.md
2. Entender a tarefa e apontar dúvidas ou conflitos com os documentos
3. Propor um plano curto  →  esperar OK
4. Implementar em passos pequenos
5. Rodar testes (pytest) e, se aplicável, as validações de qualidade
6. Atualizar documentação afetada
7. Sugerir mensagem de commit
8. Gerar rascunho do registro em prompts/
```

### Definição de pronto

Uma tarefa só está pronta quando:

- [ ] o código roda localmente sem erro;
- [ ] os testes passam;
- [ ] nenhuma credencial aparece em arquivos versionados;
- [ ] `spec.md`, `prd.md` e `README.md` refletem a mudança (se aplicável);
- [ ] a mudança está num commit próprio, com mensagem no padrão;
- [ ] o prompt relevante foi registrado em `prompts/`.

---

## 7. Padrão de commits

[Conventional Commits](https://www.conventionalcommits.org/pt-br/), em português:

```
<tipo>(<escopo>): <descrição no imperativo, minúscula, até 72 caracteres>

[corpo opcional: por que a mudança foi feita]
```

| Tipo | Quando usar |
|---|---|
| `feat` | Nova funcionalidade |
| `fix` | Correção de erro |
| `docs` | Só documentação (prd, spec, agents, README, prompts) |
| `refactor` | Mudança de código sem mudar comportamento |
| `test` | Testes |
| `chore` | Configuração, dependências, `.gitignore` |
| `ci` | GitHub Actions e n8n |

Escopos: `prd`, `spec`, `agents`, `ingestao`, `bronze`, `silver`, `gold`, `sql`, `app`, `n8n`, `ci`, `prompts`, `readme`.

Exemplos:

```
docs(prd): define critérios e pesos do ranking de academias
feat(ingestao): divide chamadas do ibge em lotes por uf e período
fix(silver): converte "..." e "-" para nulo no achatamento do ibge
feat(gold): cria ranking_expansao com recortes uf e brasil
ci(n8n): adiciona workflow semanal com checagem de novidades
docs(prompts): registra prompt da camada bronze
```

Regras: um commit por mudança lógica; commits frequentes; nada de `"projeto final"` ou `"ajustes"`.

---

## 8. Registro de prompts (`prompts/`)

Um arquivo por prompt relevante, numerado na ordem em que foi usado. Modelo:

```markdown
# NN — <Etapa>: <assunto>

- **Data:** dd/mm/aaaa
- **Ferramenta / modelo:**
- **Etapa do projeto:** (1 Planejamento, 2 Exploração, 3 Bronze, 4 Silver, 5 Gold, 6 n8n, 7 Streamlit, 8 README)

## Prompt
(texto exato enviado)

## O que a IA entregou
(resumo do resultado e arquivos gerados)

## O que eu ajustei e por quê
(correções, partes descartadas, decisões tomadas por mim)

## Aprendizado
(o que eu faria diferente no próximo prompt)
```

---

## 9. Comandos úteis

```bash
uv run src/db.py --criar-estrutura              # cria schemas, tabelas e seeds (idempotente)
uv run src/pipeline.py --modo completo          # primeira carga: bronze + silver + gold
uv run src/pipeline.py                          # dia a dia: bronze incremental + silver + gold
uv run src/pipeline.py --camadas silver,gold    # recalcula a partir da bronze existente
uv run src/pipeline.py --camadas gold           # só a gold, a partir da silver existente
uv run streamlit run src/app/streamlit_app.py   # dashboard local
uv run pytest                                   # testes
uv add <pacote>                                 # nova dependência (atualiza pyproject e uv.lock)
uv export --format requirements-txt --no-hashes -o requirements.txt
docker compose -f n8n/docker-compose.yml up -d --build   # sobe n8n + executor (http://localhost:5678)
docker compose -f n8n/docker-compose.yml logs -f pipeline  # acompanha o pipeline disparado pelo n8n
```
