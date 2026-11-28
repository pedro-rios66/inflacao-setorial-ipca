import numpy as np
import pandas as pd
import pytest
from conftest import largo_sintetico

from ipca_setorial import analise

IDX = pd.date_range("2012-01-01", periods=168, freq="MS")


def _sazonal(amplitude=2.0, ruido=0.1, semente=1):
    rng = np.random.default_rng(semente)
    return pd.Series(amplitude * np.sin(2 * np.pi * np.arange(168) / 12)
                     + rng.normal(0, ruido, 168), index=IDX)


def test_forca_sazonal_alta_em_serie_periodica_e_baixa_em_ruido():
    rng = np.random.default_rng(2)
    _, fs_saz = analise.forcas(analise.decompor(_sazonal()))
    _, fs_ruido = analise.forcas(analise.decompor(pd.Series(rng.normal(size=168), index=IDX)))
    assert fs_saz > 0.95 and fs_ruido < 0.3


def test_perfil_sazonal_localiza_pico_e_vale():
    s = pd.Series(np.where(IDX.month == 2, 4.0, 0.0), index=IDX)
    comp, perfis, _, _ = analise.componentes(pd.DataFrame({"x": s}))
    assert comp.loc["x", "mes_pico"] == 2


def test_ljung_box_distingue_ruido_branco_de_ar1():
    rng = np.random.default_rng(3)
    e = rng.normal(size=168)
    ar = np.zeros(168)
    for t in range(1, 168):
        ar[t] = 0.7 * ar[t - 1] + e[t]
    df = pd.DataFrame({"ruido": e, "ar1": ar}, index=IDX)
    _, _, resid, _ = analise.componentes(df)
    dep, banda = analise.dependencia(df, resid)
    assert dep.loc["ruido", "lb_p"] > 0.05
    assert dep.loc["ar1", "lb_p"] < 0.01 and dep.loc["ar1", "acf1"] > banda
    assert banda == pytest.approx(1.96 / np.sqrt(168))


def test_estacionariedade_classifica_passeio_aleatorio():
    rng = np.random.default_rng(4)
    df = pd.DataFrame({"estac": rng.normal(size=168),
                       "passeio": np.cumsum(rng.normal(size=168))}, index=IDX)
    est = analise.estacionariedade(df)
    assert est.loc["estac", "conclusao"] == "estacionária"
    assert est.loc["passeio", "conclusao"] == "não estacionária"


def test_correlacao_critica_e_bonferroni():
    rng = np.random.default_rng(5)
    df = pd.DataFrame(rng.normal(size=(168, 4)), index=IDX, columns=list("abcd"))
    df["d"] = df["a"] + 0.1 * rng.normal(size=168)
    t, r_crit = analise.correlacao_pares(df)
    assert r_crit == pytest.approx(0.1515, abs=1e-3)
    assert t.iloc[0][["a", "b"]].tolist() == ["a", "d"]
    assert bool(t.iloc[0]["significativa_bonferroni"])


def test_correlacao_cruzada_recupera_defasagem_conhecida():
    rng = np.random.default_rng(6)
    a = rng.normal(size=171)
    df = pd.DataFrame({"a": a[3:], "b": a[:-3]}, index=IDX)  # b repete a com 3 meses de atraso
    assert analise.maior_ccf(df)["defasagem"] == 3


def test_participacoes_somam_cem_por_cento():
    x, w = largo_sintetico()
    t, rho = analise.contribuicao(x, w)
    assert t["part_variancia"].sum() == pytest.approx(100)
    assert t["part_covariancia"].sum() == pytest.approx(100)
    assert -1 <= rho <= 1


def test_desvio_do_agregado_respeita_cota():
    x, w = largo_sintetico()
    c = analise.limite_desvio_agregado(x, w)
    assert c["observado"] <= c["cota"] and 0 < c["compensacao_pct"] < 100


def test_autocorrelacoes_limita_defasagens_e_detecta_sazonalidade():
    s = pd.Series(np.where(IDX.month == 2, 4.0, 0.0), index=IDX)
    a = analise.autocorrelacoes(s, nlags=13)
    assert len(a) == 13 and a[11] > 0.9
    assert len(analise.autocorrelacoes(s.iloc[:20], nlags=13)) == 9


def test_arredondamento_segue_nbr_5891():
    # 5 seguido de zeros: conserva o par, aumenta o ímpar
    assert [analise.arredondar(v) for v in (0.285, 0.355, 0.385, 0.515)] == [0.28, 0.36, 0.38, 0.52]
    assert analise.arredondar(-0.355) == -0.36
    assert (analise.arredondar(2.5, 0), analise.arredondar(3.5, 0)) == (2.0, 4.0)
    # demais casos: arredondamento usual; resíduo binário não interfere
    assert (analise.arredondar(0.3549), analise.arredondar(0.3551)) == (0.35, 0.36)
    assert analise.arredondar((0.35 + 0.36) / 2) == 0.36
    assert analise.formatar(0.4252) == "0.43" and analise.formatar(89.2049, 1) == "89.2"


def test_quebra_traz_media_e_desvio_dos_dois_periodos():
    x, _ = largo_sintetico()
    q = analise.quebra(x)
    assert {"media_pre", "media_pos", "dp_pre", "dp_pos", "razao"} <= set(q.columns)
