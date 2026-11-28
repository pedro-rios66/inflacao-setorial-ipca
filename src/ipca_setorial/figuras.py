"""Gráficos do TCC, gerados a partir dos resultados da análise."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from .analise import formatar  # noqa: E402
from .config import GERAL, NOMES  # noqa: E402

FUNDO, TINTA, TINTA2 = "#fcfcfb", "#0b0b0b", "#52514e"
AZUL, AZUL_E, VERM, GRADE = "#2a78d6", "#184f95", "#d03b3b", "#e3e2de"
DIVERGENTE = LinearSegmentedColormap.from_list(
    "div", ["#184f95", "#2a78d6", "#9ec5f4", "#f0efec", "#f0a9a9", "#d03b3b", "#8f2020"])
MES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]

plt.rcParams.update({
    "figure.facecolor": FUNDO, "axes.facecolor": FUNDO, "savefig.facecolor": FUNDO,
    "font.size": 9, "text.color": TINTA, "axes.labelcolor": TINTA2,
    "axes.edgecolor": GRADE, "xtick.color": TINTA2, "ytick.color": TINTA2,
    "axes.grid": True, "grid.color": GRADE, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 1.3,
})


def _salvar(fig, destino):
    fig.savefig(destino, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return destino


def gerar(largo, perfis, comp, contrib, diretorio):
    """Gera os seis gráficos da seção de resultados e devolve os caminhos."""
    d = Path(diretorio)
    d.mkdir(parents=True, exist_ok=True)
    grupos = [c for c in largo.columns if c != GERAL]
    dp = largo[grupos].std().sort_values(ascending=False)
    ordem = [GERAL] + list(dp.index)
    saidas = []

    fig, axes = plt.subplots(5, 2, figsize=(9.5, 10.5), sharex=True, sharey=True)
    for ax, g in zip(axes.ravel(), ordem):
        ax.axhline(0, color=TINTA2, lw=0.7, alpha=0.5)
        ax.plot(largo.index, largo[g], color=AZUL_E if g == GERAL else AZUL, lw=1.0)
        ax.set_title(NOMES[g], fontsize=9.5, loc="left",
                     fontweight="bold" if g == GERAL else "normal")
        ax.text(0.985, 0.90, "dp " + formatar(largo[g].std()), transform=ax.transAxes,
                ha="right", va="top", fontsize=8, color=TINTA2)
        ax.grid(axis="x", visible=False)
    fig.supylabel("Variação mensal (%)", fontsize=9, color=TINTA2)
    saidas.append(_salvar(fig, d / "grafico1_series.png"))

    asc = dp.sort_values()
    fig, ax = plt.subplots(figsize=(7.4, 3.8))
    ax.barh([NOMES[i] for i in asc.index], asc.values, color=AZUL, height=0.62)
    g_dp = largo[GERAL].std()
    ax.axvline(g_dp, color=VERM, lw=1.4, ls="--")
    ax.text(g_dp + 0.02, -0.72, "Índice geral: " + formatar(g_dp), color=VERM, fontsize=8.5)
    for i, v in enumerate(asc.values):
        ax.text(v + 0.015, i, formatar(v), va="center", fontsize=8.5, color=TINTA2)
    ax.set_xlabel("Desvio-padrão da variação mensal (p.p.)")
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, asc.max() * 1.16)
    saidas.append(_salvar(fig, d / "grafico2_volatilidade.png"))

    fig, ax = plt.subplots(figsize=(7.4, 5.0))
    for g in ordem:
        x, y = comp.loc[g, "forca_tendencia"], comp.loc[g, "forca_sazonalidade"]
        ax.scatter(x, y, s=95 if g == GERAL else 75, color=AZUL_E if g == GERAL else AZUL,
                   zorder=3, edgecolor=FUNDO, linewidth=1.6)
        off = {"Indice geral": (10, -2), "Despesas pessoais": (10, -9), "Habitacao": (10, 4),
               "Transportes": (10, -9), "Comunicacao": (10, 2),
               "Artigos de residencia": (10, -10)}.get(g, (9, 4))
        ax.annotate(NOMES[g], (x, y), textcoords="offset points", xytext=off, fontsize=8.4)
    ax.axhline(0.5, color=TINTA2, lw=0.7, ls=":", alpha=0.6)
    ax.axvline(0.5, color=TINTA2, lw=0.7, ls=":", alpha=0.6)
    ax.set_xlabel("Força da tendência")
    ax.set_ylabel("Força da sazonalidade")
    ax.set_xlim(-0.03, 0.78)
    ax.set_ylim(-0.03, 1.05)
    saidas.append(_salvar(fig, d / "grafico3_forcas.png"))

    saz = perfis.loc[ordem]
    lim = 0.8
    fig, ax = plt.subplots(figsize=(9.2, 4.4))
    im = ax.imshow(saz.values, cmap=DIVERGENTE, vmin=-lim, vmax=lim, aspect="auto")
    ax.set_xticks(range(12), MES)
    ax.set_yticks(range(len(saz)), [NOMES[i] for i in saz.index])
    for i in range(saz.shape[0]):
        for j in range(saz.shape[1]):
            v = saz.values[i, j]
            ax.text(j, i, formatar(v), ha="center", va="center", fontsize=7.2,
                    color="#ffffff" if abs(v) > lim * 0.62 else TINTA)
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(im, ax=ax, shrink=0.8, pad=0.015)
    cb.set_label("Fator sazonal médio (p.p.) — escala truncada em ±0,8", fontsize=8.5)
    cb.outline.set_visible(False)
    saidas.append(_salvar(fig, d / "grafico4_sazonal.png"))

    corr = largo[grupos].corr()
    fig, ax = plt.subplots(figsize=(7.2, 6.0))
    im = ax.imshow(corr.values, cmap=DIVERGENTE, vmin=-0.4, vmax=0.4)
    ax.set_xticks(range(len(corr)), [NOMES[i] for i in corr.columns], rotation=45,
                  ha="right", fontsize=8)
    ax.set_yticks(range(len(corr)), [NOMES[i] for i in corr.index], fontsize=8)
    for i in range(len(corr)):
        for j in range(len(corr)):
            v = corr.values[i, j]
            ax.text(j, i, formatar(v), ha="center", va="center", fontsize=7,
                    color="#ffffff" if abs(v) > 0.28 else TINTA)
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(im, ax=ax, shrink=0.75, pad=0.02)
    cb.set_label("Correlação de Pearson", fontsize=8.5)
    cb.outline.set_visible(False)
    saidas.append(_salvar(fig, d / "grafico5_correlacao.png"))

    t = contrib.sort_values("part_variancia")
    fig, ax = plt.subplots(figsize=(7.6, 3.9))
    y = np.arange(len(t))
    ax.barh(y - 0.19, t["part_variancia"], height=0.36, color=AZUL,
            label="Participação na variância")
    ax.barh(y + 0.19, t["peso_medio"], height=0.36, color="#9ec5f4",
            label="Peso médio no índice")
    ax.set_yticks(y, [NOMES[i] for i in t.index])
    for i, (v, p) in enumerate(zip(t["part_variancia"], t["peso_medio"])):
        ax.text(v + 0.5, i - 0.19, formatar(v, 1) + "%", va="center", fontsize=8, color=TINTA2)
        ax.text(p + 0.5, i + 0.19, formatar(p, 1) + "%", va="center", fontsize=8, color=TINTA2)
    ax.set_xlabel("Percentual (%)")
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, 46)
    ax.legend(frameon=False, fontsize=8.5, loc="lower right")
    saidas.append(_salvar(fig, d / "grafico6_contribuicao.png"))
    return saidas
