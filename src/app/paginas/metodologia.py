"""Como o ranking foi calculado (RF06): critérios, pesos, filtros, fontes e limitações."""

import pandas as pd
import streamlit as st

import consultas
import formatacao as fmt

parametros = consultas.parametros()
criterios = consultas.criterios()
quando = consultas.ultima_atualizacao()
ano_pib = consultas.indicadores()["ano_pib"].max()

st.title("Como o ranking é calculado")
st.markdown(
    "O Radar reduz os municípios do país a uma **lista curta por estado**, com justificativa, "
    "para a pesquisa de concorrência que o time de expansão faz em seguida. Ele não substitui a "
    "visita à cidade nem a análise de ponto comercial."
)

# ------------------------------------------------------------------ 1. quem entra
st.subheader("1. Quem entra no ranking")
st.markdown(
    f"""
- **Porte:** de {fmt.numero(int(parametros["pop_min"]))} a {fmt.numero(int(parametros["pop_max"]))} habitantes. Abaixo disso a base de
  alunos tende a não sustentar uma unidade grande; acima, a presença de redes consolidadas tende a ser maior.
- **Capitais ficam de fora:** é onde a concorrência das redes consolidadas está concentrada.
- **Dados completos:** o município precisa ter os quatro indicadores abaixo.
"""
)

# ------------------------------------------------------------------ 2. critérios e pesos
st.subheader("2. Critérios e pesos")
indicador = {
    "pib_per_capita_reais": "PIB per capita: PIB do último ano divulgado ÷ população do mesmo ano (ou a mais próxima anterior)",
    "populacao": "população estimada mais recente",
    "tx_cresc_pop_censo_aa_pct": "crescimento anual da população entre os Censos de 2010 e 2022",
    "cagr_pib_5a_pct": "crescimento anual composto do PIB em 5 anos",
}
linhas = [
    f"- **{c.nome_criterio} ({fmt.numero(c.peso * 100)}%)**: {indicador.get(c.coluna_indicador, c.coluna_indicador)}.  \n"
    f"  {c.justificativa}"
    for c in criterios.itertuples()
]
st.markdown("\n".join(linhas))

# ------------------------------------------------------------------ 3. cálculo
st.subheader("3. Como a nota é calculada")
st.markdown(
    """
1. Em cada critério, o município recebe uma nota de **0 a 100** pela sua **posição dentro do estado**:
   100 é o melhor do estado naquele critério; 0, o pior.
2. **Nota final** = soma de cada nota multiplicada pelo seu peso.
3. Empate na nota final: fica à frente a cidade com mais habitantes.

**Exemplo:** notas 90 (poder de compra), 60 (mercado), 80 (crescimento) e 50 (dinamismo) dão
0,35 × 90 + 0,25 × 60 + 0,25 × 80 + 0,15 × 50 = **74,0**.

**Por que posição e não o valor bruto?** O PIB per capita tem valores extremos (cidades com refinaria,
mineração ou grandes usinas). Pela posição, uma cidade dessas é só a primeira da fila e não distorce a nota das
demais. E fica fácil de ler: nota 90 = entre os 10% melhores do estado.

O recorte **Brasil** usa a mesma fórmula, comparando com todos os elegíveis do país.
"""
)

# ------------------------------------------------------------------ 4. fontes
st.subheader("4. Fontes")
fontes = pd.DataFrame(
    [
        ("População estimada", "IBGE", "Tabela 6579 (estimativas anuais)"),
        ("População e crescimento 2010-2022", "IBGE", "Tabela 4709 (Censo 2022)"),
        ("PIB dos municípios", "IBGE", "Tabela 5938"),
        ("IPCA", "IBGE", "Tabela 7060"),
        ("Meta Selic", "Banco Central", "Série SGS 432"),
        ("Dólar", "Banco Central", "Série SGS 10813"),
    ],
    columns=["Dado", "Fonte", "Código"],
)
st.dataframe(fontes, hide_index=True, width="stretch")

# ------------------------------------------------------------------ 5. limitações
st.subheader("5. Limitações")
defasagem = f" (o mais recente é de {int(ano_pib)})" if pd.notna(ano_pib) else ""
st.markdown(
    f"""
- **PIB per capita não é renda das famílias:** cidades com indústria extrativa ou grandes plantas têm PIB per
  capita alto sem que a população tenha renda alta. A pesquisa de campo filtra esses casos.
- **Defasagem:** o PIB dos municípios sai com cerca de dois anos de atraso{defasagem}.
- **Concorrência não medida:** o ranking não sabe se já existe academia de rede na cidade; isso é a etapa seguinte,
  feita a partir da lista curta.
- **Poucos elegíveis:** alguns estados têm menos de 10 municípios na faixa; o Distrito Federal não tem nenhum,
  porque o único município é a capital.
- **Municípios novos:** Boa Esperança do Norte (MT) foi criado depois do Censo de 2022 e ainda não tem PIB nem
  Censo, então fica fora do ranking.
"""
)

if quando is not None:
    st.caption(f"Ranking recalculado em {quando:%d/%m/%Y às %H:%M}. Atualização automática semanal.")
