"""Painel analítico da inflação setorial brasileira (grupos do IPCA).

Trabalho de Conclusão de Curso — Ciência da Computação, PUC Goiás.
Pedro Tomás · orientação: Prof. Me. Fabricio Schlag.

Execução local:  streamlit run app.py
"""

import pandas as pd
import streamlit as st

import calculos as cal
import dados as dd
import graficos as gr
import pacote as pac

st.set_page_config(page_title="Inflação setorial — grupos do IPCA",
                   page_icon="📊", layout="wide",
                   initial_sidebar_state="expanded")

GERAL = dd.GERAL

ANALISE, HISTORICO = "Análise setorial (TCC)", "Histórico do IPCA"

st.markdown("""
<style>
  .block-container {padding-top: 2.2rem; padding-bottom: 3rem;}
  h1, h2, h3 {letter-spacing: -0.01em;}
  [data-testid="stMetricValue"] {font-size: 1.5rem;}
  .legenda {opacity:0.72; font-size:0.85rem; margin-top:-0.4rem;}
</style>
""", unsafe_allow_html=True)


# ----------------------------------------------------------------- tema
@st.fragment(run_every=2)
def _acompanhar_tema():
    """Refaz o painel quando o visitante troca entre claro e escuro no menu ⋮.

    O Streamlit ajusta fundo e texto sozinho, mas as cores das séries são escolhidas
    na execução do script; este fragmento, que roda a cada 2 s sem redesenhar nada,
    detecta a troca e pede uma nova execução.
    """
    atual = gr.modo()
    if st.session_state.setdefault("_tema", atual) != atual:
        st.session_state["_tema"] = atual
        st.rerun()


_acompanhar_tema()

# ----------------------------------------------------------------- visão
with st.sidebar:
    visao = st.radio("Visão", [ANALISE, HISTORICO], key="visao",
                     help="A análise setorial reproduz o TCC com a base local; o histórico "
                          "consulta as fontes oficiais (IBGE e Banco Central) no momento do uso.")
    st.caption("Modo claro ou escuro: menu ⋮, no canto superior direito "
               "(System, Light ou Dark).")
    st.divider()

if visao == HISTORICO:
    import pagina_historico

    pagina_historico.render()
    st.stop()


# ----------------------------------------------------------------- dados
@st.cache_data(show_spinner="Lendo as séries…")
def carregar(_selo):
    return dd.ler_local()


def selo():
    """Muda quando os CSV são regravados, invalidando o cache."""
    d = dd.data_do_arquivo()
    return d.isoformat() if d else "sem-arquivo"


@st.cache_data(show_spinner="Calculando…")
def calcular(wide, longo, grupos_sel, _selo):
    desc = cal.descritivas(wide)
    ext = cal.extremos(wide)
    est = cal.estacionariedade(wide)
    forcas, perfil, dep = cal.analise_stl(wide)
    corr = cal.correlacao(wide, grupos_sel) if len(grupos_sel) > 1 else None
    sig = cal.significancia_correlacao(wide, grupos_sel) if len(grupos_sel) > 1 else None
    contrib, valid = cal.contribuicao(wide, longo, grupos_sel)
    return desc, ext, est, forcas, perfil, dep, corr, sig, contrib, valid


@st.cache_data(show_spinner=False)
def stl_de(wide, coluna, _selo):
    return cal.decompor(wide[coluna])


try:
    longo_total, wide_total = carregar(selo())
except FileNotFoundError:
    st.error("Os arquivos em `dados/` não foram encontrados. "
             "Use o botão **Atualizar dados do SIDRA** na barra lateral "
             "ou restaure os CSV do repositório.")
    st.stop()

TODOS = list(wide_total.columns)
GRUPOS = [c for c in TODOS if c != GERAL]
TODOS_GRUPOS = "__todos__"  # opção «Todos» do filtro de grupos


def _ajustar_grupos():
    """Mantém o filtro coerente: «Todos» e grupos avulsos não ficam juntos.

    - escolher «Todos» substitui os grupos avulsos;
    - adicionar um grupo enquanto «Todos» está marcado troca «Todos» por esse grupo;
    - marcar os nove grupos um a um volta a mostrar «Todos».
    """
    novo = list(st.session_state["grupos"])
    anterior = st.session_state.get("grupos_anterior", [TODOS_GRUPOS])
    if TODOS_GRUPOS in novo and TODOS_GRUPOS not in anterior:
        novo = [TODOS_GRUPOS]
    elif TODOS_GRUPOS in novo and len(novo) > 1:
        novo = [g for g in novo if g != TODOS_GRUPOS]
    if set(novo) == set(GRUPOS):
        novo = [TODOS_GRUPOS]
    st.session_state["grupos"] = novo
    st.session_state["grupos_anterior"] = novo


st.session_state.setdefault("grupos", [TODOS_GRUPOS])


# ----------------------------------------------------------------- barra lateral
with st.sidebar:
    st.markdown("### Painel da inflação setorial")
    st.caption("Grupos do IPCA · IBGE/SIDRA, tabelas 1419 e 7060")

    escolha = st.multiselect(
        "Grupos", options=[TODOS_GRUPOS] + GRUPOS, key="grupos",
        format_func=lambda g: "Todos" if g == TODOS_GRUPOS else gr.rotulo(g),
        on_change=_ajustar_grupos, placeholder="Escolha os grupos",
        help="«Todos» mostra os nove grupos do primeiro nível da classificação c315. "
             "Para comparar só alguns, adicione os grupos pelo nome: «Todos» sai da "
             "seleção. Escolher «Todos» de novo volta a mostrar os nove.")
    sel = GRUPOS if TODOS_GRUPOS in escolha else [g for g in GRUPOS if g in escolha]
    incluir_geral = st.checkbox("Incluir o índice geral", value=True)

    anos = sorted({d.year for d in wide_total.index})
    a0, a1 = st.select_slider(
        "Período (anos)", options=anos, value=(anos[0], anos[-1]))

    st.divider()
    st.markdown("**Atualização dos dados**")
    dt = dd.data_do_arquivo()
    st.caption("Arquivo local de %s." % (dt.strftime("%d/%m/%Y %H:%M") if dt else "—"))
    if st.button("Atualizar dados do SIDRA", width="stretch"):
        with st.spinner("Consultando a API do SIDRA…"):
            try:
                rel = dd.atualizar_do_sidra()
            except Exception as exc:                      # noqa: BLE001
                st.session_state["erro_sidra"] = str(exc)
                st.session_state.pop("rel_sidra", None)
            else:
                st.session_state["rel_sidra"] = rel
                st.session_state.pop("erro_sidra", None)
                st.cache_data.clear()
        st.rerun()

    if st.session_state.get("rel_sidra"):
        r = st.session_state["rel_sidra"]
        st.success("Séries de %s a %s · %d meses · %d séries · %d registros."
                   % (r["inicio"], r["fim"], r["n_meses"],
                      r["n_series"], r["registros"]))
        if r["meses_ausentes"]:
            st.warning("Meses ausentes: " + ", ".join(r["meses_ausentes"]))
        if r["nulos"]:
            st.warning("Valores nulos: %s" % r["nulos"])
    if st.session_state.get("erro_sidra"):
        st.error("Não foi possível acessar o SIDRA agora. As séries exibidas "
                 "continuam sendo as do arquivo local.")
        st.caption(st.session_state["erro_sidra"][:300])

    st.divider()
    st.caption("Cálculos do pacote ipca_setorial %s, o mesmo que produziu as "
               "tabelas do TCC: STL com período 12 e estimação robusta; ADF com "
               "defasagem por AIC; KPSS com regressão constante." % pac.VERSAO)


if not sel:
    st.info("Selecione ao menos um grupo na barra lateral.")
    st.stop()

ini = pd.Timestamp("%d-01-01" % a0)
fim = pd.Timestamp("%d-12-31" % a1)
wide, longo = cal.recortar(wide_total, longo_total, ini, fim)
colunas = ([GERAL] if incluir_geral and GERAL in wide.columns else []) + sel
wide_sel = wide[colunas]

if len(wide) < 24:
    st.warning("O recorte selecionado tem %d meses. A decomposição sazonal "
               "exige ao menos 24." % len(wide))

S = selo()
desc, ext, est, forcas, perfil, dep, corr, sig, contrib, valid = calcular(
    wide_sel, longo, sel, S)


# ----------------------------------------------------------------- cabeçalho
st.title("Inflação setorial brasileira")
st.markdown(
    '<p class="legenda">Variação mensal dos grupos do IPCA · '
    "%s a %s · %d meses · fonte: IBGE, Sistema Nacional de Índices de Preços "
    "ao Consumidor</p>"
    % (wide.index.min().strftime("%m/%Y"), wide.index.max().strftime("%m/%Y"),
       len(wide)),
    unsafe_allow_html=True)

c1, c2, c3, c4 = st.columns(4)
if GERAL in wide.columns:
    acum = ((1 + wide[GERAL] / 100).prod() - 1) * 100
    c1.metric("Índice geral acumulado no recorte", "%.1f%%" % acum)
    c2.metric("Variação mensal média", "%.2f%%" % wide[GERAL].mean())
mais_volatil = desc.index[0]
c3.metric("Grupo mais volátil", gr.rotulo(mais_volatil),
          "desvio-padrão de %.2f p.p." % desc.loc[mais_volatil, "Desvio-padrão"],
          delta_color="off")
if not forcas.empty:
    maior_saz = forcas["Força da sazonalidade"].idxmax()
    c4.metric("Maior sazonalidade", gr.rotulo(maior_saz),
              "força de %.2f" % forcas.loc[maior_saz, "Força da sazonalidade"],
              delta_color="off")

st.divider()

abas = st.tabs(["Séries", "Volatilidade", "Decomposição STL",
                "Sazonalidade", "Relação entre grupos",
                "Peso e variância", "Dados"])


# ----------------------------------------------------------------- 1. séries
with abas[0]:
    st.subheader("Variação mensal por grupo")
    st.plotly_chart(gr.series_mensais(wide_sel, colunas), width="stretch")
    st.caption("Passe o cursor para ler os valores; arraste para aproximar. "
               "Clique na legenda para isolar uma série.")

    st.markdown("#### Acumulado por ano civil")
    ac = cal.acumulado_ano(wide_sel)
    if ac.empty:
        st.info("Nenhum ano completo no recorte selecionado.")
    else:
        st.dataframe(ac.rename(columns=gr.rotulo).style.format("{:.2f}")
                     .background_gradient(cmap="RdBu_r", axis=None),
                     width="stretch")

    st.markdown("#### Meses extremos de cada série")
    st.dataframe(ext.rename(index=gr.rotulo), width="stretch")


# ----------------------------------------------------------------- 2. volatilidade
with abas[1]:
    st.subheader("Dispersão da variação mensal")
    e, d = st.columns([3, 4])
    with e:
        st.plotly_chart(gr.volatilidade(desc), width="stretch")
    with d:
        st.markdown("**Estatísticas descritivas (%)**")
        st.dataframe(desc.rename(index=gr.rotulo), width="stretch")

    st.markdown("#### Testes de estacionariedade")
    st.dataframe(est.rename(index=gr.rotulo), width="stretch")
    st.caption("ADF: H₀ é a presença de raiz unitária. KPSS: H₀ é a "
               "estacionariedade. A conclusão registra concordância entre os "
               "dois testes a 5%; divergências aparecem como «ambíguo». Os "
               "p-valores do KPSS são interpolados em tabela e ficam limitados "
               "ao intervalo de 0,01 a 0,10. A última coluna repete os testes "
               "após remover o componente sazonal estimado pelo STL.")

    q = cal.quebra_2020(wide_sel)
    if q is not None:
        st.markdown("#### Antes e depois da mudança de estrutura de ponderação")
        st.dataframe(q.rename(index=gr.rotulo), width="stretch")
        st.caption("A tabela 1419 cobre até dezembro de 2019 (POF 2008-2009) e "
                   "a tabela 7060 começa em janeiro de 2020 (POF 2017-2018). "
                   "A comparação é descritiva e não isola o efeito da troca de "
                   "estrutura do efeito da pandemia.")


# ----------------------------------------------------------------- 3. STL
with abas[2]:
    st.subheader("Decomposição sazonal e de tendência")
    alvo = st.selectbox("Série", options=colunas, format_func=gr.rotulo,
                        key="alvo_stl")
    if len(wide_sel[alvo].dropna()) < 24:
        st.warning("Série curta demais para a decomposição no recorte atual.")
    else:
        res = stl_de(wide_sel, alvo, S)
        st.plotly_chart(gr.stl_painel(res, alvo), width="stretch")
        if alvo in forcas.index:
            f = forcas.loc[alvo]
            m1, m2, m3 = st.columns(3)
            m1.metric("Força da tendência", "%.2f" % f["Força da tendência"])
            m2.metric("Força da sazonalidade", "%.2f" % f["Força da sazonalidade"])
            m3.metric("Amplitude sazonal", "%.2f p.p."
                      % f["Amplitude sazonal (p.p.)"])
        st.markdown("#### Autocorrelação da série")
        st.plotly_chart(gr.autocorrelograma(
            cal.autocorrelacao(wide_sel[alvo]), alvo), width="stretch")
        st.caption("A barra da defasagem 12 aparece destacada: quando alta, "
                   "indica repetição anual do padrão.")

    st.markdown("#### Posição dos grupos quanto às duas forças")
    if forcas.empty:
        st.info("O recorte selecionado é curto demais para estimar as forças "
                "de tendência e de sazonalidade. Amplie o período.")
    else:
        st.plotly_chart(gr.dispersao_forcas(forcas), width="stretch")
        st.dataframe(forcas.rename(index=gr.rotulo), width="stretch")

        st.markdown("#### Dependência temporal")
        st.dataframe(dep.rename(index=gr.rotulo), width="stretch")
        st.caption("Autocorrelação nas defasagens de 1 e 12 meses e teste de "
                   "Ljung-Box com 12 defasagens, na série e no resíduo do STL. "
                   "p-valor abaixo de 0,05 no resíduo indica estrutura temporal "
                   "não explicada por tendência e sazonalidade.")


# ----------------------------------------------------------------- 4. sazonalidade
with abas[3]:
    st.subheader("Fator sazonal médio por mês")
    if perfil.empty or forcas.empty:
        st.info("O recorte selecionado é curto demais para estimar os fatores "
                "sazonais. A decomposição exige ao menos 24 meses.")
    else:
        comprimir = st.checkbox(
            "Comprimir a escala de cor", value=True,
            help="O fator de Educação em fevereiro é cerca de dez vezes o dos "
                 "demais grupos. Sem compressão, ele achata a leitura das "
                 "outras linhas.")
        st.plotly_chart(gr.mapa_sazonal(perfil, colunas, comprimir),
                        width="stretch")
        st.caption("Cada célula é o fator sazonal médio do grupo naquele mês, "
                   "em pontos percentuais — o valor sob o cursor está sempre "
                   "na escala original. Azul indica pressão de baixa; "
                   "vermelho, de alta. As linhas estão ordenadas pela "
                   "amplitude sazonal.")
        st.plotly_chart(gr.perfil_sazonal(perfil, colunas), width="stretch")
        st.caption("Clique em Educação na legenda para ocultá-la e comparar os "
                   "demais grupos em escala própria.")

        st.markdown("#### Amplitude do calendário de cada grupo")
        amp = (forcas[["Amplitude sazonal (p.p.)", "Mês de pico", "Mês de vale"]]
               .copy())
        amp["Mês de pico"] = amp["Mês de pico"].map(lambda m: dd.MES[int(m) - 1])
        amp["Mês de vale"] = amp["Mês de vale"].map(lambda m: dd.MES[int(m) - 1])
        st.dataframe(amp.sort_values("Amplitude sazonal (p.p.)", ascending=False)
                     .rename(index=gr.rotulo), width="stretch")


# ----------------------------------------------------------------- 5. relação
with abas[4]:
    st.subheader("Correlação contemporânea entre os grupos")
    if corr is None:
        st.info("Selecione ao menos dois grupos para a matriz de correlação.")
    else:
        st.plotly_chart(gr.matriz_correlacao(corr), width="stretch")
        top, bot = cal.pares_extremos(corr)
        e, d = st.columns(2)
        with e:
            st.markdown("**Pares mais correlacionados**")
            st.dataframe(pd.DataFrame(
                [(gr.rotulo(a), gr.rotulo(b), v) for a, b, v in top],
                columns=["Grupo A", "Grupo B", "ρ"]), width="stretch",
                hide_index=True)
        with d:
            st.markdown("**Pares menos correlacionados**")
            st.dataframe(pd.DataFrame(
                [(gr.rotulo(a), gr.rotulo(b), v) for a, b, v in bot],
                columns=["Grupo A", "Grupo B", "ρ"]), width="stretch",
                hide_index=True)
        if sig:
            s1, s2, s3 = st.columns(3)
            s1.metric("Limiar de significância (5%)", "|ρ| > %.2f" % sig["r_critico"])
            s2.metric("Pares significativos", "%d de %d" % (
                sig["series"]["significativas"], sig["series"]["pares"]),
                "%d após Bonferroni" % sig["series"]["significativas_bonferroni"],
                delta_color="off")
            s3.metric("Nos resíduos do STL", "%d de %d" % (
                sig["residuos"]["significativas"], sig["residuos"]["pares"]),
                "%d após Bonferroni" % sig["residuos"]["significativas_bonferroni"],
                delta_color="off")
        st.caption("Correlação de Pearson entre as variações mensais, sem "
                   "defasagem. O limiar depende do número de meses do recorte; "
                   "a correção de Bonferroni considera todos os pares ao mesmo "
                   "tempo. Nos resíduos, tendência e sazonalidade são removidas "
                   "antes do cálculo. Correlação baixa indica co-movimento linear "
                   "fraco, e não independência em sentido amplo.")


# ----------------------------------------------------------------- 6. contribuição
with abas[5]:
    st.subheader("Peso no índice e participação na variância")
    st.plotly_chart(gr.peso_vs_variancia(contrib), width="stretch")
    st.dataframe(contrib.rename(index=gr.rotulo), width="stretch")
    st.caption("A contribuição de cada grupo é a variação mensal multiplicada "
               "pelo peso do mês. A participação na variância mede quanto da "
               "oscilação do índice vem de cada grupo, e não coincide com o peso; "
               "a participação na covariância inclui também a covariância entre "
               "os grupos selecionados e soma 100%.")
    if not valid:
        st.caption("A validação contra o índice geral aparece quando os nove "
                   "grupos e o índice geral estão selecionados.")
    else:
        st.info("Validação: a soma das contribuições dos nove grupos reproduz "
                "o índice geral com erro médio de %.3f p.p. e erro máximo de "
                "%.3f p.p." % (valid["erro_medio"], valid["erro_max"]))


# ----------------------------------------------------------------- 7. dados
with abas[6]:
    st.subheader("Série consolidada")
    st.dataframe(wide_sel.rename(columns=gr.rotulo), width="stretch")
    st.download_button(
        "Baixar o recorte em CSV",
        wide_sel.to_csv().encode("utf-8"),
        file_name="ipca_grupos_%d_%d.csv" % (a0, a1),
        mime="text/csv")
    st.markdown("""
**Origem.** IBGE, Sistema Nacional de Índices de Preços ao Consumidor,
via API do SIDRA: tabela 1419 (janeiro de 2012 a dezembro de 2019) e
tabela 7060 (janeiro de 2020 em diante), classificação c315, variáveis
63 (variação mensal), 66 (peso mensal), 69 (acumulada no ano) e
2265 (acumulada em doze meses).

**Ressalva.** A emenda das duas tabelas em janeiro de 2020 corresponde à
troca da estrutura de ponderação da POF 2008-2009 para a da POF 2017-2018.
A série resultante é contínua no tempo, mas não homogênea quanto à
estrutura de pesos.
""")

st.divider()
st.caption("Painel construído como artefato do Trabalho de Conclusão de Curso "
           "«Inflação setorial brasileira: decomposição e análise exploratória "
           "das séries temporais dos grupos do IPCA» · "
           "Pedro Tomás · Ciência da Computação, PUC Goiás.")
