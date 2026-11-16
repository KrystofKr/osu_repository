"""Zpřístupnění lokálních zdrojů pro unittest bez instalace balíčku."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
