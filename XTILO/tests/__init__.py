"""Zpřístupnění lokálních zdrojů testovacímu balíčku.

`unittest discover -s tests -t .` načte tento modul před testy. Ty pak
importují `prf_interpreter` přímo z adresáře `src` vlastního projektu.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
