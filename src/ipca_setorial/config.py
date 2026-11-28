"""Parâmetros do estudo, reunidos em um único ponto.

Toda decisão que afeta um número relatado no TCC está aqui: fontes, códigos
do SIDRA, recorte temporal e parâmetros dos procedimentos estatísticos.
"""

from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DIR_BRUTO = RAIZ / "dados" / "bruto"
DIR_TRATADO = RAIZ / "dados" / "tratado"
DIR_RESULTADOS = RAIZ / "resultados"
MANIFESTO = RAIZ / "dados" / "MANIFESTO.sha256"

API_SIDRA = "https://apisidra.ibge.gov.br/values"

# tabela -> período solicitado à API
TABELAS = {1419: "201201-201912", 7060: "all"}

# classificação c315: índice geral e os nove grupos
GRUPOS = {
    "7169": "Indice geral",
    "7170": "Alimentacao e bebidas",
    "7445": "Habitacao",
    "7486": "Artigos de residencia",
    "7558": "Vestuario",
    "7625": "Transportes",
    "7660": "Saude e cuidados pessoais",
    "7712": "Despesas pessoais",
    "7766": "Educacao",
    "7786": "Comunicacao",
}
GERAL = "Indice geral"

VARIAVEIS = {
    "63": "var_mensal",
    "66": "peso_mensal",
    "69": "var_acum_ano",
    "2265": "var_acum_12m",
}

NOMES = {
    "Alimentacao e bebidas": "Alimentação e bebidas",
    "Artigos de residencia": "Artigos de residência",
    "Comunicacao": "Comunicação",
    "Despesas pessoais": "Despesas pessoais",
    "Educacao": "Educação",
    "Habitacao": "Habitação",
    "Indice geral": "Índice geral",
    "Saude e cuidados pessoais": "Saúde e cuidados pessoais",
    "Transportes": "Transportes",
    "Vestuario": "Vestuário",
}


@dataclass(frozen=True)
class Parametros:
    """Parâmetros estatísticos. Imutável: uma execução usa um único conjunto."""

    inicio: str = "2012-01-01"
    fim: str = "2025-12-01"
    periodo_sazonal: int = 12
    stl_robusta: bool = True
    alfa: float = 0.05
    defasagens_ljung_box: tuple = (12,)
    defasagens_ccf: int = 6
    tolerancia_soma_pp: float = 0.01   # erro máximo aceito na soma ponderada
    tolerancia_acumulado_pp: float = 0.02  # diferença máxima aceita no acumulado anual


PADRAO = Parametros()
