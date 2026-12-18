# 05 — Gold: ranking de expansão e contexto macro

- **Data:** 18/12/2026
- **Ferramenta / modelo:** Claude Opus 5.5
- **Etapa do projeto:** 5 — Gold

## Prompt

```
Contexto
Leia prd.md (§5 e §6), spec.md (§6.3, §7.2 e §8) e agents.md. A silver já está carregada no
Supabase com os dados reais (5.571 municípios, 61.273 fatos municipais) e passou nas validações.

Tarefa
Implemente a camada gold:
1. DDL das tabelas gold.indicadores_municipio, gold.ranking_expansao, gold.contexto_macro,
   gold.ranking_criterios e gold.parametros.
2. Seeds de parâmetros e de critérios/pesos, espelhando o PRD §6.
3. Scripts SQL em sql/gold/, executados em ordem numa única transação.
4. Validações Q5–Q7 e a camada "gold" no pipeline, rodando sozinha com --camadas gold.

Requisitos
- Filtros, pesos e limiares lidos do banco, nunca fixos no SQL.
- Cada tabela da gold ligada a uma pergunta do PRD.
- Se a validação falhar, nada é gravado e a gold anterior continua no ar.
- Não recalcular a gold se a bronze ou a silver da mesma execução falharem.

Critério de aceite
Conferir o ranking e o contexto macro contra um cálculo independente antes de entregar,
incluindo os casos de borda: capital dentro da faixa, UF com um único elegível, UF sem
elegíveis e município sem PIB.

Entrega
Arquivos novos e alterados, spec.md e agents.md atualizados e um resumo do que foi testado.
```

## O que a IA entregou

- `sql/ddl/03_gold.sql` e `04_permissoes.sql`. O segundo só aplica os `grant` se o papel `leitor_dashboard` existir.
- Seeds `04_parametros.sql` e `05_ranking_criterios.sql`.
- `sql/gold/01_indicadores_municipio.sql`, `02_ranking_expansao.sql` e `03_contexto_macro.sql`.
- `src/transformacao/gold.py`: executa os scripts numa transação e valida antes do commit.
- `qualidade.py` com Q5–Q7. No `pipeline.py`, `gold` passa a fazer parte das camadas padrão.
- Teste numa silver sintética com casos de borda, conferido contra um recálculo independente em pandas: PIB per capita, CAGR, notas, posições e sinais macro iguais.
- **Bug encontrado nessa conferência:** `percent_rank()` devolve ponto flutuante, e duas notas iguais diferiam na 14ª casa decimal, furando o desempate por população em 2 pares de municípios. Correção: ordenar pela nota já arredondada (spec D12).
- Teste de rollback: com pesos somando 1,05, a Q5 barrou e a gold anterior ficou intacta.

## O que eu ajustei e por quê

- Foi necessário apenas realizar consultas no painel do Supabase para conferir se a resposta da IA estava certa.

## Aprendizado

- Conferir o SQL contra um cálculo independente achou um erro de desempate que nenhuma validação de faixa pegaria.