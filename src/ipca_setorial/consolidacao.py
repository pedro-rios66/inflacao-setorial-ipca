"""Normalização das respostas brutas e montagem da base consolidada."""

import pandas as pd

from .config import GRUPOS, VARIAVEIS


def normalizar(dados, tabela):
    """Converte uma resposta do SIDRA em tabela longa tipada.

    Códigos de indisponibilidade do IBGE ("...", "-", "X") viram NaN.
    """
    df = pd.DataFrame(dados[1:])[["D2C", "D3C", "D4C", "V"]]
    df.columns = ["cod_variavel", "periodo", "cod_grupo", "valor"]
    df["variavel"] = df["cod_variavel"].map(VARIAVEIS)
    df["grupo"] = df["cod_grupo"].map(GRUPOS)
    df["valor"] = pd.to_numeric(df["valor"], errors="coerce")
    df["data"] = pd.to_datetime(df["periodo"], format="%Y%m")
    df["tabela_origem"] = int(tabela)
    df = df.dropna(subset=["variavel", "grupo"])
    return df[["data", "periodo", "cod_grupo", "grupo", "variavel", "valor", "tabela_origem"]]


def consolidar(brutos):
    """Empilha as tabelas em formato longo, sem sobreposição de meses."""
    partes = [normalizar(d, t) for t, d in sorted(brutos.items())]
    longo = pd.concat(partes, ignore_index=True)
    dup = longo.duplicated(["data", "grupo", "variavel"])
    if dup.any():
        raise ValueError("{} observações duplicadas entre as tabelas".format(int(dup.sum())))
    return longo.sort_values(["variavel", "cod_grupo", "data"]).reset_index(drop=True)


def pivotar(longo, variavel="var_mensal"):
    """Formato largo: uma coluna por série, índice mensal regular."""
    largo = (longo[longo["variavel"] == variavel]
             .pivot(index="data", columns="grupo", values="valor")
             .sort_index())
    largo.index = pd.DatetimeIndex(largo.index).to_period("M").to_timestamp()
    largo.columns.name = None
    return largo.asfreq("MS")


def recortar(df, inicio, fim, coluna_data=None):
    """Restringe ao intervalo fechado [inicio, fim]."""
    ini, f = pd.Timestamp(inicio), pd.Timestamp(fim)
    if coluna_data is None:
        return df.loc[(df.index >= ini) & (df.index <= f)]
    return df[(df[coluna_data] >= ini) & (df[coluna_data] <= f)]
