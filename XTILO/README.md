# XTILO — interpret parciálně rekurzivních funkcí

Kryštof Kristuf - P26127

Projekt interpretu PRF v Pythonu 3.10+. Pro běh a testy používá pouze
standardní knihovnu. Balíček obsahuje neměnné uzly AST, odvozování arit
a validaci grafu. Python API vyhodnocuje nulu, následníka, projekci,
kompozici, kombinaci, primitivní rekurzi a minimalizaci s nastavitelným
limitem kroků. Modul `prf_interpreter.parser` převádí textový zápis na
AST a spravuje pojmenované definice.
Osobní varianta vychází z číslic `(a, b, c) = (1, 2, 7)` s konvencí EQ.

## Práce bez instalace

Následující příkazy spouštěj z adresáře `XTILO/`.
Virtuální prostředí ani instalace balíčku nejsou potřeba.

Ověření importu lokálního balíčku v shellu Bash:

```bash
PYTHONPATH=src python3 -c 'import prf_interpreter; print(prf_interpreter.__file__)'
```

Standardní příkaz pro testy:

```bash
python3 -m unittest discover -s tests -t . -v
```

Soubor `tests/__init__.py` přidává lokální `src/` do vyhledávací cesty Pythonu.
Test importu spouští nový proces s vypnutými `site-packages` a ignorováním
proměnných prostředí Pythonu (`-E -S`). Kontroluje načtení místních zdrojů
bez instalace. Testy evaluátoru ověřují hodnoty, limit, hloubku a trasování.

## Struktura a instalace

- `src/prf_interpreter/`: zdrojový balíček s veřejným názvem `prf_interpreter`.
- `tests/`: automatizované testy, které budou přibývat s implementací.
- `pyproject.toml`: metadata a nastavení volitelné instalace balíčku.

Volitelně lze balíček instalovat do vlastního prostředí příkazem
`python3 -m pip install .`. Sestavení používá setuptools; balíček nemá
běhové závislosti.

## AST a evaluátor

AST popisuje stavbu funkce. Následující příklad sestaví `S(S(x))` a vyhodnotí
ji pro vstup `3`. Spusť ho v Pythonu z projektového adresáře s `PYTHONPATH=src`.

```python
from prf_interpreter import Composition, EvaluationContext, Successor, evaluate

function = Composition(Successor(), (Successor(),))
result = evaluate(function, (3,), EvaluationContext(step_limit=3))
print(result.status.value, result.value, result.steps, result.maximum_depth)
```

Výstup je `RESULT 5 3 2`. Při limitu `2` běh vrátí `STEP_LIMIT_EXCEEDED`.
Modul `prf_interpreter.arithmetic` obsahuje předpisy `ADD`, `PRED`, `SUB`,
`MULTIPLY` (`MUL`) a `POWER`. Lze je předat stejnému `evaluate`.
Pravidla konstrukcí, rozpočet kroků a příklady minimalizace popisuje
[model funkcí PRF](docs/MODEL.md).

## Textový vstup

`parse_expression` načte jeden funkční výraz. `parse_program` načte
definice, požadavek na výpočet a limit. Ukázka rekurzivního sčítání v textu
včetně vyhodnocení přes Python API je v [popisu textového zápisu](docs/MODEL.md#textový-zápis).

Soubor [functions/required.txt](functions/required.txt) obsahuje definice
základní aritmetiky, podílu, zbytku, ekvivalence a tříargumentového součtu
i součinu. Z projektového adresáře ho lze načíst přes `parse_program`.

```python
from pathlib import Path

from prf_interpreter import evaluate
from prf_interpreter.parser import parse_program

source = Path("functions/required.txt").read_text(encoding="utf-8")
functions = parse_program(source).environment
for name in ("QUOTIENT", "MODULO"):
    result = evaluate(functions[name], (7, 3))
    print(name, result.value, result.steps)
```

Výstup uvádí jméno, hodnotu a počet kroků.

```text
QUOTIENT 2 1342
MODULO 1 1476
```
