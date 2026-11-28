"""Leitura das APIs públicas oficiais (sem raspagem de páginas).

IBGE — API de agregados v3 (https://servicodados.ibge.gov.br/api/docs/agregados?versao=3)
- Tabela 1737 (IPCA): variável 2266 = número-índice (dez/1993 = 100); 63 = variação mensal
- Tabela 1736 (INPC): variável 2289 = número-índice; 44 = variação mensal
- Tabela 7060 (IPCA por grupos e subitens, desde jan/2020): variáveis 63 (variação) e
  66 (peso), classificação 315, localidade N1 (Brasil). A hierarquia vem de
  /agregados/7060/metadados (nível 1 grupo, 2 subgrupo, 3 item, 4 subitem); o nome da
  categoria traz o código do IBGE ("1101002.Arroz"): o 1º dígito é o grupo e os 4
  primeiros, o item.

Banco Central — SGS (https://www3.bcb.gov.br/sgspub/)
- 433 (IPCA) e 188 (INPC), variação mensal: fonte alternativa quando o IBGE falha
- 4390, Selic acumulada no mês: o mês em curso é descartado (valor parcial)

Cada fonte recebe a sessão HTTP (requests.Session ou um objeto com o mesmo `get`) e a
função que dá a data de hoje, de modo que os testes rodam sem rede.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

import requests

from . import config
from .erros import DadosInvalidosDaFonte, EntradaInvalida, FonteIndisponivel
from .indicadores import SerieGrupo
from .inflacao import ErroValidacaoSerie, Observacao, SerieInflacao, ler_decimal
from .periodos import Mes

IBGE_URL = "https://servicodados.ibge.gov.br/api/v3/agregados"
IBGE_DOC = "https://servicodados.ibge.gov.br/api/docs/agregados?versao=3"
BCB_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
BCB_DOC = "https://www3.bcb.gov.br/sgspub/"

TABELAS_IBGE = {
    "IPCA": {"tabela": "1737", "indice": "2266", "variacao": "63"},
    "INPC": {"tabela": "1736", "indice": "2289", "variacao": "44"},
}
SERIES_BCB = {"IPCA": "433", "INPC": "188"}
SELIC = "4390"

TABELA_GRUPOS = "7060"
INICIO_GRUPOS = Mes(2020, 1)
GERAL = "7169"
GRUPOS = {
    "7170": "Alimentação e bebidas",
    "7445": "Habitação",
    "7486": "Artigos de residência",
    "7558": "Vestuário",
    "7625": "Transportes",
    "7660": "Saúde e cuidados pessoais",
    "7712": "Despesas pessoais",
    "7766": "Educação",
    "7786": "Comunicação",
}
# Símbolos do SIDRA para dado não disponível, não se aplica ou sigiloso.
INDISPONIVEL = {"...", "..", "-", "X", ""}
_NOME_CATEGORIA = re.compile(r"^(\d+)\.(.+)$")


def agora() -> datetime:
    return datetime.now().astimezone()


@dataclass(frozen=True)
class InfoFonte:
    id_fonte: str
    nome: str
    conjunto: str
    codigo: str
    url_api: str
    url_doc: str
    tem_numero_indice: bool = False


@dataclass(frozen=True)
class SerieDaFonte:
    serie: SerieInflacao
    fonte: InfoFonte
    consultado_em: datetime


class _Http:
    nome = ""

    def __init__(self, sessao, tempo_limite: float = config.TEMPO_LIMITE_S,
                 hoje: Callable[[], date] | None = None) -> None:
        self._sessao = sessao
        self._tempo = tempo_limite
        # sem `hoje`, consulta config.hoje a cada chamada (os testes o substituem)
        self._hoje = hoje or (lambda: config.hoje())

    def _resposta(self, url: str, params: dict[str, str]):
        try:
            return self._sessao.get(url, params=params, timeout=self._tempo)
        except requests.Timeout as exc:
            raise FonteIndisponivel(f"{self.nome} não respondeu dentro do tempo limite.") from exc
        except (requests.RequestException, OSError) as exc:
            raise FonteIndisponivel(f"Não foi possível conectar ao {self.nome}.") from exc

    @staticmethod
    def _json(resposta, nome: str) -> object:
        try:
            return resposta.json()
        except ValueError as exc:
            raise DadosInvalidosDaFonte(f"Resposta do {nome} não é JSON válido.") from exc


# =================================================================== IBGE 1737/1736
class FonteIBGE(_Http):
    id_fonte = "ibge"
    nome = "IBGE"

    def info(self, indice: str) -> InfoFonte:
        c = TABELAS_IBGE[indice]
        return InfoFonte(
            "ibge", "IBGE — SIDRA (API de agregados v3)",
            f"Tabela {c['tabela']} — {indice}: número-índice (var. {c['indice']}) e "
            f"variação mensal (var. {c['variacao']}), Brasil",
            c["tabela"], f"{IBGE_URL}/{c['tabela']}", IBGE_DOC, True)

    def suporta(self, indice: str) -> bool:
        return indice in TABELAS_IBGE

    def buscar(self, indice: str) -> SerieDaFonte:
        c = TABELAS_IBGE[indice]
        # começa um mês antes para permitir a razão de índices desde o início da série
        ini = config.INICIO_SERIE.somar(-1)
        fim = Mes.de_data(self._hoje())
        url = (f"{IBGE_URL}/{c['tabela']}/periodos/{ini.ano}{ini.mes:02d}-{fim.ano}{fim.mes:02d}"
               f"/variaveis/{c['indice']}|{c['variacao']}")
        r = self._resposta(url, {"localidades": "N1[all]"})
        if r.status_code != 200:
            raise FonteIndisponivel(f"O IBGE respondeu com HTTP {r.status_code}.")
        dados = self._json(r, "IBGE")
        try:
            serie = SerieInflacao(indice, self._ler(indice, dados))
        except ErroValidacaoSerie as exc:
            raise DadosInvalidosDaFonte(f"Dados inválidos do IBGE: {exc}") from exc
        return SerieDaFonte(serie, self.info(indice), agora())

    @staticmethod
    def _serie_da_variavel(dados: object, var: str) -> dict[str, object]:
        if not isinstance(dados, list):
            raise ErroValidacaoSerie("formato inesperado (esperada lista)")
        for v in dados:
            if isinstance(v, dict) and str(v.get("id")) == var:
                try:
                    serie = v["resultados"][0]["series"][0]["serie"]
                except (KeyError, IndexError, TypeError) as exc:
                    raise ErroValidacaoSerie(f"variável {var} sem série") from exc
                if not isinstance(serie, dict):
                    raise ErroValidacaoSerie(f"variável {var}: série inválida")
                return serie
        raise ErroValidacaoSerie(f"variável {var} ausente na resposta")

    @classmethod
    def _ler(cls, indice: str, dados: object) -> list[Observacao]:
        c = TABELAS_IBGE[indice]
        indices = cls._serie_da_variavel(dados, c["indice"])
        variacoes = cls._serie_da_variavel(dados, c["variacao"])

        def valor(bruto, oque):
            if bruto is None or (isinstance(bruto, str) and bruto.strip() in INDISPONIVEL):
                return None
            return ler_decimal(bruto, oque)

        obs = []
        for chave, bruto in variacoes.items():
            if len(chave) != 6 or not chave.isdigit():
                raise ErroValidacaoSerie(f"período inválido {chave!r}")
            v = valor(bruto, f"variação {chave}")
            if v is None:
                continue  # mês ainda sem dado publicado
            obs.append(Observacao(Mes(int(chave[:4]), int(chave[4:])), v,
                                  valor(indices.get(chave), f"índice {chave}")))
        return obs


# =================================================================== BCB / SGS
def _ler_sgs(dados: object) -> list[tuple[date, Decimal]]:
    if not isinstance(dados, list):
        raise ErroValidacaoSerie("formato inesperado (esperada lista)")
    saida = []
    for item in dados:
        if not isinstance(item, dict) or "data" not in item or "valor" not in item:
            raise ErroValidacaoSerie("item sem 'data' ou 'valor'")
        try:
            dia = datetime.strptime(str(item["data"]), "%d/%m/%Y").date()
        except ValueError as exc:
            raise ErroValidacaoSerie(f"data inválida {item['data']!r}") from exc
        if item["valor"] in (None, ""):
            raise ErroValidacaoSerie(f"valor ausente em {item['data']}")
        saida.append((dia, ler_decimal(item["valor"], str(item["data"]))))
    return saida


class _FonteSGS(_Http):
    nome = "Banco Central"

    def _baixar(self, codigo: str) -> object:
        params = {"formato": "json",
                  "dataInicial": config.INICIO_SERIE.primeiro_dia().strftime("%d/%m/%Y"),
                  "dataFinal": self._hoje().strftime("%d/%m/%Y")}
        r = self._resposta(BCB_URL.format(codigo=codigo), params)
        # sem dados no intervalo, o SGS responde 404 "Value(s) not found": série vazia
        if r.status_code == 404 and "Value(s) not found" in r.text:
            return []
        if r.status_code != 200:
            raise FonteIndisponivel(f"O Banco Central respondeu com HTTP {r.status_code}.")
        return self._json(r, "Banco Central")


class FonteBCB(_FonteSGS):
    id_fonte = "bcb"

    def info(self, indice: str) -> InfoFonte:
        c = SERIES_BCB[indice]
        return InfoFonte("bcb", "Banco Central do Brasil — SGS",
                         f"SGS série {c} — {indice}, variação mensal (%)", c,
                         BCB_URL.format(codigo=c), BCB_DOC, False)

    def suporta(self, indice: str) -> bool:
        return indice in SERIES_BCB

    def buscar(self, indice: str) -> SerieDaFonte:
        dados = self._baixar(SERIES_BCB[indice])
        try:
            obs = [Observacao(Mes.de_data(d), v) for d, v in _ler_sgs(dados)]
            serie = SerieInflacao(indice, obs)
        except ErroValidacaoSerie as exc:
            raise DadosInvalidosDaFonte(f"Dados inválidos do Banco Central: {exc}") from exc
        return SerieDaFonte(serie, self.info(indice), agora())


@dataclass(frozen=True)
class SerieMensal:
    valores: dict[Mes, Decimal]
    consultado_em: datetime

    @property
    def ultimo_mes(self) -> Mes | None:
        return max(self.valores) if self.valores else None


class FonteSelic(_FonteSGS):
    """SGS 4390: Selic acumulada no mês (% a.m.), sem o mês em curso."""

    info = InfoFonte("bcb", "Banco Central do Brasil — SGS 4390",
                     "Selic acumulada no mês (% a.m.)", SELIC, BCB_URL.format(codigo=SELIC),
                     BCB_DOC)

    def buscar(self) -> SerieMensal:
        dados = self._baixar(SELIC)
        atual = Mes.de_data(self._hoje())
        valores: dict[Mes, Decimal] = {}
        try:
            for dia, v in _ler_sgs(dados):
                m = Mes.de_data(dia)
                if m >= atual:
                    continue  # mês em curso (valor parcial) ou futuro
                if m in valores and valores[m] != v:
                    raise ErroValidacaoSerie(f"{m}: valores divergentes")
                valores[m] = v
        except ErroValidacaoSerie as exc:
            raise DadosInvalidosDaFonte(f"Dados inválidos do Banco Central: {exc}") from exc
        return SerieMensal(valores, agora())


# =================================================================== IBGE 7060
@dataclass(frozen=True)
class Categoria:
    id: str
    codigo_ibge: str  # "1101002" (subitem), "1101" (item), "1" (grupo)
    nome: str
    nivel: int


@dataclass(frozen=True)
class DadosGrupos:
    geral: SerieGrupo
    grupos: list[SerieGrupo]
    consultado_em: datetime

    @property
    def ultimo_mes(self) -> Mes | None:
        return max(self.geral.variacao) if self.geral.variacao else None


@dataclass(frozen=True)
class DetalheGrupo:
    grupo: Categoria
    itens: list[Categoria]
    subitens: list[tuple[Categoria, SerieGrupo]]
    consultado_em: datetime


class FonteGruposIBGE(_Http):
    nome = "IBGE"
    url = f"{IBGE_URL}/{TABELA_GRUPOS}"

    def _get(self, url: str, params: dict[str, str]) -> object:
        r = self._resposta(url, params)
        if r.status_code != 200:
            raise FonteIndisponivel(f"O IBGE respondeu com HTTP {r.status_code}.")
        return self._json(r, "IBGE")

    def _url_periodos(self) -> str:
        fim = Mes.de_data(self._hoje())
        i = INICIO_GRUPOS
        return f"{self.url}/periodos/{i.ano}{i.mes:02d}-{fim.ano}{fim.mes:02d}/variaveis/63|66"

    def catalogo(self) -> list[Categoria]:
        """Categorias da classificação 315 com código do IBGE e nível."""
        dados = self._get(f"{self.url}/metadados", {})
        try:
            saida = []
            for c in dados["classificacoes"][0]["categorias"]:  # type: ignore[index]
                m = _NOME_CATEGORIA.match(str(c["nome"]).strip())
                if m:
                    saida.append(Categoria(str(c["id"]), m[1], m[2].strip(), int(c["nivel"])))
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise DadosInvalidosDaFonte("Metadados da tabela 7060 em formato inesperado.") from exc
        if not saida:
            raise DadosInvalidosDaFonte("Metadados da tabela 7060 sem categorias.")
        return saida

    def buscar(self) -> DadosGrupos:
        cats = ",".join([GERAL, *GRUPOS])
        dados = self._get(self._url_periodos(),
                          {"localidades": "N1[all]", "classificacao": f"315[{cats}]"})
        try:
            lido = self._ler(dados)
        except ErroValidacaoSerie as exc:
            raise DadosInvalidosDaFonte(f"Dados inválidos do IBGE: {exc}") from exc
        if GERAL not in lido["63"]:
            raise DadosInvalidosDaFonte("O IBGE não devolveu o índice geral do IPCA.")
        var, peso = lido["63"], lido.get("66", {})
        geral = SerieGrupo(GERAL, "Índice geral", var[GERAL], peso.get(GERAL, {}))
        grupos = [SerieGrupo(c, n, var.get(c, {}), peso.get(c, {})) for c, n in GRUPOS.items()]
        return DadosGrupos(geral, grupos, agora())

    def detalhe(self, id_grupo: str, catalogo: list[Categoria]) -> DetalheGrupo:
        grupo = next((c for c in catalogo if c.id == id_grupo and c.nivel == 1), None)
        if grupo is None:
            raise EntradaInvalida("Grupo do IPCA não encontrado.")
        itens = [c for c in catalogo if c.nivel == 3 and c.codigo_ibge.startswith(grupo.codigo_ibge)]
        subs = [c for c in catalogo if c.nivel == 4 and c.codigo_ibge.startswith(grupo.codigo_ibge)]
        dados = self._get(self._url_periodos(),
                          {"localidades": "N1[all]",
                           "classificacao": f"315[{','.join(c.id for c in subs)}]"})
        try:
            lido = self._ler(dados)
        except ErroValidacaoSerie as exc:
            raise DadosInvalidosDaFonte(f"Dados inválidos do IBGE: {exc}") from exc
        var, peso = lido["63"], lido.get("66", {})
        series = [(c, SerieGrupo(c.id, c.nome, var.get(c.id, {}), peso.get(c.id, {})))
                  for c in subs]
        return DetalheGrupo(grupo, itens, series, agora())

    @staticmethod
    def _ler(dados: object) -> dict[str, dict[str, dict[Mes, Decimal]]]:
        if not isinstance(dados, list):
            raise ErroValidacaoSerie("formato inesperado (esperada lista)")
        saida: dict[str, dict[str, dict[Mes, Decimal]]] = {}
        for v in dados:
            var = str(v.get("id")) if isinstance(v, dict) else None
            if var not in ("63", "66"):
                continue
            for res in v.get("resultados", []):
                try:
                    cat = next(iter(res["classificacoes"][0]["categoria"]))
                    serie = res["series"][0]["serie"]
                except (KeyError, IndexError, TypeError, StopIteration) as exc:
                    raise ErroValidacaoSerie("resultado sem categoria ou série") from exc
                valores: dict[Mes, Decimal] = {}
                for chave, bruto in serie.items():
                    if len(chave) != 6 or not chave.isdigit():
                        raise ErroValidacaoSerie(f"período inválido {chave!r}")
                    if bruto is None or (isinstance(bruto, str) and bruto.strip() in INDISPONIVEL):
                        continue
                    valores[Mes(int(chave[:4]), int(chave[4:]))] = ler_decimal(bruto, chave)
                saida.setdefault(var, {})[str(cat)] = valores
        if "63" not in saida:
            raise ErroValidacaoSerie("variação mensal ausente")
        return saida
