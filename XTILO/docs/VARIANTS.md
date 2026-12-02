# Individuální varianty PRF

Generátor `make_individual` vybírá předpis z posledních tří číslic
studentského čísla. ID začíná písmenem ASCII, obsahuje písmena a číslice
a končí alespoň třemi číslicemi. Výsledný objekt `Individual` poskytuje
textové definice v `source`, vzorec v `formula`, definiční obor v `domain`,
poznámky v `notes`, odvození v `derivation` a vstup pro ukázku v
`example_arguments`. Předpisy se načítají s
[povinnou knihovnou](../functions/required.txt) stejným parserem jako
[osobní varianta P26127](../functions/individual.txt).

## Volba podle číslic

Číslice `a` vybírá kompozici `F`. Číslice `b` určuje rekurzi `R` a pomocnou
funkci `H`. Číslice `c` určuje dvojici argumentů v těle `G`. Ve sloupci
`F` jsou `R`, `M` a `H` hodnoty pro stejný vstup `(x,y)`.

| Číslice | `F` podle `a` | `R(x,y)` podle `b` | `H(x,y)` podle `b` | Argumenty `G` podle `c` |
|---|---|---|---|---|
| 0 | `R+M+H` | `x+y` | `x+1` | `z`, `x+y` |
| 1 | `(2*R+M)*H` | `x*y` | `y+1` | `2*z`, `x` |
| 2 | `R+M*H` | `max(x-y,0)` | `x+y` | `3*z`, `x` |
| 3 | `(R+M)*H` | `x*y+y` | `2*x` | `z*z`, `x` |
| 4 | `R*H+M` | `(x+1)*y` | `2*y` | `z*y`, `x` |
| 5 | `max(R+M-H,0)` | `x+2*y` | `max(x+y-1,0)` | `z+y`, `x` |
| 6 | `R+(M+H)` | `x*(y+1)` | `max(x-y,0)` | `z*(y+1)`, `x` |
| 7 | `(R+M)*(H+1)` | `x*y+x` | `max(y-x,0)` | `2*z+1`, `x` |
| 8 | `R*M+H` | `2*(x+y)` s `formula` | `x*y+1` | `z*z`, `x+y` |
| 9 | `R+(M+1)*H` | `2*y+x+1` s `formula` | `(x+1)*(y+1)` | `z*z`, `x*y` |

Pro `b = 8` nebo `9` vyžaduje generátor výslovný argument `r89`.
Zadání pro tyto řádky uvádí dva různé předpisy. Volba `formula` používá
rekurzi, která odpovídá uvedenému uzavřenému vzorci. Začíná na `2*x`
pro `b = 8` a `x+1` pro `b = 9`. V obou případech každý krok přičte `2`.
Volba `recurrence` používá zadaný základ `0` a v kroku z `j` na `j+1`
přičte `j`. Tím v obou řádcích dostane `R(x,y) = y*(y-1)/2`.

## Definiční obor

`M` hledá první nulu těla `G(x,y,z)`. Pro `EQ` jde o první nerovnost.
Při `c ≠ 4` nabývá první argument `G` pro kandidáty `0` a `1` dvou
různých hodnot a druhý argument je pevný. Alespoň jeden z těchto kandidátů
tedy dává nerovnost. Při `c = 4` se porovnává `z*y` s `x`. Pro `x > 0`
vyjde `M = 0`, pro `x = 0` a `y > 0` vyjde `M = 1`. V bodě `(0,0)` jsou
oba argumenty rovné pro každé `z`, takže `M` v tomto bodě není definována.

`EQ0` je absolutní rozdíl a minimalizace hledá první rovnost. Následující
podmínky plynou z řešení zobrazené rovnice v přirozených číslech včetně nuly.

| `c` | Rovnice | Podmínka definovanosti | `M` |
|---|---|---|---|
| 0 | `z = x+y` | Všechny vstupy | `x+y` |
| 1 | `2*z = x` | `x` je sudé | `x/2` |
| 2 | `3*z = x` | `3` dělí `x` | `x/3` |
| 3 | `z*z = x` | `x` je úplný čtverec | `sqrt(x)` |
| 4 | `z*y = x` | `y > 0` a `y` dělí `x`, nebo `x = y = 0` | `x/y` pro `y > 0`, `0` v bodě `(0,0)` |
| 5 | `z+y = x` | `x ≥ y` | `x-y` |
| 6 | `z*(y+1) = x` | `y+1` dělí `x` | `x/(y+1)` |
| 7 | `2*z+1 = x` | `x` je kladné liché číslo | `(x-1)/2` |
| 8 | `z*z = x+y` | `x+y` je úplný čtverec | `sqrt(x+y)` |
| 9 | `z*z = x*y` | `x*y` je úplný čtverec | `sqrt(x*y)` |

V řádku `c = 4` s `y = 0` má rovnice tvar `0 = x`. Pro `x = 0` ji
splňuje už `z = 0` a pro `x > 0` nemá řešení. V každém řádku jsou
`R` a `H` totální. Evaluátor musí při skládání `F` dokončit také `M`, i
když se její hodnota násobí nulou. Obor `F` je proto oborem `M`.

## Vyhodnocení vygenerovaného předpisu

Ukázka používá ID P26016 s `EQ0`. Spusť ji z adresáře projektu s
`PYTHONPATH=src`. Výchozí dvojice pro `c = 6` je `(6, 2)`.

```python
from pathlib import Path

from prf_interpreter import EvaluationContext, evaluate
from prf_interpreter.individual import make_individual
from prf_interpreter.parser import parse_program

library = parse_program(Path("functions/required.txt").read_text(encoding="utf-8"))
variant = make_individual("P26016", equality="EQ0")
program = parse_program(variant.source, library.environment)
result = evaluate(program.environment["F"], variant.example_arguments, EvaluationContext(548))
print(result.status.value, result.value, result.steps, result.maximum_depth)
```

Výstup je `RESULT 17 548 10`. Při limitu `547` skončí běh stavem
`STEP_LIMIT_EXCEEDED`. Zde `M(6,2) = 2`, protože první rovnost nastane pro
`2*(2+1) = 6`. Rekurze dává `R(6,2) = 12`, pomocná funkce `H(6,2) = 3`
a `F(6,2) = 12 + 2 + 3 = 17`.
