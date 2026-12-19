# 07 — Dashboard no Streamlit e deploy no Streamlit Cloud

- **Data:** 19/12/2026
- **Ferramenta / modelo:** Claude Opus 5.5
- **Etapa do projeto:** 7 — Streamlit

## Prompt

```
Contexto
Leia prd.md (perguntas P1–P9 e RF06), spec.md (§6.3 e §11) e agents.md. A gold está pronta e é
atualizada toda semana pelo n8n: gold.ranking_expansao, gold.indicadores_municipio,
gold.contexto_macro, gold.ranking_criterios e gold.parametros.

Tarefa
Construa o dashboard em Streamlit (src/app/streamlit_app.py) para o diretor de expansão da rede
de academias e prepare o deploy gratuito no Streamlit Community Cloud.

Requisitos
- Ranking de municípios com filtros por estado e região, mostrando o porquê de cada posição.
- Ficha de cada município: população, PIB e PIB per capita, comparados com o estado.
- Contexto macro: Selic, dólar e IPCA ao longo do tempo, com o termômetro da gold.
- Página que explique em linguagem simples como o ranking é calculado, lendo pesos e filtros
  das tabelas (nada fixo no código).
- Ler só a gold, com o usuário leitor_dashboard; nenhuma senha no repositório.
- Números no padrão brasileiro, tema claro e escuro, gráficos com legenda e tooltip.

Critério de aceite
O diretor entende quais cidades priorizar e por quê em até 30 segundos na página inicial.
Todas as páginas testadas contra um banco local antes da entrega, inclusive casos de borda
(estado com um só elegível, capital, município sem PIB).

Entrega
Código em src/app/, .streamlit/config.toml, modelo de secrets, spec.md e agents.md atualizados
e o passo a passo do deploy.
```

## O que a IA entregou

- **Quatro páginas**, cada uma ligada às perguntas do PRD:
  - *Ranking* (P1, P2, P5): frase-resposta no topo, barras empilhadas com a contribuição de cada critério, tabela e download da lista curta em CSV;
  - *Município* (P3, P4): cartões de indicadores, posição na UF e no Brasil ou o motivo de estar fora do ranking;
  - *Cenário macro* (P6–P9): leitura geral, três cartões e um gráfico por indicador;
  - *Metodologia* (RF06): critérios, pesos e filtros lidos da gold, exemplo de cálculo e limitações.
- **Conexão segura e simples:** `st.connection` lendo `[connections.radar]` dos secrets; no ambiente local, cai para o `DATABASE_URL_LEITURA` do `.env`. Sem configuração, o app mostra uma mensagem clara em vez de um erro.
- **Deploy enxuto:** `src/app/requirements.txt` só com as bibliotecas do app, que o Cloud usa no lugar do `uv.lock` da raiz.
- **Visual consistente:** uma cor fixa por critério em todos os gráficos, nada de dois eixos Y, cores de alerta reservadas ao termômetro e sempre com ícone e texto.
- **Testes:**
  - as quatro páginas e os filtros com o `AppTest` do Streamlit, conectado com um papel só de leitura num Postgres local com gold sintética;
  - casos de borda da ficha (fora da faixa, capital, sem PIB) e da conexão (só secrets, nada configurado);
  - prints nos temas claro e escuro para conferir legenda, rótulos e cores.

## O que eu ajustei e por quê

- _(preencher: o que mudei depois de abrir o app com os dados reais)_
- _(preencher: link público do Streamlit Cloud e prints em docs/img/)_

## Aprendizado

- O primeiro print no tema escuro mostrou rótulos invisíveis: definir uma cor de destaque no `config.toml` forçava o tema claro, enquanto o gráfico já desenhava no escuro. Olhar o resultado renderizado pegou o que o teste automático não pegaria.