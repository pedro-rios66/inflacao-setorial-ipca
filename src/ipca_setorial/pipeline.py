"""Orquestração: bruto -> consolidado -> validado -> analisado -> relatado.

Cada etapa grava seu produto em disco e registra o tempo gasto, de modo que a
execução completa possa ser auditada e repetida por terceiros.
"""

import json
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import __version__, analise, consolidacao, extracao, figuras, integridade, validacao
from .config import (DIR_BRUTO, DIR_RESULTADOS, DIR_TRATADO, GERAL, MANIFESTO, PADRAO)


class Cronometro:
    def __init__(self):
        self.etapas = {}

    def medir(self, nome):
        crono = self

        class _Ctx:
            def __enter__(self):
                self.t0 = time.perf_counter()

            def __exit__(self, *exc):
                crono.etapas[nome] = round(time.perf_counter() - self.t0, 3)
                print("  [{:>6.2f} s] {}".format(crono.etapas[nome], nome))

        return _Ctx()


def _json(obj):
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (pd.Timestamp,)):
        return str(obj.date())
    raise TypeError(type(obj))


def executar(atualizar=False, parametros=PADRAO, dir_bruto=DIR_BRUTO,
             dir_tratado=DIR_TRATADO, dir_resultados=DIR_RESULTADOS,
             manifesto=MANIFESTO, gerar_figuras=True):
    """Executa o fluxo completo e devolve o dicionário de resultados."""
    c = Cronometro()
    dir_tratado, dir_resultados = Path(dir_tratado), Path(dir_resultados)
    dir_tratado.mkdir(parents=True, exist_ok=True)
    dir_resultados.mkdir(parents=True, exist_ok=True)

    with c.medir("1. extração"):
        if atualizar:
            extracao.extrair_tudo(dir_bruto)
            integridade.gerar(dir_bruto, manifesto)
        elif Path(manifesto).exists():
            problemas = integridade.verificar(dir_bruto, manifesto)
            if problemas:
                raise validacao.ErroDeValidacao("dados brutos não conferem: {}".format(problemas))
        brutos = extracao.ler_bruto(dir_bruto)

    with c.medir("2. consolidação"):
        longo = consolidacao.consolidar(brutos)
        longo.to_csv(dir_tratado / "ipca_grupos_longo.csv", index=False)
        completo = consolidacao.pivotar(longo)
        largo = consolidacao.recortar(completo, parametros.inicio, parametros.fim)
        pesos = consolidacao.recortar(consolidacao.pivotar(longo, "peso_mensal"),
                                      parametros.inicio, parametros.fim)
        acum12 = consolidacao.pivotar(longo, "var_acum_12m")
        largo.to_csv(dir_tratado / "ipca_grupos_largo.csv")

    with c.medir("3. validação"):
        val = validacao.validar(largo, pesos, acum12, parametros)

    with c.medir("4. análise"):
        grupos = [g for g in largo.columns if g != GERAL]
        desc = analise.descritivas(largo)
        cota = analise.limite_desvio_agregado(largo, pesos)
        est = analise.estacionariedade(largo, parametros)
        comp, perfis, resid, tend = analise.componentes(largo, parametros)
        dep, banda = analise.dependencia(largo, resid, parametros)
        corr_s, r_crit = analise.correlacao_pares(largo[grupos], parametros.alfa)
        corr_r, _ = analise.correlacao_pares(resid[grupos], parametros.alfa)
        ccf_s = analise.maior_ccf(largo[grupos], parametros.defasagens_ccf)
        ccf_r = analise.maior_ccf(resid[grupos], parametros.defasagens_ccf)
        contrib, rho = analise.contribuicao(largo, pesos)
        qb = analise.quebra(largo)

    with c.medir("5. relatório"):
        for nome, df in [("descritivas", desc), ("estacionariedade", est),
                         ("componentes_stl", comp), ("fatores_sazonais", perfis),
                         ("dependencia", dep), ("correlacao_series", corr_s),
                         ("correlacao_residuos", corr_r), ("contribuicao", contrib),
                         ("quebra_2020", qb)]:
            df.to_csv(dir_resultados / "{}.csv".format(nome))
        resultados = {
            "versao_pacote": __version__,
            "ambiente": {"python": platform.python_version(), "pandas": pd.__version__,
                         "numpy": np.__version__},
            "recorte": [parametros.inicio, parametros.fim], "meses": int(len(largo)),
            "validacao": val,
            "cota_desvio_agregado": cota,
            "dependencia_banda_95": banda,
            "correlacao_r_critico": r_crit,
            "correlacao_series": analise.resumo_correlacao(corr_s),
            "correlacao_residuos": analise.resumo_correlacao(corr_r),
            "ccf_series": ccf_s, "ccf_residuos": ccf_r,
            "contribuicao_spearman_var_cov": rho,
        }
        (dir_resultados / "resultados.json").write_text(
            json.dumps(resultados, ensure_ascii=False, indent=1, default=_json),
            encoding="utf-8")

    if gerar_figuras:
        with c.medir("6. figuras"):
            figuras.gerar(largo, perfis, comp, contrib, dir_resultados / "figuras")

    resultados["tempos_s"] = c.etapas
    (dir_resultados / "tempos.json").write_text(json.dumps(c.etapas, indent=1), encoding="utf-8")
    return resultados
