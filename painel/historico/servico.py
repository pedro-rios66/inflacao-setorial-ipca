"""Serviço do histórico: fontes em ordem, cache com validade e cópia antiga sinalizada.

- As fontes de IPCA/INPC são tentadas na ordem configurada (IBGE e depois BCB).
  Cada resultado usa UMA série de UMA fonte; observações de fontes diferentes nunca
  são misturadas.
- Se todas falharem e houver cópia vencida no cache, ela é devolvida com
  `desatualizado=True`, junto com a data da consulta.
- Mês não publicado gera erro explícito; nenhum outro mês é usado no lugar.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Generic, TypeVar

import requests

from . import config
from .erros import (EntradaInvalida, ErroHistorico, FonteIndisponivel, IndiceNaoPublicado,
                    SemObservacoes)
from .fontes import (GRUPOS, Categoria, DadosGrupos, DetalheGrupo, FonteBCB, FonteGruposIBGE,
                     FonteIBGE, FonteSelic, InfoFonte, SerieDaFonte, SerieMensal)
from .indicadores import (GruposNoPeriodo, HistoricoSubitem, PontoJuros, SubitensNoPeriodo,
                          grupos_no_periodo, historico_subitem, juros_12m, subitens_no_periodo)
from .inflacao import Acumulado, Observacao, SerieInflacao, acumulado
from .periodos import Mes

log = logging.getLogger("painel.historico")
T = TypeVar("T")


class CacheTTL:
    """Cache em memória com validade. Entradas vencidas não são apagadas: servem de
    cópia antiga quando a fonte está indisponível (sempre sinalizada)."""

    def __init__(self, validade_s: float, relogio: Callable[[], float] = time.monotonic) -> None:
        self._validade = validade_s
        self._relogio = relogio
        self._dados: dict[str, tuple[float, object]] = {}
        self._trava = threading.Lock()

    def valido(self, chave: str):
        with self._trava:
            e = self._dados.get(chave)
            if e is None or self._relogio() - e[0] > self._validade:
                return None
            return e[1]

    def qualquer(self, chave: str):
        with self._trava:
            e = self._dados.get(chave)
            return e[1] if e else None

    def guardar(self, chave: str, valor: object) -> None:
        with self._trava:
            self._dados[chave] = (self._relogio(), valor)

    def limpar(self) -> None:
        with self._trava:
            self._dados.clear()


@dataclass(frozen=True)
class EmCache(Generic[T]):
    valor: T
    desatualizado: bool


@dataclass(frozen=True)
class ResultadoSerie:
    serie: SerieInflacao
    fonte: InfoFonte
    consultado_em: datetime
    desatualizado: bool
    erros_fontes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class HistoricoInflacao:
    resultado: ResultadoSerie
    inicio: Mes
    fim: Mes
    observacoes: list[Observacao]
    faltando: list[Mes]
    acumulado: Acumulado | None
    acumulado_ate: dict[Mes, Acumulado]  # do início até cada mês (vazio se houver lacunas)

    @property
    def fim_apos_ultimo(self) -> bool:
        u = self.resultado.serie.ultimo_mes
        return bool(u and self.fim > u)


@dataclass(frozen=True)
class ResultadoJuros:
    pontos: list[PontoJuros]
    inflacao: ResultadoSerie
    selic: EmCache[SerieMensal]


@dataclass(frozen=True)
class ResultadoGrupos:
    resultado: GruposNoPeriodo
    dados: EmCache[DadosGrupos]
    inicio_pedido: Mes
    fim_pedido: Mes

    @property
    def inicio_ajustado(self) -> bool:
        """Só o início anterior a 2020 gera aviso; o fim não publicado já é avisado na consulta."""
        return self.resultado.inicio > self.inicio_pedido


@dataclass(frozen=True)
class ResultadoSubitens:
    grupos: ResultadoGrupos
    codigo_grupo: str
    resultado: SubitensNoPeriodo
    detalhe: EmCache[DetalheGrupo]


@dataclass(frozen=True)
class ResultadoHistoricoSubitem:
    grupos: ResultadoGrupos
    codigo_grupo: str
    subitem: Categoria
    item: str
    peso: Decimal | None
    resultado: HistoricoSubitem
    detalhe: EmCache[DetalheGrupo]


class ServicoHistorico:
    def __init__(self, fontes_inflacao, selic: FonteSelic, grupos: FonteGruposIBGE,
                 cache: CacheTTL, servir_antiga: bool = config.SERVIR_COPIA_ANTIGA) -> None:
        self._fontes = list(fontes_inflacao)
        self._selic = selic
        self._grupos = grupos
        self._cache = cache
        self._servir_antiga = servir_antiga

    # ---------------------------------------------------------------- utilitários
    def _em_cache(self, chave: str, carregar: Callable[[], T], oque: str) -> EmCache[T]:
        novo = self._cache.valido(chave)
        if novo is not None:
            return EmCache(novo, False)
        try:
            valor = carregar()
        except ErroHistorico as exc:
            log.warning("Falha ao obter %s: %s", oque, exc.mensagem)
            antigo = self._cache.qualquer(chave) if self._servir_antiga else None
            if antigo is not None:
                return EmCache(antigo, True)
            raise
        self._cache.guardar(chave, valor)
        return EmCache(valor, False)

    @staticmethod
    def validar_indice(indice: str) -> str:
        c = indice.upper()
        if c not in config.INDICES:
            raise EntradaInvalida(f"Índice não suportado: {indice}. Use IPCA ou INPC.")
        return c

    # ------------------------------------------------------------------ inflação
    def serie(self, indice: str) -> ResultadoSerie:
        codigo = self.validar_indice(indice)
        erros: list[str] = []
        candidatas = [f for f in self._fontes if f.suporta(codigo)]
        for fonte in candidatas:
            chave = f"{fonte.id_fonte}:{codigo}"
            em_cache: SerieDaFonte | None = self._cache.valido(chave)
            if em_cache is not None:
                return ResultadoSerie(em_cache.serie, em_cache.fonte, em_cache.consultado_em,
                                      False, erros)
            try:
                obtida = fonte.buscar(codigo)
            except ErroHistorico as exc:
                log.warning("Fonte %s falhou para %s: %s", fonte.id_fonte, codigo, exc.mensagem)
                erros.append(f"{fonte.id_fonte}: {exc.mensagem}")
                continue
            if obtida.serie.ultimo_mes is None:
                erros.append(f"{fonte.id_fonte}: série vazia")
                continue
            self._cache.guardar(chave, obtida)
            return ResultadoSerie(obtida.serie, obtida.fonte, obtida.consultado_em, False, erros)
        if self._servir_antiga:
            for fonte in candidatas:
                antiga = self._cache.qualquer(f"{fonte.id_fonte}:{codigo}")
                if antiga is not None:
                    return ResultadoSerie(antiga.serie, antiga.fonte, antiga.consultado_em,
                                          True, erros)
        raise FonteIndisponivel(
            f"Não foi possível obter a série do {codigo} em nenhuma fonte oficial configurada. "
            "Tente novamente mais tarde.", detalhes=erros or None)

    def historico(self, indice: str, inicio: Mes, fim: Mes) -> HistoricoInflacao:
        if fim < inicio:
            raise EntradaInvalida("O mês final deve ser igual ou posterior ao mês inicial.")
        res = self.serie(indice)
        s = res.serie
        obs = s.recorte(inicio, fim)
        if not obs:
            raise SemObservacoes(
                f"Não há observações publicadas do {s.indice} entre {inicio.rotulo} e "
                f"{fim.rotulo}. Série disponível de {s.primeiro_mes.rotulo} a "
                f"{s.ultimo_mes.rotulo}.")
        fim_ef = min(fim, s.ultimo_mes or fim)
        ini_ef = max(inicio, s.primeiro_mes or inicio)
        faltando = s.faltando(ini_ef, fim_ef)
        acum, ate = None, {}
        if not faltando:
            acum = acumulado(s, ini_ef, fim_ef)
            ate = {o.mes: acumulado(s, ini_ef, o.mes) for o in obs}
        return HistoricoInflacao(res, inicio, fim, obs, faltando, acum, ate)

    # ---------------------------------------------------------------- juros
    def selic(self) -> EmCache[SerieMensal]:
        return self._em_cache("bcb:selic", self._selic.buscar, "Selic")

    def juros(self, indice: str, inicio: Mes, fim: Mes) -> ResultadoJuros:
        if fim < inicio:
            raise EntradaInvalida("O mês final deve ser igual ou posterior ao mês inicial.")
        inflacao = self.serie(indice)
        selic = self.selic()
        return ResultadoJuros(juros_12m(inflacao.serie, selic.valor.valores, inicio, fim),
                              inflacao, selic)

    # ---------------------------------------------------------------- grupos
    def dados_grupos(self) -> EmCache[DadosGrupos]:
        return self._em_cache("ibge:grupos", self._grupos.buscar, "grupos do IPCA")

    def grupos(self, inicio: Mes, fim: Mes) -> ResultadoGrupos:
        """Grupos do IPCA (Brasil), com o período limitado ao que a tabela 7060 cobre."""
        if fim < inicio:
            raise EntradaInvalida("O mês final deve ser igual ou posterior ao mês inicial.")
        dados = self.dados_grupos()
        ultimo = dados.valor.ultimo_mes
        variacoes = dados.valor.geral.variacao
        if ultimo is None or not variacoes:
            raise IndiceNaoPublicado("O IBGE ainda não publicou o IPCA por grupos.")
        primeiro = min(variacoes)
        ini, fi = max(inicio, primeiro), min(fim, ultimo)
        if ini > fi:
            raise EntradaInvalida(
                f"O IPCA por grupos cobre de {primeiro.rotulo} a {ultimo.rotulo} (tabela 7060 "
                "do IBGE). Escolha um período dentro desse intervalo.")
        r = grupos_no_periodo(dados.valor.geral, dados.valor.grupos, ini, fi)
        return ResultadoGrupos(r, dados, inicio, fim)

    def _detalhe(self, codigo_grupo: str) -> EmCache[DetalheGrupo]:
        def carregar() -> DetalheGrupo:
            cat = self._em_cache("ibge:catalogo", self._grupos.catalogo,
                                 "categorias do IPCA").valor
            return self._grupos.detalhe(codigo_grupo, cat)
        return self._em_cache(f"ibge:detalhe:{codigo_grupo}", carregar, "subitens do IPCA")

    def subitens(self, codigo_grupo: str, inicio: Mes, fim: Mes) -> ResultadoSubitens:
        """Subitens de um grupo no mesmo período ajustado da análise por grupos."""
        if codigo_grupo not in GRUPOS:
            raise EntradaInvalida("Grupo do IPCA não encontrado.")
        g = self.grupos(inicio, fim)
        det = self._detalhe(codigo_grupo)
        itens = {c.codigo_ibge: c.nome for c in det.valor.itens}
        linhas = [(c.codigo_ibge, itens.get(c.codigo_ibge[:4], ""), c.nome, s)
                  for c, s in det.valor.subitens]
        r = subitens_no_periodo(linhas, g.resultado.geral, g.resultado.inicio, g.resultado.fim)
        return ResultadoSubitens(g, codigo_grupo, r, det)

    def historico_subitem(self, codigo_grupo: str, codigo_subitem: str,
                          inicio: Mes, fim: Mes) -> ResultadoHistoricoSubitem:
        if codigo_grupo not in GRUPOS:
            raise EntradaInvalida("Grupo do IPCA não encontrado.")
        g = self.grupos(inicio, fim)
        det = self._detalhe(codigo_grupo)
        achado = next(((c, s) for c, s in det.valor.subitens if c.id == codigo_subitem), None)
        if achado is None:
            raise EntradaInvalida("Subitem não encontrado neste grupo do IPCA.")
        cat, serie = achado
        b = g.resultado
        r = historico_subitem(serie, g.dados.valor.geral, b.inicio, b.fim)
        itens = {c.codigo_ibge: c.nome for c in det.valor.itens}
        return ResultadoHistoricoSubitem(g, codigo_grupo, cat, itens.get(cat.codigo_ibge[:4], ""),
                                         serie.peso.get(b.fim), r, det)


def criar_servico(sessao=None) -> ServicoHistorico:
    """Monta o serviço com as fontes oficiais na ordem de config.ORDEM_FONTES."""
    sessao = sessao or requests.Session()
    disponiveis = {"ibge": FonteIBGE(sessao), "bcb": FonteBCB(sessao)}
    return ServicoHistorico([disponiveis[i] for i in config.ORDEM_FONTES],
                            FonteSelic(sessao), FonteGruposIBGE(sessao),
                            CacheTTL(config.VALIDADE_CACHE_S))
