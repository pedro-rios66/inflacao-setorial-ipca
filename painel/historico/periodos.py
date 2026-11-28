"""Meses no formato AAAA-MM (competência)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

_FORMATO = re.compile(r"^(\d{4})-(\d{2})$")
_ABREV = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
_EXTENSO = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
            "setembro", "outubro", "novembro", "dezembro"]


@dataclass(frozen=True, eq=False)
class Mes:
    ano: int
    mes: int

    # Igualdade e hash também por (ano, mes), sem checar a classe: com instâncias
    # de versões recarregadas, `m in dict` e `lista.index(m)` falhariam (o que
    # aparecia como "faltam dados" e "Mes(...) is not in list").
    def __eq__(self, outro: object) -> bool:
        c = self._chave(outro)
        return NotImplemented if c is None else c[0] == c[1]

    def __hash__(self) -> int:
        return hash((self.ano, self.mes))

    # Ordenação por (ano, mes) sem exigir a mesma identidade de classe: o
    # Streamlit recarrega módulos e pode deixar instâncias de duas versões da
    # classe em circulação, o que quebra o order=True do dataclass.
    def _chave(self, outro: object) -> tuple[tuple[int, int], tuple[int, int]] | None:
        try:
            return (self.ano, self.mes), (outro.ano, outro.mes)  # type: ignore[attr-defined]
        except AttributeError:
            return None

    def __lt__(self, outro: object) -> bool:
        c = self._chave(outro)
        return NotImplemented if c is None else c[0] < c[1]

    def __le__(self, outro: object) -> bool:
        c = self._chave(outro)
        return NotImplemented if c is None else c[0] <= c[1]

    def __gt__(self, outro: object) -> bool:
        c = self._chave(outro)
        return NotImplemented if c is None else c[0] > c[1]

    def __ge__(self, outro: object) -> bool:
        c = self._chave(outro)
        return NotImplemented if c is None else c[0] >= c[1]

    def __post_init__(self) -> None:
        if not 1 <= self.mes <= 12:
            raise ValueError("Mês deve estar entre 01 e 12")
        if not 1900 <= self.ano <= 2100:
            raise ValueError("Ano fora do intervalo suportado")

    @classmethod
    def ler(cls, texto: str) -> Mes:
        m = _FORMATO.match(texto.strip()) if isinstance(texto, str) else None
        if not m:
            raise ValueError("Use o formato AAAA-MM")
        return cls(int(m.group(1)), int(m.group(2)))

    @classmethod
    def de_data(cls, valor: date) -> Mes:
        return cls(valor.year, valor.month)

    def somar(self, n: int) -> Mes:
        i = self.ano * 12 + (self.mes - 1) + n
        return Mes(i // 12, i % 12 + 1)

    def meses_ate(self, outro: Mes) -> int:
        return (outro.ano * 12 + outro.mes) - (self.ano * 12 + self.mes)

    def primeiro_dia(self) -> date:
        return date(self.ano, self.mes, 1)

    @property
    def rotulo(self) -> str:
        """2026-03 -> mar/2026."""
        return f"{_ABREV[self.mes - 1]}/{self.ano}"

    @property
    def extenso(self) -> str:
        """2026-03 -> março de 2026."""
        return f"{_EXTENSO[self.mes - 1]} de {self.ano}"

    def __str__(self) -> str:
        return f"{self.ano:04d}-{self.mes:02d}"


def intervalo(inicio: Mes, fim: Mes) -> list[Mes]:
    """Meses de `inicio` até `fim`, inclusive. Lista vazia se fim < inicio."""
    return [inicio.somar(i) for i in range(inicio.meses_ate(fim) + 1)]
