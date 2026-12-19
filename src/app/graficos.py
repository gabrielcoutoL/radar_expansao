"""Gráficos do dashboard (Plotly).

Paleta e regras visuais seguem a referência de data viz do projeto:
- cores categóricas em ordem fixa (azul, laranja, água, amarelo), com passos próprios no tema escuro;
- marcas finas: linhas de 2 px, barras com cantos de 4 px e 2 px de espaço entre segmentos;
- um eixo por gráfico e tooltip em todos os gráficos;
- textos, grade e eixos ficam com o tema do Streamlit, que já acompanha o modo claro/escuro.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import formatacao as fmt

CATEGORICA = {
    "light": ["#257de0", "#f47230", "#00b894", "#f2a600"],
    "dark": ["#338ced", "#e76624", "#00a888", "#d28e05"],
}
SUPERFICIE = {"light": "#ffffff", "dark": "#0e1117"}  # fundo padrão do Streamlit em cada modo
CONFIG = {"displayModeBar": False}

CRITERIOS = [
    ("nota_renda", "Renda"),
    ("nota_mercado", "Mercado"),
    ("nota_crescimento", "Crescimento"),
    ("nota_dinamismo", "Dinamismo"),
]


def _tema() -> str:
    tipo = getattr(getattr(st.context, "theme", None), "type", None)
    return "dark" if tipo == "dark" else "light"


def _layout_base(fig: go.Figure, altura: int) -> go.Figure:
    fig.update_layout(height=altura, margin={"l": 8, "r": 24, "t": 8, "b": 8}, separators=",.")
    fig.update_xaxes(zeroline=False)
    fig.update_yaxes(zeroline=False)
    return fig


def contribuicao_por_criterio(df: pd.DataFrame, pesos: dict[str, float]) -> go.Figure:
    """Barras horizontais empilhadas: quanto cada critério soma na nota final de cada município."""
    tema = _tema()
    cores = CATEGORICA[tema]
    dados = df.sort_values("posicao")
    rotulos = [
        f"{p}º  {n} ({uf})"
        for p, n, uf in zip(dados["posicao"], dados["nome_municipio"], dados["sigla_uf"], strict=True)
    ]

    fig = go.Figure()
    for (coluna, nome), cor in zip(CRITERIOS, cores, strict=True):
        peso = pesos.get(coluna, 0)
        fig.add_trace(
            go.Bar(
                y=rotulos,
                x=dados[coluna] * peso,
                name=f"{nome} ({fmt.numero(peso * 100)}%)",
                orientation="h",
                marker={"color": cor, "line": {"color": SUPERFICIE[tema], "width": 2}},
                customdata=dados[coluna],
                hovertemplate=(
                    f"<b>%{{y}}</b><br>{nome}: nota %{{customdata:.1f}} × peso {fmt.numero(peso * 100)}%"
                    " = %{x:.1f} pontos<extra></extra>"
                ),
            )
        )

    for rotulo, total in zip(rotulos, dados["nota_final"], strict=True):
        fig.add_annotation(
            x=total,
            y=rotulo,
            text=f"<b>{fmt.numero(total, 1)}</b>",
            showarrow=False,
            xanchor="left",
            xshift=6,
            font={"size": 13},
        )

    fig.update_layout(
        barmode="stack",
        bargap=0.35,
        barcornerradius=4,
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.0, "x": 0, "title": None, "traceorder": "normal"},
    )
    _layout_base(fig, altura=90 + 34 * len(dados))
    fig.update_xaxes(range=[0, 108], title={"text": "Nota final (0 a 100)"}, showgrid=True)
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_layout(margin={"t": 40})
    return fig


def barras_horizontais(
    rotulos: list[str], valores: list[float], formato_valor, maximo: float | None = None, altura: int | None = None
) -> go.Figure:
    """Uma série só (sem legenda), com o valor escrito no fim de cada barra."""
    cor = CATEGORICA[_tema()][0]

    fig = go.Figure(
        go.Bar(
            y=rotulos,
            x=valores,
            orientation="h",
            marker={"color": cor},
            text=[formato_valor(v) for v in valores],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="<b>%{y}</b>: %{text}<extra></extra>",
        )
    )
    fig.update_layout(bargap=0.4, barcornerradius=4, showlegend=False)
    _layout_base(fig, altura=altura or 60 + 40 * len(rotulos))
    fig.update_xaxes(range=[0, (maximo or max(valores or [1])) * 1.15], showgrid=True)
    fig.update_yaxes(autorange="reversed", showgrid=False)
    return fig


def linha_mensal(df: pd.DataFrame, coluna: str, formato_hover: str) -> go.Figure:
    """Série mensal de um indicador, com tooltip por mês. Um eixo por gráfico; a unidade vai no título acima."""
    cor = CATEGORICA[_tema()][0]
    dados = df.dropna(subset=[coluna])

    fig = go.Figure(
        go.Scatter(
            x=dados["mes"],
            y=dados[coluna],
            mode="lines",
            line={"color": cor, "width": 2},
            customdata=[fmt.mes_ano(m) for m in dados["mes"]],
            hovertemplate=f"%{{customdata}}: {formato_hover}<extra></extra>",
        )
    )
    fig.update_layout(hovermode="x unified", showlegend=False)
    _layout_base(fig, altura=260)
    fig.update_yaxes(showgrid=True)
    fig.update_xaxes(showgrid=False, showspikes=True, spikethickness=1, spikedash="solid", spikemode="across")
    return fig
