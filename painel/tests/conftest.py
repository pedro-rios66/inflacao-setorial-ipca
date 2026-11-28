import sys
from pathlib import Path

PAINEL = Path(__file__).resolve().parents[1]
for p in (PAINEL, PAINEL / "tests"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
