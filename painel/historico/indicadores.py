"""Inflação e Selic em 12 meses, IPCA por grupos, subitens e índice base 100.

Fórmulas (idênticas às do Salário Real):
- inflação em 12 meses terminados em m: acumulado de m−11 a m;
- Selic em 12 meses: Π (1 + Selic do mês / 100) − 1 nos mesmos 12 meses (SGS 4390);
- juro real (equação de Fisher): (1 + Selic) / (1 + inflação) − 1, não a diferença;
- grupos e subitens (tabela 7060): composição das variações mensais do período;
  diferença em p.p. = variação − índice geral da mesma tabela; peso = o do mês final;
- índice base 100 do subitem: 100 no mês anterior ao início, × (1 + v/100) a cada mês.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .erros import ErroHistorico, SerieIncompleta
from .inflacao import CEM, UM, SerieInflacao, acumulado
from .periodos import Mes, intervalo


@dataclass(frozen=True)
class SerieGrupo:
    """Série de um grupo ou subitem da tabela 7060: variação e peso por mês (%)."""

    codigo: str
    nome: str
    variacao: dict[Mes, Decimal]
    peso: dict[Mes, Decimal]


# ------------------------------------------------------------- juros x inflação
@dataclass(frozen=True)
class PontoJuros:
    mes: Mes
    inflacao_12m: Decimal  # %
    selic_12m: Decimal  # %
    juro_real_12m: Decimal  # %


def _selic_12m(selic: dict[Mes, Decimal], fim: Mes) -> Decimal | None:
    fator = UM
    for m in intervalo(fim.somar(-11), fim):
        if m not in selic:
            return None
        fator *= UM + selic[m] / CEM
    return (fator - UM) * CEM


def juros_12m(serie: SerieInflacao, selic: dict[Mes, Decimal],
              inicio: Mes, fim: Mes) -> list[PontoJuros]:
    """Meses de inicio a fim em que há 12 meses completos das duas séries."""
    pontos = []
    for m in intervalo(inicio, fim):
        s = _selic_12m(selic, m)
        if s is None:
            continue
        try:
            inf = acumulado(serie, m.somar(-11), m)
        except ErroHistorico:
            continue  # mês não publicado ou sem os 12 meses anteriores
        real = ((UM + s / CEM) / inf.fator - UM) * CEM
        pontos.append(PontoJuros(m, inf.percentual, s, real))
    return pontos


# ------------------------------------------------------------------- grupos
@dataclass(frozen=True)
class VariacaoGrupo:
    codigo: str
    nome: str
    percentual: Decimal
    peso: Decimal | None  # peso no mês final
    vs_geral_pp: Decimal


@dataclass(frozen=True)
class GruposNoPeriodo:
    inicio: Mes
    fim: Mes
    geral: Decimal
    grupos: tuple[VariacaoGrupo, ...]  # da maior para a menor alta


def _acumular(serie: SerieGrupo, meses: list[Mes]) -> Decimal:
    faltam = [m for m in meses if m not in serie.variacao]
    if faltam:
        raise SerieIncompleta(
            f"Faltam dados de {serie.nome} para {', '.join(str(m) for m in faltam[:6])}.")
    fator = UM
    for m in meses:
        fator *= UM + serie.variacao[m] / CEM
    return (fator - UM) * CEM


def grupos_no_periodo(geral: SerieGrupo, grupos: list[SerieGrupo],
                      inicio: Mes, fim: Mes) -> GruposNoPeriodo:
    meses = intervalo(inicio, fim)
    pct_geral = _acumular(geral, meses)
    lista = []
    for g in grupos:
        pct = _acumular(g, meses)
        lista.append(VariacaoGrupo(g.codigo, g.nome, pct, g.peso.get(fim), pct - pct_geral))
    lista.sort(key=lambda v: v.percentual, reverse=True)
    return GruposNoPeriodo(inicio, fim, pct_geral, tuple(lista))


# ------------------------------------------------------------------ subitens
@dataclass(frozen=True)
class VariacaoSubitem:
    codigo: str
    codigo_ibge: str
    nome: str
    item: str
    percentual: Decimal
    peso: Decimal | None
    vs_geral_pp: Decimal


@dataclass(frozen=True)
class SubitensNoPeriodo:
    subitens: tuple[VariacaoSubitem, ...]  # da maior para a menor alta
    incompletos: tuple[str, ...]  # sem todos os meses do período


def subitens_no_periodo(subitens: list[tuple[str, str, str, SerieGrupo]], pct_geral: Decimal,
                        inicio: Mes, fim: Mes) -> SubitensNoPeriodo:
    """`subitens`: (código IBGE, nome do item, nome do subitem, série).

    Subitens criados ou extintos no meio do período ficam fora do ranking e são
    listados à parte, sem estimativa.
    """
    meses = intervalo(inicio, fim)
    lista, incompletos = [], []
    for cod_ibge, item, nome, serie in subitens:
        if any(m not in serie.variacao for m in meses):
            incompletos.append(nome)
            continue
        pct = _acumular(serie, meses)
        lista.append(VariacaoSubitem(serie.codigo, cod_ibge, nome, item, pct,
                                     serie.peso.get(fim), pct - pct_geral))
    lista.sort(key=lambda v: v.percentual, reverse=True)
    return SubitensNoPeriodo(tuple(lista), tuple(incompletos))


# --------------------------------------------------- índice base 100 do subitem
@dataclass(frozen=True)
class PontoIndice:
    mes: Mes
    variacao: Decimal | None  # None no ponto de partida
    indice: Decimal  # subitem, base 100 no mês anterior ao início
    indice_geral: Decimal  # IPCA geral na mesma base


@dataclass(frozen=True)
class HistoricoSubitem:
    pontos: tuple[PontoIndice, ...]
    percentual: Decimal
    pct_geral: Decimal
    maior_alta: tuple[Mes, Decimal]
    maior_queda: tuple[Mes, Decimal]


def historico_subitem(serie: SerieGrupo, geral: SerieGrupo,
                      inicio: Mes, fim: Mes) -> HistoricoSubitem:
    """O IPCA não publica preços em reais: o índice compõe as variações oficiais."""
    meses = intervalo(inicio, fim)
    for s in (serie, geral):
        faltam = [m for m in meses if m not in s.variacao]
        if faltam:
            raise SerieIncompleta(
                f"Faltam dados de {s.nome} para {', '.join(str(m) for m in faltam[:6])}.")
    idx = idx_geral = CEM
    pontos = [PontoIndice(inicio.somar(-1), None, idx, idx_geral)]
    for m in meses:
        v = serie.variacao[m]
        idx *= UM + v / CEM
        idx_geral *= UM + geral.variacao[m] / CEM
        pontos.append(PontoIndice(m, v, idx, idx_geral))
    ordem = sorted(meses, key=lambda m: serie.variacao[m])
    return HistoricoSubitem(tuple(pontos), idx - CEM, idx_geral - CEM,
                            (ordem[-1], serie.variacao[ordem[-1]]),
                            (ordem[0], serie.variacao[ordem[0]]))
