# PRD — Radar de Expansão · Rede de Academias

| | |
|---|---|
| **Produto** | Radar de Expansão — Bússola Pública |
| **Cliente** | Rede de academias de grande porte em fase de expansão |
| **Versão** | 0.1 — 16/12/2026 |
| **Documentos relacionados** | [spec.md](spec.md) · [agents.md](agents.md) |

---

## 1. Resumo

A rede quer abrir novas unidades fora dos grandes centros, onde a disputa com redes consolidadas é menor. O Radar de Expansão cruza dados oficiais do **IBGE** (população, PIB e crescimento dos municípios) e do **Banco Central** (Selic e câmbio) para entregar, toda semana e sem intervenção manual:

1. um **ranking dos 10 municípios com maior potencial em cada estado**;
2. um **termômetro do momento econômico** (expandir agora ou esperar).

O ranking é a lista curta que o time de expansão leva para a pesquisa de concorrência.

---

## 2. Cliente e vertical

- **Vertical:** academias (fitness).
- **Perfil:** rede de academias de grande porte, com modelo de alto volume de alunos e mensalidade acessível — o mesmo modelo de redes como Smart Fit e Contorno do Corpo.
- **Momento:** fase de crescimento, com meta de levar a marca a novos municípios.
- **Usuário principal:** Diretor(a) de Expansão — decide onde priorizar e precisa justificar a escolha para o comitê.
- **Usuários secundários:** comitê de expansão e área financeira, que avaliam o momento de investir.

---

## 3. Problema

**Como é hoje.** A escolha de novas praças é feita no feeling: *"a cidade parece estar crescendo"*, *"um conhecido disse que lá tem movimento"*, *"o concorrente abriu, então deve ser bom"*. Não existe um critério padrão, então não dá para comparar cidades de estados diferentes nem explicar por que uma foi escolhida e outra não.

**A dor principal é a concorrência.** Capitais e grandes cidades já estão ocupadas por redes consolidadas. Entrar nelas significa disputar ponto comercial, alunos e preço com quem já tem escala e marca. O caminho de crescimento é a **interiorização**: cidades médias e pequenas com poder de compra, onde a chance de já existir uma rede de grande porte é menor.

**O que falta** é um método objetivo, baseado em dados oficiais, que:

1. encontre essas cidades entre os ~5.570 municípios do país;
2. use a mesma régua para todos os estados;
3. se atualize sozinho quando IBGE e Banco Central publicarem dados novos;
4. mostre de forma transparente por que cada cidade está no topo.

---

## 4. Objetivo e lugar do Radar na decisão

O Radar não substitui a decisão final. Ele reduz milhares de municípios a uma lista curta, com justificativa, que segue para as próximas etapas do processo de expansão:

```mermaid
flowchart LR
    A["Radar de Expansão<br/>(este projeto)"] --> B["Pesquisa manual<br/>de concorrência"]
    B --> C["Análise de ponto<br/>e imóvel"]
    C --> D["Comitê de<br/>expansão"]
    style A fill:#1f6feb,color:#fff
```

---

## 5. Perguntas de negócio

| ID | Pergunta | Onde é respondida |
|---|---|---|
| **P1** ⭐ | **Quais são os 10 municípios de cada estado com maior potencial para uma nova academia?** | `gold.ranking_expansao` (recorte por UF) |
| P2 | Se a rede abrisse 5 unidades no próximo ano, em qualquer lugar do país, quais seriam as melhores candidatas? | `gold.ranking_expansao` (recorte Brasil) |
| P3 | Quais cidades médias (50 a 500 mil hab.) têm PIB per capita acima do PIB per capita do próprio estado? | `gold.indicadores_municipio` |
| P4 | Quais municípios mais cresceram em população entre os Censos de 2010 e 2022? | `gold.indicadores_municipio` |
| P5 | Qual região do país concentra mais municípios no topo do ranking nacional? | `gold.ranking_expansao` (recorte Brasil, agrupado por região) |
| P6 | A Selic subiu ou caiu nos últimos 12 meses? Financiar a abertura de unidades ficou mais caro? | `gold.contexto_macro` |
| P7 | O dólar subiu nos últimos 12 meses? Isso encarece esteiras, bikes e aparelhos de musculação? | `gold.contexto_macro` |
| P8 | A inflação (IPCA) está acelerando ou desacelerando? | `gold.contexto_macro` |
| P9 | O momento econômico favorece expandir agora ou esperar? | `gold.contexto_macro` (termômetro) |

> **Regra:** toda tabela da camada gold precisa estar ligada a pelo menos uma pergunta desta lista.

---

## 6. Critérios do ranking

### 6.1 Quem entra no ranking (filtros de elegibilidade)

| Filtro | Regra | Por quê |
|---|---|---|
| Porte | População estimada entre **50 mil e 500 mil** habitantes | Abaixo de 50 mil, a base de alunos tende a não sustentar uma unidade de grande porte. Acima de 500 mil, a presença de redes consolidadas tende a ser maior. |
| Capitais | **Excluídas** | É onde a concorrência das redes consolidadas está concentrada. |
| Dados completos | Os quatro indicadores do ranking precisam existir | Sem dado, não há nota. |

> Filtros e pesos são **premissas de negócio a validar com o cliente**. Ficam parametrizados no banco (`gold.parametros` e `gold.ranking_criterios`), então ajustá-los não exige mudar código.

### 6.2 Critérios e pesos

| | Critério | Indicador | Fonte | Peso | Por que importa para uma academia |
|---|---|---|---|---|---|
| C1 | **Poder de compra** | PIB per capita (R$) | IBGE — PIB dos Municípios + população | **35%** | Academia de rede vive de mensalidade recorrente. Sem renda local, não há base de alunos que pague todo mês. |
| C2 | **Tamanho de mercado** | População estimada mais recente | IBGE — Estimativas de População | **25%** | Mais habitantes = mais alunos potenciais. A concorrência já foi tratada pelo filtro de porte; dentro da faixa, maior é melhor. |
| C3 | **Crescimento populacional** | Taxa de crescimento anual entre os Censos 2010 e 2022 | IBGE — Censo 2022 | **25%** | Cidade que cresce recebe gente nova e costuma ter oferta de serviços atrasada em relação à demanda. Usa a contagem real dos Censos, e não as estimativas, porque a série de estimativas mudou de base em 2022 (ver §10). |
| C4 | **Dinamismo econômico** | Crescimento anual composto do PIB nos últimos 5 anos | IBGE — PIB dos Municípios | **15%** | Economia local em expansão sustenta a unidade no médio prazo. Peso menor porque o PIB sai com cerca de dois anos de atraso e oscila mais. |

### 6.3 Como a nota é calculada

1. Aplicam-se os filtros de elegibilidade.
2. Em cada critério, o município recebe uma nota de **0 a 100** conforme sua **posição percentual dentro do estado**: 100 = melhor do estado naquele critério; 0 = pior.
3. **Nota final** = 0,35 × C1 + 0,25 × C2 + 0,25 × C3 + 0,15 × C4.
4. Os municípios são ordenados pela nota final; empates são decididos pela maior população.

**Exemplo:** um município com notas C1 = 90, C2 = 60, C3 = 80 e C4 = 50 tem nota final
0,35×90 + 0,25×60 + 0,25×80 + 0,15×50 = 31,5 + 15 + 20 + 7,5 = **74,0**.

**Por que posição percentual, e não o valor bruto?**

- O PIB per capita tem valores extremos (municípios com refinaria, mineração ou grandes usinas). Com o valor bruto, uma cidade dessas achataria a escala das demais; com o percentil, ela é apenas a primeira da fila.
- É fácil de explicar: *"nota 90 em poder de compra = está entre os 10% melhores do estado"*.
- A inflação afeta todos os municípios do mesmo jeito, então ordenar pelo crescimento nominal ou real do PIB dá o mesmo resultado. Não é preciso deflacionar.

**Dois recortes, mesma fórmula:**

| Recorte | Percentis calculados entre… | Responde |
|---|---|---|
| **UF** | os elegíveis do mesmo estado | P1 — top 10 de cada estado |
| **Brasil** | todos os elegíveis do país | P2 e P5 — melhores candidatas nacionais |

### 6.4 Cenário macroeconômico (não entra na nota)

Selic, dólar e IPCA são iguais para todos os municípios, então não ajudam a escolher **onde** abrir. Eles ajudam a decidir **quando**. O dashboard mostra um termômetro com três sinais (favorável, neutro ou desfavorável):

| Sinal | O que observa | Por que importa |
|---|---|---|
| Selic | Variação da meta Selic em 12 meses | Juros altos encarecem o financiamento da obra e dos equipamentos. |
| Câmbio | Variação do dólar em 12 meses | Muitos aparelhos de cardio e musculação são importados ou têm componentes importados. |
| IPCA | Tendência do IPCA acumulado em 12 meses | Inflação alta pressiona custos (energia, aluguel, salários) e o orçamento dos alunos. |

As regras de cada sinal estão no [spec.md](spec.md#72-silver--gold).

---

## 7. Escopo

### Dentro

- Todos os municípios e as 27 UFs.
- Dados públicos do IBGE (Localidades, Estimativas de População, Censo 2022, PIB dos Municípios, IPCA) e do Banco Central (meta Selic e dólar).
- Lakehouse em três camadas (bronze, silver e gold) no Supabase.
- Ranking por UF e nacional, com a nota de cada critério e a nota final.
- Termômetro macroeconômico.
- Dashboard no Streamlit com filtros por região e UF, ficha do município, cenário macro, explicação da metodologia e download da lista curta em CSV.
- Atualização semanal automática com n8n.

### Fora (nesta versão)

- Mapeamento de academias concorrentes: feito manualmente pelo time do cliente a partir da lista curta.
- Escolha de bairro, ponto comercial ou imóvel.
- Viabilidade financeira da unidade (investimento, payback, fluxo de caixa).
- Dados internos do cliente (unidades atuais, alunos, faturamento).
- Modelos preditivos ou machine learning.

---

## 8. Requisitos

### Funcionais

| ID | Requisito |
|---|---|
| RF01 | Ingerir os indicadores obrigatórios das duas APIs e guardar a resposta original na bronze. |
| RF02 | Calcular o ranking nos recortes UF e Brasil, com nota por critério e nota final. |
| RF03 | Exibir o ranking com filtros por região e UF. |
| RF04 | Exibir a ficha de cada município (população, PIB, PIB per capita, crescimento, notas). |
| RF05 | Exibir a evolução mensal de Selic, dólar e IPCA e o termômetro macro. |
| RF06 | Explicar no dashboard como o ranking foi calculado (critérios, pesos, filtros, fontes e data da última atualização). |
| RF07 | Permitir baixar a lista curta de uma UF em CSV para a pesquisa de concorrência. |
| RF08 | Atualizar as três camadas toda semana, buscando só o que é novo, sem intervenção manual. |

### Não funcionais

| ID | Requisito |
|---|---|
| RNF01 | Custo zero: apenas planos gratuitos (Supabase, Streamlit Community Cloud, GitHub). |
| RNF02 | Reprocessável: silver e gold podem ser reconstruídas a partir da bronze sem chamar as APIs. |
| RNF03 | Rastreável: qualquer número da gold leva até o JSON original na bronze. |
| RNF04 | Seguro: nenhuma credencial no repositório; o dashboard usa um usuário só de leitura. |
| RNF05 | Reprodutível: a mesma bronze gera sempre o mesmo ranking. |

---

## 9. Como saber que o projeto deu certo

| Dimensão | Métrica | Meta |
|---|---|---|
| Cobertura | Municípios com população e PIB no último ano disponível | ≥ 99% |
| Cobertura | UFs com ranking publicado | 100% das UFs que têm ao menos um município elegível |
| Qualidade | Soma da população dos municípios × total Brasil publicado pelo IBGE | Diferença zero |
| Qualidade | Registros duplicados na silver | Zero |
| Rastreabilidade | Linhas da silver com referência à bronze | 100% |
| Confiança | Critérios, pesos e fontes visíveis no dashboard | Página de metodologia publicada |
| Valor | Lista curta pronta para a pesquisa de concorrência | Download em CSV por UF |

---

## 10. Premissas, riscos e limitações

| Tema | Descrição | Como lidamos |
|---|---|---|
| PIB per capita ≠ renda das famílias | Municípios com indústria extrativa, royalties ou grandes plantas industriais têm PIB per capita alto sem que a população tenha renda alta. | Notas por percentil reduzem o efeito; a etapa manual filtra casos estranhos. Ver próximos passos. |
| Defasagem do PIB | O PIB dos Municípios sai com cerca de dois anos de atraso, e o ano mais recente do PIB não coincide com o da população. | PIB per capita calculado com a população do ano mais próximo, regra documentada no spec. |
| Estimativas de população | São projeções, não contagens. A série mudou de base com o Censo 2022: estimativas até 2021 não são comparáveis com as de 2024 em diante. | Crescimento do ranking vem dos Censos 2010 e 2022. |
| Ranking relativo | O top 10 de um estado pequeno não é comparável, em valores absolutos, ao de um estado grande. | O recorte Brasil existe para a comparação nacional. |
| Poucos elegíveis | Alguns estados têm menos de 10 municípios elegíveis; o DF não tem nenhum (o único município é a capital). | O top 10 mostra todos os elegíveis existentes; a quantidade aparece no dashboard. |
| Concorrência não medida | O ranking não sabe se já existe academia de rede na cidade. | Pesquisa manual sobre a lista curta (fora do escopo). |

---

## 11. Próximos passos (depois do MVP)

1. **Contar academias por município** a partir do cadastro de CNPJs da Receita Federal (CNAE 9313-1/00 — atividades de condicionamento físico), automatizando parte da pesquisa de concorrência.
2. **Renda domiciliar do Censo 2022** por município, para complementar ou substituir o PIB per capita como medida de poder de compra.
3. **Alerta de PIB concentrado**: sinalizar municípios em que a indústria responde pela maior parte do valor adicionado.
4. **Simulação de pesos no dashboard**, para o diretor testar cenários.
5. **Mapa** dos municípios ranqueados.

---

## 12. Histórico de versões

| Versão | Data | Mudança |
|---|---|---|
| 0.1 | 16/12/2026 | Primeira versão: cliente, problema, perguntas, critérios, escopo e métricas de sucesso. |