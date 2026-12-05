"""Vstupní bod pro příkaz `python3 src/run.py`.

Předává argumenty příkazové řádky modulu `prf_interpreter.cli`.
Návratový kód jeho funkce `main` se stane návratovým kódem procesu.
"""

from prf_interpreter.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
