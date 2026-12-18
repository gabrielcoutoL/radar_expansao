"""Configuração da ingestão: URLs das APIs, códigos dos indicadores e parâmetros do .env.

Códigos de tabela, variável e série espelham a spec §4.1. Não use códigos fora desta lista.
"""

import os
from datetime import date

from dotenv import load_dotenv

load_dotenv()

# Banco (segredo: só no .env)
DATABASE_URL = os.getenv("DATABASE_URL")

# URLs base das APIs (públicas e fixas, por isso não ficam no .env)
URL_IBGE_LOCALIDADES = "https://servicodados.ibge.gov.br/api/v1/localidades/"
URL_IBGE_AGREGADOS = "https://servicodados.ibge.gov.br/api/v3/agregados/"
URL_BCB_SGS = "https://api.bcb.gov.br/dados/serie/"

# HTTP
HTTP_TIMEOUT = (5, int(os.getenv("HTTP_TIMEOUT_SEGUNDOS", "60")))  # (conexão, leitura)
HTTP_MAX_TENTATIVAS = int(os.getenv("HTTP_MAX_TENTATIVAS", "4"))
HTTP_ESPERA_BASE_SEGUNDOS = 1.0
IBGE_PAUSA_SEGUNDOS = float(os.getenv("IBGE_PAUSA_SEGUNDOS", "0.5"))

# Janelas de carga
ANO_INICIAL_POP = int(os.getenv("ANO_INICIAL_POP", "2024"))
ANO_INICIAL_PIB = int(os.getenv("ANO_INICIAL_PIB", "2018"))
DATA_INICIAL_MACRO = date.fromisoformat(os.getenv("DATA_INICIAL_MACRO", "2020-01-01"))
JANELA_BCB_ANOS = 5  # a API aceita no máximo 10 anos por chamada em séries diárias
BCB_SOBREPOSICAO_DIAS = (
    7  # incremental: volta 7 dias para nunca pedir um intervalo sem dado
)

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# IBGE Localidades
RECURSOS_LOCALIDADES = ("regioes", "estados", "municipios")

# IBGE Agregados municipais: lote = 1 tabela × 1 período × 1 UF (spec §5.1)
# "indicador_controle": indicador da silver usado pelo modo incremental para saber
# quais lotes (ano, UF) já foram carregados.
AGREGADOS_MUNICIPAIS = (
    {
        "nome": "populacao_estimada",
        "tabela": "6579",
        "variaveis": "9324",
        "periodo_inicial": ANO_INICIAL_POP,
        "indicador_controle": "POP_EST",
        "validar_total_brasil": True,  # chamada extra com N1[all] para a validação Q2
    },
    {
        "nome": "censo_2022",
        "tabela": "4709",
        "variaveis": "93|10605",
        "periodo_inicial": 2022,
        "indicador_controle": "POP_CENSO",
        "validar_total_brasil": False,
    },
    {
        "nome": "pib",
        "tabela": "5938",
        "variaveis": "37",
        "periodo_inicial": ANO_INICIAL_PIB,
        "indicador_controle": "PIB",
        "validar_total_brasil": False,
    },
)

# IBGE IPCA: lote = 1 ano (até 12 meses), Brasil
IPCA = {
    "nome": "ipca",
    "tabela": "7060",
    "variaveis": "63|2265",
    "classificacao": "315[7169]",
    "periodo_inicial": 202001,
    "indicador_controle": "IPCA_MES",
}

# Total Brasil da população (nível N1), usado na validação Q2
INDICADOR_TOTAL_BRASIL = "POP_EST_BR"

# Banco Central SGS: código da série -> indicador
SERIES_BCB = {
    "432": "SELIC_META",
    "10813": "DOLAR",
}
