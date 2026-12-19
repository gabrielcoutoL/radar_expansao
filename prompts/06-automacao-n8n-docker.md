# 06 — Automação: agendamento com n8n em Docker

- **Data:** 18/12/2026
- **Ferramenta / modelo:** Claude Opus 5.5
- **Etapa do projeto:** 6 — n8n

## Prompt

```
Contexto
Leia spec.md (§5.4 e §10) e agents.md. Bronze, silver e gold rodam com `uv run src/pipeline.py`,
e o modo incremental já busca só os lotes que faltam na silver.

Tarefa
Implemente o agendamento semanal no n8n. O n8n deve rodar
via Docker Compose na minha máquina e acionar o pipeline ali mesmo.

Requisitos
- Subir tudo com um único docker compose.
- Usar o mesmo src/pipeline.py da execução manual (nada de reimplementar a ingestão no n8n).
- Não expor segredos nem portas além do editor do n8n.
- A execução no n8n precisa terminar em erro quando o pipeline falhar.
- Ligar cada execução do n8n à linha correspondente em bronze.execucoes.

Critério de aceite
Testar o caminho de sucesso e o de falha antes de entregar.

Entrega
docker-compose, workflow exportado (.json), spec.md e agents.md atualizados e o passo a passo
para importar, testar e ativar.
```

## O que a IA entregou

- **Pesquisa antes de codar.** A imagem oficial do n8n (2.x em diante) não tem gerenciador de pacotes, e o nó Execute Command vem desabilitado e roda dentro do container. Por isso, em vez de colocar Python dentro do n8n, o compose sobe dois serviços:
  - `n8n`: imagem oficial, sem alteração;
  - `pipeline`: Python 3.12 + `uv`, com um endpoint HTTP interno (`n8n/executor/servidor.py`, só biblioteca padrão).
- **Código montado, não copiado.** O projeto é montado em modo somente leitura, com o ambiente virtual fora da pasta, para não mexer no `.venv` do Windows.
- **Proteções:**
  - o executor não publica porta;
  - valida cada campo do pedido e monta o comando sem shell;
  - aceita um pipeline por vez.
- **Workflow `n8n/radar_expansao.json`:** Schedule Trigger (segunda, 9h) + gatilho manual → HTTP Request → IF → sucesso ou Stop and Error.
- **Testes do executor contra um Postgres local:**
  - caminho de sucesso;
  - caminho de falha (pesos quebrados de propósito, com a Q5 aparecendo no resumo);
  - pedidos inválidos (inclusive tentativa de injeção no `origem_id`);
  - registro do `origem_id` em `bronze.execucoes`.
- **Não testado aqui:** o n8n em si e o build da imagem. Ficam para o teste no Docker Desktop.

## O que eu ajustei e por quê

- Pedi Docker Compose em vez de instalar o n8n por npm.

## Aprendizado

- A versão atual de uma ferramenta muda o desenho: a imagem *hardened* do n8n tornou inviável o caminho "instalar Python no container", e um executor separado ficou mais simples e mais seguro.
