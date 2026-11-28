"""Respostas simuladas das APIs do IBGE e do Banco Central (nenhum teste usa a rede).

Os valores são escolhidos para que os resultados possam ser conferidos à mão:
IPCA de 0,5% ao mês, Selic de 1% ao mês, grupos com taxas constantes e
subitens com 2% (Arroz), −1% (Feijão) e uma série criada no meio do período.
"""

from __future__ import annotations

from decimal import Decimal

import requests

from historico.periodos import Mes, intervalo

D = Decimal


class Resposta:
    def __init__(self, status: int = 200, dados=None, texto: str = "") -> None:
        self.status_code = status
        self._dados = dados
        self.text = texto

    def json(self):
        if self._dados is None:
            raise ValueError("não é JSON")
        return self._dados


class SessaoFalsa:
    """Imita requests.Session.get e registra as URLs pedidas."""

    def __init__(self, responder) -> None:
        self.responder = responder
        self.pedidos: list[tuple[str, dict]] = []

    def get(self, url, params=None, timeout=None):
        self.pedidos.append((url, dict(params or {})))
        return self.responder(url, dict(params or {}))


def ym(texto: str) -> Mes:
    return Mes.ler(texto)


def chave(m: Mes) -> str:
    return f"{m.ano}{m.mes:02d}"


# ------------------------------------------------------------------ IBGE 1737/1736
def payload_ibge(indices: dict, variacoes: dict, var_indice="2266", var_variacao="63"):
    def var(id_, serie):
        return {"id": id_, "variavel": "x", "unidade": "x",
                "resultados": [{"classificacoes": [],
                                "series": [{"localidade": {"id": "1"}, "serie": serie}]}]}
    return [var(var_indice, indices), var(var_variacao, variacoes)]


def ipca_constante(inicio: str, fim: str, taxa: str = "0.50", base: str = "1000"):
    """Variação constante com números-índice coerentes (calculados aqui, em Decimal)."""
    indices, variacoes, idx = {}, {}, D(base)
    for i, m in enumerate(intervalo(ym(inicio), ym(fim))):
        if i:
            idx *= 1 + D(taxa) / 100
        indices[chave(m)] = str(idx)
        variacoes[chave(m)] = taxa
    return indices, variacoes


# ------------------------------------------------------------------ BCB / SGS
def payload_sgs(valores: dict[Mes, str]):
    return [{"data": f"01/{m.mes:02d}/{m.ano}", "valor": v} for m, v in sorted(valores.items())]


# ------------------------------------------------------------------ IBGE 7060
def resultado_7060(categoria: str, nome: str, serie: dict[str, str]):
    return {"classificacoes": [{"id": "315", "categoria": {categoria: nome}}],
            "series": [{"localidade": {"id": "1"}, "serie": serie}]}


def payload_7060(series: dict[str, tuple[dict[str, str], dict[str, str]]]):
    """series: categoria -> (variações, pesos), ambas por chave AAAAMM."""
    return [
        {"id": "63", "resultados": [resultado_7060(c, c, v) for c, (v, _) in series.items()]},
        {"id": "66", "resultados": [resultado_7060(c, c, p) for c, (_, p) in series.items()]},
    ]


METADADOS_7060 = {"classificacoes": [{"id": 315, "categorias": [
    {"id": 7169, "nome": "Índice geral", "nivel": 0},
    {"id": 7170, "nome": "1.Alimentação e bebidas", "nivel": 1},
    {"id": 7171, "nome": "11.Alimentação no domicílio", "nivel": 2},
    {"id": 7172, "nome": "1101.Cereais, leguminosas e oleaginosas", "nivel": 3},
    {"id": 7173, "nome": "1101002.Arroz", "nivel": 4},
    {"id": 7174, "nome": "1101004.Feijão - mulatinho", "nivel": 4},
    {"id": 7190, "nome": "1103.Farinhas, féculas e massas", "nivel": 3},
    {"id": 107608, "nome": "1103055.Massa semipreparada", "nivel": 4},
    {"id": 7445, "nome": "2.Habitação", "nivel": 1},
    {"id": 7486, "nome": "3.Artigos de residência", "nivel": 1},
    {"id": 7558, "nome": "4.Vestuário", "nivel": 1},
    {"id": 7625, "nome": "5.Transportes", "nivel": 1},
    {"id": 7627, "nome": "5101001.Ônibus urbano", "nivel": 4},
    {"id": 7660, "nome": "6.Saúde e cuidados pessoais", "nivel": 1},
    {"id": 7712, "nome": "7.Despesas pessoais", "nivel": 1},
    {"id": 7766, "nome": "8.Educação", "nivel": 1},
    {"id": 7786, "nome": "9.Comunicação", "nivel": 1},
]}]}

# taxa mensal constante de cada grupo e peso (%)
TAXAS_GRUPOS = {
    "7169": ("0.5", "100"),
    "7170": ("1.0", "21.5"),
    "7445": ("0.6", "15.0"),
    "7486": ("0.1", "3.8"),
    "7558": ("0.5", "4.6"),
    "7625": ("0.0", "20.2"),
    "7660": ("0.4", "13.5"),
    "7712": ("0.3", "10.2"),
    "7766": ("0.7", "6.0"),
    "7786": ("-0.2", "5.2"),
}


class ApiOficialSimulada:
    """Responde às URLs das fontes oficiais com dados de `inicio` até `fim` publicados.

    `falhar` recebe um conjunto com "ibge", "bcb", "selic" ou "grupos" para simular quedas.
    """

    def __init__(self, inicio="2019-12", fim="2026-09", falhar=None) -> None:
        self.inicio, self.fim = ym(inicio), ym(fim)
        self.falhar = set(falhar or ())
        self.sessao = SessaoFalsa(self.responder)

    def meses(self, desde: Mes | None = None):
        return intervalo(max(desde or self.inicio, self.inicio), self.fim)

    def responder(self, url: str, params: dict):
        if "bcdata.sgs." in url:
            codigo = url.split("bcdata.sgs.")[1].split("/")[0]
            if ("selic" if codigo == "4390" else "bcb") in self.falhar:
                raise requests.ConnectionError("BCB fora do ar")
            taxa = "1.0" if codigo == "4390" else "0.50"
            # o SGS publica a Selic do mês em curso como valor parcial: o serviço descarta
            meses = self.meses() + ([self.fim.somar(1)] if codigo == "4390" else [])
            return Resposta(200, payload_sgs({m: taxa for m in meses}))
        if "/agregados/7060/metadados" in url:
            if "grupos" in self.falhar:
                return Resposta(500)
            return Resposta(200, METADADOS_7060)
        if "/agregados/7060/" in url:
            if "grupos" in self.falhar:
                return Resposta(500)
            cats = params["classificacao"][4:-1].split(",")
            meses = self.meses(ym("2020-01"))
            series = {}
            for c in cats:
                if c in TAXAS_GRUPOS:
                    taxa, peso = TAXAS_GRUPOS[c]
                    ms = meses
                elif c == "7173":
                    taxa, peso, ms = "2", "0.45", meses
                elif c == "7174":
                    taxa, peso, ms = "-1", "0.12", meses
                elif c == "107608":  # criada no penúltimo mês publicado
                    taxa, peso, ms = "1", "0.05", meses[-2:]
                else:
                    continue
                series[c] = ({chave(m): taxa for m in ms}, {chave(m): peso for m in ms})
            return Resposta(200, payload_7060(series))
        if "/agregados/1737/" in url or "/agregados/1736/" in url:
            if "ibge" in self.falhar:
                raise requests.ConnectTimeout("IBGE fora do ar")
            idx, var = ipca_constante(str(self.inicio), str(self.fim))
            if "/1736/" in url:
                return Resposta(200, payload_ibge(idx, var, "2289", "44"))
            return Resposta(200, payload_ibge(idx, var))
        return Resposta(404, texto="Not Found")
