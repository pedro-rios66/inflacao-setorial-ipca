"""Histórico do IPCA: consulta de inflação, juros e grupos com dados oficiais.

Funcionalidade portada do projeto Salário Real (backend FastAPI) para o painel
Streamlit do TCC. As camadas seguem a mesma divisão do projeto de origem:

    fontes      leitura das APIs públicas (IBGE/SIDRA v3 e Banco Central/SGS)
    inflacao    série de inflação e acumulado de um período
    indicadores juros em 12 meses, grupos, subitens e índice base 100
    servico     ordem das fontes, cache com validade e cópia antiga sinalizada
    apresentacao formatação pt-BR (o arredondamento só acontece aqui)

Os cálculos usam Decimal, nunca float. Nenhum valor é estimado: mês ainda não
publicado ou série com lacunas geram erro explícito, mostrado na interface.
"""
