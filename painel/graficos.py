"""Gráficos do painel, em Plotly, com a mesma paleta das figuras do TCC.

As cores acompanham o tema do painel (claro ou escuro), lido de st.context.theme
a cada execução: as figuras são montadas no momento de exibir, e não guardadas
em cache, de modo que mudar o tema refaz os gráficos com a paleta correspondente.
"""

from types import SimpleNamespace

import numpy as np
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from dados import MES, NOMES

CLARO = SimpleNamespace(
    SURFACE="#fcfcfb", INK="#0b0b0b", INK2="#52514e", GRID="#e3e2de", CINZA="#9a9893",
    BLUE="#2a78d6", BLUE_D="#184f95", RED="#d03b3b", GREEN="#1b8f6e",
    ALTA="#b42318", BAIXA="#1b7f5a",  # diferença positiva/negativa nas tabelas
    # escala divergente equivalente à usada nas figuras do TCC
    DIVERGENTE=[[0.00, "#184f95"], [0.17, "#2a78d6"], [0.33, "#9ec5f4"], [0.50, "#f0efec"],
                [0.67, "#f0a9a9"], [0.83, "#d03b3b"], [1.00, "#8f2020"]],
    # cores estáveis por grupo, para que a mesma série tenha a mesma cor em todo o painel
    CORES={
        "Indice geral": "#0b0b0b",
        "Alimentacao e bebidas": "#1b8f6e",
        "Habitacao": "#2a78d6",
        "Artigos de residencia": "#8f6b20",
        "Vestuario": "#7a4fa3",
        "Transportes": "#d03b3b",
        "Saude e cuidados pessoais": "#0f8fa8",
        "Despesas pessoais": "#c06a1f",
        "Educacao": "#184f95",
        "Comunicacao": "#8a8f3f",
    },
)

# mesmas matizes, mais claras, para manter o contraste sobre fundo escuro
ESCURO = SimpleNamespace(
    SURFACE="#121418", INK="#ebe9e4", INK2="#a8a6a0", GRID="#2d3038", CINZA="#5d5b57",
    BLUE="#5b9cf0", BLUE_D="#8ab8f5", RED="#f06b6b", GREEN="#3fbf98",
    ALTA="#ff8a80", BAIXA="#5fd3a8",
    DIVERGENTE=[[0.00, "#8ab8f5"], [0.17, "#5b9cf0"], [0.33, "#2f5f99"], [0.50, "#24272d"],
                [0.67, "#99403f"], [0.83, "#e05a5a"], [1.00, "#f59b9b"]],
    CORES={
        "Indice geral": "#ebe9e4",
        "Alimentacao e bebidas": "#3fbf98",
        "Habitacao": "#5b9cf0",
        "Artigos de residencia": "#d1a54a",
        "Vestuario": "#b08ad6",
        "Transportes": "#f06b6b",
        "Saude e cuidados pessoais": "#3cc3dc",
        "Despesas pessoais": "#ef9a4f",
        "Educacao": "#8ab8f5",
        "Comunicacao": "#c3c86a",
    },
)


def modo():
    """'dark' ou 'light', conforme o tema em uso no navegador."""
    try:
        return "dark" if st.context.theme.type == "dark" else "light"
    except Exception:  # noqa: BLE001 - fora de uma sessão do Streamlit
        return "light"


def C():
    """Paleta do tema atual."""
    return ESCURO if modo() == "dark" else CLARO


# nomes antigos, na paleta clara, mantidos para compatibilidade
SURFACE, INK, INK2, GRID = CLARO.SURFACE, CLARO.INK, CLARO.INK2, CLARO.GRID
BLUE, BLUE_D, RED, GREEN = CLARO.BLUE, CLARO.BLUE_D, CLARO.RED, CLARO.GREEN
DIVERGENTE, CORES = CLARO.DIVERGENTE, CLARO.CORES


def rotulo(c):
    return NOMES.get(c, c)


def _base(fig, altura=420, titulo_y=None):
    """Layout comum. Fundo, fonte e grade não são fixados: ficam a cargo do tema do
    Streamlit, que os ajusta no navegador assim que o visitante troca entre claro e
    escuro, sem precisar refazer o gráfico. As cores das séries vêm da paleta do tema
    em uso na última execução (função C)."""
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(size=13),
        height=altura,
        margin=dict(l=10, r=10, t=30, b=10),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02,
                    xanchor="left", x=0, font=dict(size=11)),
    )
    fig.update_xaxes(zeroline=False)
    fig.update_yaxes(title=titulo_y)
    return fig


def series_mensais(wide, colunas):
    fig = go.Figure()
    for c in colunas:
        fig.add_trace(go.Scatter(
            x=wide.index, y=wide[c], name=rotulo(c), mode="lines",
            line=dict(color=C().CORES.get(c), width=2 if c == "Indice geral" else 1.4),
            hovertemplate="%{y:.2f}%<extra>" + rotulo(c) + "</extra>"))
    fig.add_hline(y=0, line_color=C().INK2, line_width=0.8)
    return _base(fig, 460, "variação mensal (%)")


def volatilidade(desc):
    d = desc.sort_values("Desvio-padrão")
    fig = go.Figure(go.Bar(
        x=d["Desvio-padrão"], y=[rotulo(i) for i in d.index], orientation="h",
        marker_color=[C().CORES.get(i, C().BLUE) for i in d.index],
        hovertemplate="desvio-padrão: %{x:.2f} p.p.<extra>%{y}</extra>"))
    fig.update_layout(hovermode="closest")
    return _base(fig, 420, None)


def dispersao_forcas(forcas):
    fig = go.Figure()
    for c in forcas.index:
        fig.add_trace(go.Scatter(
            x=[forcas.loc[c, "Força da tendência"]],
            y=[forcas.loc[c, "Força da sazonalidade"]],
            mode="markers+text", name=rotulo(c),
            text=[rotulo(c)], textposition="top center",
            textfont=dict(size=10, color=C().INK2),
            marker=dict(size=13, color=C().CORES.get(c, C().BLUE),
                        line=dict(color=C().SURFACE, width=1.5)),
            hovertemplate=("tendência: %{x:.2f}<br>sazonalidade: %{y:.2f}"
                           "<extra>" + rotulo(c) + "</extra>"),
            showlegend=False))
    fig.add_hline(y=0.3, line_dash="dot", line_color=C().GRID)
    fig.add_vline(x=0.3, line_dash="dot", line_color=C().GRID)
    fig.update_layout(hovermode="closest")
    fig.update_xaxes(title="força da tendência", range=[-0.05, 1.05])
    fig.update_yaxes(title="força da sazonalidade", range=[-0.05, 1.05])
    return _base(fig, 500)


def stl_painel(res, nome):
    fig = make_subplots(rows=4, cols=1, shared_xaxes=True,
                        vertical_spacing=0.04,
                        subplot_titles=("Série observada", "Tendência",
                                        "Sazonalidade", "Resíduo"))
    dados = [(res.observed, C().INK), (res.trend, C().BLUE_D),
             (res.seasonal, C().GREEN), (res.resid, C().RED)]
    for i, (s, cor) in enumerate(dados, start=1):
        modo = "lines" if i < 4 else "markers"
        fig.add_trace(go.Scatter(x=s.index, y=s, mode=modo, name="",
                                 line=dict(color=cor, width=1.4),
                                 marker=dict(color=cor, size=4),
                                 showlegend=False,
                                 hovertemplate="%{y:.2f}<extra></extra>"), row=i, col=1)
    fig.add_hline(y=0, row=4, col=1, line_color=C().GRID)
    fig.update_annotations(font=dict(size=12, color=C().INK2))
    fig = _base(fig, 640)
    fig.update_layout(title=None, hovermode="x")
    return fig


def perfil_sazonal(perfil, colunas):
    fig = go.Figure()
    for c in colunas:
        if c not in perfil.index:
            continue
        fig.add_trace(go.Scatter(
            x=MES, y=[perfil.loc[c, m] for m in range(1, 13)],
            mode="lines+markers", name=rotulo(c),
            line=dict(color=C().CORES.get(c), width=1.8),
            hovertemplate="%{y:.2f} p.p.<extra>" + rotulo(c) + "</extra>"))
    fig.add_hline(y=0, line_color=C().INK2, line_width=0.8)
    return _base(fig, 430, "fator sazonal médio (p.p.)")


def mapa_sazonal(perfil, colunas, comprimir=True):
    """Mapa de calor dos fatores sazonais.

    Com `comprimir`, a cor mapeia a raiz quadrada com sinal do fator, de modo
    que o degrau de Educação em fevereiro não achate a leitura dos demais
    grupos. Os valores exibidos no cursor continuam em pontos percentuais.
    """
    linhas = [c for c in colunas if c in perfil.index]
    # da maior para a menor amplitude sazonal, de cima para baixo
    linhas.sort(key=lambda c: perfil.loc[c].max() - perfil.loc[c].min())
    z = np.array([[perfil.loc[c, m] for m in range(1, 13)] for c in linhas])
    if not z.size:
        z = np.zeros((1, 12))
        linhas = ["—"]

    zc = np.sign(z) * np.sqrt(np.abs(z)) if comprimir else z
    lim = float(np.nanmax(np.abs(zc))) or 1.0

    if comprimir:
        marcas = [v for v in (-4, -2, -1, -0.5, 0, 0.5, 1, 2, 4)
                  if abs(v) <= lim ** 2]
        barra = dict(title="p.p.", thickness=12,
                     tickvals=[np.sign(v) * np.sqrt(abs(v)) for v in marcas],
                     ticktext=[("%g" % v) for v in marcas])
    else:
        barra = dict(title="p.p.", thickness=12)

    fig = go.Figure(go.Heatmap(
        z=zc, x=MES, y=[rotulo(c) for c in linhas],
        customdata=z, colorscale=C().DIVERGENTE, zmid=0, zmin=-lim, zmax=lim,
        colorbar=barra,
        hovertemplate="%{y} · %{x}: %{customdata:.2f} p.p.<extra></extra>"))
    fig = _base(fig, max(320, 40 * len(linhas) + 120))
    fig.update_layout(hovermode="closest")
    return fig


def matriz_correlacao(corr):
    rot = [rotulo(c) for c in corr.columns]
    z = corr.values.copy()
    fig = go.Figure(go.Heatmap(
        z=z, x=rot, y=rot, colorscale=C().DIVERGENTE, zmid=0, zmin=-1, zmax=1,
        text=np.round(z, 2), texttemplate="%{text}",
        textfont=dict(size=11),
        colorbar=dict(title="ρ", thickness=12),
        hovertemplate="%{y} × %{x}: %{z:.2f}<extra></extra>"))
    fig = _base(fig, max(420, 46 * len(rot) + 140))
    fig.update_layout(hovermode="closest")
    fig.update_xaxes(tickangle=-40)
    return fig


def peso_vs_variancia(tab):
    d = tab.sort_values("Participação na variância (%)")
    nomes = [rotulo(i) for i in d.index]
    fig = go.Figure()
    fig.add_trace(go.Bar(x=d["Peso médio (%)"], y=nomes, orientation="h",
                         name="Peso médio no índice (%)", marker_color=C().BLUE,
                         hovertemplate="peso: %{x:.1f}%<extra></extra>"))
    fig.add_trace(go.Bar(x=d["Participação na variância (%)"], y=nomes,
                         orientation="h", name="Participação na variância (%)",
                         marker_color=C().RED,
                         hovertemplate="variância: %{x:.1f}%<extra></extra>"))
    fig.update_layout(barmode="group", hovermode="closest")
    return _base(fig, 480)


def autocorrelograma(valores, nome):
    lags = list(range(1, len(valores) + 1))
    cores = [C().RED if l == 12 else C().BLUE for l in lags]
    fig = go.Figure(go.Bar(x=lags, y=valores, marker_color=cores,
                           hovertemplate="defasagem %{x}: %{y:.2f}<extra></extra>"))
    fig.add_hline(y=0, line_color=C().INK2, line_width=0.8)
    fig.update_layout(hovermode="closest")
    fig.update_xaxes(title="defasagem (meses)", dtick=1)
    return _base(fig, 300, "autocorrelação")
