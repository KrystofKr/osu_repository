"""Vstupní bod pro příkaz `python3 -m prf_interpreter`.

Stejně jako `src/run.py` volá funkci `main` modulu `cli` a předává
její návratový kód operačnímu systému.
"""

from .cli import main


if __name__ == "__main__":
    raise SystemExit(main())
