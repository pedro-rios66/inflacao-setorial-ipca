"""Extração das séries no SIDRA, com repetição e verificação da resposta."""

import json
import time
from pathlib import Path

from .config import API_SIDRA, GRUPOS, TABELAS, VARIAVEIS


class ErroDeExtracao(RuntimeError):
    """Resposta da API ausente, malformada ou incompleta."""


def montar_url(tabela, periodo, variaveis=VARIAVEIS, grupos=GRUPOS):
    """URL da API de valores do SIDRA para o nível Brasil (n1)."""
    return "{}/t/{}/n1/all/v/{}/p/{}/c315/{}".format(
        API_SIDRA, tabela, ",".join(variaveis), periodo, ",".join(grupos))


def verificar_resposta(dados, variaveis=VARIAVEIS, grupos=GRUPOS):
    """Confere a estrutura devolvida pela API antes de gravá-la.

    A primeira linha é o dicionário de rótulos; as demais são observações.
    Levanta ErroDeExtracao se faltar cabeçalho, variável ou grupo.
    """
    if not isinstance(dados, list) or len(dados) < 2:
        raise ErroDeExtracao("resposta vazia ou fora do formato de lista")
    cab = dados[0]
    for chave in ("V", "D2C", "D3C", "D4C"):
        if chave not in cab:
            raise ErroDeExtracao("cabeçalho sem o campo {}".format(chave))
    obs = dados[1:]
    faltam_v = set(variaveis) - {o["D2C"] for o in obs}
    faltam_g = set(grupos) - {o["D4C"] for o in obs}
    if faltam_v or faltam_g:
        raise ErroDeExtracao("variáveis ausentes: {} | grupos ausentes: {}".format(
            sorted(faltam_v), sorted(faltam_g)))
    return len(obs)


def baixar(tabela, periodo, sessao=None, tentativas=3, espera=2.0, timeout=180):
    """Requisita uma tabela, repetindo com espera exponencial em caso de falha."""
    if sessao is None:
        import requests
        sessao = requests.Session()
    url = montar_url(tabela, periodo)
    ultimo = None
    for i in range(tentativas):
        try:
            resp = sessao.get(url, timeout=timeout)
            resp.raise_for_status()
            dados = resp.json()
            verificar_resposta(dados)
            return dados
        except Exception as exc:  # rede, HTTP ou formato
            ultimo = exc
            if i < tentativas - 1:
                time.sleep(espera * (2 ** i))
    raise ErroDeExtracao("falha após {} tentativas: {}".format(tentativas, ultimo))


def caminho_bruto(diretorio, tabela):
    return Path(diretorio) / "ipca_grupos_bruto_{}.json".format(tabela)


def extrair_tudo(diretorio, sessao=None):
    """Baixa as duas tabelas e grava a resposta bruta, sem tratamento."""
    Path(diretorio).mkdir(parents=True, exist_ok=True)
    gravados = {}
    for tabela, periodo in TABELAS.items():
        dados = baixar(tabela, periodo, sessao=sessao)
        destino = caminho_bruto(diretorio, tabela)
        destino.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
        gravados[tabela] = destino
    return gravados


def ler_bruto(diretorio):
    """Lê as respostas brutas gravadas, verificando cada uma."""
    brutos = {}
    for tabela in TABELAS:
        dados = json.loads(caminho_bruto(diretorio, tabela).read_text(encoding="utf-8"))
        verificar_resposta(dados)
        brutos[tabela] = dados
    return brutos
