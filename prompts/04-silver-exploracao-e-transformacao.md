# 04 — Silver: exploração da bronze e transformação

- **Data:** 18/12/2026
- **Ferramenta / modelo:** Claude Opus 5.5
- **Etapa do projeto:** 4 — Silver

## Prompt

> Prompt consolidado a partir da conversa, feita em duas rodadas: exploração da bronze e implementação da silver.

```
Rodada 1 — exploração
Exportei a bronze em CSV: Localidades (3 linhas), BCB (4 linhas) e ~20 linhas de Agregados.
Explore a estrutura dos payloads e diga se essa amostra é segura para definir as regras da silver.

Rodada 2 — implementação
Gere a etapa da silver (DDL, seeds, transformação e validações) seguindo spec §6.2 e §7.1,
com o que descobrimos na exploração. A silver precisa rodar sozinha, sem rodar a bronze antes.
Atualize as pastas src e sql e o que mais for necessário.
```

## O que a IA entregou

**Rodada 1 — exploração**
- Análise dos CSVs com pandas. A amostra dos Agregados foi considerada **insegura**: as 20 linhas eram todas da tabela 6579, ano 2024, e não cobriam Censo, PIB, IPCA nem o total Brasil.
- Em vez de exportar mais linhas, a IA propôs consultas SQL sobre a bronze inteira (`jsonb_array_elements` + `jsonb_each_text`), testadas antes num Postgres local:
  - valores não numéricos por tabela;
  - cobertura de municípios por tabela, variável e período;
  - seleção de uma resposta de cada formato que faltava.
- Achados, confirmados nos dados reais:
  - **Boa Esperança do Norte (MT)**: criado depois do Censo, sem `microrregiao`, sem Censo e sem PIB, e com `"..."` na população de 2024. Explica 5.571 × 5.570 municípios.
  - IPCA acumulado 12 meses com `"..."` de jan a nov/2020, porque a tabela começa em 2020.
  - Códigos de localidade como texto nos Agregados × inteiro nas Localidades.
  - 232 nomes de município repetidos entre UFs.
  - Unidade vazia na variável 2265.
  - Soma da população dos municípios = total Brasil, exatamente, em 2024, 2025 e 2026.

**Rodada 2 — implementação**
- `sql/ddl/02_silver.sql`: dimensões, fatos, `ref_capitais` e `vw_ultimo_periodo`.
- Seeds:
  - calendário;
  - `dim_indicador`, com o novo `POP_EST_BR`;
  - 27 capitais, com os códigos conferidos na própria bronze pelo par nome + UF.
- `src/transformacao/`: `parsers.py` (funções puras), `silver.py` (upsert condicionado ao `bronze_id`) e `qualidade.py` (Q1–Q3, Q8).
- `src/incremental.py` e modo incremental no `pipeline.py`. `--camadas silver` roda a silver sozinha.
- `tests/test_parsers.py`: 16 testes com trechos reais da bronze.
- Testes de integração num Postgres local:
  - silver sobre a amostra real: idempotente, 27 capitais, rastreabilidade até a URL;
  - fluxo completo com APIs simuladas: o incremental buscou só 5 lotes quando não havia novidade e só os 3 lotes de um ano novo quando ele apareceu.
- `spec.md` (v0.2) e `agents.md` atualizados.

## O que eu ajustei e por quê

- Rodei as consultas de exploração no Supabase e confirmei os achados (Boa Esperança do Norte e soma igual ao total Brasil).

## Aprendizado

- Uma amostra das primeiras linhas não serve para descobrir valores ausentes: eles aparecem em municípios e anos específicos. Consultar a bronze inteira em SQL foi mais rápido e mais seguro que exportar mais CSV.
