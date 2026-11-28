"""Procedimentos estatísticos. Funções puras: recebem séries, devolvem tabelas."""

import itertools
import warnings
from decimal import ROUND_HALF_EVEN, Decimal

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.diagnostic import acorr_ljungbox
from statsmodels.tsa.seasonal import STL
from statsmodels.tsa.stattools import acf, adfuller, kpss

from .config import GERAL, PADRAO


# --------------------------------------------------------------- arredondamento
def arredondar(valor, casas=2):
    """Arredonda conforme a ABNT NBR 5891.

    Quando o primeiro algarismo abandonado é 5 seguido apenas de zeros, o último
    algarismo conservado permanece se for par e aumenta uma unidade se for ímpar
    (0,285 -> 0,28; 0,355 -> 0,36); nos demais casos vale o arredondamento usual.
    O valor passa antes por dez casas decimais, o que elimina o resíduo da
    representação binária (0,355 é guardado como 0,35499999...).
    """
    exato = Decimal(format(float(valor), ".10f"))
    return float(exato.quantize(Decimal(1).scaleb(-casas), rounding=ROUND_HALF_EVEN))


def formatar(valor, casas=2):
    """Texto do valor arredondado pela NBR 5891, com o número de casas pedido."""
    return "{:.{}f}".format(arredondar(valor, casas), casas)


# ------------------------------------------------------------------ descritivas
def descritivas(largo):
    d = pd.DataFrame({
        "media": largo.mean(),
        "mediana": largo.median(),
        "desvio_padrao": largo.std(),
        "minimo": largo.min(),
        "maximo": largo.max(),
        "assimetria": largo.apply(lambda s: stats.skew(s.dropna())),
        "curtose_excesso": largo.apply(lambda s: stats.kurtosis(s.dropna(), fisher=True)),
        "meses_negativos": (largo < 0).sum(),
    })
    return d.sort_values("desvio_padrao", ascending=False)


def limite_desvio_agregado(largo, pesos):
    """Cota superior para o desvio do índice: média ponderada dos desvios dos grupos.

    Para X = soma(w_i X_i), dp(X) <= soma(w_i dp(X_i)) (desigualdade triangular
    da norma L2). A diferença entre a cota e o desvio observado mede quanto da
    volatilidade setorial é compensada na agregação.
    """
    grupos = [c for c in largo.columns if c != GERAL]
    w = pesos[grupos].mean() / 100.0
    cota = float((w * largo[grupos].std()).sum())
    obs = float(largo[GERAL].std())
    return {"cota": cota, "observado": obs, "compensacao_pct": 100 * (1 - obs / cota)}


# ------------------------------------------------------------ estacionariedade
def _classificar(p_adf, p_kpss, alfa):
    ru = p_adf < alfa      # rejeita raiz unitária
    est = p_kpss < alfa    # rejeita estacionariedade
    if ru and not est:
        return "estacionária"
    if not ru and est:
        return "não estacionária"
    return "ambíguo"


def estacionariedade(largo, parametros=PADRAO):
    """ADF (defasagem por AIC) e KPSS (constante), na série e na dessazonalizada.

    A segunda aplicação remove o componente sazonal estimado pelo STL antes do
    ADF. Se a ambiguidade desaparece, ela era devida à sazonalidade.
    """
    linhas = {}
    for c in largo.columns:
        s = largo[c].dropna()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            a = adfuller(s, autolag="AIC")
            k = kpss(s, regression="c", nlags="auto")
            sa = s - decompor(s, parametros).seasonal
            a2 = adfuller(sa, autolag="AIC")
            k2 = kpss(sa, regression="c", nlags="auto")
        linhas[c] = {
            "adf_stat": float(a[0]), "adf_p": float(a[1]),
            "kpss_stat": float(k[0]), "kpss_p": float(k[1]),
            "conclusao": _classificar(a[1], k[1], parametros.alfa),
            "adf_p_dessaz": float(a2[1]), "kpss_p_dessaz": float(k2[1]),
            "conclusao_dessaz": _classificar(a2[1], k2[1], parametros.alfa),
        }
    return pd.DataFrame(linhas).T


# -------------------------------------------------------------------------- STL
def decompor(serie, parametros=PADRAO):
    return STL(serie.dropna(), period=parametros.periodo_sazonal,
               robust=parametros.stl_robusta).fit()


def forcas(resultado):
    """Força da tendência e da sazonalidade (Hyndman; Athanasopoulos, 2021)."""
    vr = np.var(resultado.resid, ddof=1)
    ft = max(0.0, 1 - vr / np.var(resultado.trend + resultado.resid, ddof=1))
    fs = max(0.0, 1 - vr / np.var(resultado.seasonal + resultado.resid, ddof=1))
    return ft, fs


def componentes(largo, parametros=PADRAO):
    """Medidas por série a partir da decomposição STL."""
    linhas, perfis, residuos, tendencias = {}, {}, {}, {}
    for c in largo.columns:
        r = decompor(largo[c], parametros)
        ft, fs = forcas(r)
        perfil = r.seasonal.groupby(r.seasonal.index.month).mean()
        t = r.trend
        linhas[c] = {
            "forca_tendencia": ft, "forca_sazonalidade": fs,
            "desvio_residuo": float(np.std(r.resid, ddof=1)),
            "amplitude_sazonal": float(perfil.max() - perfil.min()),
            "mes_pico": int(perfil.idxmax()), "mes_vale": int(perfil.idxmin()),
            "tendencia_min": float(t.min()), "tendencia_max": float(t.max()),
            "tendencia_data_max": str(t.idxmax().date()),
            "tendencia_amplitude": float(t.max() - t.min()),
        }
        perfis[c] = perfil
        residuos[c] = r.resid
        tendencias[c] = t
    return (pd.DataFrame(linhas).T, pd.DataFrame(perfis).T,
            pd.DataFrame(residuos), pd.DataFrame(tendencias))


# ------------------------------------------------------- dependência temporal
def dependencia(largo, residuos, parametros=PADRAO):
    """ACF nas defasagens 1 e 12 e teste de Ljung-Box na série e no resíduo do STL.

    Na série, a Ljung-Box mede a persistência total; no resíduo, indica se resta
    estrutura temporal não capturada por tendência e sazonalidade.
    """
    lag = parametros.defasagens_ljung_box[0]
    linhas = {}
    for c in largo.columns:
        s = largo[c].dropna()
        r = residuos[c].dropna()
        a = acf(s, nlags=lag)
        ar = acf(r, nlags=lag)
        lb = acorr_ljungbox(s, lags=[lag])
        lbr = acorr_ljungbox(r, lags=[lag])
        linhas[c] = {
            "acf1": float(a[1]), "acf12": float(a[12]),
            "lb_p": float(lb["lb_pvalue"].iloc[0]),
            "acf1_resid": float(ar[1]),
            "lb_p_resid": float(lbr["lb_pvalue"].iloc[0]),
        }
    banda = 1.96 / np.sqrt(len(largo))
    return pd.DataFrame(linhas).T, banda


def autocorrelacoes(serie, nlags=13):
    """ACF da série nas defasagens 1..nlags (limitada à metade da série)."""
    s = serie.dropna()
    return acf(s, nlags=min(nlags, len(s) // 2 - 1))[1:]


# ---------------------------------------------------------------- correlação
def correlacao_pares(df, alfa=PADRAO.alfa):
    """Correlação de Pearson por par, com p-valor e correção de Bonferroni."""
    n = len(df)
    linhas = []
    pares = list(itertools.combinations(df.columns, 2))
    for a, b in pares:
        r, p = stats.pearsonr(df[a], df[b])
        linhas.append({"a": a, "b": b, "r": float(r), "p": float(p)})
    t = pd.DataFrame(linhas)
    t["significativa"] = t["p"] < alfa
    t["significativa_bonferroni"] = t["p"] < alfa / len(pares)
    limiar = stats.t.ppf(1 - alfa / 2, n - 2)
    r_crit = limiar / np.sqrt(n - 2 + limiar ** 2)
    return t.sort_values("r", key=np.abs, ascending=False).reset_index(drop=True), r_crit


def resumo_correlacao(tabela):
    return {
        "pares": int(len(tabela)),
        "max_abs": float(tabela["r"].abs().max()),
        "media_abs": float(tabela["r"].abs().mean()),
        "significativas": int(tabela["significativa"].sum()),
        "significativas_bonferroni": int(tabela["significativa_bonferroni"].sum()),
    }


def correlacao_cruzada(df, a, b, max_lag=PADRAO.defasagens_ccf):
    """corr(a_t, b_{t+k}) para k = 0..max_lag: a antecede b em k meses."""
    return {k: float(df[a].iloc[:len(df) - k].reset_index(drop=True)
                     .corr(df[b].iloc[k:].reset_index(drop=True)))
            for k in range(max_lag + 1)}


def maior_ccf(df, max_lag=PADRAO.defasagens_ccf):
    melhor = (None, None, 0, 0.0)
    for a, b in itertools.permutations(df.columns, 2):
        for k, v in correlacao_cruzada(df, a, b, max_lag).items():
            if k > 0 and abs(v) > abs(melhor[3]):
                melhor = (a, b, k, v)
    return {"de": melhor[0], "para": melhor[1], "defasagem": melhor[2], "r": melhor[3]}


# ---------------------------------------------------------------- contribuição
def contribuicao(largo, pesos):
    """Participação de cada grupo na variabilidade do índice.

    c_it = w_it x_it / 100. Duas medidas:
      - participação na variância:   Var(c_i) / soma_j Var(c_j)
      - participação na covariância: Cov(c_i, X) / Var(X), com X = soma_j c_j;
        soma exatamente 100% porque Var(X) = soma_i Cov(c_i, X).
    """
    grupos = [c for c in largo.columns if c != GERAL]
    c = largo[grupos] * pesos[grupos] / 100.0
    x = c.sum(axis=1)
    v = c.var()
    cov = c.apply(lambda col: col.cov(x))
    t = pd.DataFrame({
        "peso_medio": pesos[grupos].mean(),
        "contribuicao_media": c.mean(),
        "part_variancia": 100 * v / v.sum(),
        "part_covariancia": 100 * cov / x.var(),
    }).sort_values("part_variancia", ascending=False)
    rho = (float(stats.spearmanr(t["part_variancia"], t["part_covariancia"])[0])
           if len(t) >= 3 else float("nan"))
    return t, rho


# ---------------------------------------------------------------- quebra 2020
def quebra(largo, data="2020-01-01"):
    pre, pos = largo[largo.index < data], largo[largo.index >= data]
    return pd.DataFrame({"media_pre": pre.mean(), "media_pos": pos.mean(),
                         "dp_pre": pre.std(), "dp_pos": pos.std(),
                         "razao": pos.std() / pre.std()})
