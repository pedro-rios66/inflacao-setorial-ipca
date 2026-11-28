import numpy as np
import pandas as pd
import pytest

from ipca_setorial import consolidacao


def test_codigo_de_indisponibilidade_vira_nulo(sintetica):
    df = consolidacao.normalizar(sintetica(["202001"], faltando=("202001", "63", "7766")), 7060)
    alvo = df[(df.variavel == "var_mensal") & (df.grupo == "Educacao")]
    assert alvo["valor"].isna().all()
    assert df["valor"].notna().sum() == 39


def test_consolidar_empilha_tabelas_e_detecta_sobreposicao(sintetica):
    brutos = {1419: sintetica(["201912"]), 7060: sintetica(["202001"])}
    longo = consolidacao.consolidar(brutos)
    assert set(longo.tabela_origem) == {1419, 7060} and len(longo) == 80
    with pytest.raises(ValueError, match="duplicadas"):
        consolidacao.consolidar({1419: sintetica(["202001"]), 7060: sintetica(["202001"])})


def test_pivotar_gera_indice_mensal_regular(sintetica):
    longo = consolidacao.consolidar({7060: sintetica(["202001", "202003"])})
    largo = consolidacao.pivotar(longo)
    assert largo.index.freqstr == "MS" and len(largo) == 3
    assert largo.loc["2020-02-01"].isna().all()  # mês faltante fica explícito


def test_recorte_e_fechado_nos_dois_extremos():
    idx = pd.date_range("2011-12-01", "2026-01-01", freq="MS")
    df = pd.DataFrame({"x": np.arange(len(idx))}, index=idx)
    r = consolidacao.recortar(df, "2012-01-01", "2025-12-01")
    assert r.index.min() == pd.Timestamp("2012-01-01")
    assert r.index.max() == pd.Timestamp("2025-12-01") and len(r) == 168
