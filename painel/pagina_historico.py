"""Visão "Histórico do IPCA" do painel.

Interface Streamlit da funcionalidade portada do Salário Real. Sete partes, cada uma
carregada e tratada de forma independente: se uma fonte falhar, as demais seções
continuam funcionando. Nenhum cálculo é feito aqui; a página só chama o serviço
(pacote `historico`) e formata os resultados.
"""

from __future__ import annotations

import logging

import pandas as pd
import requests
import streamlit as st

from historico import apresentacao as ap
from historico import config
from historico import graficos as gh
from historico.erros import ErroHistorico
from historico.fontes import GRUPOS, IBGE_DOC
from historico.periodos import Mes, intervalo
from historico.servico import criar_servico

log = logging.getLogger("painel.historico")

DESCRICAO = {
    "IPCA": "IPCA (Índice Nacional de Preços ao Consumidor Amplo): famílias com rendimento de "
            "1 a 40 salários mínimos. É o índice oficial da meta de inflação.",
    "INPC": "INPC (Índice Nacional de Preços ao Consumidor): famílias com rendimento de 1 a 5 "
            "salários mínimos, cuja cesta pesa mais itens básicos como alimentação.",
}
PREVIA = 15
SIDRA_7060 = "https://sidra.ibge.gov.br/tabela/7060"


def criar_sessao():
    """Sessão HTTP das fontes (substituída nos testes por uma API simulada)."""
    return requests.Session()


@st.cache_resource(show_spinner=False)
def servico():
    """Um serviço por processo: o cache com validade vale para todas as sessões."""
    return criar_servico(criar_sessao())


# ------------------------------------------------------------------ utilitários
def _fonte(nome: str, url: str, consultado_em, desatualizado: bool = False,
           detalhe: str = "") -> None:
    st.caption(f"Fonte: [{nome}]({url}){' — ' + detalhe if detalhe else ''} · "
               f"consultado em {ap.data_hora(consultado_em)}")
    if desatualizado:
        st.warning("A fonte não respondeu agora. Os números desta seção vêm da última cópia "
                   f"obtida, consultada em {ap.data_hora(consultado_em)}.")


def _cartao(coluna, rotulo: str, valor: str, dica: str | None = None, ajuda: str | None = None):
    coluna.metric(rotulo, valor, help=ajuda)
    if dica:
        coluna.caption(dica)


def _falha(titulo: str, exc: Exception) -> None:
    if isinstance(exc, ErroHistorico):
        st.error(f"**{titulo}.** {exc.mensagem}")
    else:  # erro inesperado: a mensagem técnica fica no log, não na tela
        log.exception("Erro inesperado no histórico")
        st.error(f"**{titulo}.** Erro interno inesperado. Tente novamente.")


def _tabela_selecionavel(df: pd.DataFrame, chave: str, ao_selecionar, colunas_cor=()):
    estilo = df.style
    paleta = gh.C()  # cores do tema atual (claro ou escuro)
    for c in colunas_cor:
        estilo = estilo.map(lambda v: "color:%s" % paleta.ALTA if v.startswith("+") else
                            "color:%s" % paleta.BAIXA if v.startswith("−") else "", subset=[c])
    # altura para todas as linhas visíveis, sem rolagem interna (35 px por linha + cabeçalho)
    st.dataframe(estilo, hide_index=True, width="stretch", key=chave, on_select=ao_selecionar,
                 selection_mode="single-row", height=35 * (len(df) + 1) + 3)


def _linha_escolhida(chave: str):
    estado = st.session_state.get(chave)
    try:
        linhas = estado.selection.rows
    except AttributeError:
        linhas = estado.get("selection", {}).get("rows", []) if isinstance(estado, dict) else []
    return linhas[0] if linhas else None


def _versao() -> int:
    return st.session_state.setdefault("h_versao", 0)


# ------------------------------------------------------------------ estado
def _limites() -> tuple[Mes, Mes]:
    """(mais antigo, mais recente) mês com registro no IPCA/INPC, até hoje.

    Sem rede, cai em config.INICIO_SERIE e no mês atual.
    """
    hoje = Mes.de_data(config.hoje())
    primeiros, ultimos = [], []
    for indice in config.INDICES:
        try:
            s = servico().serie(indice).serie
        except Exception:  # noqa: BLE001 - a consulta principal mostrará o erro
            continue
        if s.primeiro_mes is not None and s.ultimo_mes is not None:
            primeiros.append(s.primeiro_mes)
            ultimos.append(s.ultimo_mes)
    if not ultimos:
        return config.INICIO_SERIE, hoje
    return min(primeiros), min(max(ultimos), hoje)


def _consulta_padrao() -> dict:
    """Do começo do ano vigente ao mês com registro mais recente."""
    _, fim = _limites()
    inicio = min(Mes(config.hoje().year, 1), fim)  # em janeiro sem dado novo, usa o último mês
    return {"indice": "IPCA", "inicio": inicio, "fim": fim}


def _fechar_grupo() -> None:
    st.session_state["h_grupo"] = None
    st.session_state["h_subitem"] = None
    st.session_state["h_versao"] = _versao() + 1  # novas chaves limpam as seleções


def _fechar_subitem() -> None:
    st.session_state["h_subitem"] = None
    st.session_state["h_versao"] = _versao() + 1


def _escolher_grupo(codigo: str | None) -> None:
    if codigo and codigo != st.session_state.get("h_grupo"):
        st.session_state["h_grupo"] = codigo
        st.session_state["h_subitem"] = None


# =================================================================== 1. consulta
def _consulta() -> dict:
    if "h_consulta" not in st.session_state or not st.session_state.get("h_editada"):
        # Sem escolha do usuário, o padrão é sempre recalculado (início do ano ao último mês
        # publicado), em vez de reaproveitar um padrão antigo guardado na sessão.
        st.session_state["h_consulta"] = _consulta_padrao()
    atual = st.session_state["h_consulta"]
    primeiro, ultimo = _limites()
    meses = list(reversed(intervalo(primeiro, ultimo)))
    padrao = _consulta_padrao()
    for k in ("inicio", "fim"):  # consulta guardada fora da lista
        if atual[k] not in meses:
            atual = {**atual, k: padrao[k]}
    st.session_state["h_consulta"] = atual

    with st.form("h_form"):
        c1, c2, c3, c4 = st.columns([1, 1, 1, 0.6], vertical_alignment="bottom")
        indice = c1.selectbox("Índice", config.INDICES, index=config.INDICES.index(atual["indice"]),
                              format_func=lambda i: "IPCA (padrão)" if i == "IPCA" else i)
        inicio = c2.selectbox("Mês inicial", meses, index=meses.index(atual["inicio"]),
                              format_func=lambda m: m.rotulo)
        fim = c3.selectbox("Mês final", meses, index=meses.index(atual["fim"]),
                           format_func=lambda m: m.rotulo)
        enviar = c4.form_submit_button("Consultar", type="primary", width="stretch")
    if enviar and fim < inicio:
        st.error("O mês final deve ser igual ou posterior ao mês inicial. "
                 "A consulta anterior foi mantida.")
    elif enviar:
        nova = {"indice": indice, "inicio": inicio, "fim": fim}
        st.session_state["h_editada"] = True
        if nova != atual:
            st.session_state["h_consulta"] = nova
            _fechar_grupo()
        atual = nova
    return atual


# =================================================================== 2. resumo
def _resumo(q: dict) -> None:
    try:
        h = servico().historico(q["indice"], q["inicio"], q["fim"])
    except Exception as exc:  # noqa: BLE001
        _falha("Não foi possível consultar a inflação", exc)
        return
    r = h.resultado
    s = r.serie
    st.info(DESCRICAO[s.indice])
    if h.fim_apos_ultimo:
        st.warning(f"O índice de meses após {s.ultimo_mes.extenso} ainda não foi publicado. "
                   "Os resultados vão até a última observação disponível.")
    if h.faltando:
        st.warning("Faltam observações para " + ", ".join(m.rotulo for m in h.faltando)
                   + ". A inflação acumulada não foi calculada para evitar resultado incorreto.")
    if r.erros_fontes and not r.desatualizado:
        st.caption("A primeira fonte não respondeu (" + "; ".join(r.erros_fontes) + "). "
                   f"Os números vêm de {r.fonte.nome}, sem misturar séries.")

    a = h.acumulado
    c1, c2, c3 = st.columns(3)
    c1.metric(f"Acumulado de {a.inicio.rotulo} a {a.fim.rotulo}" if a else "Acumulado no período",
              ap.pct(a.percentual, sinal=True) if a else "—",
              help="Composição dos fatores mensais (ou razão de números-índice), "
                   "não a soma das taxas.")
    c2.metric("Última observação publicada", s.ultimo_mes.rotulo if s.ultimo_mes else "—")
    c3.metric("Meses no período", str(len(h.observacoes)))

    g1, g2 = st.columns(2)
    with g1:
        st.markdown(f"**{s.indice}: variação mensal (%)**")
        st.plotly_chart(gh.barras_mensais(h.observacoes, s.indice), width="stretch")
    with g2:
        st.markdown(f"**{s.indice}: acumulado no período (%)**")
        if h.acumulado_ate:
            st.plotly_chart(gh.linha_acumulado(h.acumulado_ate, s.indice), width="stretch")
        else:
            st.caption("Sem acumulado: a série tem lacunas no período.")

    with st.expander(f"Tabela de dados ({len(h.observacoes)} observações)"):
        st.dataframe(pd.DataFrame({
            "Mês": [o.mes.rotulo for o in h.observacoes],
            "Variação mensal": [ap.pct(o.variacao) for o in h.observacoes],
            "Acumulado": [ap.pct(h.acumulado_ate[o.mes].percentual) if o.mes in h.acumulado_ate
                          else "—" for o in h.observacoes],
            "Número-índice": [ap.num(o.numero_indice) if o.numero_indice is not None else "—"
                              for o in h.observacoes],
        }), hide_index=True, width="stretch")
    _fonte(r.fonte.nome, r.fonte.url_doc, r.consultado_em, r.desatualizado, r.fonte.conjunto)


# =================================================================== 3. juros
def _juros(q: dict) -> None:
    st.subheader(f"{q['indice']} e Selic acumulados em 12 meses")
    st.caption("Mês a mês, a inflação dos últimos 12 meses ao lado dos juros básicos da economia "
               "no mesmo prazo. Quando a Selic fica acima da inflação, o juro real é positivo.")
    try:
        r = servico().juros(q["indice"], q["inicio"], q["fim"])
    except Exception as exc:  # noqa: BLE001
        _falha("Não foi possível carregar a Selic", exc)
        return
    if not r.pontos:
        st.info(f"Não há 12 meses completos de {q['indice']} e Selic para os meses escolhidos. "
                "Tente um período mais recente ou mais longo.")
        return
    u = r.pontos[-1]
    c1, c2, c3 = st.columns(3)
    _cartao(c1, f"{q['indice']} em 12 meses", ap.pct(u.inflacao_12m), f"até {u.mes.rotulo}")
    _cartao(c2, "Selic em 12 meses", ap.pct(u.selic_12m), f"até {u.mes.rotulo}")
    _cartao(c3, "Juro real", ap.pct(u.juro_real_12m, sinal=True), "Selic descontada a inflação")
    st.plotly_chart(gh.linhas_juros(r.pontos, q["indice"]), width="stretch")
    st.caption(f"{q['indice']} e Selic acumulados nos 12 meses terminados em cada mês. Juro real: "
               f"(1 + Selic) ÷ (1 + {q['indice']}) − 1, pela equação de Fisher, e não a diferença "
               "simples. Só entram meses com as duas séries completas.")
    sel = r.selic
    _fonte("Banco Central — SGS 4390 (Selic acumulada no mês)",
           "https://api.bcb.gov.br/dados/serie/bcdata.sgs.4390/dados?formato=json",
           sel.valor.consultado_em, sel.desatualizado)
    if r.inflacao.desatualizado:
        _fonte(r.inflacao.fonte.nome, r.inflacao.fonte.url_doc, r.inflacao.consultado_em, True)


# =================================================================== 4. grupos
def _grupos(q: dict) -> None:
    st.subheader("Quais grupos de preços subiram mais")
    st.caption("Os nove grupos do IPCA, da maior para a menor alta no período, comparados com o "
               "índice geral. Clique em uma barra ou em uma linha da tabela para ver os subitens, "
               "como arroz, gasolina ou mensalidade escolar.")
    if q["indice"] == "INPC":
        st.caption("A análise por grupos usa o IPCA, porque o IBGE publica os grupos só para "
                   "esse índice.")
    try:
        r = servico().grupos(q["inicio"], q["fim"])
    except Exception as exc:  # noqa: BLE001
        _falha("Não foi possível carregar os grupos", exc)
        return
    b = r.resultado
    if r.inicio_ajustado:
        st.warning(f"O IBGE publica o IPCA por grupos desde janeiro de 2020. A análise usa "
                   f"{b.inicio.extenso} a {b.fim.extenso}.")
    topo, base = b.grupos[0], b.grupos[-1]
    st.markdown(
        f"De {b.inicio.rotulo} a {b.fim.rotulo}, o IPCA subiu **{ap.pct(b.geral)}**. "
        f"**{topo.nome}** foi o grupo que mais subiu ({ap.pct(topo.percentual)}), e "
        f"**{base.nome}** o que menos subiu ({ap.pct(base.percentual)}).")

    codigos = [g.codigo for g in b.grupos]
    v = _versao()
    chave_graf, chave_tab = f"h_graf_grupos_{v}", f"h_tab_grupos_{v}"

    def ao_clicar_barra():
        try:
            pontos = st.session_state[chave_graf].selection.points
        except (KeyError, AttributeError):
            return
        if pontos:
            cd = pontos[0].get("customdata")
            _escolher_grupo(cd[0] if isinstance(cd, list) else cd)

    def ao_escolher_linha():
        i = _linha_escolhida(chave_tab)
        if i is not None and i < len(codigos):
            _escolher_grupo(codigos[i])

    selecionado = st.session_state.get("h_grupo")
    st.plotly_chart(gh.ranking_grupos(b.grupos, b.geral, selecionado), width="stretch",
                    key=chave_graf, on_select=ao_clicar_barra, selection_mode="points")
    _tabela_selecionavel(pd.DataFrame({
        "Grupo": [g.nome for g in b.grupos],
        "Variação": [ap.pct(g.percentual) for g in b.grupos],
        "Diferença para o IPCA": [ap.pp(g.vs_geral_pp) for g in b.grupos],
        "Peso no orçamento": [ap.pct(g.peso) if g.peso is not None else "—" for g in b.grupos],
    }), chave_tab, ao_escolher_linha, colunas_cor=("Diferença para o IPCA",))

    if selecionado in GRUPOS and selecionado in codigos:
        _subitens(selecionado, next(g for g in b.grupos if g.codigo == selecionado), q)

    st.caption("Variação acumulada de cada grupo no período, pela composição das variações "
               "mensais publicadas pelo IBGE (Brasil). O peso indica quanto o grupo pesa no "
               "orçamento médio das famílias no mês final.")
    _fonte("IBGE — SIDRA, tabela 7060 (IPCA por grupos)", SIDRA_7060,
           r.dados.valor.consultado_em, r.dados.desatualizado)


# =================================================================== 5. subitens
def _subitens(codigo: str, grupo, q: dict) -> None:
    with st.container(border=True, key="h_painel_subitens"):
        topo = st.columns([5, 1], vertical_alignment="center")
        topo[0].markdown(f"##### Subitens do grupo · {grupo.nome}: {ap.pct(grupo.percentual)} "
                         "no período")
        topo[1].button("Fechar", key="h_fechar_grupo", on_click=_fechar_grupo, width="stretch")
        try:
            r = servico().subitens(codigo, q["inicio"], q["fim"])
        except Exception as exc:  # noqa: BLE001
            _falha("Não foi possível carregar os subitens", exc)
            return
        todos = list(r.resultado.subitens)
        if not todos:
            st.info("Nenhum subitem tem todos os meses do período.")
            return
        g = r.grupos.resultado
        peso = lambda s: s.peso if s.peso is not None else 0  # noqa: E731
        pesados = sorted(todos, key=peso, reverse=True)[:3]
        lista = ", ".join(f"**{s.nome}** ({ap.pct(s.percentual, sinal=True)})" for s in pesados[:-1])
        lista = (lista + " e " if lista else "") + \
            f"**{pesados[-1].nome}** ({ap.pct(pesados[-1].percentual, sinal=True)})"
        st.markdown(
            f"De {g.inicio.rotulo} a {g.fim.rotulo}, entre os {len(todos)} subitens, o que mais "
            f"subiu foi **{todos[0].nome}** ({ap.pct(todos[0].percentual, sinal=True)}) e o que "
            f"menos subiu foi **{todos[-1].nome}** ({ap.pct(todos[-1].percentual, sinal=True)}). "
            f"Os que mais pesam no orçamento: {lista}.")

        c1, c2 = st.columns([1, 1], vertical_alignment="bottom")
        ordem = c1.radio("Ordenar por", ["Maior alta", "Maior peso"], horizontal=True,
                         key=f"h_ordem_{codigo}")
        itens = sorted({s.item for s in todos})
        item = c2.selectbox("Item", ["Todos os itens", *itens], key=f"h_item_{codigo}") \
            if len(itens) > 1 else "Todos os itens"
        linhas = [s for s in todos if item == "Todos os itens" or s.item == item]
        if ordem == "Maior peso":  # o serviço já entrega da maior para a menor alta
            linhas = sorted(linhas, key=peso, reverse=True)
        tudo = st.session_state.get(f"h_todos_{codigo}", False)
        visiveis = linhas if tudo else linhas[:PREVIA]

        codigos = [s.codigo for s in visiveis]
        chave_tab = f"h_tab_sub_{codigo}_{_versao()}"

        def ao_escolher():
            i = _linha_escolhida(chave_tab)
            if i is not None and i < len(codigos):
                st.session_state["h_subitem"] = codigos[i]

        _tabela_selecionavel(pd.DataFrame({
            "Subitem": [s.nome for s in visiveis],
            "Item": [s.item for s in visiveis],
            "Variação": [ap.pct(s.percentual, sinal=True) for s in visiveis],
            "Diferença para o IPCA": [ap.pp(s.vs_geral_pp) for s in visiveis],
            "Peso no IPCA": [ap.pct(s.peso) if s.peso is not None else "—" for s in visiveis],
        }), chave_tab, ao_escolher, colunas_cor=("Diferença para o IPCA",))
        if len(linhas) > PREVIA:
            st.toggle(f"Mostrar todos os {len(linhas)} subitens", key=f"h_todos_{codigo}")

        escolhido = st.session_state.get("h_subitem")
        if escolhido and any(s.codigo == escolhido for s in todos):
            _historico_subitem(codigo, escolhido, q)

        nota = ("Clique em um subitem para ver a evolução do preço. Peso no IPCA: quanto o subitem "
                "representa no orçamento médio das famílias no mês final. Subitens com peso muito "
                "pequeno podem ter altas grandes sem afetar muito o índice.")
        if r.resultado.incompletos:
            nota += (" Sem série completa no período (fora da lista, sem estimativa): "
                     + ", ".join(r.resultado.incompletos) + ".")
        st.caption(nota)
        _fonte("IBGE — SIDRA, tabela 7060 (IPCA por subitens)", SIDRA_7060,
               r.detalhe.valor.consultado_em, r.detalhe.desatualizado)


# =================================================================== 6. subitem
def _historico_subitem(codigo: str, subitem: str, q: dict) -> None:
    with st.container(border=True, key="h_painel_subitem"):
        try:
            r = servico().historico_subitem(codigo, subitem, q["inicio"], q["fim"])
        except Exception as exc:  # noqa: BLE001
            _falha("Não foi possível carregar o subitem", exc)
            st.button("Fechar", key="h_fechar_sub_erro", on_click=_fechar_subitem)
            return
        h = r.resultado
        topo = st.columns([5, 1], vertical_alignment="center")
        topo[0].markdown(f"##### Preço ao longo do tempo · {r.subitem.nome}")
        topo[0].caption(r.item)
        topo[1].button("Fechar", key="h_fechar_sub", on_click=_fechar_subitem, width="stretch")
        base, ultimo = h.pontos[0], h.pontos[-1]
        # "\$" impede que o Streamlit leia o trecho entre os dois "$" como fórmula LaTeX
        st.markdown(
            f"O que custava R\\$ 100 em {base.mes.rotulo} passou a custar "
            f"**{ap.reais(ultimo.indice).replace('$', chr(92) + '$')}** em {ultimo.mes.rotulo} "
            f"({ap.pct(h.percentual, sinal=True)}). No mesmo período, o IPCA geral foi de "
            f"{ap.pct(h.pct_geral, sinal=True)}.")
        c1, c2 = st.columns(2)
        _cartao(c1, "Maior alta em um mês", ap.pct(h.maior_alta[1], sinal=True),
                h.maior_alta[0].rotulo)
        # sem nenhum mês negativo, "queda" seria impróprio: o cartão mostra a menor variação
        _cartao(c2, "Maior queda em um mês" if h.maior_queda[1] < 0 else "Menor variação em um mês",
                ap.pct(h.maior_queda[1], sinal=True), h.maior_queda[0].rotulo)
        st.plotly_chart(gh.indice_subitem(h.pontos, r.subitem.nome), width="stretch")
        st.caption("O IPCA não publica preços em reais. O índice parte de 100 no mês anterior ao "
                   "início e acumula as variações mensais oficiais: 150 significa 50% mais caro.")


# =================================================================== página
def render() -> None:
    st.title("Histórico do IPCA")
    st.markdown(
        '<p class="legenda">Variação mensal e acumulada do IPCA ou do INPC, a inflação em 12 '
        "meses ao lado da Selic e quais grupos de preços subiram mais, com dados oficiais do "
        "IBGE e do Banco Central consultados no momento do uso.</p>", unsafe_allow_html=True)
    st.session_state.setdefault("h_grupo", None)
    st.session_state.setdefault("h_subitem", None)

    q = _consulta()
    _resumo(q)
    st.divider()
    _juros(q)
    st.divider()
    _grupos(q)

    st.divider()
    st.caption(
        "Fontes oficiais, sem raspagem de páginas: IBGE, API de agregados v3 do SIDRA "
        f"([documentação]({IBGE_DOC})) — tabelas 1737 (IPCA), 1736 (INPC) e 7060 (grupos e "
        "subitens); Banco Central, SGS — séries 433 e 188 (alternativa automática quando o IBGE "
        "não responde) e 4390 (Selic). Meses ainda não publicados são informados, nunca "
        "estimados. Funcionalidade adaptada do projeto Salário Real.")
