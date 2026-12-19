"""Radar de Expansão · dashboard (spec §11).

Rodar localmente (na raiz do repositório):  uv run streamlit run src/app/streamlit_app.py
"""

import streamlit as st

import consultas

st.set_page_config(
    page_title="Radar de Expansão · Academias",
    page_icon=":material/location_on:",
    layout="wide",
)

paginas = st.navigation(
    [
        st.Page("paginas/ranking.py", title="Ranking", icon=":material/leaderboard:", default=True),
        st.Page("paginas/municipio.py", title="Município", icon=":material/location_city:"),
        st.Page("paginas/macro.py", title="Cenário macro", icon=":material/monitoring:"),
        st.Page("paginas/metodologia.py", title="Metodologia", icon=":material/menu_book:"),
    ]
)

with st.sidebar:
    st.markdown("**Radar de Expansão**  \nRede de academias")
    quando = consultas.ultima_atualizacao()
    if quando is not None:
        st.caption(f"Dados atualizados em {quando:%d/%m/%Y às %H:%M}")
    st.caption("Fontes: IBGE e Banco Central. Atualização semanal automática (n8n).")

paginas.run()
