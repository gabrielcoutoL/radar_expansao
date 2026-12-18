# 03 — Bronze: gravação no banco e orquestrador

- **Data:** 17/12/2026
- **Ferramenta / modelo:** Claude Opus 5.5
- **Etapa do projeto:** 3 — Bronze (carga)

## Prompt

```
Contexto
Leia spec.md (§5 e §6.1) e agents.md. A extração já devolve um registro por chamada no
formato de bronze.api_respostas.

Tarefa
1. DDL idempotente dos schemas e das tabelas bronze.api_respostas e bronze.execucoes.
2. Gravação na bronze: uma linha por chamada, payload exatamente como veio (jsonb),
   hash MD5 do JSON com chaves ordenadas, unique (url, hash_payload) e ON CONFLICT DO NOTHING
   devolvendo o id existente quando a resposta já estiver gravada.
3. Orquestrador (pipeline.py) que roda Localidades → Agregados → IPCA → BCB e grava cada
   resposta, registrando a execução em bronze.execucoes ao final.

Requisitos
- Bronze append-only, garantida também por trigger no banco.
- Cada lote isolado: uma falha é registrada e não derruba os demais; a execução termina
  com status "falha" e código de saída diferente de zero.
- Falhar cedo se o banco estiver inacessível, antes de chamar as APIs.
- Cada responsabilidade no seu arquivo (agents.md §2). Sem credenciais no código.
- Testar antes de entregar: carga completa, reexecução sem duplicar e falha forçada num lote.
```

## O que a IA entregou

- `sql/ddl/00_schemas.sql` e `sql/ddl/01_bronze.sql`, com triggers que bloqueiam UPDATE, DELETE e TRUNCATE.
- `src/ingestao/bronze.py`, `src/db.py` (engine e `--criar-estrutura`) e `src/pipeline.py`.
- Teste num Postgres local, com as APIs simuladas nos formatos reais:
  - a carga completa gravou todos os lotes;
  - a reexecução gravou 0 respostas novas;
  - a falha forçada num lote do PIB gerou status `falha` e código de saída 1, e os demais lotes foram gravados;
  - os triggers recusaram UPDATE, DELETE e TRUNCATE.
- Achado durante o teste: o SQLAlchemy 2.1 usa o driver `psycopg` (v3) por padrão em URLs `postgresql://`. O driver foi trocado de `psycopg2-binary` para `psycopg[binary]` e deixado explícito na criação do engine.

## O que eu ajustei e por quê

- Ajuste na forma de realizar a conexão no banco, onde a IA sugeriu utilizar a connection string do Supabase via IPV6 e o correto é utilizar via session pooler.

## Aprendizado

- Garantir regras importantes no banco (triggers), e não só por convenção.