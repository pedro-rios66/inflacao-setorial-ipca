"""Configuração do histórico: validade do cache, tempo limite e ordem das fontes."""

from datetime import date

from .periodos import Mes

INICIO_SERIE = Mes(1995, 1)  # após a estabilização do Plano Real
INDICES = ("IPCA", "INPC")
VALIDADE_CACHE_S = 3600.0  # uma hora; vencida, a cópia só é usada se a fonte falhar
TEMPO_LIMITE_S = 20.0
ORDEM_FONTES = ("ibge", "bcb")  # IBGE primeiro; o BCB é a alternativa automática
SERVIR_COPIA_ANTIGA = True


def hoje() -> date:
    """Data de referência (substituída nos testes para não depender do relógio)."""
    return date.today()
