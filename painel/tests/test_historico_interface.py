"""Interface do Histórico do IPCA (streamlit.testing), com as APIs oficiais simuladas.

Data de referência fixa (22/10/2026) e dados publicados até set/2026: a página abre
com jan/2026 a set/2026 (início do ano até o último mês publicado), e out/2026 ainda não foi publicado. Contas à mão:
IPCA 0,5% a.m.: em 9 meses (jan–set) 1,005^9 − 1 = 4,59%; em 12 meses = 6,17%; Selic 1% a.m. = 12,68%;
juro real = 1,126825 / 1,061678 − 1 = 6,14%; Alimentação 1% a.m. = 12,68%;
Comunicação −0,2% a.m. = 0,998^12 − 1 = −2,37%; Arroz 2% a.m. = 26,82%.
"""

from datetime import date
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import pagina_historico
from fontes_simuladas import ApiOficialSimulada
from historico.periodos import Mes

APP = str(Path(__file__).resolve().parents[1] / "app.py")


@pytest.fixture
def abrir(monkeypatch):
    def _abrir(**kw):
        api = ApiOficialSimulada(fim="2026-09", **kw)
        monkeypatch.setattr("historico.config.hoje", lambda: date(2026, 10, 22))
        monkeypatch.setattr(pagina_historico, "criar_sessao", lambda: api.sessao)
        st.cache_resource.clear()
        at = AppTest.from_file(APP, default_timeout=120).run()
        at.radio(key="visao").set_value("Histórico do IPCA").run()
        assert not at.exception, at.exception
        return at, api
    return _abrir


def textos(at):
    return " ".join([m.value for m in at.markdown] + [c.value for c in at.caption])


def metricas(at):
    return {m.label: m.value for m in at.metric}


def test_abre_do_inicio_do_ano_ao_ultimo_mes_publicado_e_as_secoes(abrir):
    at, _ = abrir()
    m = metricas(at)
    assert m["Acumulado de jan/2026 a set/2026"] == "+4,59%"
    assert m["Última observação publicada"] == "set/2026"
    assert m["Meses no período"] == "9"
    assert not any("ainda não foi publicado" in w.value for w in at.warning)  # fim = último mês
    assert (m["IPCA em 12 meses"], m["Selic em 12 meses"], m["Juro real"]) == \
        ("6,17%", "12,68%", "+6,14%")
    t = textos(at)
    assert "o IPCA subiu **4,59%**" in t
    assert "**Alimentação e bebidas** foi o grupo que mais subiu (9,37%)" in t
    assert "**Comunicação** o que menos subiu (−1,79%)" in t
    assert "tabela 7060" in t and "SGS 4390" in t and "consultado em" in t
    assert not at.error


def test_subitens_e_evolucao_do_preco(abrir):
    at, _ = abrir()
    at.session_state["h_grupo"] = "7170"
    at.run()
    t = textos(at)
    assert "Subitens do grupo · Alimentação e bebidas: 9,37%" in t
    assert "o que mais subiu foi **Arroz** (+19,51%)" in t
    assert "Massa semipreparada" in t  # fora do ranking, listada à parte
    at.session_state["h_subitem"] = "7173"
    at.run()
    t = textos(at)
    assert r"O que custava R\$ 100 em dez/2025 passou a custar **R\$ 119,51** em set/2026" in t
    assert "o IPCA geral foi de +4,59%" in t
    assert metricas(at)["Maior alta em um mês"] == "+2,00%"
    assert "não publica preços em reais" in t
    at.button(key="h_fechar_grupo").click().run()
    assert at.session_state["h_grupo"] is None and "Subitens do grupo" not in textos(at)


def test_periodo_antes_de_2020_e_inpc(abrir):
    at, _ = abrir()
    form = at.selectbox
    form[0].set_value("INPC")
    form[1].set_value(Mes(2019, 12))
    at.button[0].click().run()  # Consultar
    assert not at.exception
    t = textos(at)
    assert "grupos usa o IPCA" in t
    assert any("desde janeiro de 2020" in w.value for w in at.warning)
    assert "INPC em 12 meses" in metricas(at)


def test_selic_fora_do_ar_nao_derruba_as_outras_secoes(abrir):
    at, _ = abrir(falhar={"selic"})
    assert any("Selic" in e.value for e in at.error)
    assert "Acumulado de jan/2026 a set/2026" in metricas(at)
    assert "o IPCA subiu **4,59%**" in textos(at)


def test_ibge_fora_do_ar_usa_o_banco_central(abrir):
    at, _ = abrir(falhar={"ibge"})
    assert metricas(at)["Acumulado de jan/2026 a set/2026"] == "+4,59%"
    assert "Banco Central do Brasil — SGS" in textos(at)


def test_tudo_fora_do_ar_mostra_erros_sem_quebrar(abrir):
    at, _ = abrir(falhar={"ibge", "bcb", "selic", "grupos"})
    assert len(at.error) == 3 and not at.exception


def test_analise_setorial_continua_igual(abrir):
    at, _ = abrir()
    at.radio(key="visao").set_value("Análise setorial (TCC)").run()
    assert not at.exception and len(at.tabs) == 7


def test_periodo_invertido_mantem_a_consulta_anterior(abrir):
    at, _ = abrir()
    at.selectbox[1].set_value(Mes(2026, 9))
    at.selectbox[2].set_value(Mes(2026, 1))
    at.button[0].click().run()
    assert any("mês final deve ser igual ou posterior" in e.value for e in at.error)
    assert "Acumulado de jan/2026 a set/2026" in metricas(at)
