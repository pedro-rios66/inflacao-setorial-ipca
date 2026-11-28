"""Gráficos do Histórico do IPCA, em Plotly, com a paleta do restante do painel.

Os valores chegam em Decimal e só são convertidos em float para desenhar.
"""

from __future__ import annotations

import plotly.graph_objects as go

from graficos import C, _base  # noqa: F401 (C reexportado para a página)

from . import apresentacao as ap



def _y_pct(fig, casas=2):
    fig.update_yaxes(ticksuffix="%", tickformat=f".{casas}f", separatethousands=True)
    fig.update_layout(separators=",.")
    return fig


def barras_mensais(observacoes, indice: str):
    x = [o.mes.rotulo for o in observacoes]
    y = [float(o.variacao) for o in observacoes]
    fig = go.Figure(go.Bar(
        x=x, y=y, marker_color=C().BLUE, name="Variação mensal",
        text=[ap.pct(o.variacao) for o in observacoes],
        hovertemplate="%{x}: %{text}<extra>" + indice + "</extra>", textposition="none"))
    fig.add_hline(y=0, line_color=C().INK2, line_width=0.8)
    fig.update_layout(hovermode="closest", showlegend=False)
    return _y_pct(_base(fig, 300))


def linha_acumulado(acumulados, indice: str):
    pares = sorted(acumulados.items())
    x = [m.rotulo for m, _ in pares]
    fig = go.Figure(go.Scatter(
        x=x, y=[float(a.percentual) for _, a in pares], mode="lines+markers" if len(x) <= 24
        else "lines", line=dict(color=C().BLUE_D, width=2), name="Acumulado",
        text=[ap.pct(a.percentual) for _, a in pares],
        hovertemplate="%{x}: %{text}<extra>" + indice + " acumulado</extra>"))
    fig.add_hline(y=0, line_color=C().INK2, line_width=0.8)
    fig.update_layout(hovermode="closest", showlegend=False)
    return _y_pct(_base(fig, 300))


def linhas_juros(pontos, indice: str):
    x = [p.mes.rotulo for p in pontos]
    fig = go.Figure()
    for nome, cor, valores in ((f"{indice} em 12 meses", C().BLUE, [p.inflacao_12m for p in pontos]),
                               ("Selic em 12 meses", C().RED, [p.selic_12m for p in pontos])):
        fig.add_trace(go.Scatter(
            x=x, y=[float(v) for v in valores], mode="lines", name=nome,
            line=dict(color=cor, width=2), text=[ap.pct(v) for v in valores],
            hovertemplate="%{text}<extra>" + nome + "</extra>"))
    fig.add_hline(y=0, line_color=C().INK2, line_width=0.8)
    return _y_pct(_base(fig, 340), 0)


def ranking_grupos(grupos, geral, selecionado: str | None):
    """Barras horizontais da maior (no topo) para a menor alta, com o índice geral tracejado."""
    ordem = list(reversed(grupos))  # o Plotly desenha de baixo para cima
    cores = [C().RED if g.codigo == selecionado else C().BLUE if selecionado is None
             else C().CINZA for g in ordem]
    fig = go.Figure(go.Bar(
        x=[float(g.percentual) for g in ordem], y=[g.nome for g in ordem], orientation="h",
        marker_color=cores, customdata=[g.codigo for g in ordem],
        text=[ap.pct(g.percentual) for g in ordem], textposition="outside",
        cliponaxis=False, hovertemplate="%{y}: %{text}<extra></extra>"))
    fig.add_vline(x=float(geral), line_dash="dash", line_color=C().INK, line_width=1.2,
                  annotation_text=f"IPCA {ap.pct(geral)}", annotation_position="top",
                  annotation_font=dict(size=11, color=C().INK))
    fig.add_vline(x=0, line_color=C().INK2, line_width=0.8)
    fig.update_layout(hovermode="closest", showlegend=False)
    fig = _base(fig, 60 + 38 * len(grupos))
    fig.update_layout(margin=dict(l=10, r=60, t=36, b=10))
    fig.update_xaxes(ticksuffix="%", separatethousands=True)
    fig.update_layout(separators=",.")
    return fig


def indice_subitem(pontos, nome: str):
    x = [p.mes.rotulo for p in pontos]
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=x, y=[float(p.indice) for p in pontos], mode="lines+markers" if len(x) <= 25
        else "lines", name=nome, line=dict(color=C().BLUE_D, width=2),
        text=[ap.num(p.indice) for p in pontos], hovertemplate="%{text}<extra>" + nome + "</extra>"))
    fig.add_trace(go.Scatter(
        x=x, y=[float(p.indice_geral) for p in pontos], mode="lines", name="IPCA geral",
        line=dict(color=C().INK2, width=1.5, dash="dash"),
        text=[ap.num(p.indice_geral) for p in pontos],
        hovertemplate="%{text}<extra>IPCA geral</extra>"))
    fig.add_hline(y=100, line_color=C().GRID, line_width=1)
    fig.update_layout(separators=",.")
    return _base(fig, 340, "índice (base 100)")


__all__ = ["barras_mensais", "linha_acumulado", "linhas_juros", "ranking_grupos",
           "indice_subitem"]
