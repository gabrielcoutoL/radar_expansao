"""Página inicial: ranking de municípios (P1, P2, P5). Em 30 segundos: quais cidades e por quê."""

import pandas as pd
import streamlit as st

import consultas
import formatacao as fmt
import graficos

ranking = consultas.ranking()
parametros = consultas.parametros()
criterios = consultas.criterios()
contexto = consultas.contexto_macro()

pesos = {
    coluna: float(peso)
    for coluna, peso in zip(
        ["nota_renda", "nota_mercado", "nota_crescimento", "nota_dinamismo"],
        criterios.sort_values("cod_criterio")["peso"],
        strict=True,
    )
}
top_n_padrao = int(parametros.get("top_n", 10))

st.title("Onde abrir as próximas academias")
st.caption(
    f"Municípios de {fmt.numero(int(parametros['pop_min']))} a {fmt.numero(int(parametros['pop_max']))} "
    "habitantes, sem capitais, ordenados por poder de compra, tamanho de mercado, crescimento e dinamismo "
    "econômico. Veja **Metodologia** para o cálculo."
)

# ------------------------------------------------------------------ filtros (uma linha, acima de tudo)
col_recorte, col_regiao, col_uf, col_n = st.columns([1.3, 1.2, 1.6, 1])

recorte = col_recorte.segmented_control("Recorte", ["Por estado", "Brasil"], default="Por estado", required=True)

regioes = sorted(ranking["nome_regiao"].unique())
regiao = col_regiao.selectbox("Região", ["Todas"] + regioes)

ufs_disponiveis = ranking.loc[ranking["escopo"] == "UF"]
if regiao != "Todas":
    ufs_disponiveis = ufs_disponiveis[ufs_disponiveis["nome_regiao"] == regiao]
ufs = sorted(ufs_disponiveis["sigla_uf"].unique())

if recorte == "Por estado":
    if not ufs:
        st.info("Nenhum município elegível nesta região.")
        st.stop()
    uf = col_uf.selectbox("Estado", ufs, index=ufs.index("MG") if "MG" in ufs else 0)
else:
    uf = col_uf.selectbox("Estado", ["Todos"] + ufs)

quantidade = col_n.number_input("Cidades na lista", min_value=3, max_value=50, value=top_n_padrao, step=1)

# ------------------------------------------------------------------ recorte escolhido
if recorte == "Por estado":
    dados = ranking[(ranking["escopo"] == "UF") & (ranking["sigla_uf"] == uf)]
    qtd_elegiveis = int(dados["qtd_elegiveis_escopo"].max()) if not dados.empty else 0
else:
    dados = ranking[ranking["escopo"] == "BR"]
    if regiao != "Todas":
        dados = dados[dados["nome_regiao"] == regiao]
    if uf != "Todos":
        dados = dados[dados["sigla_uf"] == uf]
    qtd_elegiveis = len(dados)

lista = dados.sort_values("posicao").head(int(quantidade))

if lista.empty:
    st.info("Nenhum município atende aos filtros do ranking neste recorte.")
    st.stop()

# ------------------------------------------------------------------ resposta em uma frase
leitura = contexto.dropna(subset=["leitura_geral"]).tail(1)
frase_macro = ""
if not leitura.empty:
    linha = leitura.iloc[0]
    frase_macro = (
        f" Cenário econômico em {fmt.mes_ano(linha['mes'])}: "
        f"**{fmt.ROTULO_LEITURA[linha['leitura_geral']]}** (veja Cenário macro)."
    )

primeiras = [f"**{nome}**" for nome in lista["nome_municipio"].head(3)]
onde = f"Em {uf}" if recorte == "Por estado" else ("No Brasil" if regiao == "Todas" else f"Na região {regiao}")
st.markdown(
    f"#### {onde}, as cidades prioritárias são {fmt.lista_com_e(primeiras)}.\n"
    f"{fmt.numero(qtd_elegiveis)} {'município elegível' if qtd_elegiveis == 1 else 'municípios elegíveis'} "
    f"neste recorte.{frase_macro}"
)
if recorte == "Por estado" and qtd_elegiveis < quantidade:
    st.caption(
        f"{uf} tem só {qtd_elegiveis} {'município que atende' if qtd_elegiveis == 1 else 'municípios que atendem'} "
        "aos filtros; a lista mostra todos."
    )

# ------------------------------------------------------------------ por quê: contribuição de cada critério
st.plotly_chart(
    graficos.contribuicao_por_criterio(lista, pesos),
    width="stretch",
    config=graficos.CONFIG,
)

# ------------------------------------------------------------------ tabela (também é a visão acessível do gráfico)
tabela = lista[
    [
        "posicao",
        "nome_municipio",
        "sigla_uf",
        "nota_final",
        "populacao",
        "pib_per_capita_reais",
        "tx_cresc_pop_censo_aa_pct",
        "cagr_pib_5a_pct",
        "nota_renda",
        "nota_mercado",
        "nota_crescimento",
        "nota_dinamismo",
    ]
].copy()
tabela["pib_per_capita_reais"] = tabela["pib_per_capita_reais"].round(0)
tabela = tabela.round(
    {
        "nota_final": 1,
        "tx_cresc_pop_censo_aa_pct": 2,
        "cagr_pib_5a_pct": 1,
        "nota_renda": 0,
        "nota_mercado": 0,
        "nota_crescimento": 0,
        "nota_dinamismo": 0,
    }
)

st.dataframe(
    tabela,
    hide_index=True,
    width="stretch",
    column_config={
        "posicao": st.column_config.NumberColumn("Posição", format="%dº", width="small"),
        "nome_municipio": st.column_config.TextColumn("Município"),
        "sigla_uf": st.column_config.TextColumn("UF", width="small"),
        "nota_final": st.column_config.ProgressColumn("Nota final", min_value=0, max_value=100, format="localized"),
        "populacao": st.column_config.NumberColumn("População", format="localized"),
        "pib_per_capita_reais": st.column_config.NumberColumn("PIB per capita (R$)", format="localized"),
        "tx_cresc_pop_censo_aa_pct": st.column_config.NumberColumn("Crescimento 2010-22 (% a.a.)", format="localized"),
        "cagr_pib_5a_pct": st.column_config.NumberColumn("PIB em 5 anos (% a.a.)", format="localized"),
        "nota_renda": st.column_config.NumberColumn("Nota renda", format="localized"),
        "nota_mercado": st.column_config.NumberColumn("Nota mercado", format="localized"),
        "nota_crescimento": st.column_config.NumberColumn("Nota crescimento", format="localized"),
        "nota_dinamismo": st.column_config.NumberColumn("Nota dinamismo", format="localized"),
    },
)

# ------------------------------------------------------------------ lista curta para a pesquisa de concorrência (RF07)
csv = tabela.rename(
    columns={
        "posicao": "posicao",
        "nome_municipio": "municipio",
        "sigla_uf": "uf",
    }
).to_csv(index=False, sep=";", decimal=",", encoding="utf-8-sig")
nome_arquivo = f"lista_curta_{uf if recorte == 'Por estado' else 'brasil'}_{pd.Timestamp.today():%Y%m%d}.csv"
st.download_button(
    "Baixar lista curta (CSV)",
    data=csv,
    file_name=nome_arquivo.lower(),
    mime="text/csv",
    icon=":material/download:",
    help="Lista para a pesquisa manual de concorrência. Abre direto no Excel.",
)

# ------------------------------------------------------------------ P5: onde se concentram as melhores cidades
if recorte == "Brasil" and regiao == "Todas" and uf == "Todos":
    st.subheader("Onde estão as melhores cidades do país")
    melhores = ranking[ranking["escopo"] == "BR"].nsmallest(100, "posicao")
    contagem = melhores["nome_regiao"].value_counts()
    st.caption("Quantas das 100 primeiras do ranking nacional ficam em cada região.")
    st.plotly_chart(
        graficos.barras_horizontais(list(contagem.index), list(contagem.values), lambda v: fmt.numero(v)),
        width="stretch",
        config=graficos.CONFIG,
    )
