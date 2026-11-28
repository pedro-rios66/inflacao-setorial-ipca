"""Camada de dados do painel: leitura local e reextração no SIDRA/IBGE.

A extração, a normalização e a verificação das respostas da API são feitas
pelo pacote ipca_setorial (módulos extracao, consolidacao e validacao), o
mesmo usado no TCC. Este módulo só decide onde os arquivos do painel ficam.

Fontes:
  Tabela 1419 - jan/2012 a dez/2019 (estrutura POF 2008-2009)
  Tabela 7060 - jan/2020 em diante  (estrutura POF 2017-2018)
"""

import json
import os
from datetime import datetime

import pandas as pd

from pacote import config, consolidacao, extracao, validacao

DIR = os.path.dirname(os.path.abspath(__file__))
DIR_DADOS = os.path.join(DIR, "dados")
CSV_LONGO = os.path.join(DIR_DADOS, "ipca_grupos.csv")
CSV_WIDE = os.path.join(DIR_DADOS, "ipca_grupos_wide.csv")

GERAL = config.GERAL
GRUPOS = config.GRUPOS
VARIAVEIS = config.VARIAVEIS
NOMES = config.NOMES

MES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
       "Jul", "Ago", "Set", "Out", "Nov", "Dez"]


# --------------------------------------------------------------- leitura local
def ler_local():
    """Devolve (longo, wide) a partir dos CSV versionados no repositório."""
    longo = pd.read_csv(CSV_LONGO, parse_dates=["data"])
    wide = pd.read_csv(CSV_WIDE, parse_dates=["data"], index_col="data")
    wide.index = pd.DatetimeIndex(wide.index).to_period("M").to_timestamp()
    wide = wide.asfreq("MS")
    return longo, wide


def data_do_arquivo():
    """Data de modificação do CSV consolidado, para exibição no rodapé."""
    if not os.path.exists(CSV_WIDE):
        return None
    return datetime.fromtimestamp(os.path.getmtime(CSV_WIDE))


# --------------------------------------------------------- reextração no SIDRA
def atualizar_do_sidra(sessao=None, tentativas=2, espera=1.0):
    """Rebusca as duas tabelas, valida e só então regrava os arquivos locais.

    Levanta exceção quando a API não responde ou a resposta está incompleta;
    nesse caso nenhum arquivo é alterado. Quem chama trata a exceção.
    """
    brutos = {t: extracao.baixar(t, p, sessao=sessao, tentativas=tentativas, espera=espera)
              for t, p in config.TABELAS.items()}
    longo = consolidacao.consolidar(brutos)
    wide = consolidacao.pivotar(longo)

    # --- validação antes de gravar ---
    if wide.shape[1] != len(GRUPOS):
        raise ValueError("esperadas %d séries, obtidas %d" % (len(GRUPOS), wide.shape[1]))
    comp = validacao.completude(wide)

    os.makedirs(DIR_DADOS, exist_ok=True)
    for t, dados_t in brutos.items():
        with open(extracao.caminho_bruto(DIR_DADOS, t), "w", encoding="utf-8") as fh:
            json.dump(dados_t, fh, ensure_ascii=False)
    longo.to_csv(CSV_LONGO, index=False, encoding="utf-8")
    wide.rename_axis("data").to_csv(CSV_WIDE, encoding="utf-8")

    return {
        "inicio": wide.index.min().strftime("%m/%Y"),
        "fim": wide.index.max().strftime("%m/%Y"),
        "n_meses": comp["meses"],
        "n_series": comp["series"],
        "meses_ausentes": [pd.Timestamp(d).strftime("%m/%Y") for d in comp["meses_ausentes"]],
        "nulos": comp["nulos"],
        "registros": len(longo),
    }
