"""Testes de regressão: cada número aqui aparece no texto do TCC (versão 1.29).

Se uma alteração no código mudar um resultado relatado, o teste falha e
indica qual tabela do trabalho deixou de ser reproduzida.
"""

import pytest

from ipca_setorial import analise, validacao
from ipca_setorial.config import PADRAO


def test_base_tem_168_meses_e_dez_series(base_real):
    _, largo, _, _ = base_real
    assert largo.shape == (168, 10)
    assert not largo.isna().any().any()


def test_validacao_da_base_apendice_a3(base_real):
    _, largo, pesos, acum = base_real
    v = validacao.validar(largo, pesos, acum, PADRAO)
    assert round(v["soma_ponderada"]["erro_medio"], 3) == 0.003
    assert round(v["soma_ponderada"]["erro_max"], 3) == 0.007
    difs = [a["diferenca"] for a in v["acumulados"]]
    assert sum(d != 0 for d in difs) == 1  # só 2022, com 0,01 p.p.


@pytest.mark.parametrize("grupo,media,dp,neg", [
    ("Educacao", 0.54, 1.41, 12), ("Transportes", 0.39, 1.02, 49),
    ("Comunicacao", 0.10, 0.45, 55), ("Despesas pessoais", 0.50, 0.39, 7),
    ("Indice geral", 0.46, 0.37, 12)])
def test_tabela_2_descritivas(base_real, grupo, media, dp, neg):
    d = analise.descritivas(base_real[1])
    assert round(d.loc[grupo, "media"], 2) == media
    assert round(d.loc[grupo, "desvio_padrao"], 2) == dp
    assert d.loc[grupo, "meses_negativos"] == neg


def test_tabela_2_medianas_arredondadas_pela_nbr_5891(base_real):
    # medianas com 5 exato na terceira casa (0,285; 0,355; 0,385; 0,515)
    d = analise.descritivas(base_real[1])
    med = {g: analise.formatar(d.loc[g, "mediana"]) for g in
           ("Artigos de residencia", "Transportes", "Vestuario", "Habitacao")}
    assert med == {"Artigos de residencia": "0.28", "Transportes": "0.36",
                   "Vestuario": "0.38", "Habitacao": "0.52"}


def test_tabela_3_estacionariedade(base_real):
    e = analise.estacionariedade(base_real[1])
    assert (e["conclusao"] == "estacionária").sum() == 5
    assert (e["conclusao"] == "ambíguo").sum() == 4
    assert e.loc["Despesas pessoais", "conclusao"] == "não estacionária"


@pytest.mark.parametrize("grupo,fs", [("Educacao", 0.93), ("Vestuario", 0.65),
                                      ("Saude e cuidados pessoais", 0.48),
                                      ("Habitacao", 0.12), ("Transportes", 0.11)])
def test_tabela_4_forca_sazonal(base_real, grupo, fs):
    comp = analise.componentes(base_real[1])[0]
    assert round(comp.loc[grupo, "forca_sazonalidade"], 2) == fs


def test_secao_5_4_correlacao(base_real):
    largo = base_real[1]
    grupos = [c for c in largo.columns if c != "Indice geral"]
    t, _ = analise.correlacao_pares(largo[grupos])
    r = analise.resumo_correlacao(t)
    assert r["pares"] == 36 and r["max_abs"] < 0.3 and round(r["media_abs"], 2) == 0.11


def test_tabela_6_participacao_na_variancia(base_real):
    _, largo, pesos, _ = base_real
    t, _ = analise.contribuicao(largo, pesos)
    assert round(t.loc["Transportes", "part_variancia"], 1) == 40.9
    tres = t.loc[["Transportes", "Alimentacao e bebidas", "Habitacao"]]
    assert round(tres["part_variancia"].sum(), 1) == 89.2
