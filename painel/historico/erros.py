"""Erros padronizados (código + mensagem), exibidos na interface sem stack trace."""

from __future__ import annotations

from typing import Any


class ErroHistorico(Exception):
    codigo = "ERRO"

    def __init__(self, mensagem: str, detalhes: list[Any] | None = None) -> None:
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.detalhes = detalhes


class EntradaInvalida(ErroHistorico):
    codigo = "INVALID_INPUT"


class IndiceNaoPublicado(ErroHistorico):
    """O índice do mês pedido ainda não foi publicado."""

    codigo = "INDEX_NOT_PUBLISHED"


class SerieIncompleta(ErroHistorico):
    codigo = "INCOMPLETE_SERIES"


class SemObservacoes(ErroHistorico):
    codigo = "NO_OBSERVATIONS"


class FonteIndisponivel(ErroHistorico):
    codigo = "EXTERNAL_SERVICE_UNAVAILABLE"


class DadosInvalidosDaFonte(ErroHistorico):
    """A fonte respondeu, mas com dados inválidos."""

    codigo = "UPSTREAM_INVALID_DATA"
