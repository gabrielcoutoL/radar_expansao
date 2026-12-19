"""Cenário macroeconômico: Selic, dólar e IPCA ao longo do tempo e o termômetro (P6 a P9)."""

import pandas as pd
import streamlit as st

import consultas
import formatacao as fmt
import graficos

contexto = consultas.contexto_macro()
parametros = consultas.parametros()

st.title("Cenário macroeconômico")
st.caption(
    "Selic, dólar e IPCA valem para todos os municípios: não mudam **onde** abrir, mas ajudam a decidir "
    "**quando**. O termômetro não entra na nota do ranking."
)

if contexto.empty:
    st.info("Sem dados de contexto macro na gold.")
    st.stop()

# ------------------------------------------------------------------ resposta: expandir agora ou esperar? (P9)
com_leitura = contexto.dropna(subset=["leitura_geral"])
if not com_leitura.empty:
    atual = com_leitura.iloc[-1]
    texto = {
        "favoravel": ("Momento favorável para expandir", st.success, ":material/trending_up:"),
        "neutro": ("Momento neutro: expansão seletiva", st.info, ":material/trending_flat:"),
        "cautela": (
            "Momento de cautela: priorize as cidades mais fortes do ranking",
            st.warning,
            ":material/trending_down:",
        ),
    }[atual["leitura_geral"]]
    titulo, caixa, icone = texto
    sinais = (
        f"Selic {fmt.ROTULO_SINAL[atual['sinal_selic']]} · dólar {fmt.ROTULO_SINAL[atual['sinal_cambio']]} · "
        f"IPCA {fmt.ROTULO_SINAL[atual['sinal_ipca']]}"
    )
    caixa(f"**{titulo}** ({fmt.mes_ano(atual['mes'])}). {sinais}.", icon=icone)

# ------------------------------------------------------------------ cartões do último mês (P6, P7, P8)
ultimo = contexto.iloc[-1]
ultimo_ipca = contexto.dropna(subset=["ipca_12m_pct"]).iloc[-1]

c1, c2, c3 = st.columns(3)
c1.metric(
    f"Selic meta ({fmt.mes_ano(ultimo['mes'])})",
    f"{fmt.percentual(ultimo['selic_meta_aa_pct'], 2)} a.a.",
    delta=f"{fmt.pontos_percentuais(ultimo['var_selic_12m_pp'])} em 12 meses"
    if pd.notna(ultimo["var_selic_12m_pp"])
    else None,
    delta_color="inverse",
    help="Juros altos encarecem o financiamento da obra e dos equipamentos.",
    border=True,
)
c2.metric(
    f"Dólar médio ({fmt.mes_ano(ultimo['mes'])})",
    fmt.reais(ultimo["dolar_medio_reais"], 2),
    delta=f"{fmt.percentual(ultimo['var_dolar_12m_pct'], 1, sinal=True)} em 12 meses"
    if pd.notna(ultimo["var_dolar_12m_pct"])
    else None,
    delta_color="inverse",
    help="Muitos aparelhos de cardio e musculação são importados ou têm componentes importados.",
    border=True,
)
c3.metric(
    f"IPCA em 12 meses ({fmt.mes_ano(ultimo_ipca['mes'])})",
    fmt.percentual(ultimo_ipca["ipca_12m_pct"], 2),
    delta=f"{fmt.pontos_percentuais(ultimo_ipca['var_ipca_12m_3m_pp'])} em 3 meses"
    if pd.notna(ultimo_ipca["var_ipca_12m_3m_pp"])
    else None,
    delta_color="inverse",
    help="Inflação alta pressiona custos (energia, aluguel, salários) e o orçamento dos alunos.",
    border=True,
)

# ------------------------------------------------------------------ séries no tempo (um gráfico por indicador)
periodo = st.segmented_control("Período", ["12 meses", "3 anos", "Desde 2020"], default="3 anos", required=True)
meses = {"12 meses": 12, "3 anos": 36, "Desde 2020": len(contexto)}[periodo]
recorte = contexto.tail(meses)

g1, g2, g3 = st.columns(3)
with g1:
    st.markdown("**Selic meta** (% a.a., fim do mês)")
    st.plotly_chart(
        graficos.linha_mensal(recorte, "selic_meta_aa_pct", "%{y:.2f}% a.a."), width="stretch", config=graficos.CONFIG
    )
with g2:
    st.markdown("**Dólar** (R$, média do mês)")
    st.plotly_chart(
        graficos.linha_mensal(recorte, "dolar_medio_reais", "R$ %{y:.2f}"), width="stretch", config=graficos.CONFIG
    )
with g3:
    st.markdown("**IPCA acumulado em 12 meses** (%)")
    st.plotly_chart(
        graficos.linha_mensal(recorte, "ipca_12m_pct", "%{y:.2f}%"), width="stretch", config=graficos.CONFIG
    )

# ------------------------------------------------------------------ tabela (visão acessível dos gráficos)
with st.expander("Ver os números mês a mês"):
    tabela = recorte.sort_values("mes", ascending=False).copy()
    tabela["mes"] = tabela["mes"].map(fmt.mes_ano)
    st.dataframe(
        tabela[
            [
                "mes",
                "selic_meta_aa_pct",
                "dolar_medio_reais",
                "ipca_mensal_pct",
                "ipca_12m_pct",
                "sinal_selic",
                "sinal_cambio",
                "sinal_ipca",
                "leitura_geral",
            ]
        ],
        hide_index=True,
        width="stretch",
        column_config={
            "mes": "Mês",
            "selic_meta_aa_pct": st.column_config.NumberColumn("Selic (% a.a.)", format="localized"),
            "dolar_medio_reais": st.column_config.NumberColumn("Dólar médio (R$)", format="localized"),
            "ipca_mensal_pct": st.column_config.NumberColumn("IPCA no mês (%)", format="localized"),
            "ipca_12m_pct": st.column_config.NumberColumn("IPCA 12 meses (%)", format="localized"),
            "sinal_selic": "Sinal Selic",
            "sinal_cambio": "Sinal dólar",
            "sinal_ipca": "Sinal IPCA",
            "leitura_geral": "Leitura geral",
        },
    )

with st.expander("Como o termômetro funciona"):
    st.markdown(
        f"""
- **Selic**: variação da meta em 12 meses. Queda de {fmt.numero(float(parametros["limiar_selic_pp"]), 2)} p.p. ou mais é
  favorável; alta do mesmo tamanho é desfavorável; entre os dois, neutro.
- **Dólar**: variação da média mensal em 12 meses, com limite de {fmt.numero(float(parametros["limiar_dolar_pct"]))}% para cima ou
  para baixo.
- **IPCA**: variação do acumulado em 12 meses nos últimos 3 meses, com limite de
  {fmt.numero(float(parametros["limiar_ipca_pp"]), 2)} p.p. Usa o último mês já divulgado pelo IBGE.
- **Leitura geral**: dois ou mais sinais favoráveis → favorável; dois ou mais desfavoráveis → cautela; senão, neutro.

A leitura completa começa em mar/2021: o IPCA acumulado em 12 meses só existe a partir de dez/2020, e as variações
de 12 meses precisam de um ano de histórico.
"""
    )
