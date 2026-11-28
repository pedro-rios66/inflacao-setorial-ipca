"""Histórico do IPCA: regras de cálculo, leitura das fontes e serviço.

Os valores esperados foram calculados à parte (contas ao lado), sem usar o código
testado. Os casos reproduzem os testes do Salário Real; nenhum teste usa a rede.
"""

import json
from decimal import Decimal
from pathlib import Path

import pytest
import requests

from fontes_simuladas import (ApiOficialSimulada, Resposta, SessaoFalsa, payload_ibge,
                              payload_sgs, ym)
from historico import apresentacao as ap
from historico.erros import (DadosInvalidosDaFonte, EntradaInvalida, FonteIndisponivel,
                             IndiceNaoPublicado, SerieIncompleta)
from historico.fontes import FonteBCB, FonteGruposIBGE, FonteIBGE, FonteSelic
from historico.indicadores import (SerieGrupo, grupos_no_periodo, historico_subitem,
                                   juros_12m, subitens_no_periodo)
from historico.inflacao import (ErroValidacaoSerie, Observacao, SerieInflacao, acumulado,
                                ler_decimal)
from historico.periodos import intervalo
from historico.servico import CacheTTL, ServicoHistorico, criar_servico

D = Decimal
HOJE = lambda: __import__("datetime").date(2026, 10, 22)  # noqa: E731


def serie(linhas, indice="IPCA"):
    return SerieInflacao(indice, [Observacao(ym(m), D(v), D(i) if i else None)
                                  for m, v, i in linhas])


# série sintética: 0% em out/25, 1% em nov e dez, −0,5% em jan/26, 0,5% em fev, 2% em mar
LINHAS = [("2025-10", "0.00", "1000.00"), ("2025-11", "1.00", "1010.00"),
          ("2025-12", "1.00", "1020.10"), ("2026-01", "-0.50", "1015.00"),
          ("2026-02", "0.50", "1020.08"), ("2026-03", "2.00", "1040.48")]
COM_INDICE = serie(LINHAS)
SEM_INDICE = serie([(m, v, None) for m, v, _ in LINHAS])


# ===================================================================== acumulado
def test_acumulado_usa_razao_de_indices_incluindo_o_primeiro_mes():
    a = acumulado(COM_INDICE, ym("2025-11"), ym("2025-12"))
    assert a.metodo == "razao_de_indices"
    assert a.fator == D("1020.10") / D("1000.00")  # I(dez) / I(out)


def test_acumulado_compoe_sem_numero_indice_e_nao_soma():
    a = acumulado(SEM_INDICE, ym("2025-11"), ym("2026-01"))
    assert a.metodo == "composicao_mensal"
    assert a.fator == D("1.01") * D("1.01") * D("0.995")  # 1,0149995, e não 1,015
    assert a.fator != D("1") + (D("1") + D("1") - D("0.5")) / 100


def test_composicao_e_razao_de_indices_coincidem_salvo_arredondamento():
    a = acumulado(COM_INDICE, ym("2025-11"), ym("2026-03")).fator
    b = acumulado(SEM_INDICE, ym("2025-11"), ym("2026-03")).fator
    assert b == D("1.01") * D("1.01") * D("0.995") * D("1.005") * D("1.02")  # 1,0404755
    assert abs(a - b) < D("0.00001")


def test_acumulado_no_inicio_da_serie_compoe():
    a = acumulado(COM_INDICE, ym("2025-10"), ym("2025-11"))  # não há mês anterior a out/25
    assert a.metodo == "composicao_mensal" and a.fator == D("1.01")


def test_acumulado_periodo_invertido():
    with pytest.raises(EntradaInvalida):
        acumulado(COM_INDICE, ym("2026-03"), ym("2025-11"))


def test_mes_nao_publicado_e_erro_explicito():
    with pytest.raises(IndiceNaoPublicado) as exc:
        acumulado(COM_INDICE, ym("2026-01"), ym("2026-04"))
    assert "2026-03" in exc.value.mensagem  # informa a última observação disponível


def test_mes_antes_do_inicio_da_serie():
    with pytest.raises(SerieIncompleta):
        acumulado(COM_INDICE, ym("2020-01"), ym("2026-03"))


def test_lacuna_no_meio_sem_numero_indice():
    s = serie([(m, v, None) for m, v, _ in LINHAS if m != "2025-12"])
    with pytest.raises(SerieIncompleta) as exc:
        acumulado(s, ym("2025-11"), ym("2026-02"))
    assert "2025-12" in exc.value.mensagem
    assert s.faltando(ym("2025-10"), ym("2026-03")) == [ym("2025-12")]


def test_duplicatas_identicas_unidas_e_divergentes_recusadas():
    o = Observacao(ym("2026-01"), D("0.33"), D("100"))
    assert len(SerieInflacao("IPCA", [o, o]).observacoes) == 1
    with pytest.raises(ErroValidacaoSerie):
        SerieInflacao("IPCA", [Observacao(ym("2026-01"), D("0.33")),
                               Observacao(ym("2026-01"), D("0.34"))])


def test_serie_ordenada_e_valores_impossiveis():
    s = SerieInflacao("IPCA", [Observacao(ym("2026-02"), D("1")), Observacao(ym("2026-01"), D("1"))])
    assert [o.mes for o in s.observacoes] == [ym("2026-01"), ym("2026-02")]
    with pytest.raises(ErroValidacaoSerie):
        SerieInflacao("IPCA", [Observacao(ym("2026-01"), D("-100"))])
    with pytest.raises(ErroValidacaoSerie):
        SerieInflacao("IPCA", [Observacao(ym("2026-01"), D("0.1"), D("0"))])


@pytest.mark.parametrize("bruto", ["abc", "NaN", "Infinity", "", None, 0.5])
def test_valores_invalidos_recusados(bruto):
    with pytest.raises(ErroValidacaoSerie):
        ler_decimal(bruto, "teste")


def test_serie_vazia():
    s = SerieInflacao("IPCA", [])
    assert s.ultimo_mes is None
    with pytest.raises(IndiceNaoPublicado):
        acumulado(s, ym("2026-01"), ym("2026-01"))


# ===================================================================== juros
def constante(inicio, fim, taxa):
    linhas, idx = [], D("1000")
    for i, m in enumerate(intervalo(ym(inicio), ym(fim))):
        if i:
            idx *= 1 + D(taxa) / 100
        linhas.append((str(m), taxa, str(idx)))
    return serie(linhas)


IPCA_05 = constante("2025-03", "2026-03", "0.50")
SELIC_1 = {m: D("1.0") for m in intervalo(ym("2025-01"), ym("2026-03"))}


def test_juro_real_pela_equacao_de_fisher_e_nao_pela_diferenca():
    pts = juros_12m(IPCA_05, SELIC_1, ym("2026-01"), ym("2026-03"))
    # a série começa em mar/25: só fev e mar/26 têm 12 meses completos
    assert [str(p.mes) for p in pts] == ["2026-02", "2026-03"]
    p = pts[-1]
    assert ap.arred(p.inflacao_12m) == D("6.17")  # 1,005^12 − 1 = 6,1678%
    assert ap.arred(p.selic_12m) == D("12.68")  # 1,01^12 − 1 = 12,6825%
    # 1,126825 ÷ 1,061678 − 1 = 6,1363%, e não 12,68 − 6,17 = 6,51
    assert ap.arred(p.juro_real_12m) == D("6.14")


def test_mes_sem_doze_meses_de_selic_fica_de_fora():
    selic = {m: v for m, v in SELIC_1.items() if str(m) != "2025-08"}
    assert juros_12m(IPCA_05, selic, ym("2026-03"), ym("2026-03")) == []


# ===================================================================== grupos
def grupo(codigo, nome, taxa, peso="10", meses=("2026-01", "2026-03")):
    ms = intervalo(ym(meses[0]), ym(meses[1]))
    return SerieGrupo(codigo, nome, {m: D(taxa) for m in ms}, {m: D(peso) for m in ms})


def test_grupos_ordenados_e_comparados_ao_indice_geral():
    geral = grupo("7169", "Índice geral", "0.5", "100")
    b = grupos_no_periodo(geral, [grupo("7625", "Transportes", "0.0", "20.2"),
                                  grupo("7170", "Alimentação e bebidas", "1.0", "21.5"),
                                  grupo("7558", "Vestuário", "0.5")],
                          ym("2026-01"), ym("2026-03"))
    assert ap.arred(b.geral) == D("1.51")  # 1,005^3 − 1 = 1,5075%
    assert [g.nome for g in b.grupos] == ["Alimentação e bebidas", "Vestuário", "Transportes"]
    alim = b.grupos[0]
    assert ap.arred(alim.percentual) == D("3.03")  # 1,01^3 − 1 = 3,0301%
    assert ap.arred(alim.vs_geral_pp) == D("1.52")  # 3,0301 − 1,5075
    assert alim.peso == D("21.5")  # peso do mês final
    assert b.grupos[-1].percentual == 0


def test_grupo_sem_um_mes_e_erro():
    quebrado = grupo("7170", "Alimentação e bebidas", "1.0")
    del quebrado.variacao[ym("2026-02")]
    with pytest.raises(SerieIncompleta):
        grupos_no_periodo(grupo("7169", "Índice geral", "0.5"), [quebrado],
                          ym("2026-01"), ym("2026-03"))


def test_subitens_ranqueados_e_incompletos_listados_a_parte():
    linhas = [("1101002", "Cereais", "Arroz", grupo("7173", "Arroz", "2", "0.45")),
              ("1101004", "Cereais", "Feijão - mulatinho", grupo("7174", "Feijão", "-1")),
              ("1103055", "Massas", "Massa semipreparada",
               grupo("107608", "Massa", "1", meses=("2026-02", "2026-03")))]
    r = subitens_no_periodo(linhas, D("1.5075125"), ym("2026-01"), ym("2026-03"))
    arroz, feijao = r.subitens
    assert ap.arred(arroz.percentual) == D("6.12")  # 1,02^3 − 1 = 6,1208%
    assert ap.arred(feijao.percentual) == D("-2.97")  # 0,99^3 − 1 = −2,9701%
    assert ap.arred(arroz.vs_geral_pp) == D("4.61")  # 6,1208 − 1,5075
    assert arroz.peso == D("0.45") and arroz.item == "Cereais"
    assert r.incompletos == ("Massa semipreparada",)  # criada em fev: sem estimativa


def test_indice_base_100_do_subitem():
    ms = intervalo(ym("2026-01"), ym("2026-03"))
    item = SerieGrupo("7173", "Arroz", dict(zip(ms, [D("10"), D("-5"), D("2")])), {})
    geral = SerieGrupo("7169", "Índice geral", {m: D("0.5") for m in ms}, {})
    h = historico_subitem(item, geral, ym("2026-01"), ym("2026-03"))
    assert [str(p.mes) for p in h.pontos] == ["2025-12", "2026-01", "2026-02", "2026-03"]
    assert h.pontos[0].indice == 100 and h.pontos[0].variacao is None
    # 100 × 1,10 = 110; × 0,95 = 104,5; × 1,02 = 106,59
    assert [p.indice for p in h.pontos[1:]] == [D("110"), D("104.5"), D("106.59")]
    assert ap.arred(h.percentual) == D("6.59")
    assert ap.arred(h.pontos[-1].indice_geral) == D("101.51")  # 100 × 1,005^3
    assert h.maior_alta == (ym("2026-01"), D("10"))
    assert h.maior_queda == (ym("2026-02"), D("-5"))


def test_indice_do_subitem_incompleto_e_erro():
    ms = intervalo(ym("2026-02"), ym("2026-03"))
    with pytest.raises(SerieIncompleta):
        historico_subitem(SerieGrupo("107608", "Massa", {m: D("1") for m in ms}, {}),
                          SerieGrupo("7169", "Geral", {m: D("0.5") for m in ms}, {}),
                          ym("2026-01"), ym("2026-03"))


# ===================================================================== fontes
def test_ibge_le_indice_e_variacao_e_ignora_mes_nao_publicado():
    s = SessaoFalsa(lambda u, p: Resposta(200, payload_ibge(
        {"202608": "7632.6100000000000", "202609": "7695.8200000000000", "202610": "..."},
        {"202608": "-0.32", "202609": "0.82", "202610": "..."})))
    r = FonteIBGE(s, hoje=HOJE).buscar("IPCA")
    url, params = s.pedidos[0]
    assert "/agregados/1737/periodos/199412-202610/variaveis/2266|63" in url
    assert params["localidades"] == "N1[all]"
    assert r.serie.ultimo_mes == ym("2026-09")  # out/26 ainda não publicado
    o = r.serie.get(ym("2026-09"))
    assert (o.numero_indice, o.variacao) == (D("7695.82"), D("0.82"))
    assert r.fonte.tem_numero_indice


def test_ibge_inpc_usa_tabela_1736():
    s = SessaoFalsa(lambda u, p: Resposta(200, payload_ibge({"202609": "100"}, {"202609": "0.1"},
                                                             "2289", "44")))
    FonteIBGE(s, hoje=HOJE).buscar("INPC")
    assert "/agregados/1736/" in s.pedidos[0][0] and "2289|44" in s.pedidos[0][0]


@pytest.mark.parametrize("resposta,erro", [
    (lambda u, p: Resposta(500), FonteIndisponivel),
    (lambda u, p: Resposta(200, texto="<html>"), DadosInvalidosDaFonte),
    (lambda u, p: Resposta(200, payload_ibge({"202609": "1"}, {"202609": "1"})[:1]),
     DadosInvalidosDaFonte),
    (lambda u, p: Resposta(200, payload_ibge({"202609": "abc"}, {"202609": "0.82"})),
     DadosInvalidosDaFonte),
    (lambda u, p: Resposta(200, payload_ibge({"2026-9": "1"}, {"2026-9": "0.82"})),
     DadosInvalidosDaFonte),
])
def test_ibge_falhas(resposta, erro):
    with pytest.raises(erro):
        FonteIBGE(SessaoFalsa(resposta), hoje=HOJE).buscar("IPCA")


@pytest.mark.parametrize("excecao", [requests.ReadTimeout, requests.ConnectionError])
def test_ibge_sem_conexao(excecao):
    def resposta(u, p):
        raise excecao("x")
    with pytest.raises(FonteIndisponivel):
        FonteIBGE(SessaoFalsa(resposta), hoje=HOJE).buscar("IPCA")


def test_bcb_le_serie_e_envia_intervalo():
    s = SessaoFalsa(lambda u, p: Resposta(200, [{"data": "01/08/2026", "valor": "-0.32"},
                                                {"data": "01/09/2026", "valor": "0.82"}]))
    r = FonteBCB(s, hoje=HOJE).buscar("IPCA")
    url, params = s.pedidos[0]
    assert url.endswith("bcdata.sgs.433/dados")
    assert (params["dataInicial"], params["dataFinal"]) == ("01/01/1995", "22/10/2026")
    assert r.serie.ultimo_mes == ym("2026-09")
    assert r.serie.get(ym("2026-08")).variacao == D("-0.32")
    assert r.serie.get(ym("2026-08")).numero_indice is None


def test_bcb_404_sem_dados_e_serie_vazia_mas_outro_404_e_falha():
    corpo = '{"erro": "SGSNegocioException: Value(s) not found"}'
    assert FonteBCB(SessaoFalsa(lambda u, p: Resposta(404, texto=corpo)), hoje=HOJE) \
        .buscar("IPCA").serie.ultimo_mes is None
    with pytest.raises(FonteIndisponivel):
        FonteBCB(SessaoFalsa(lambda u, p: Resposta(404, texto="Not Found")), hoje=HOJE).buscar("IPCA")


@pytest.mark.parametrize("dados", [
    {"nao": "lista"}, [{"data": "2026-09-01", "valor": "0.1"}],
    [{"data": "01/09/2026", "valor": ""}], [{"data": "01/09/2026"}],
    [{"data": "01/09/2026", "valor": "x"}],
    [{"data": "01/09/2026", "valor": "0.1"}, {"data": "01/09/2026", "valor": "0.2"}],
])
def test_bcb_dados_invalidos(dados):
    with pytest.raises(DadosInvalidosDaFonte):
        FonteBCB(SessaoFalsa(lambda u, p: Resposta(200, dados)), hoje=HOJE).buscar("IPCA")


def test_selic_descarta_o_mes_em_curso():
    valores = {ym("2026-08"): "1.16", ym("2026-09"): "1.22", ym("2026-10"): "0.70"}
    s = SessaoFalsa(lambda u, p: Resposta(200, payload_sgs(valores)))
    r = FonteSelic(s, hoje=HOJE).buscar()
    assert "bcdata.sgs.4390" in s.pedidos[0][0]
    assert r.valores == {ym("2026-08"): D("1.16"), ym("2026-09"): D("1.22")}  # out/26 é parcial


def test_catalogo_e_detalhe_pedem_so_os_subitens_do_grupo():
    api = ApiOficialSimulada(fim="2026-03")
    fonte = FonteGruposIBGE(api.sessao, hoje=HOJE)
    cat = fonte.catalogo()
    assert [c.codigo_ibge for c in cat][:5] == ["1", "11", "1101", "1101002", "1101004"]
    det = fonte.detalhe("7170", cat)
    assert api.sessao.pedidos[-1][1]["classificacao"] == "315[7173,7174,107608]"
    assert [c.nome for c in det.itens] == ["Cereais, leguminosas e oleaginosas",
                                          "Farinhas, féculas e massas"]
    arroz, serie_arroz = det.subitens[0]
    assert arroz.nome == "Arroz" and serie_arroz.variacao[ym("2026-03")] == D("2")
    with pytest.raises(EntradaInvalida):
        fonte.detalhe("1234", cat)


# ===================================================================== serviço
def servico(api, relogio=None):
    s = criar_servico(api.sessao)
    if relogio:
        s._cache = CacheTTL(3600, relogio)
    return s


@pytest.fixture(autouse=True)
def hoje_fixo(monkeypatch):
    monkeypatch.setattr("historico.config.hoje", HOJE)


def test_ibge_fora_do_ar_usa_bcb_sem_misturar_fontes():
    api = ApiOficialSimulada(fim="2026-09", falhar={"ibge"})
    r = servico(api).serie("IPCA")
    assert r.fonte.id_fonte == "bcb" and not r.desatualizado
    assert r.erros_fontes and r.erros_fontes[0].startswith("ibge:")
    assert all(o.numero_indice is None for o in r.serie.observacoes)


def test_fontes_fora_do_ar_usam_copia_antiga_sinalizada():
    tempo = [0.0]
    api = ApiOficialSimulada(fim="2026-09")
    s = servico(api, relogio=lambda: tempo[0])
    assert not s.serie("IPCA").desatualizado
    api.falhar = {"ibge", "bcb"}
    tempo[0] = 7200.0  # cache vencido
    r = s.serie("IPCA")
    assert r.desatualizado and r.fonte.id_fonte == "ibge"


def test_sem_fonte_e_sem_cache_e_erro_claro():
    api = ApiOficialSimulada(falhar={"ibge", "bcb"})
    with pytest.raises(FonteIndisponivel) as exc:
        servico(api).serie("IPCA")
    assert len(exc.value.detalhes) == 2


def test_historico_avisa_fim_nao_publicado_e_lacunas():
    api = ApiOficialSimulada(inicio="2025-01", fim="2026-09")
    h = servico(api).historico("IPCA", ym("2025-10"), ym("2026-12"))
    assert h.fim_apos_ultimo and h.acumulado.fim == ym("2026-09")
    assert ap.arred(h.acumulado.percentual) == D("6.17")  # 12 meses de 0,5%: 1,005^12 − 1
    assert len(h.acumulado_ate) == 12


def test_historico_com_lacuna_nao_calcula_acumulado():
    linhas = [(m, v, None) for m, v, _ in LINHAS if m != "2025-12"]
    s = ServicoHistorico([], None, None, CacheTTL(60))
    s.serie = lambda indice: type("R", (), {"serie": serie(linhas)})()
    h = s.historico("IPCA", ym("2025-10"), ym("2026-03"))
    assert h.faltando == [ym("2025-12")] and h.acumulado is None and not h.acumulado_ate


def test_grupos_limitados_a_tabela_7060():
    api = ApiOficialSimulada(fim="2026-09")
    s = servico(api)
    r = s.grupos(ym("2019-06"), ym("2026-12"))
    assert (r.resultado.inicio, r.resultado.fim) == (ym("2020-01"), ym("2026-09"))
    assert r.inicio_ajustado
    assert not s.grupos(ym("2026-01"), ym("2026-12")).inicio_ajustado  # só o fim mudou
    with pytest.raises(EntradaInvalida):
        s.grupos(ym("2019-01"), ym("2019-12"))


def test_servico_subitens_e_evolucao_de_um_subitem():
    api = ApiOficialSimulada(fim="2026-03")
    s = servico(api)
    r = s.subitens("7170", ym("2026-01"), ym("2026-03"))
    assert [x.nome for x in r.resultado.subitens] == ["Arroz", "Feijão - mulatinho"]
    assert ap.arred(r.resultado.subitens[0].percentual) == D("6.12")
    assert r.resultado.incompletos == ("Massa semipreparada",)
    h = s.historico_subitem("7170", "7173", ym("2026-01"), ym("2026-03"))
    # Arroz +2%/mês: 100 → 102 → 104,04 → 106,1208; IPCA 0,5%/mês → 101,5075
    assert [ap.num(p.indice) for p in h.resultado.pontos] == ["100,00", "102,00", "104,04", "106,12"]
    assert ap.num(h.resultado.pontos[-1].indice_geral) == "101,51"
    assert h.item == "Cereais, leguminosas e oleaginosas" and h.peso == D("0.45")
    with pytest.raises(EntradaInvalida):
        s.historico_subitem("7170", "7627", ym("2026-01"), ym("2026-03"))  # de outro grupo
    with pytest.raises(SerieIncompleta):
        s.historico_subitem("7170", "107608", ym("2026-01"), ym("2026-03"))
    with pytest.raises(EntradaInvalida):
        s.subitens("1234", ym("2026-01"), ym("2026-03"))


# ===================================================================== dado real
def test_grupos_com_dados_reais_do_ibge_reproduzem_o_ipca_de_2025():
    """Composição sobre o arquivo bruto da tabela 7060 já usado no TCC.

    O IPCA de 2025 divulgado pelo IBGE foi de 4,26%; Habitação 6,79%, Educação 6,22%,
    Artigos de residência −0,28% e Comunicação 0,77% (valores citados no TCC).
    O IBGE acumula as variações sem arredondar; a tabela 7060 publica cada mês com
    duas casas. Compor os valores publicados reproduz o acumulado oficial com
    diferença de no máximo 0,01 ponto percentual, que é o limite aceito aqui.
    """
    bruto = json.loads((Path(__file__).resolve().parents[1] / "dados" /
                        "ipca_grupos_bruto_7060.json").read_text(encoding="utf-8"))[1:]
    var, peso = {}, {}
    for r in bruto:
        alvo = var if r["D2C"] == "63" else peso if r["D2C"] == "66" else None
        if alvo is not None and r["V"] not in ("...", "-", "X", ""):
            m = ym(f"{r['D3C'][:4]}-{r['D3C'][4:]}")
            alvo.setdefault(r["D4C"], {})[m] = D(r["V"])
    geral = SerieGrupo("7169", "Índice geral", var["7169"], peso.get("7169", {}))
    nomes = {"7445": "Habitação", "7766": "Educação", "7486": "Artigos", "7786": "Comunicação"}
    grupos = [SerieGrupo(c, n, var[c], peso[c]) for c, n in nomes.items()]
    b = grupos_no_periodo(geral, grupos, ym("2025-01"), ym("2025-12"))
    assert ap.arred(b.geral) == D("4.26")
    oficial = {"Habitação": D("6.79"), "Educação": D("6.22"),
               "Artigos": D("-0.28"), "Comunicação": D("0.77")}
    for g in b.grupos:
        assert abs(ap.arred(g.percentual) - oficial[g.nome]) <= D("0.01"), g.nome


# ===================================================================== apresentação
def test_formatacao_pt_br():
    assert ap.pct(D("6.1678")) == "6,17%"
    assert ap.pct(D("6.135"), sinal=True) == "+6,14%"  # ROUND_HALF_UP
    assert ap.pct(D("-2.9701"), sinal=True) == "−2,97%"
    assert ap.pp(D("1.5226")) == "+1,52 p.p." and ap.pp(D("-0.4")) == "−0,40 p.p."
    assert ap.reais(D("1234.5")) == "R$ 1.234,50"
