# Model funkcí PRF

Funkce jsou reprezentované syntaktickým stromem. Uzly uchovávají konstrukci,
její podfunkce a vstupní aritu. Atribut `arity` vždy znamená počet vstupů,
také u vektorové `Combination`. Samotné uzly výpočet neprovádějí.

## Konstrukce a arity

Pracujeme s přirozenými čísly včetně nuly. Písmeno `x` ve složených pravidlech
označuje celou n-tici pevných parametrů.

| Konstruktor Python API | Matematické pravidlo | Arita |
|---|---|---|
| `Zero(n)` | `Z(x) = 0` | `n >= 0` |
| `Successor()` | `S(x) = x + 1` | `1` |
| `Projection(n, i)` | `πⁿᵢ(x₁, …, xₙ) = xᵢ` | `n`, kde `1 <= i <= n` |
| `Composition(g, (h₁, …, hₘ))` | `f(x) = g(h₁(x), …, hₘ(x))` | Společná arita `n` všech `hᵢ`; `g` má aritu `m` |
| `Recursion(g, h)` | `f(x, 0) = g(x)`, `f(x, y+1) = h(x, y, f(x, y))` | `k+1`, pokud `g` má aritu `k` a `h` aritu `k+2` |
| `Minimization(g)` | Nejmenší `z` s `g(x, z) = 0`, přičemž všechny předchozí výpočty těla jsou definované | `k`, pokud `g` má aritu `k+1 >= 1` |
| `Combination((f₁, …, fₘ))` | `(f₁(x), …, fₘ(x))` | Společná vstupní arita složek |

Projekce používá označení `πⁿₖ` podle *TILO — custom skripta, audit v3*,
oddíl 5.2, s. 12. Horní index `n` udává aritu, dolní index `k` vybíranou
složku a odpovídá parametru `i` v API. Například `π³₂(7, 8, 9) = 8`
je projekce reprezentovaná uzlem `Projection(3, 2)`.

Arity a indexy přijímají přesný Python `int`; `bool`, desetinné hodnoty
a podtřídy `int` se nepřijímají. `Zero(0)` je platná funkce bez argumentů.
Projekce s nulovou aritou neexistuje. Kompozice i kombinace musí mít alespoň
jednu vnitřní funkci.

Nula, následník, projekce, kompozice, rekurze a minimalizace jsou skalární.
`Combination` je rozšíření pro souběžné použití více funkcí na stejných
vstupech; výstupem má být uspořádaná n-tice. Jedna složka stále znamená
vektor. Vektory nelze vnořovat ani použít jako vnější funkci kompozice,
základ či krok rekurze nebo tělo minimalizace.

Pokud je `Combination` mezi vnitřními funkcemi kompozice, konstruktor ji
rozvine na její skalární složky ve stejném pořadí. Například
`Composition(g, (a, Combination((b, c))))` má stejné vnitřní uzly jako
`Composition(g, (a, b, c))`. Předané objekty se přitom nesestavují znovu.

## Rekurzivní předpis sčítání

Pro `ADD(x, 0) = x` a `ADD(x, y+1) = S(ADD(x, y))` potřebujeme základ,
který přijímá `x`, a krok, který přijímá `(x, y, předchozí výsledek)`.
Krok použije následníka na třetí argument:

```python
from prf_interpreter import (
    Composition, Projection, Recursion, Successor, validate_function,
)

base = Projection(1, 1)
step = Composition(Successor(), (Projection(3, 3),))
addition = Recursion(base, step)
validate_function(addition)
print(base.arity, step.arity, addition.arity)
```

Výstup:

```text
1 3 2
```

Strom popisuje funkci dvou argumentů. Třída `Recursion` přitom nezná
sčítání: stejný konstruktor lze použít s jiným základem a krokem.
Konstanty se obdobně skládají z `Zero(n)` a opakovaných kompozic
s `Successor()`. Pro aritmetiku ani konstanty neexistují zvláštní uzly.

## Neměnnost a validace grafu

Uzly jsou neměnné datové objekty. Posloupnosti vnitřních funkcí a složek
se při konstrukci převádějí na n-tice, takže pozdější změna vstupního seznamu
nemění AST. Stejný uzel může mít více rodičů; sdílení zachovává jeho identitu.

Konstruktory kontrolují místní pravidla a odvozují aritu. Funkce
`validate_function(root)` ověřuje celý graf včetně potomků, jejich typů
a uložených arit. Při úspěchu vrací `None`, jinak vyvolá `InvalidFunction`.

Validace používá explicitní zásobník a identity uzlů. Uzel právě na cestě
od kořene odlišuje od již dokončeného uzlu: návrat k prvnímu znamená cyklus,
k druhému dovolené sdílení. Časová složitost je `O(V + E)` pro počet uzlů
a hran. Hloubka stromu není omezena zásobníkem volání Pythonu.

Testy konstrukcí a grafu jsou v [test_ast.py](../tests/test_ast.py).

## Evaluace a rozpočet kroků

`evaluate(function, arguments, context=None)` ověří AST, počet a hodnoty
argumentů. Argumenty jsou iterovatelné a jejich hodnoty musejí být přesné
nezáporné Python `int`. Neplatný AST vrací `INVALID_FUNCTION`, chyba vstupu
vrací `INVALID_ARGUMENTS`. Při chybném počtu argumentů výsledek obsahuje
očekávanou i přijatou aritu. Validace nespotřebovává kroky.

Evaluátor podporuje `Zero`, `Successor`, `Projection`, `Composition`
a `Combination`. Pokud během vyhodnocování narazí na `Recursion` nebo
`Minimization`, vrátí `INVALID_FUNCTION` s informací o nepodporovaném uzlu.

Každý vstup do uzlu stojí jeden krok. Kompozice vyhodnotí nejprve všechny
vnitřní funkce zleva doprava a z jejich výsledků sestaví vstup pro vnější
funkci. Samostatná kombinace vrací n-tici výsledků ve stejném pořadí.
Kombinace rozvinutá uvnitř kompozice nemá vlastní krok. Sdílený uzel se
vyhodnotí při každém použití. Kořen má hloubku `1` a jeho podfunkce mají
hloubku o jedna větší. Výpočet používá vlastní zásobník úloh a zásobník
výsledků podvýpočtů.

`EvaluationContext` má výchozí limit `100_000` kroků. Počítadlo kroků
a maximální hloubka se při každém volání `evaluate` vynulují. Rozpočet
se kontroluje před započtením kroku, takže přesně dosažený limit stačí
k dokončení posledního kroku. Pokud rozpočet nestačí na další potřebný
krok, evaluátor vrací `STEP_LIMIT_EXCEEDED` s `value=None`. Maximální
hloubka zahrnuje jen uzly, do kterých běh vstoupil. Vyčerpaný limit
vypovídá o tomto běhu s daným rozpočtem. Například u `S(S(3))` je limit
`2` vyčerpán, s limitem `3` má funkce výsledek `5`.

Volitelný callback `trace` dostane jeden `TraceEvent` za každý započtený
krok. Událost nese pořadí kroku, hloubku, název operace a aktuální
argumenty. Pro `S(S(3))` má trasa tuto podobu.

| Krok | Hloubka | Operace | Argumenty |
|---|---|---|---|
| 1 | 1 | `COMPOSITION` | `(3,)` |
| 2 | 2 | `SUCCESSOR` | `(3,)` |
| 3 | 2 | `SUCCESSOR` | `(4,)` |

Testy hodnot, statistiky a trasování jsou v [test_evaluator.py](../tests/test_evaluator.py).
