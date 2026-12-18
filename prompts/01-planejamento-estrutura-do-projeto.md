# 01 — Planejamento: estrutura do projeto (PRD, spec e agents)

- **Data:** 16/12/2026
- **Ferramenta / modelo:** Claude Opus 5.5
- **Etapa do projeto:** 1 — Planejamento

## Prompt

> Prompt consolidado a partir da conversa; o enunciado e o rascunho foram anexados.

```
Contexto
Anexei o enunciado do Projeto Integrador 2 (Radar de Expansão: lakehouse bronze/silver/gold
com APIs do IBGE e do Banco Central, automação com n8n e dashboard no Streamlit).
Meu cliente é uma rede de academias de grande porte (modelo semelhante a Smart Fit), em fase
de crescimento. O maior problema é a concorrência de redes já consolidadas nas capitais e
grandes cidades. Depois do ranking, as cidades passam por uma pesquisa manual de concorrência.

Meu rascunho do prd.md:
[rascunho com cliente, problema, pergunta principal (top 10 municípios por estado) e critérios
iniciais: PIB per capita e cidades médias/pequenas]

Tarefa
1. Reescreva o prd.md em Markdown apresentável, mantendo minhas decisões e completando:
   perguntas de negócio, critérios e pesos do ranking com justificativa, escopo (dentro/fora)
   e critérios de sucesso mensuráveis.
2. Crie o spec.md: arquitetura, endpoints e parâmetros de cada API, modelo das tabelas por
   camada, regras bronze→silver e silver→gold, divisão das chamadas do IBGE em lotes,
   carga incremental, automação com n8n, stack e como rodar.
3. Crie o agents.md: estrutura de pastas, convenções de nomes, o que a IA sempre e nunca
   deve fazer, padrão de commits e modelo de registro de prompts.

Requisitos
- Nada genérico: tudo específico para uma rede de academias.
- Confira na API os códigos das tabelas e os períodos disponíveis antes de escrever.
- Os três documentos devem usar os mesmos nomes de tabelas, colunas e códigos.
```

## O que a IA entregou

- `prd.md`, `spec.md` e `agents.md`, com nomes de tabelas, colunas e códigos consistentes entre si.
- Consulta à API do IBGE antes de escrever: a estimativa de população (6579) pula de 2021 para 2024 e o PIB dos Municípios (5938) vai até 2023.
- Decisões propostas no PRD:
  - faixa de 50 a 500 mil habitantes, sem capitais;
  - pesos de 35/25/25/15, com notas por percentil dentro da UF;
  - crescimento populacional calculado pelo Censo (tabela 4709), e não pela série de estimativas, que muda de base em 2022.
- Decisões propostas no spec: n8n disparando o GitHub Actions; bronze append-only protegida por trigger; gold sempre ligada a uma pergunta do PRD.

## O que eu ajustei e por quê

- Ajustes pontuais nos documentos md. Principalmente no prd.md na definição dos critérios para ranqueamento das cidades.

## Aprendizado

- Conferir os períodos disponíveis na API antes de definir critérios evitou um erro de metodologia: o crescimento entre 2021 e 2024 mistura duas bases diferentes de estimativa.
