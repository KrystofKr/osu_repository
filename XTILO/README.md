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
`python3 -m pip install .`. Sestavení používá setuptools. Instalace zpřístupní
příkaz `prf` a běh vyžaduje jen standardní knihovnu.

## Příkazové rozhraní

Individuální příklad `F(3, 1)` spustíš přímo ze složky `XTILO/`.

```bash
python3 src/run.py --load functions/required.txt --load functions/individual.txt examples/input.txt
```

Výstup odpovídá [examples/output.txt](examples/output.txt). Každý `--load`
načte soubor s příkazy `DEFINE`. Přepínače se zpracují v uvedeném pořadí,
aby individuální definice mohly odkazovat na knihovnu. Stejné rozhraní
poskytují `PYTHONPATH=src python3 -m prf_interpreter` a instalovaný příkaz
`prf`.

Znak `-` čte program ze standardního vstupu. Přepínač `--trace` vypisuje
jednotlivé kroky na standardní chybový výstup. Standardní výstup obsahuje
stav, hodnotu nebo diagnostiku a statistiky výpočtu.

```bash
printf '%s\n' 'DEFINE F = SUCCESSOR EVALUATE F(4)' | python3 src/run.py - --trace
```

`--max-steps N` má přednost před `STEP_LIMIT` ze vstupu, včetně `N = 0`.
Výchozí rozpočet je 100 000 kroků. Návratový kód `0` znamená výsledek,
`1` vyčerpaný limit nebo chybné argumenty a `2` chybu programu, souboru
nebo přepínačů. Chyby při čtení souboru se vypisují na chybový výstup.

Pro další příklady použij `examples/add.txt` nebo `examples/combine.txt`
s `--load functions/required.txt`. `examples/limit-input.txt` používá obě
knihovny s limitem 269. `examples/nonterminating.txt` lze spustit přímo.
Dlouhý desetinný výstup se interně skládá z krátkých bloků. Vstupní
literály podléhají limitu převodu Pythonu.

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

## Individuální funkce P26127

Poslední tři číslice studentského čísla určují `(a, b, c) = (1, 2, 7)`.
[functions/individual.txt](functions/individual.txt) obsahuje definice
`R`, `G`, `M`, `H` a `F` pro konvenci `EQ`.

| Číslice | Předpis |
|---|---|
| `a = 1` | `F(x, y) = (2·R(x, y) + M(x, y))·H(x, y)` |
| `b = 2` | `R(x, 0) = x`, `R(x, j+1) = PRED(R(x, j))` a `H(x, y) = x + y` |
| `c = 7` | `G(x, y, z) = EQ(2z + 1, x)` a `M(x, y) = μz[G(x, y, z) = 0]` |

`R(x, y) = max(x − y, 0)` plyne indukcí podle `y`. V základu je
`R(x, 0) = x = max(x − 0, 0)`. Je-li předchozí hodnota `max(x − j, 0)`,
aplikace `PRED(v) = max(v − 1, 0)` dá `max(x − (j + 1), 0)`.
V AST krok vybírá předchozí výsledek třetí projekcí.

`G` používá první a třetí vstup z trojice `(x, y, z)`. Protože `EQ` vrací
jedničku při rovnosti, minimalizace hledá nejmenší `z` splňující `2z + 1 ≠ x`.
Pro `x ≠ 1` je už `G(x, y, 0) = EQ(1, x) = 0`, tedy `M(x, y) = 0`.
Pro `x = 1` vrátí první pokus `1` a druhý `G(1, y, 1) = EQ(3, 1) = 0`,
takže `M(1, y) = 1`. Každé hledání tak skončí nejvýše po dvou kandidátech.

`R` a `H` jsou definované pro všechny dvojice přirozených čísel a `M`
vždy skončí. Sčítání a násobení v `F` jsou také totální, takže definiční
obor `F` je `ℕ²` včetně nul. Uzavřený předpis je
`F(x, y) = (2·max(x − y, 0) + [x = 1])·(x + y)`, kde `[x = 1]` je
jednička pro `x = 1` a nula pro ostatní `x`.

Pro `(3, 1)` dávají `R`, `M` a `H` hodnoty `2`, `0` a `4`. Vnější
kompozice tedy vypočítá `(2·2 + 0)·4 = 16`. Běh vyžaduje 270 kroků
a dosahuje hloubky 11. Hranici rozpočtu lze ověřit z projektového adresáře.

```python
from pathlib import Path

from prf_interpreter import EvaluationContext, evaluate
from prf_interpreter.parser import parse_program

directory = Path("functions")
required = parse_program((directory / "required.txt").read_text(encoding="utf-8"))
individual = (directory / "individual.txt").read_text(encoding="utf-8")
function = parse_program(individual, required.environment).environment["F"]
for limit in (270, 269):
    result = evaluate(function, (3, 1), EvaluationContext(limit))
    print(limit, result.status.value, result.value, result.steps, result.maximum_depth)
```

```text
270 RESULT 16 270 11
269 STEP_LIMIT_EXCEEDED None 269 11
```

## Generování individuálních variant

`prf_interpreter.individual.make_individual` sestaví textovou definici
pro zadané studentské číslo a připojí matematické odvození i popis
definičního oboru. [Přehled variant](docs/VARIANTS.md) uvádí volby `EQ`
a `EQ0`, řešení rozporných řádků `b = 8/9` a příklad vyhodnocení.
