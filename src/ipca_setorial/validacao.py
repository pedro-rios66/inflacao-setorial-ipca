"""Verificações de consistência da base. Falham de forma explícita."""

import numpy as np
import pandas as pd

from .analise import arredondar
from .config import GERAL


class ErroDeValidacao(AssertionError):
    """A base não passou em uma verificação de consistência."""


def completude(largo):
    """Meses ausentes no índice temporal e valores nulos por série."""
    esperado = pd.date_range(largo.index.min(), largo.index.max(), freq="MS")
    ausentes = esperado.difference(largo.index)
    nulos = largo.isna().sum()
    return {
        "meses": int(len(largo)),
        "series": int(largo.shape[1]),
        "meses_ausentes": [str(d.date()) for d in ausentes],
        "nulos": {k: int(v) for k, v in nulos[nulos > 0].items()},
    }


def contribuicoes(largo, pesos):
    """Contribuição mensal de cada grupo: variação x peso / 100 (em p.p.)."""
    grupos = [c for c in largo.columns if c != GERAL]
    return largo[grupos] * pesos[grupos] / 100.0


def soma_ponderada(largo, pesos):
    """Erro entre a soma das contribuições dos grupos e o índice geral."""
    erro = (contribuicoes(largo, pesos).sum(axis=1) - largo[GERAL]).abs()
    return {"erro_medio": float(erro.mean()), "erro_max": float(erro.max())}


def acumulados_anuais(largo, acum12):
    """Composição das 12 variações mensais x acumulado em 12 meses de dezembro."""
    linhas = []
    for ano, bloco in largo[GERAL].groupby(largo.index.year):
        if len(bloco) != 12:
            continue
        calc = (np.prod(1 + bloco.values / 100) - 1) * 100
        dez = acum12.loc[pd.Timestamp(int(ano), 12, 1), GERAL]
        calculado = arredondar(calc, 2)
        linhas.append({"ano": int(ano), "calculado": calculado,
                       "divulgado": float(dez), "diferenca": arredondar(calculado - dez, 2)})
    return pd.DataFrame(linhas)


def validar(largo, pesos, acum12, parametros):
    """Executa todas as verificações e levanta ErroDeValidacao na primeira falha."""
    c = completude(largo)
    if c["meses_ausentes"] or c["nulos"]:
        raise ErroDeValidacao("base incompleta: {}".format(c))
    s = soma_ponderada(largo, pesos)
    if s["erro_max"] > parametros.tolerancia_soma_pp:
        raise ErroDeValidacao("soma ponderada diverge do índice geral: {}".format(s))
    a = acumulados_anuais(largo, acum12)
    pior = float(a["diferenca"].abs().max())
    if pior > parametros.tolerancia_acumulado_pp:
        raise ErroDeValidacao("acumulado anual diverge em {:.2f} p.p.".format(pior))
    return {"completude": c, "soma_ponderada": s, "acumulados": a.to_dict("records")}
