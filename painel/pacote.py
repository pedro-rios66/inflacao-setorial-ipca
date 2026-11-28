"""Localiza o pacote ipca_setorial, que concentra todos os cálculos do painel.

Ordem de busca:
  1. pacote instalado no ambiente (pip install -e ../repositorio);
  2. pasta irmã ../repositorio/src (estrutura da pasta do TCC);
  3. pasta ../src (painel publicado dentro do próprio repositório).
"""

import sys
from pathlib import Path

try:
    import ipca_setorial  # noqa: F401
except ImportError:
    _AQUI = Path(__file__).resolve().parent
    for _src in (_AQUI.parent / "repositorio" / "src", _AQUI.parent / "src"):
        if (_src / "ipca_setorial" / "__init__.py").exists():
            sys.path.insert(0, str(_src))
            break
    else:
        raise ImportError(
            "Pacote ipca_setorial não encontrado. Mantenha a pasta 'repositorio' "
            "ao lado de 'painel' ou instale-o com: pip install -e ../repositorio")
    import ipca_setorial  # noqa: F401

from ipca_setorial import analise, config, consolidacao, extracao, validacao  # noqa: E402,F401

VERSAO = ipca_setorial.__version__
