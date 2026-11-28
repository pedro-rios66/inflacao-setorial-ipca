import pytest

from ipca_setorial import extracao


def test_url_contem_tabela_variaveis_e_grupos():
    url = extracao.montar_url(7060, "all")
    assert url.startswith("https://apisidra.ibge.gov.br/values/t/7060/n1/all/v/")
    assert "/v/63,66,69,2265/" in url
    assert url.endswith("/c315/7169,7170,7445,7486,7558,7625,7660,7712,7766,7786")


def test_resposta_valida_devolve_numero_de_observacoes(sintetica):
    assert extracao.verificar_resposta(sintetica(["202001"])) == 40


@pytest.mark.parametrize("dados", [[], {}, [{"V": "Valor"}]])
def test_resposta_vazia_ou_malformada_e_rejeitada(dados):
    with pytest.raises(extracao.ErroDeExtracao):
        extracao.verificar_resposta(dados)


def test_resposta_sem_um_grupo_e_rejeitada(sintetica):
    dados = [d for d in sintetica(["202001"]) if d.get("D4C") != "7766"]
    with pytest.raises(extracao.ErroDeExtracao, match="7766"):
        extracao.verificar_resposta(dados)


class _Resposta:
    def __init__(self, dados, erro=None):
        self._dados, self._erro = dados, erro

    def raise_for_status(self):
        if self._erro:
            raise self._erro

    def json(self):
        return self._dados


class _SessaoInstavel:
    """Falha nas primeiras n requisições, depois responde normalmente."""

    def __init__(self, dados, falhas):
        self.dados, self.falhas, self.chamadas = dados, falhas, 0

    def get(self, url, timeout):
        self.chamadas += 1
        if self.chamadas <= self.falhas:
            return _Resposta(None, ConnectionError("indisponível"))
        return _Resposta(self.dados)


def test_baixar_repete_apos_falha_transitoria(sintetica):
    sessao = _SessaoInstavel(sintetica(["202001"]), falhas=2)
    dados = extracao.baixar(7060, "all", sessao=sessao, tentativas=3, espera=0)
    assert sessao.chamadas == 3 and len(dados) == 41


def test_baixar_desiste_apos_esgotar_tentativas(sintetica):
    sessao = _SessaoInstavel(sintetica(["202001"]), falhas=5)
    with pytest.raises(extracao.ErroDeExtracao, match="3 tentativas"):
        extracao.baixar(7060, "all", sessao=sessao, tentativas=3, espera=0)


def test_extrair_grava_bruto_e_relê(tmp_path, sintetica):
    sessao = _SessaoInstavel(sintetica(["201201", "202001"]), falhas=0)
    gravados = extracao.extrair_tudo(tmp_path, sessao=sessao)
    assert set(gravados) == {1419, 7060}
    assert set(extracao.ler_bruto(tmp_path)) == {1419, 7060}
