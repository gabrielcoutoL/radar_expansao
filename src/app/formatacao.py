"""Formatação de números no padrão brasileiro (1.234,5) para textos e cartões do dashboard."""

import math

import pandas as pd

ROTULO_LEITURA = {"favoravel": "favorável", "neutro": "neutro", "cautela": "cautela"}
ROTULO_SINAL = {"favoravel": "favorável", "neutro": "neutro", "desfavoravel": "desfavorável"}
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def _vazio(valor) -> bool:
    return valor is None or (isinstance(valor, float) and math.isnan(valor)) or pd.isna(valor)


def numero(valor, casas: int = 0) -> str:
    """1234567.891 -> '1.234.567,89' (com casas=2)."""
    if _vazio(valor):
        return "—"
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "§").replace(".", ",").replace("§", ".")


def reais(valor, casas: int = 0) -> str:
    return "—" if _vazio(valor) else f"R$ {numero(valor, casas)}"


def reais_compacto(valor_reais) -> str:
    """Valores grandes em reais: 'R$ 2,3 bi', 'R$ 450,1 mi', 'R$ 12,5 mil'."""
    if _vazio(valor_reais):
        return "—"
    for limite, sufixo in ((1e9, "bi"), (1e6, "mi"), (1e3, "mil")):
        if abs(valor_reais) >= limite:
            return f"R$ {numero(valor_reais / limite, 1)} {sufixo}"
    return reais(valor_reais)


def percentual(valor, casas: int = 1, sinal: bool = False) -> str:
    """1.234 -> '1,2%' (com sinal=True: '+1,2%')."""
    if _vazio(valor):
        return "—"
    prefixo = "+" if sinal and valor > 0 else ""
    return f"{prefixo}{numero(valor, casas)}%"


def taxa_anual(valor, casas: int = 1) -> str:
    """Taxa de crescimento ao ano: 1.234 -> '+1,2% a.a.'; sem valor -> '—'."""
    return "—" if _vazio(valor) else f"{percentual(valor, casas, sinal=True)} a.a."


def pontos_percentuais(valor, casas: int = 2) -> str:
    if _vazio(valor):
        return "—"
    prefixo = "+" if valor > 0 else ""
    return f"{prefixo}{numero(valor, casas)} p.p."


def mes_ano(data) -> str:
    """Timestamp -> 'nov/2026'."""
    if _vazio(data):
        return "—"
    data = pd.Timestamp(data)
    return f"{MESES[data.month - 1]}/{data.year}"


def lista_com_e(itens: list[str]) -> str:
    """['A', 'B', 'C'] -> 'A, B e C'."""
    if len(itens) <= 1:
        return "".join(itens)
    return f"{', '.join(itens[:-1])} e {itens[-1]}"
