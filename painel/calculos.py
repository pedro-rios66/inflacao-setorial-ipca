"""Cálculos do painel.

Todos os procedimentos estatísticos vêm do pacote ipca_setorial (módulo
analise), o mesmo que produziu as tabelas do TCC e que é verificado pela suíte
de testes do repositório. Este módulo apenas recorta as séries, aplica os
procedimentos e traduz as colunas para os rótulos exibidos na interface.
"""

import warnings

import numpy as np
import pandas as pd

from pacote import analise, consolidacao, validacao

warnings.filterwarnings("ignore")

GERAL = "Indice geral"
MIN_MESES = 24  # a decomposição sazonal exige ao menos dois ciclos anuais


def recortar(wide, longo, ini, fim):
    """Recorta as duas estruturas ao intervalo [ini, fim] (Timestamps)."""
    w = wide.loc[(wide.index >= ini) & (wide.index <= fim)]
    l = longo[(longo["data"] >= ini) & (longo["data"] <= fim)]
    return w, l


def _longas(wide):
    """Colunas com observações suficientes para STL e testes."""
    return wide[[c for c in wide.columns if wide[c].dropna().size >= MIN_MESES]]


# ------------------------------------------------------------------ descritivas
def descritivas(wide):
    d = analise.descritivas(wide)
    d.insert(5, "amplitude", d["maximo"] - d["minimo"])
    d = d.rename(columns={
        "media": "Média", "mediana": "Mediana", "desvio_padrao": "Desvio-padrão",
        "minimo": "Mínimo", "maximo": "Máximo", "amplitude": "Amplitude",
        "assimetria": "Assimetria", "curtose_excesso": "Curtose",
        "meses_negativos": "Meses negativos"})
    return d.round(3)


def extremos(wide):
    linhas = {}
    for c in wide.columns:
        s = wide[c].dropna()
        if s.empty:
            continue
        linhas[c] = {
            "Máximo (%)": round(float(s.max()), 2),
            "Mês do máximo": s.idxmax().strftime("%m/%Y"),
            "Mínimo (%)": round(float(s.min()), 2),
            "Mês do mínimo": s.idxmin().strftime("%m/%Y"),
        }
    return pd.DataFrame(linhas).T


# ------------------------------------------------------------ estacionariedade
def estacionariedade(wide):
    w = _longas(wide)
    if w.shape[1] == 0:
        return pd.DataFrame()
    e = analise.estacionariedade(w)
    return pd.DataFrame({
        "ADF (estatística)": e["adf_stat"].astype(float).round(3),
        "ADF (p-valor)": e["adf_p"].astype(float).round(4),
        "KPSS (estatística)": e["kpss_stat"].astype(float).round(3),
        "KPSS (p-valor)": e["kpss_p"].astype(float).round(4),
        "Conclusão": e["conclusao"],
        "Conclusão após dessazonalização": e["conclusao_dessaz"],
    })


# ------------------------------------------------------------------------- STL
def decompor(serie):
    """STL robusta de uma série mensal (parâmetros de ipca_setorial.config)."""
    return analise.decompor(serie)


def analise_stl(wide):
    """Forças, perfil sazonal e dependência temporal, com uma única decomposição."""
    w = _longas(wide)
    if w.shape[1] == 0:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    comp, perfis, resid, _ = analise.componentes(w)
    forcas = pd.DataFrame({
        "Força da tendência": comp["forca_tendencia"].astype(float).round(3),
        "Força da sazonalidade": comp["forca_sazonalidade"].astype(float).round(3),
        "Desvio do resíduo": comp["desvio_residuo"].astype(float).round(3),
        "Amplitude sazonal (p.p.)": comp["amplitude_sazonal"].astype(float).round(3),
        "Mês de pico": comp["mes_pico"].astype(int),
        "Mês de vale": comp["mes_vale"].astype(int),
    })
    perfis.columns = [int(m) for m in perfis.columns]
    dep, _ = analise.dependencia(w, resid)
    dep = pd.DataFrame({
        "ACF defasagem 1": dep["acf1"].astype(float).round(2),
        "ACF defasagem 12": dep["acf12"].astype(float).round(2),
        "Ljung-Box (p-valor)": dep["lb_p"].astype(float).round(3),
        "ACF 1 do resíduo": dep["acf1_resid"].astype(float).round(2),
        "Ljung-Box do resíduo (p-valor)": dep["lb_p_resid"].astype(float).round(3),
    })
    return forcas, perfis, dep


def forcas_stl(wide):
    """Compatibilidade: forças e perfil sazonal."""
    forcas, perfis, _ = analise_stl(wide)
    return forcas, perfis


def autocorrelacao(serie, nlags=13):
    return analise.autocorrelacoes(serie, nlags)


# ------------------------------------------------------------------ correlação
def correlacao(wide, grupos):
    return wide[grupos].corr().round(3)


def significancia_correlacao(wide, grupos):
    """Resumo da significância das correlações, nas séries e nos resíduos do STL."""
    w = _longas(wide[grupos])
    if w.shape[1] < 2:
        return None
    t, r_crit = analise.correlacao_pares(w)
    _, _, resid, _ = analise.componentes(w)
    tr, _ = analise.correlacao_pares(resid)
    return {"r_critico": float(r_crit), "n": int(len(w)),
            "series": analise.resumo_correlacao(t),
            "residuos": analise.resumo_correlacao(tr)}


def pares_extremos(corr, n=5):
    m = corr.where(np.triu(np.ones(corr.shape), 1).astype(bool)).stack()
    m = m.sort_values(ascending=False)
    top = [(a, b, round(float(v), 3)) for (a, b), v in m.head(n).items()]
    bot = [(a, b, round(float(v), 3)) for (a, b), v in m.tail(n).items()]
    return top, bot


# ---------------------------------------------------------------- contribuição
def contribuicao(wide, longo, grupos):
    """Peso médio, contribuição média e participação na variabilidade do índice."""
    pesos = consolidacao.pivotar(longo, "peso_mensal").reindex(wide.index)
    cols = [g for g in grupos if g in pesos.columns and g in wide.columns]
    t, _ = analise.contribuicao(wide[cols], pesos)
    tabela = pd.DataFrame({
        "Peso médio (%)": t["peso_medio"],
        "Contribuição média (p.p.)": t["contribuicao_media"],
        "Participação na variância (%)": t["part_variancia"],
        "Participação na covariância (%)": t["part_covariancia"],
    }).round(3)

    # a soma ponderada só reproduz o índice geral com os nove grupos presentes
    validado = None
    todos = [g for g in pesos.columns if g != GERAL]
    if GERAL in wide.columns and set(todos) <= set(cols):
        s = validacao.soma_ponderada(wide[todos + [GERAL]], pesos)
        validado = {"erro_medio": round(s["erro_medio"], 4),
                    "erro_max": round(s["erro_max"], 4)}
    return tabela, validado


# ------------------------------------------------------------- outras visões
def acumulado_ano(wide):
    """Acumulado por ano civil (apenas anos completos)."""
    linhas = {}
    for ano, bloco in wide.groupby(wide.index.year):
        if len(bloco) == 12:
            linhas[int(ano)] = ((1 + bloco / 100).prod() - 1).mul(100).round(2)
    return pd.DataFrame(linhas).T


def quebra_2020(wide):
    if (wide.index < "2020-01-01").sum() < 2 or (wide.index >= "2020-01-01").sum() < 2:
        return None
    q = analise.quebra(wide)
    return pd.DataFrame({
        "Média até 2019": q["media_pre"],
        "Média a partir de 2020": q["media_pos"],
        "Desvio até 2019": q["dp_pre"],
        "Desvio a partir de 2020": q["dp_pos"],
        "Razão dos desvios": q["razao"],
    }).round(3)
