"""Formatação pt-BR para a interface. O arredondamento (ROUND_HALF_UP) só acontece aqui."""

from __future__ import annotations

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

MENOS = "−"  # sinal de menos tipográfico, como no Salário Real


def arred(valor: Decimal, casas: int = 2) -> Decimal:
    return Decimal(valor).quantize(Decimal(1).scaleb(-casas), rounding=ROUND_HALF_UP)


def num(valor: Decimal | float | int, casas: int = 2) -> str:
    """Decimal("1234.5") -> "1.234,50"; negativos com o sinal de menos tipográfico."""
    q = arred(Decimal(str(valor)), casas)
    sinal = MENOS if q < 0 else ""
    inteiro, _, frac = f"{abs(q):f}".partition(".")
    grupos = []
    while len(inteiro) > 3:
        grupos.insert(0, inteiro[-3:])
        inteiro = inteiro[:-3]
    grupos.insert(0, inteiro)
    return sinal + ".".join(grupos) + ("," + frac if casas else "")


def pct(valor: Decimal, casas: int = 2, sinal: bool = False) -> str:
    """Decimal("6.1678") -> "6,17%"; com sinal, "+6,17%" (zero fica sem sinal)."""
    texto = num(valor, casas)
    if sinal and arred(Decimal(str(valor)), casas) > 0:
        texto = "+" + texto
    return texto + "%"


def pp(valor: Decimal) -> str:
    """Diferença em pontos percentuais: "+1,52 p.p.", "−0,40 p.p.", "0,00 p.p."."""
    q = arred(valor, 2)
    marca = "+" if q > 0 else MENOS if q < 0 else ""
    return f"{marca}{num(abs(q), 2)} p.p."


def reais(valor: Decimal) -> str:
    return "R$ " + num(valor, 2)


def data_hora(momento: datetime) -> str:
    return momento.strftime("%d/%m/%Y %H:%M")
