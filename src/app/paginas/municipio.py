"""Ficha do município: indicadores, posição no ranking e comparação com o estado (P3, P4)."""

import pandas as pd
import streamlit as st

import consultas
import formatacao as fmt
import graficos

indicadores = consultas.indicadores()
ranking = consultas.ranking()
parametros = consultas.parametros()

pop_min, pop_max = int(parametros["pop_min"]), int(parametros["pop_max"])

st.title("Ficha do município")

# ------------------------------------------------------------------ escolha (padrão: 1º do ranking nacional)
indicadores["rotulo"] = indicadores["nome_municipio"] + " - " + indicadores["sigla_uf"]
opcoes = indicadores.sort_values("rotulo")
nacional = ranking[ranking["escopo"] == "BR"].sort_values("posicao")
padrao = int(nacional["cod_municipio"].iloc[0]) if not nacional.empty else int(opcoes["cod_municipio"].iloc[0])
codigos = list(opcoes["cod_municipio"])

cod = st.selectbox(
    "Município",
    codigos,
    index=codigos.index(padrao),
    format_func=dict(zip(opcoes["cod_municipio"], opcoes["rotulo"], strict=True)).get,
    help="Digite para buscar pelo nome.",
)
m = indicadores.set_index("cod_municipio").loc[cod]

detalhes = [m["nome_regiao"], m["faixa_porte"] or "sem população estimada"]
if m["is_capital"]:
    detalhes.append("capital")
st.subheader(f"{m['nome_municipio']} ({m['sigla_uf']})")
st.caption(" · ".join(detalhes))

# ------------------------------------------------------------------ indicadores
c1, c2, c3 = st.columns(3)
c1.metric(
    f"População ({int(m['ano_populacao'])})" if pd.notna(m["ano_populacao"]) else "População",
    fmt.numero(m["populacao"]),
    border=True,
)
c2.metric(
    f"PIB ({int(m['ano_pib'])})" if pd.notna(m["ano_pib"]) else "PIB",
    fmt.reais_compacto(m["pib_mil_reais"] * 1000 if pd.notna(m["pib_mil_reais"]) else None),
    border=True,
)
delta_uf = None
if pd.notna(m["pib_per_capita_reais"]) and pd.notna(m["pib_per_capita_uf_reais"]) and m["pib_per_capita_uf_reais"]:
    delta_uf = (m["pib_per_capita_reais"] / m["pib_per_capita_uf_reais"] - 1) * 100
c3.metric(
    "PIB per capita",
    fmt.reais(m["pib_per_capita_reais"]),
    delta=f"{fmt.percentual(delta_uf, 0, sinal=True)} em relação a {m['sigla_uf']}" if delta_uf is not None else None,
    help=f"PIB de {int(m['ano_pib']) if pd.notna(m['ano_pib']) else '—'} ÷ população de "
    f"{int(m['ano_pop_per_capita']) if pd.notna(m['ano_pop_per_capita']) else '—'}. "
    f"Média de {m['sigla_uf']}: {fmt.reais(m['pib_per_capita_uf_reais'])}.",
    border=True,
)

c4, c5, c6 = st.columns(3)
c4.metric("Crescimento 2010–2022 (Censo)", fmt.taxa_anual(m["tx_cresc_pop_censo_aa_pct"], 2), border=True)
c5.metric(
    "Crescimento recente (estimativas)",
    fmt.taxa_anual(m["tx_cresc_pop_recente_aa_pct"], 2),
    border=True,
    help="Entre a primeira estimativa pós-Censo (2024) e a mais recente. Informativo: não entra no ranking.",
)
c6.metric(
    "PIB nos últimos 5 anos",
    fmt.taxa_anual(m["cagr_pib_5a_pct"], 1),
    border=True,
    help="Crescimento anual composto do PIB nominal.",
)

# ------------------------------------------------------------------ posição no ranking ou motivo de ficar fora
st.markdown("##### No ranking")
linhas = ranking[ranking["cod_municipio"] == cod].set_index("escopo")

if linhas.empty:
    motivos = []
    if pd.isna(m["populacao"]):
        motivos.append("não tem população estimada no último ano")
    elif not pop_min <= m["populacao"] <= pop_max:
        motivos.append(
            f"a população ({fmt.numero(m['populacao'])}) está fora da faixa de "
            f"{fmt.numero(pop_min)} a {fmt.numero(pop_max)} habitantes"
        )
    if m["is_capital"] and parametros.get("excluir_capitais") == "true":
        motivos.append("é capital, onde a concorrência das redes consolidadas é maior")
    faltando = [
        nome
        for coluna, nome in [
            ("pib_per_capita_reais", "PIB per capita"),
            ("tx_cresc_pop_censo_aa_pct", "crescimento do Censo"),
            ("cagr_pib_5a_pct", "crescimento do PIB"),
        ]
        if pd.isna(m[coluna])
    ]
    if faltando:
        motivos.append(f"faltam dados oficiais: {fmt.lista_com_e(faltando)}")
    st.info(f"Fora do ranking porque {fmt.lista_com_e(motivos) or 'não atende aos filtros'}.", icon=":material/info:")
else:
    uf_linha, br_linha = linhas.loc["UF"], linhas.loc["BR"]
    col_a, col_b = st.columns([1, 2])
    with col_a:
        st.metric(
            f"Posição em {m['sigla_uf']}",
            f"{int(uf_linha['posicao'])}º de {int(uf_linha['qtd_elegiveis_escopo'])}",
            border=True,
        )
        st.metric(
            "Posição no Brasil", f"{int(br_linha['posicao'])}º de {int(br_linha['qtd_elegiveis_escopo'])}", border=True
        )
        st.metric("Nota final no estado", fmt.numero(uf_linha["nota_final"], 1), border=True)
    with col_b:
        st.caption(f"Notas por critério dentro de {m['sigla_uf']} (100 = melhor do estado)")
        st.plotly_chart(
            graficos.barras_horizontais(
                [nome for _, nome in graficos.CRITERIOS],
                [float(uf_linha[coluna]) for coluna, _ in graficos.CRITERIOS],
                lambda v: fmt.numero(v, 0),
                maximo=100,
                altura=220,
            ),
            width="stretch",
            config=graficos.CONFIG,
        )

# ------------------------------------------------------------------ comparação com o estado
st.markdown(f"##### Outras cidades de {m['sigla_uf']}")
do_estado = indicadores[indicadores["sigla_uf"] == m["sigla_uf"]]
aba_renda, aba_crescimento = st.tabs(["Cidades médias acima da média do estado", "Quem mais cresceu"])

with aba_renda:
    medias = do_estado[
        do_estado["populacao"].between(pop_min, pop_max) & do_estado["is_acima_media_uf"].fillna(False)
    ].sort_values("pib_per_capita_reais", ascending=False)
    st.caption(
        f"Municípios de {fmt.numero(pop_min)} a {fmt.numero(pop_max)} habitantes com PIB per capita acima do "
        f"estado ({fmt.reais(m['pib_per_capita_uf_reais'])})."
    )
    st.dataframe(
        medias[["nome_municipio", "populacao", "pib_per_capita_reais"]].round({"pib_per_capita_reais": 0}),
        hide_index=True,
        width="stretch",
        column_config={
            "nome_municipio": "Município",
            "populacao": st.column_config.NumberColumn("População", format="localized"),
            "pib_per_capita_reais": st.column_config.NumberColumn("PIB per capita (R$)", format="localized"),
        },
    )

with aba_crescimento:
    st.caption("Taxa de crescimento anual da população entre os Censos de 2010 e 2022.")
    crescimento = do_estado.dropna(subset=["tx_cresc_pop_censo_aa_pct"]).nlargest(15, "tx_cresc_pop_censo_aa_pct")
    st.dataframe(
        crescimento[["nome_municipio", "populacao", "tx_cresc_pop_censo_aa_pct"]].round(
            {"tx_cresc_pop_censo_aa_pct": 2}
        ),
        hide_index=True,
        width="stretch",
        column_config={
            "nome_municipio": "Município",
            "populacao": st.column_config.NumberColumn("População", format="localized"),
            "tx_cresc_pop_censo_aa_pct": st.column_config.NumberColumn("Crescimento (% a.a.)", format="localized"),
        },
    )
