"""Reextração das séries do IPCA por grupo fora do painel.

Use este script quando a máquina que executa o painel não tiver acesso ao
domínio apisidra.ibge.gov.br: rode-o em uma rede sem restrição e leve os
arquivos gerados em dados/ para o ambiente do painel.

Uso:  python baixar_ipca.py
"""

import sys

import dados as dd


def main():
    print("Baixando as séries do IPCA por grupo (SIDRA, tabelas 1419 e 7060)…")
    rel = dd.atualizar_do_sidra()
    print("\n" + "=" * 58)
    print("RELATÓRIO DE VALIDAÇÃO")
    print("=" * 58)
    print("Período coberto : %s a %s" % (rel["inicio"], rel["fim"]))
    print("Meses           : %d" % rel["n_meses"])
    print("Séries          : %d" % rel["n_series"])
    print("Registros       : %d" % rel["registros"])
    print("Meses ausentes  : %s"
          % (", ".join(rel["meses_ausentes"]) if rel["meses_ausentes"] else "nenhum"))
    print("Valores nulos   : %s" % (rel["nulos"] or "nenhum"))
    print("\nArquivos gravados em %s" % dd.DIR_DADOS)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:                                  # noqa: BLE001
        print("\nFalha ao acessar o SIDRA: %s" % exc, file=sys.stderr)
        print("Verifique a conexão ou baixe as planilhas manualmente em "
              "https://sidra.ibge.gov.br/tabela/7060", file=sys.stderr)
        sys.exit(1)
