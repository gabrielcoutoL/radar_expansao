# Radar de Expansão · Rede de Academias

Ranking semanal dos municípios com maior potencial para uma rede de academias abrir novas unidades, feito com dados públicos do IBGE e do Banco Central.

**[Abrir o dashboard](https://radarexpansao-projeto.streamlit.app/)** · [Apresentação](docs/apresentacao-radar-expansao.pptx) · [PRD](prd.md) · [Spec](spec.md) · [Regras para a IA](agents.md) · [Prompts](prompts/)

---

## O problema

Uma rede de academias de grande porte quer crescer pelo interior, longe das capitais já ocupadas pelas redes consolidadas. Hoje a escolha de cidades é feita no feeling: não existe um critério padrão para comparar os ~5.570 municípios do país nem para justificar a escolha ao comitê.

O Radar responde a uma pergunta: **quais são os 10 municípios de cada estado com maior potencial para uma nova academia?** Ele também mostra se o momento econômico favorece expandir agora ou esperar.

## Entregáveis

| Entregável | Onde está |
|---|---|
| Código e documentação | `src/` e `sql/` (pipeline), [`prd.md`](prd.md), [`spec.md`](spec.md), [`agents.md`](agents.md), [`prompts/`](prompts/) com 7 prompts |
| Banco com as três camadas | Supabase, schemas `bronze`, `silver` e `gold` (print em [`docs/img/supabase.png`](docs/img/supabase.png)) |
| Workflow n8n | [`n8n/radar_expansao.json`](n8n/radar_expansao.json) e o print da execução em [`n8n/prints/`](n8n/prints/) |
| Dashboard publicado | [link público no Streamlit Cloud](https://radarexpansao-projeto.streamlit.app/) |
| Apresentação executiva | [`docs/apresentacao-radar-expansao.pptx`](docs/apresentacao-radar-expansao.pptx) (6 slides) |

## Arquitetura

```mermaid
flowchart LR
    IBGE["API IBGE<br/>Localidades e Agregados"] --> P
    BCB["API Banco Central<br/>SGS"] --> P
    N8N["n8n (Docker)<br/>segunda, 9h"] -->|HTTP interno| P["src/pipeline.py"]
    subgraph SB["Supabase (PostgreSQL)"]
        B["bronze<br/>JSON original"] --> S["silver<br/>modelo estrela"] --> G["gold<br/>ranking e macro"]
    end
    P --> B
    G -->|usuário só de leitura| APP["Streamlit Cloud"]
```

Custo zero: tudo roda em planos gratuitos (Supabase, Streamlit Community Cloud, GitHub) e no Docker local.

## Etapas

**1. Planejamento.** O [PRD](prd.md) define o cliente, nove perguntas de negócio (P1 a P9), critérios e pesos. A [spec](spec.md) define o como. O [agents.md](agents.md) traz as regras para qualquer IA que trabalhe no repositório. *Decisão:* toda tabela da gold precisa responder a uma pergunta do PRD.

**2. Exploração das APIs.** Nenhuma das duas pede autenticação. As tabelas do IBGE são consultadas por estado (`N6[N3[uf]]`), e as séries diárias do BCB em janelas de 5 anos (o limite da API é 10). A exploração revelou casos que viraram regras da silver ([spec §4.4](spec.md)): o `"..."` como dado ausente, um município criado depois do Censo 2022 (Boa Esperança do Norte, MT) e códigos que vêm como texto numa API e como número na outra.

**3. Bronze.** Guarda o JSON original de cada chamada, com URL, status e hash. *Decisões:*
- só aceita inserção: triggers no banco bloqueiam `UPDATE`, `DELETE` e `TRUNCATE`;
- a mesma resposta não é gravada duas vezes (URL + hash);
- o modo incremental busca só os lotes (ano × UF) que ainda faltam.

A primeira carga completa trouxe 287 lotes em cerca de 11 minutos.

**4. Silver.** Modelo estrela com dimensões de município, UF, região, indicador e calendário, e dois fatos em formato longo (municipal e macro). Pode rodar sozinha, sem chamar as APIs, e cada linha aponta para o registro da bronze de onde veio. Validações bloqueiam a carga se a soma da população dos municípios não bater com o total do Brasil publicado pelo IBGE (deu diferença zero), se a cobertura ficar abaixo de 99% ou se houver duplicados. Resultado: 5.571 municípios e 61.273 fatos municipais.

**5. Gold.** O ranking é calculado em SQL com funções de janela, numa única transação, e validado antes do commit (pesos somando 100%, notas entre 0 e 100, ranking não vazio, sem posição repetida). Uma gold inválida nunca chega ao dashboard. *Decisões:*
- nota por **percentil dentro do estado**, que resiste a valores extremos de PIB per capita;
- desempate pela nota exibida e, depois, pela população.

Um recálculo independente em pandas conferiu o resultado e achou um bug de desempate por resíduo de ponto flutuante, já corrigido.

**6. Automação (n8n).** Um `docker compose` sobe a imagem oficial do n8n e um executor Python que expõe o pipeline por HTTP só na rede interna. *Decisão:* o executor separado deixa o n8n intacto, com o Execute Command desligado. O workflow roda toda segunda às 9h, marca erro quando o pipeline falha e grava o id da execução em `bronze.execucoes`.

**7. Dashboard.** O app em Streamlit tem quatro páginas:
- **Ranking:** filtros de estado e região, contribuição de cada critério e download da lista em CSV;
- **Município:** a ficha da cidade;
- **Cenário macro:** Selic, dólar e IPCA;
- **Metodologia:** pesos e filtros lidos do banco.

O app lê só a gold, com um usuário de banco somente leitura, e guarda as consultas em cache por 1 hora.

**8. Documentação.** Este README, a apresentação e o registro dos prompts.

## Como o ranking funciona

Entram municípios de **50 mil a 500 mil habitantes**, sem capitais e com os quatro indicadores. Cada critério vira uma nota de 0 a 100 pela posição do município dentro do estado:

| Critério | Indicador (IBGE) | Peso |
|---|---|---|
| Poder de compra | PIB per capita | 35% |
| Tamanho de mercado | População estimada | 25% |
| Crescimento | Crescimento anual da população entre os Censos 2010 e 2022 | 25% |
| Dinamismo | Crescimento anual do PIB em 5 anos | 15% |

**Resultado (nov/2026):** 634 municípios elegíveis. Em MG, o topo é Pouso Alegre, Betim e Uberaba. O termômetro está em **cautela**, então a recomendação é priorizar só as cidades de nota mais alta.

Selic, dólar e IPCA não entram na nota: eles formam um termômetro que indica **quando** expandir. Filtros e pesos ficam em tabelas (`gold.parametros` e `gold.ranking_criterios`), então mudá-los não exige mexer no código.

## Como rodar

Pré-requisitos: Python 3.12 com [uv](https://docs.astral.sh/uv/), um projeto gratuito no [Supabase](https://supabase.com) e o Docker Desktop (só para o n8n).

```bash
git clone https://github.com/PREENCHER_USUARIO/radar-expansao.git
cd radar-expansao
uv sync
copy .env.example .env        # no Linux ou Mac: cp .env.example .env
```

No `.env`, preencha o `DATABASE_URL` com a connection string do **Session pooler**: no Supabase, clique em *Connect* e escolha *Session pooler*. A conexão direta só funciona por IPv6.

```bash
uv run src/db.py --criar-estrutura          # cria schemas, tabelas, triggers e seeds
uv run src/pipeline.py --modo completo      # primeira carga: bronze + silver + gold (~11 min)
uv run src/pipeline.py                      # depois: só o que é novo
uv run pytest                               # testes
```

**Dashboard local.** Crie o usuário de leitura no SQL Editor do Supabase e rode de novo a criação da estrutura, que aplica as permissões:

```sql
create role leitor_dashboard with login password 'SUA_SENHA';
```

```bash
uv run src/db.py --criar-estrutura
uv run streamlit run src/app/streamlit_app.py   # abre em http://localhost:8501
```

O dashboard usa o `DATABASE_URL_LEITURA` do `.env`, com o usuário `leitor_dashboard.<project-ref>`.

**n8n.**

```bash
docker compose -f n8n/docker-compose.yml up -d --build
```

Abra `http://localhost:5678`, crie o usuário local, importe `n8n/radar_expansao.json` (*Import from File*) e clique em *Execute workflow*.

Também funciona com um PostgreSQL 14+ local no lugar do Supabase. Nesse caso, para o n8n, use `host.docker.internal` no lugar de `localhost` no `.env`.

## Como a IA foi usada

- **Ferramenta:** Claude Code, em todas as etapas. Cada prompt relevante está em [`prompts/`](prompts/), com o que a IA entregou, o que eu ajustei e o que aprendi.
- **Documentos antes do código:** a IA trabalhou a partir do PRD, da spec e do `agents.md`, que dizem o que pode e o que não pode ser feito (por exemplo: nunca apagar a bronze, nunca colocar credenciais no código).
- **Eu no controle:** escrevi a primeira versão da extração, e a IA revisou. Explorei a bronze com SQL antes da silver, e os achados viraram regras. Rodei e conferi cada camada no meu Supabase.
- **Validação, não confiança cega:** o recálculo em pandas pegou o bug de desempate, e os prints do dashboard pegaram rótulos invisíveis no tema escuro. Também troquei a ideia inicial (GitHub Actions) pelo n8n rodando na minha máquina.

## Estrutura

```
├── prd.md · spec.md · agents.md · prompts/
├── sql/          ddl (schemas, tabelas, triggers, permissões), seeds e scripts da gold
├── src/
│   ├── pipeline.py       ponto de entrada: bronze → silver → gold
│   ├── ingestao/         chamadas às APIs e gravação na bronze
│   ├── transformacao/    silver (pandas), gold (SQL) e validações
│   └── app/              dashboard Streamlit
├── n8n/          docker-compose, executor e workflow exportado
├── tests/
└── docs/         apresentação e prints
```

## Próximos passos

1. Contar academias por município a partir do cadastro de CNPJs da Receita Federal (CNAE 9313-1/00), automatizando parte da pesquisa de concorrência.
2. Usar a renda domiciliar do Censo 2022 junto com o PIB per capita.
3. Permitir simular pesos no dashboard e mostrar os municípios num mapa.
