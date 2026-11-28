import json

from ipca_setorial import pipeline
from ipca_setorial.__main__ import main
from ipca_setorial.config import DIR_BRUTO, MANIFESTO


def test_execucao_completa_grava_artefatos(tmp_path):
    r = pipeline.executar(dir_bruto=DIR_BRUTO, dir_tratado=tmp_path / "t",
                          dir_resultados=tmp_path / "r", manifesto=MANIFESTO,
                          gerar_figuras=True)
    assert r["meses"] == 168
    assert len(list((tmp_path / "r" / "figuras").glob("*.png"))) == 6
    assert json.loads((tmp_path / "r" / "resultados.json").read_text())["meses"] == 168


def test_cli_verificar_retorna_zero():
    assert main(["verificar"]) == 0
