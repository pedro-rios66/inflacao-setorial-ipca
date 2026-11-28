from ipca_setorial import integridade
from ipca_setorial.config import DIR_BRUTO, MANIFESTO


def test_manifesto_confere_com_dados_versionados():
    assert integridade.verificar(DIR_BRUTO, MANIFESTO) == []


def test_alteracao_de_um_byte_e_detectada(tmp_path):
    (tmp_path / "a.json").write_text("[1]")
    integridade.gerar(tmp_path, tmp_path / "M")
    (tmp_path / "a.json").write_text("[2]")
    assert integridade.verificar(tmp_path, tmp_path / "M") == ["alterado: a.json"]
