import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ipca_setorial import consolidacao, extracao  # noqa: E402
from ipca_setorial.config import DIR_BRUTO, GERAL, GRUPOS, VARIAVEIS  # noqa: E402


@pytest.fixture(scope="session")
def base_real():
    """Base consolidada a partir dos arquivos brutos versionados."""
    longo = consolidacao.consolidar(extracao.ler_bruto(DIR_BRUTO))
    largo = consolidacao.recortar(consolidacao.pivotar(longo), "2012-01-01", "2025-12-01")
    pesos = consolidacao.recortar(consolidacao.pivotar(longo, "peso_mensal"),
                                  "2012-01-01", "2025-12-01")
    acum = consolidacao.pivotar(longo, "var_acum_12m")
    return longo, largo, pesos, acum


def resposta_sidra(meses, valor="0.5", faltando=None):
    """Resposta sintética no formato da API do SIDRA."""
    cab = {"V": "Valor", "D2C": "Variável (Código)", "D3C": "Mês (Código)",
           "D4C": "Geral, grupo (Código)"}
    linhas = [cab]
    for m in meses:
        for v in VARIAVEIS:
            for g in GRUPOS:
                val = "..." if faltando == (m, v, g) else valor
                linhas.append({"V": val, "D2C": v, "D3C": m, "D4C": g})
    return linhas


@pytest.fixture
def sintetica():
    return resposta_sidra


def largo_sintetico(n=168, semente=0):
    """Nove grupos com pesos fixos e índice geral coerente com a soma ponderada."""
    rng = np.random.default_rng(semente)
    idx = pd.date_range("2012-01-01", periods=n, freq="MS")
    grupos = [g for g in GRUPOS.values() if g != GERAL]
    x = pd.DataFrame(rng.normal(0.4, 0.5, (n, len(grupos))), index=idx, columns=grupos)
    w = pd.DataFrame(np.tile(np.full(len(grupos), 100 / len(grupos)), (n, 1)),
                     index=idx, columns=grupos)
    x[GERAL] = (x[grupos] * w[grupos] / 100).sum(axis=1)
    return x, w
