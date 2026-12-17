# 02 — Ingestão: extração das APIs do IBGE e do Banco Central

- **Data:** 16/12/2026 e 17/12/2026
- **Ferramenta / modelo:** Claude Opus 5.5 (chat no claude.ai)
- **Etapa do projeto:** 2 — Exploração e 3 — Bronze (extração)

## Prompt

> Prompt consolidado a partir da conversa, feita em três rodadas: resumo das APIs, revisão do meu código e implementação dos recursos restantes.

```
Contexto
Leia prd.md, spec.md (§4 e §5) e agents.md. Vou implementar a etapa de extração.

Rodada 1 — antes de codar
Resuma como chamar as APIs: se existe autenticação ou token, rotas, parâmetros, formato da
resposta, limites e cuidados. Não escreva código: quero implementar eu mesmo para praticar.

Rodada 2 — revisão
Revise meu cliente HTTP e a extração de Localidades [código anexado]. Responda também:
- É melhor uma função genérica com o recurso como parâmetro ou uma função por fonte?
- O que significa timeout=(5, 30)?
- Qual a diferença entre ler a config numa função e usar um dict constante?
- Por que "dict | None = None" e não só "dict | None"?
Depois, corrija os pontos apontados e explique o que mudou e por quê.

Rodada 3 — recursos restantes
Implemente a extração de Agregados do IBGE e das séries do SGS do Banco Central seguindo
a spec: lotes de 1 tabela × 1 período × 1 UF, períodos descobertos via /periodos (nada de
ano fixo), IPCA com classificacao 315[7169], janelas de até 5 anos no BCB. As funções só
buscam e devolvem o registro no formato da bronze: não gravam nem transformam o payload.
```

## O que a IA entregou

- **Rodada 1:** resumo das rotas. Nenhuma das APIs exige autenticação. O resumo cobriu os parâmetros dos Agregados (`localidades`, `classificacao`, períodos com `|`), o formato das datas do BCB e o limite de 10 anos.
- **Rodada 2:** respostas às dúvidas e revisão do código. A revisão apontou:
  - `datetime.now` chamado no módulo, o que dá `AttributeError`;
  - retorno em tupla com anotação de lista;
  - `fonte` incompatível com o `check` da tabela e coluna `recurso` faltando;
  - status e URL escritos à mão;
  - retry ainda não implementado.
- **Rodada 3:** módulos `cliente_http.py`, `ibge.py` e `bcb.py`, e `config.py` com os códigos da spec §4.1.

## O que eu ajustei e por quê

- Escrevi eu mesmo a primeira versão do cliente HTTP e da extração de Localidades, a partir do resumo da rodada 1.
- Decidi separar uma função por fonte, mantendo um cliente HTTP genérico, em vez de uma função com `if recurso == ...`.
- Tirei as URLs das APIs do `.env` e deixei como constantes, porque não são segredo.
- Troquei o `extend` por um registro por chamada: cada resposta vira uma linha na bronze.
- Mantive uma sessão HTTP por recurso, em vez de uma sessão por chamada.
- _(preencher: outros ajustes feitos ao testar)_

## Aprendizado

- `timeout=(conexão, leitura)`: a leitura conta o tempo entre pedaços da resposta, não o tempo total.
- `= None` é o que torna o argumento opcional; a dica de tipo não obriga nada.
- _(preencher)_
