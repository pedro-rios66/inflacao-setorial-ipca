"""Interface de linha de comando.

    python -m ipca_setorial executar              # reproduz a análise a partir do bruto
    python -m ipca_setorial executar --atualizar  # reextrai do SIDRA antes
    python -m ipca_setorial verificar             # confere o manifesto SHA-256
"""

import argparse
import sys

from . import __version__, integridade
from .config import DIR_BRUTO, MANIFESTO


def main(argv=None):
    p = argparse.ArgumentParser(prog="ipca_setorial")
    p.add_argument("--versao", action="version", version=__version__)
    sub = p.add_subparsers(dest="comando", required=True)
    e = sub.add_parser("executar", help="executa o fluxo completo")
    e.add_argument("--atualizar", action="store_true", help="reextrai os dados do SIDRA")
    e.add_argument("--sem-figuras", action="store_true")
    sub.add_parser("verificar", help="confere a integridade dos dados brutos")
    a = p.parse_args(argv)

    if a.comando == "verificar":
        problemas = integridade.verificar(DIR_BRUTO, MANIFESTO)
        print("dados brutos íntegros" if not problemas else "\n".join(problemas))
        return 1 if problemas else 0

    from .pipeline import executar
    r = executar(atualizar=a.atualizar, gerar_figuras=not a.sem_figuras)
    print("concluído: {} meses, {:.2f} s".format(r["meses"], sum(r["tempos_s"].values())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
