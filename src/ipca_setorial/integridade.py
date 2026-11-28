"""Manifesto SHA-256 dos dados brutos: detecta qualquer alteração nos arquivos."""

import hashlib
from pathlib import Path


def sha256(caminho, bloco=1 << 16):
    h = hashlib.sha256()
    with open(caminho, "rb") as fh:
        for parte in iter(lambda: fh.read(bloco), b""):
            h.update(parte)
    return h.hexdigest()


def gerar(diretorio, destino):
    """Grava 'hash  nome' para cada arquivo do diretório (formato do sha256sum)."""
    linhas = ["{}  {}".format(sha256(p), p.name)
              for p in sorted(Path(diretorio).glob("*.json"))]
    Path(destino).write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return len(linhas)


def verificar(diretorio, manifesto):
    """Devolve a lista de divergências (vazia quando tudo confere)."""
    problemas = []
    for linha in Path(manifesto).read_text(encoding="utf-8").splitlines():
        if not linha.strip():
            continue
        esperado, nome = linha.split(maxsplit=1)
        p = Path(diretorio) / nome
        if not p.exists():
            problemas.append("ausente: " + nome)
        elif sha256(p) != esperado:
            problemas.append("alterado: " + nome)
    return problemas
