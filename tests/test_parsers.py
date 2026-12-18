"""Testes das funções puras da silver, com trechos reais da bronze (exploração de 18/12/2026)."""

from datetime import date
from decimal import Decimal

import pytest

from ingestao.bcb import gerar_janelas
from transformacao import parsers

LOCALIDADE_BRASIL = {
    "id": "1",
    "nome": "Brasil",
    "nivel": {"id": "N1", "nome": "Brasil"},
}
CLASSIFICACAO_IPCA = [
    {
        "id": "315",
        "nome": "Geral, grupo, subgrupo, item e subitem",
        "categoria": {"7169": "Índice geral"},
    }
]

# 7060 · 2020: 2 variáveis × 12 meses; o acumulado 12m só existe a partir de dez/2020
IPCA_2020 = [
    {
        "id": "63",
        "unidade": "%",
        "variavel": "IPCA - Variação mensal",
        "resultados": [
            {
                "classificacoes": CLASSIFICACAO_IPCA,
                "series": [
                    {
                        "localidade": LOCALIDADE_BRASIL,
                        "serie": {
                            "202001": "0.21",
                            "202002": "0.25",
                            "202003": "0.07",
                            "202004": "-0.31",
                            "202005": "-0.38",
                            "202006": "0.26",
                            "202007": "0.36",
                            "202008": "0.24",
                            "202009": "0.64",
                            "202010": "0.86",
                            "202011": "0.89",
                            "202012": "1.35",
                        },
                    }
                ],
            }
        ],
    },
    {
        "id": "2265",
        "unidade": "",
        "variavel": "IPCA - Variação acumulada em 12 meses",
        "resultados": [
            {
                "classificacoes": CLASSIFICACAO_IPCA,
                "series": [
                    {
                        "localidade": LOCALIDADE_BRASIL,
                        "serie": {f"2020{m:02d}": "..." for m in range(1, 12)}
                        | {"202012": "4.52"},
                    }
                ],
            }
        ],
    },
]

# 4709 · Censo 2022 (RO): 2 variáveis na mesma resposta, taxa negativa
CENSO_RO = [
    {
        "id": "93",
        "unidade": "Pessoas",
        "variavel": "População residente",
        "resultados": [
            {
                "classificacoes": [],
                "series": [
                    {
                        "localidade": {
                            "id": "1100015",
                            "nome": "Alta Floresta D'Oeste - RO",
                            "nivel": {"id": "N6", "nome": "Município"},
                        },
                        "serie": {"2022": "21494"},
                    }
                ],
            }
        ],
    },
    {
        "id": "10605",
        "unidade": "%",
        "variavel": "Taxa de crescimento geométrico",
        "resultados": [
            {
                "classificacoes": [],
                "series": [
                    {
                        "localidade": {
                            "id": "1100015",
                            "nome": "Alta Floresta D'Oeste - RO",
                            "nivel": {"id": "N6", "nome": "Município"},
                        },
                        "serie": {"2022": "-1.05"},
                    }
                ],
            }
        ],
    },
]

# Município criado depois do Censo: sem microrregiao
BOA_ESPERANCA_DO_NORTE = {
    "id": 5101837,
    "nome": "Boa Esperança do Norte",
    "microrregiao": None,
    "regiao-imediata": {
        "id": 510008,
        "nome": "Sorriso",
        "regiao-intermediaria": {
            "id": 5103,
            "nome": "Sinop",
            "UF": {
                "id": 51,
                "nome": "Mato Grosso",
                "sigla": "MT",
                "regiao": {"id": 5, "nome": "Centro-Oeste", "sigla": "CO"},
            },
        },
    },
}


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("22853", Decimal(22853)),
        ("-1.05", Decimal("-1.05")),
        ("13.75", Decimal("13.75")),
        ("...", None),
        ("-", None),
        ("..", None),
        ("X", None),
        ("", None),
        (None, None),
    ],
)
def test_limpar_valor(texto, esperado):
    assert parsers.limpar_valor(texto) == esperado


def test_limpar_valor_rejeita_texto_desconhecido():
    with pytest.raises(ValueError, match="Valor inesperado"):
        parsers.limpar_valor("n/d")


def test_converter_periodos():
    assert parsers.converter_ano("2024") == 2024
    assert parsers.converter_mes("202412") == date(2024, 12, 1)
    with pytest.raises(ValueError):
        parsers.converter_mes("2024")


def test_achatar_ipca_percorre_todos_os_periodos_e_variaveis():
    linhas = parsers.achatar_agregado(IPCA_2020)

    assert len(linhas) == 24  # 2 variáveis × 12 meses
    acumulado = [linha for linha in linhas if linha["cod_variavel"] == "2265"]
    assert sum(linha["valor"] is None for linha in acumulado) == 11
    assert acumulado[-1] == {
        "cod_variavel": "2265",
        "nivel": "N1",
        "cod_localidade": 1,
        "periodo": "202012",
        "valor": Decimal("4.52"),
    }


def test_achatar_censo_converte_codigo_para_inteiro():
    linhas = parsers.achatar_agregado(CENSO_RO)

    assert [linha["cod_variavel"] for linha in linhas] == ["93", "10605"]
    assert all(linha["cod_localidade"] == 1100015 for linha in linhas)  # texto -> int
    assert linhas[1]["valor"] == Decimal("-1.05")


def test_achatar_municipio_sem_microrregiao():
    (linha,) = parsers.achatar_municipios([BOA_ESPERANCA_DO_NORTE])

    assert linha == {
        "cod_municipio": 5101837,
        "nome_municipio": "Boa Esperança do Norte",
        "cod_uf": 51,
        "cod_regiao_imediata": 510008,
        "nome_regiao_imediata": "Sorriso",
    }


def test_achatar_sgs():
    linhas = parsers.achatar_sgs([{"data": "17/12/2026", "valor": "5.7250"}])

    assert linhas == [{"data": date(2026, 12, 17), "valor": Decimal("5.7250")}]


def test_gerar_janelas_respeita_limite_e_cobre_o_intervalo():
    janelas = gerar_janelas(date(2020, 1, 1), date(2026, 12, 17), anos=5)

    assert janelas == [
        (date(2020, 1, 1), date(2024, 12, 31)),
        (date(2025, 1, 1), date(2026, 12, 17)),
    ]
