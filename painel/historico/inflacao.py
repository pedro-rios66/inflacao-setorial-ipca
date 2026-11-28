"""Séries de inflação e acumulado de um período.

Metodologia (idêntica à do Salário Real):
- Acumulado de [início, fim] = I(fim) / I(início − 1), pela razão de números-índice
  quando os dois existem (IBGE/SIDRA).
- Sem número-índice (BCB/SGS), compõem-se as variações: Π (1 + v/100) − 1.
  Taxas mensais nunca são somadas.
- Cada cálculo usa uma única série, de um único provedor.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, getcontext

from .erros import EntradaInvalida, IndiceNaoPublicado, SerieIncompleta
from .periodos import Mes, intervalo

getcontext().prec = 28

UM = Decimal("1")
CEM = Decimal("100")


class ErroValidacaoSerie(ValueError):
    """Dados recebidos de uma fonte são inconsistentes."""


@dataclass(frozen=True)
class Observacao:
    mes: Mes
    variacao: Decimal  # variação mensal em %
    numero_indice: Decimal | None = None


def ler_decimal(bruto: object, oque: str) -> Decimal:
    """Converte o texto da API em Decimal; float é recusado para não perder precisão."""
    if isinstance(bruto, float | bool):
        raise ErroValidacaoSerie(f"{oque}: tipo numérico inesperado")
    try:
        valor = Decimal(str(bruto).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ErroValidacaoSerie(f"{oque}: valor inválido {bruto!r}") from exc
    if not valor.is_finite():
        raise ErroValidacaoSerie(f"{oque}: valor não finito")
    return valor


class SerieInflacao:
    """Série mensal ordenada, sem duplicatas e com valores válidos."""

    def __init__(self, indice: str, observacoes: list[Observacao]) -> None:
        por_mes: dict[Mes, Observacao] = {}
        for o in observacoes:
            if o.variacao <= Decimal("-100"):
                raise ErroValidacaoSerie(f"{o.mes}: variação mensal impossível")
            if o.numero_indice is not None and o.numero_indice <= 0:
                raise ErroValidacaoSerie(f"{o.mes}: número-índice deve ser positivo")
            existente = por_mes.get(o.mes)
            if existente is not None and existente != o:
                raise ErroValidacaoSerie(f"{o.mes}: observações duplicadas e divergentes")
            por_mes[o.mes] = o  # duplicatas idênticas são unificadas
        self.indice = indice
        self._obs = dict(sorted(por_mes.items()))

    @property
    def observacoes(self) -> list[Observacao]:
        return list(self._obs.values())

    @property
    def primeiro_mes(self) -> Mes | None:
        return next(iter(self._obs), None)

    @property
    def ultimo_mes(self) -> Mes | None:
        return next(reversed(self._obs)) if self._obs else None

    def get(self, mes: Mes) -> Observacao | None:
        return self._obs.get(mes)

    def recorte(self, inicio: Mes, fim: Mes) -> list[Observacao]:
        return [o for m, o in self._obs.items() if inicio <= m <= fim]

    def faltando(self, inicio: Mes, fim: Mes) -> list[Mes]:
        return [m for m in intervalo(inicio, fim) if m not in self._obs]


def _exigir_publicado(serie: SerieInflacao, mes: Mes, papel: str) -> Observacao:
    obs = serie.get(mes)
    if obs is not None:
        return obs
    ultimo, primeiro = serie.ultimo_mes, serie.primeiro_mes
    if ultimo is None or mes > ultimo:
        raise IndiceNaoPublicado(
            f"O {serie.indice} de {mes} ({papel}) ainda não foi publicado. "
            f"Última observação disponível: {ultimo or 'nenhuma'}.")
    if primeiro is not None and mes < primeiro:
        raise SerieIncompleta(
            f"O mês {mes} ({papel}) está antes do início da série disponível ({primeiro}).")
    raise SerieIncompleta(f"A série {serie.indice} não tem observação para {mes}.")


def _compor(serie: SerieInflacao, inicio: Mes, fim: Mes) -> Decimal:
    """Π (1 + v/100) para os meses de inicio até fim, inclusive."""
    faltam = serie.faltando(inicio, fim)
    if faltam:
        raise SerieIncompleta(
            f"Série {serie.indice} incompleta: faltam observações para "
            + ", ".join(str(m) for m in faltam[:12]) + ("..." if len(faltam) > 12 else ""))
    fator = UM
    for o in serie.recorte(inicio, fim):
        fator *= UM + o.variacao / CEM
    return fator


@dataclass(frozen=True)
class Acumulado:
    inicio: Mes
    fim: Mes
    fator: Decimal
    percentual: Decimal
    metodo: str  # "razao_de_indices" | "composicao_mensal"


def acumulado(serie: SerieInflacao, inicio: Mes, fim: Mes) -> Acumulado:
    """Inflação acumulada nos meses [inicio, fim], inclusive."""
    if fim < inicio:
        raise EntradaInvalida("O mês final deve ser igual ou posterior ao mês inicial.")
    _exigir_publicado(serie, fim, "fim do período")
    _exigir_publicado(serie, inicio, "início do período")
    anterior = serie.get(inicio.somar(-1))
    obs_fim = serie.get(fim)
    if anterior is not None and anterior.numero_indice is not None and obs_fim.numero_indice:
        fator = obs_fim.numero_indice / anterior.numero_indice
        metodo = "razao_de_indices"
    else:
        fator = _compor(serie, inicio, fim)
        metodo = "composicao_mensal"
    return Acumulado(inicio, fim, fator, (fator - UM) * CEM, metodo)
