# Inflação setorial brasileira: análise dos grupos do IPCA

Código do Trabalho de Conclusão de Curso **"Inflação setorial brasileira:
decomposição e análise exploratória das séries temporais dos grupos do IPCA"**
(Ciência da Computação, PUC Goiás, 2026). Autor: Pedro Tomás. Orientador:
Prof. Me. Fabricio Schlag.

## O que faz

O pacote `ipca_setorial` extrai do SIDRA/IBGE (Tabelas 1419 e 7060) as séries
mensais do índice geral e dos nove grupos do IPCA. Em seguida, valida a base
(soma ponderada dos grupos e acumulados anuais) e reproduz as tabelas e os seis
gráficos da seção 5 do TCC:

- estatísticas descritivas;
- testes de estacionariedade ADF e KPSS;
- decomposição STL;
- autocorrelação e teste de Ljung-Box;
- correlações com correção de Bonferroni;
- contribuição de cada grupo para a variabilidade do índice.

O recorte é fixo: janeiro de 2012 a dezembro de 2025 (168 meses), definido em
`config.py`.

## Estrutura de pastas

```
src/ipca_setorial/
  config.py           fontes, códigos, recorte e parâmetros estatísticos (único ponto de decisão)
  extracao.py         API do SIDRA: montagem da URL, repetição com espera exponencial, verificação
  consolidacao.py     normalização, empilhamento das tabelas 1419 e 7060, formatos longo e largo
  validacao.py        completude, soma ponderada x índice geral, acumulados anuais
  analise.py          descritivas, ADF/KPSS, STL, ACF/Ljung-Box, correlação, contribuição
                      e arredondamento pela ABNT NBR 5891
  figuras.py          os seis gráficos da seção 5
  integridade.py      manifesto SHA-256
  pipeline.py         orquestração das etapas, com tempo de cada uma
  __main__.py         linha de comando
tests/                testes do pacote (pytest)
dados/bruto/          respostas da API do SIDRA, gravadas sem tratamento
dados/MANIFESTO.sha256  hashes dos arquivos brutos
painel/               painel interativo em Streamlit (ver painel/README.md)
resultados/           gerado pela execução: tabelas CSV, resultados.json, tempos.json, figuras/
```

## Como reproduzir

É preciso Python 3.11 ou superior. Os resultados do TCC foram produzidos em
Python 3.13 com as versões fixadas em `requirements.txt`.

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m ipca_setorial verificar    # confere o SHA-256 dos dados brutos
PYTHONPATH=src python -m ipca_setorial executar     # roda o fluxo completo
```

## Testes

```bash
pip install -r requirements-dev.txt
python -m pytest --cov=ipca_setorial
```

São 48 testes (unitários, de falha e de reprodução dos valores do TCC), com
cobertura de 95%.

Testes do painel (71 testes, com as APIs simuladas, sem acesso à rede):

```bash
cd painel
pip install -r requirements.txt pytest
python -m pytest
```

## Painel

```bash
cd painel
pip install -r requirements.txt
streamlit run app.py
```

O painel tem duas visões:

- **Análise setorial**: reproduz os resultados do TCC, usando os cálculos do
  próprio pacote `ipca_setorial`.
- **Histórico do IPCA**: consulta o SIDRA e o Banco Central no momento do uso.
  Foi adaptada do projeto Salário Real:
  <https://github.com/pedro-rios66/calculadora-salario-real>.

## Arredondamento

Os valores relatados seguem a ABNT NBR 5891.

## Fontes dos dados

- IBGE/SIDRA: Tabelas 1419, 7060, 1736 e 1737.
- Banco Central do Brasil/SGS: série 4390.

## Licença

MIT (ver [LICENSE](LICENSE)). Os dados públicos pertencem às respectivas
instituições.

## Como citar

RIOS, P. T. C. **ipca_setorial**: extração, validação e análise das séries dos
grupos do IPCA. Versão 1.2.0. [S. l.], 2026. Disponível em:
<https://github.com/pedro-rios66/inflacao-setorial-ipca>.
