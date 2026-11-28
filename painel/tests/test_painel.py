"""Testes do painel: cálculos, interface (streamlit.testing) e atualização pelo SIDRA.

Execução, a partir da pasta do painel:  python -m pytest tests
Nenhum teste acessa a rede: a API do SIDRA é simulada com as respostas brutas
gravadas em dados/.
"""

import hashlib
import json
import shutil
import sys
from pathlib import Path

import pandas as pd
import pytest

PAINEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAINEL))

import calculos as cal  # noqa: E402
import dados as dd  # noqa: E402
from pacote import extracao  # noqa: E402

APP = str(PAINEL / "app.py")


def _md5(p):
    return hashlib.md5(Path(p).read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def recorte_tcc():
    longo, wide = dd.ler_local()
    return cal.recortar(wide, longo, pd.Timestamp("2012-01-01"), pd.Timestamp("2025-12-31"))


# ------------------------------------------------------------------ cálculos
def test_calculos_reproduzem_o_tcc(recorte_tcc):
    w, l = recorte_tcc
    grupos = [c for c in w.columns if c != dd.GERAL]
    forcas, _, dep = cal.analise_stl(w)
    contrib, valid = cal.contribuicao(w, l, grupos)
    sig = cal.significancia_correlacao(w, grupos)
    assert round(forcas.loc["Educacao", "Força da sazonalidade"], 2) == 0.93
    assert round(contrib.loc["Transportes", "Participação na variância (%)"], 1) == 40.9
    assert sig["series"]["significativas"] == 9 and sig["series"]["significativas_bonferroni"] == 3
    assert round(dep.loc["Transportes", "ACF 1 do resíduo"], 2) == 0.37
    assert valid["erro_medio"] < 0.005


# ------------------------------------------------------------------ interface
def _app():
    from streamlit.testing.v1 import AppTest
    return AppTest.from_file(APP, default_timeout=180).run()


def test_painel_abre_com_sete_abas_sem_erros():
    at = _app()
    assert not at.exception
    assert len(at.tabs) == 7
    assert "Pares significativos" in [m.label for m in at.metric]


def test_selecoes_de_grupo_e_periodo():
    at = _app()
    at.select_slider[0].set_value((2012, 2025)).run()
    assert not at.exception
    at.multiselect[0].set_value(["Educacao"]).run()
    assert not at.exception
    assert any("ao menos dois grupos" in i.value for i in at.info)
    at.checkbox[0].uncheck().run()
    assert not at.exception


def test_recorte_curto_avisa_sem_quebrar():
    at = _app()
    at.select_slider[0].set_value((2025, 2025)).run()
    assert not at.exception
    assert any("24" in w.value for w in at.warning)


# ------------------------------------------------------------------ atualização
class _Resp:
    def __init__(self, dados):
        self.dados = dados

    def raise_for_status(self):
        pass

    def json(self):
        return self.dados


class _SessaoSIDRA:
    """Simula a API devolvendo as respostas brutas gravadas (ou falhando)."""

    def __init__(self, brutos, falhar=False):
        self.brutos, self.falhar = brutos, falhar

    def get(self, url, timeout):
        if self.falhar:
            raise ConnectionError("SIDRA indisponível")
        return _Resp(self.brutos[1419 if "/t/1419/" in url else 7060])


@pytest.fixture
def copia_dados(tmp_path, monkeypatch):
    destino = tmp_path / "dados"
    shutil.copytree(dd.DIR_DADOS, destino)
    monkeypatch.setattr(dd, "DIR_DADOS", str(destino))
    monkeypatch.setattr(dd, "CSV_LONGO", str(destino / "ipca_grupos.csv"))
    monkeypatch.setattr(dd, "CSV_WIDE", str(destino / "ipca_grupos_wide.csv"))
    brutos = {t: json.loads(Path(extracao.caminho_bruto(destino, t)).read_text(encoding="utf-8"))
              for t in (1419, 7060)}
    return destino, brutos


def test_atualizacao_regrava_base_identica(copia_dados):
    destino, brutos = copia_dados
    _, antes = dd.ler_local()
    rel = dd.atualizar_do_sidra(sessao=_SessaoSIDRA(brutos), espera=0)
    _, depois = dd.ler_local()
    pd.testing.assert_frame_equal(antes, depois)
    assert rel["n_series"] == 10 and not rel["meses_ausentes"]


@pytest.mark.parametrize("caso", ["rede", "incompleta"])
def test_falha_na_atualizacao_preserva_a_base(copia_dados, caso):
    destino, brutos = copia_dados
    if caso == "incompleta":
        brutos[7060] = [d for d in brutos[7060] if d.get("D4C") != "7766"]
    arquivos = [destino / "ipca_grupos.csv", destino / "ipca_grupos_wide.csv"]
    antes = [_md5(a) for a in arquivos]
    with pytest.raises(Exception):
        dd.atualizar_do_sidra(sessao=_SessaoSIDRA(brutos, falhar=caso == "rede"),
                              tentativas=1, espera=0)
    assert [_md5(a) for a in arquivos] == antes


# ------------------------------------------------------------------ filtro de grupos
def test_filtro_de_grupos_todos_e_avulsos():
    at = _app()
    f = at.multiselect(key="grupos")
    assert f.value == ["__todos__"]  # abre com «Todos»
    assert at.multiselect(key="grupos").options[0] == "Todos"
    f.set_value(["__todos__", "Educacao"]).run()  # adicionar um grupo tira «Todos»
    assert not at.exception
    assert at.multiselect(key="grupos").value == ["Educacao"]
    at.multiselect(key="grupos").set_value(["Educacao", "Transportes"]).run()
    assert at.multiselect(key="grupos").value == ["Educacao", "Transportes"]
    assert any("Pares significativos" == m.label for m in at.metric)
    at.multiselect(key="grupos").set_value(["Educacao", "Transportes", "__todos__"]).run()
    assert at.multiselect(key="grupos").value == ["__todos__"]  # «Todos» volta a valer
    at.multiselect(key="grupos").set_value([]).run()
    assert any("ao menos um grupo" in i.value for i in at.info)


def test_marcar_os_nove_grupos_vira_todos():
    at = _app()
    grupos = [o for o in at.multiselect(key="grupos").options if o != "Todos"]
    assert len(grupos) == 9
    at.multiselect(key="grupos").set_value(["Educacao"]).run()
    at.multiselect(key="grupos").set_value(
        [c for c in pd.read_csv(dd.CSV_WIDE, nrows=1).columns if c not in ("data", dd.GERAL)]).run()
    assert at.multiselect(key="grupos").value == ["__todos__"]


# ------------------------------------------------------------------ tema claro/escuro
def test_paleta_acompanha_o_tema(monkeypatch, recorte_tcc):
    import graficos as gr
    w, _ = recorte_tcc
    assert gr.C() is gr.CLARO  # fora de uma sessão do Streamlit, vale o tema claro
    claro = gr.series_mensais(w, ["Indice geral", "Educacao"])
    monkeypatch.setattr(gr, "modo", lambda: "dark")
    escuro = gr.series_mensais(w, ["Indice geral", "Educacao"])
    assert claro.data[0].line.color == gr.CLARO.CORES["Indice geral"]
    assert escuro.data[0].line.color == gr.ESCURO.CORES["Indice geral"]
    assert escuro.data[1].line.color == gr.ESCURO.CORES["Educacao"]
    # fundo transparente: quem pinta é o tema do Streamlit, que troca sem refazer o gráfico
    assert escuro.layout.paper_bgcolor == "rgba(0,0,0,0)"


def test_tema_configurado_nos_dois_modos():
    import tomllib
    cfg = tomllib.loads((PAINEL / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert cfg["theme"]["light"]["base"] == "light" and cfg["theme"]["dark"]["base"] == "dark"
