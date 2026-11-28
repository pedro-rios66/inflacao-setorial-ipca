# Painel analítico da inflação setorial brasileira

Painel interativo sobre as séries mensais dos nove grupos do IPCA, construído
como artefato de software do Trabalho de Conclusão de Curso *Inflação setorial
brasileira: decomposição e análise exploratória das séries temporais dos grupos
do IPCA* (Ciência da Computação, PUC Goiás).

O painel reproduz de forma interativa as seis visualizações apresentadas no
texto. Ele não tem cálculos estatísticos próprios: todos vêm do pacote
`ipca_setorial` (pasta `../src`), o mesmo que produziu as tabelas do TCC
e que é verificado pela suíte de testes do repositório. Assim, painel e texto
compartilham uma única implementação de cada procedimento (STL com período 12 e
estimação robusta, ADF com defasagem por AIC, KPSS com regressão constante,
Ljung-Box, correlações com correção de Bonferroni e contribuições).

## Como executar

```bash
pip install -r requirements.txt
streamlit run app.py
```

O painel fica na pasta `painel/` dentro do repositório e encontra o pacote
`ipca_setorial` automaticamente em `../src` (o módulo `pacote.py` faz essa
busca); não é preciso instalá-lo. Se preferir, o pacote também pode ser
instalado no ambiente com `pip install -e ..`, que tem prioridade.

Para testar (sem acesso à rede; a API do SIDRA é simulada):

```bash
pip install pytest
python -m pytest tests
```

O navegador abre em `http://localhost:8501`.

## O que o painel permite

**Explorar.** Na barra lateral, selecione quais grupos entram na análise, se o
índice geral é exibido e qual recorte de anos considerar. Todos os cálculos são
refeitos sobre o recorte escolhido — não são números pré-calculados.

As abas cobrem:

| Aba | Conteúdo |
|---|---|
| Séries | Variação mensal por grupo, acumulado por ano civil e meses extremos |
| Volatilidade | Estatísticas descritivas, testes de estacionariedade (também na série dessazonalizada) e comparação antes/depois de 2020 |
| Decomposição STL | Tendência, sazonalidade e resíduo de cada série, autocorrelograma, plano força de tendência × força de sazonalidade e dependência temporal (Ljung-Box) |
| Sazonalidade | Mapa de calor e perfil do fator sazonal médio por mês, com amplitude, mês de pico e mês de vale |
| Relação entre grupos | Matriz de correlação, significância (com correção de Bonferroni, nas séries e nos resíduos do STL) e pares extremos |
| Peso e variância | Peso médio no índice frente à participação na variância e na covariância, com validação da soma das contribuições |
| Dados | Série consolidada, download do recorte em CSV e nota de origem |

**Histórico do IPCA.** Na barra lateral, a opção *Visão* troca a análise
setorial pelo histórico, adaptado do projeto Salário Real. Ele consulta as
fontes oficiais no momento do uso e tem sete partes independentes (se uma
fonte falhar, as outras seções continuam funcionando):

| Parte | Conteúdo |
|---|---|
| Consulta | IPCA (padrão) ou INPC, mês inicial e final desde jan/1995; abre com os últimos 12 meses |
| Resumo | Acumulado no período, última observação publicada, variação mensal, acumulado mês a mês e tabela |
| Juros | IPCA (ou INPC) e Selic acumulados em 12 meses e juro real pela equação de Fisher |
| Grupos | Ranking dos nove grupos com o índice geral tracejado, diferença em p.p. e peso (desde jan/2020) |
| Subitens | Clique numa barra ou numa linha: maior alta, maior peso, filtro por item e subitens incompletos à parte |
| Preço de um subitem | Índice base 100 ao lado do IPCA geral ("o que custava R$ 100…") |
| Fontes | Cada seção mostra a fonte oficial e a data e hora da consulta |

Fontes: IBGE, API de agregados v3 (tabelas 1737, 1736 e 7060) e Banco Central,
SGS (433 e 188 como alternativa automática quando o IBGE não responde; 4390 para
a Selic). As respostas ficam uma hora em cache; se a fonte cair, a última cópia
é usada e sinalizada. Mês não publicado é avisado, nunca estimado. Os cálculos
usam `Decimal` e estão no pacote `historico/`, separado da interface
(`pagina_historico.py`).

Os grupos são acumulados a partir das variações mensais publicadas com duas
casas decimais, por isso podem diferir em até 0,01 ponto percentual do
acumulado divulgado pelo IBGE (verificado nos testes com o ano de 2025).

**Modo claro e modo escuro.** O painel tem os dois temas. A escolha fica no
menu ⋮, no canto superior direito: *System* (segue o sistema operacional),
*Light* ou *Dark*. Fundo, texto e grades dos gráficos mudam na hora; as cores
das séries, mais claras no modo escuro para manter o contraste, são refeitas em
seguida, automaticamente. Exige Streamlit 1.51 ou superior
(`pip install -r requirements.txt`).

**Atualizar com dados novos.** O botão *Atualizar dados do SIDRA* rebusca as
duas tabelas na API do IBGE, verifica a resposta, valida o resultado (número de
séries, meses ausentes, valores nulos) e só então regrava os arquivos em
`dados/` e refaz os cálculos.
Quando a API não está acessível, o painel informa a falha e mantém as séries do
arquivo local — os CSV não são sobrescritos por uma resposta incompleta.

> Em redes que bloqueiam o domínio `apisidra.ibge.gov.br` o botão falhará. Nesse
> caso, execute `baixar_ipca.py` em uma rede sem restrição e substitua os
> arquivos em `dados/`.

## Fonte dos dados

IBGE, Sistema Nacional de Índices de Preços ao Consumidor, via API do SIDRA:

- tabela **1419** — janeiro de 2012 a dezembro de 2019 (estrutura de ponderação da POF 2008-2009);
- tabela **7060** — janeiro de 2020 em diante (estrutura de ponderação da POF 2017-2018);
- classificação **c315**, variáveis 63 (variação mensal), 66 (peso mensal), 69 (acumulada no ano) e 2265 (acumulada em doze meses).

A emenda das duas tabelas em janeiro de 2020 corresponde à troca da estrutura de
pesos. A série resultante é contínua no tempo, mas não homogênea quanto à
estrutura de ponderação — ressalva registrada no próprio painel.

## Organização dos arquivos

```
app.py            interface e composição das abas; escolha da visão
pagina_historico.py  interface do Histórico do IPCA
historico/        fontes oficiais, regras de cálculo e serviço do histórico
pacote.py         localiza o pacote ipca_setorial
dados.py          leitura local dos CSV; reextração no SIDRA pelo pacote
calculos.py       adapta os resultados do pacote aos rótulos da interface
graficos.py       gráficos em Plotly, com a paleta das figuras do TCC
dados/            séries consolidadas (formato longo e largo)
tests/            testes de cálculo, de interface e de atualização
                  (o histórico usa APIs simuladas em tests/fontes_simuladas.py)
requirements.txt  dependências
```

## Publicação

O painel pode ser publicado no Streamlit Community Cloud apontando para este
repositório e para `app.py`. Nesse ambiente o sistema de arquivos é efêmero: a
atualização pelo SIDRA vale para a sessão em curso, e a atualização permanente
se faz versionando os CSV de `dados/` no repositório.

---

Pedro Tomás · orientação: Prof. Me. Fabricio Schlag · Pontifícia Universidade
Católica de Goiás, 2026.
