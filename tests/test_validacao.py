import pandas as pd
import pytest
from conftest import largo_sintetico

from ipca_setorial import validacao
from ipca_setorial.config import GERAL, PADRAO


def test_soma_ponderada_exata_em_base_coerente():
    x, w = largo_sintetico()
    assert validacao.soma_ponderada(x, w)["erro_max"] < 1e-12


def test_completude_aponta_mes_ausente():
    x, _ = largo_sintetico(24)
    falha = x.drop(pd.Timestamp("2012-05-01"))
    assert validacao.completude(falha)["meses_ausentes"] == ["2012-05-01"]


def test_validar_rejeita_indice_geral_inconsistente():
    x, w = largo_sintetico()
    x.loc["2013-03-01", GERAL] += 0.5
    acum = pd.DataFrame({GERAL: 0.0}, index=x.index)
    with pytest.raises(validacao.ErroDeValidacao, match="soma ponderada"):
        validacao.validar(x, w, acum, PADRAO)


def test_acumulado_anual_compoe_variacoes():
    idx = pd.date_range("2020-01-01", periods=12, freq="MS")
    x = pd.DataFrame({GERAL: [1.0] * 12}, index=idx)
    acum = pd.DataFrame({GERAL: [12.68] * 12}, index=idx)
    r = validacao.acumulados_anuais(x, acum)
    assert r.loc[0, "calculado"] == 12.68 and r.loc[0, "diferenca"] == 0
