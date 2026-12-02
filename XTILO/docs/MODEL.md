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

Pro `ADD(x, 0) = x` a `ADD(x, j+1) = S(ADD(x, j))` má základ jediný
parametr `x`. Krok přijímá trojici `(x, j, v)`, kde `v` je předchozí
výsledek. Použije následníka na třetí argument.

```python
from prf_interpreter import (
    Composition, Projection, Recursion, Successor, evaluate,
)

base = Projection(1, 1)
step = Composition(Successor(), (Projection(3, 3),))
addition = Recursion(base, step)
print(base.arity, step.arity, addition.arity)
result = evaluate(addition, (3, 2))
print(result.status.value, result.value, result.steps, result.maximum_depth)
```

První řádek vypíše arity. Druhý uvádí stav, hodnotu, počet kroků a hloubku.

```text
1 3 2
RESULT 5 10 3
```

V bázi platí `ADD(x, 0) = x = x + 0`. Předpokládejme `ADD(x, j) = x + j`.
Krok vybere předchozí výsledek a použije na něj následníka, proto
`ADD(x, j+1) = S(x + j) = x + (j+1)`. Indukcí tedy platí `ADD(x, y) = x + y`
pro každé přirozené `y`.

Pro `ADD(3, 2)` je výsledek základu `3`. Oba kroky dostanou stejný pevný
parametr `x = 3`.

| Index `j` | Vstup kroku `(x, j, v)` | Výsledek kroku |
|---|---|---|
| `0` | `(3, 0, 3)` | `4` |
| `1` | `(3, 1, 4)` | `5` |

Vstup do rekurze a vyhodnocení základu stojí dohromady dva kroky. Každá
iterace stojí čtyři kroky za `RECURSION_STEP`, kompozici, projekci
a následníka. Celková cena je `2 + 4y` kroků.

## Odvozená aritmetika

Předpisy v `prf_interpreter.arithmetic` jsou složené z obecných uzlů AST.
Konstanty vznikají z `Zero(n)` a kompozic s `Successor()`.

| Předpis | Základ | Krok s předchozí hodnotou `v` |
|---|---|---|
| `PRED(y)` | `0` | Vrátí aktuální index `j`, tedy `PRED(j+1) = j`. |
| `SUB(x, y)` | `x` | `PRED(v)`. Výsledek je `max(x - y, 0)`. |
| `MULTIPLY(x, y)` | `0` | `ADD(x, v)`. Jméno `MUL` odkazuje na tentýž AST. |
| `POWER(x, y)` | `S(0) = 1` | `MULTIPLY(v, x)`. Volba základu dává i `POWER(0, 0) = 1`. |

[Testy aritmetiky](../tests/test_arithmetic.py) ověřují hodnoty a počet kroků.

### Textová knihovna funkcí

Soubor [functions/required.txt](../functions/required.txt) obsahuje
strukturální zápis aritmetiky. `ONE_1` je jednička s jedním vstupem.
`ONE_2` a `TWO_2` jsou jednička a dvojka se dvěma vstupy. `SIGMA` (`SUM3`)
sečte první dva vstupy a přičte třetí. `PI` (`PRODUCT3`) stejným způsobem
zřetězí dvojargumentové násobení.

`DIST(x, y)` sečte `SUB(x, y)` a `SUB(y, x)`, takže vrací `|x − y|`.
`EQUIVALENCE(x, y)` použije `SUB(1, DIST(x, y))` a vrátí `1` právě při
rovnosti. `EQ` je alias ekvivalence a `EQ0` je alias vzdálenosti.

| Vstup | `EQ` | `EQ0` |
|---|---|---|
| `(4, 4)` | `1` | `0` |
| `(4, 7)` | `0` | `3` |

Minimalizace hledá nulovou hodnotu těla. S `EQ` proto hledá první
nerovnost, s `EQ0` první rovnost, pokud jsou předchozí výpočty definované.

#### Podíl a zbytek

`Q_INTERNAL(y, j)` pro `y > 0` označuje počet kladných násobků `y`,
které nepřevyšují `j`. Základ je `q(y, 0) = 0`. Má-li průběžný podíl
hodnotu `v`, další násobek je `v·y + y`. Krok porovná tento násobek
s `j + 1` a k `v` přičte výsledek `EQ(j + 1, v·y + y)`. Počítadlo se tak
zvýší právě při dosažení dalšího násobku a indukcí `q(y, j) = ⌊j / y⌋`.

`QUOTIENT(x, y)` použije `Q_INTERNAL(y, x)`. Pro `(7, 3)` se počítadlo
zvýší při dosažení `3` a `6`, takže podíl vyjde `2`. `MODULO(x, y)` spočítá
`SUB(x, MULTIPLY(QUOTIENT(x, y), y))`, v tomto případě `1`.

Při `y = 0` je `v·y + y` stále nula a `j + 1` je kladné. Každý krok
tedy přičte nulu. Tato definice dává `QUOTIENT(x, 0) = 0` a následně
`MODULO(x, 0) = x`. [Testy knihovny](../tests/test_interpreter.py) ověřují
hodnoty, arity a vybrané počty kroků.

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

Každý vstup do uzlu stojí jeden krok. Kompozice vyhodnotí nejprve všechny
vnitřní funkce zleva doprava a z jejich výsledků sestaví vstup pro vnější
funkci. Samostatná kombinace vrací n-tici výsledků ve stejném pořadí.
Kombinace rozvinutá uvnitř kompozice nemá vlastní krok. Sdílený uzel se
vyhodnotí při každém použití. Kořen má hloubku `1` a jeho podfunkce mají
hloubku o jedna větší. Výpočet používá vlastní zásobník úloh a zásobník
výsledků podvýpočtů.

Rekurze nejprve vyhodnotí základ na pevných parametrech. Poslední vstup
určuje počet iterací. Každá iterace přidá jeden krok `RECURSION_STEP`
na hloubce uzlu rekurze a vyhodnotí krokovou funkci o jednu úroveň hlouběji.
Iterace používají stejnou hloubku. Vyhodnocení kroku předá hodnotu další
iteraci nebo vrátí výsledek celé rekurze.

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

Testy hodnot, statistiky a trasování jsou v [test_interpreter.py](../tests/test_interpreter.py).

## Minimalizace a nedefinovanost

`Minimization(g)` postupně vyhodnocuje `g(x, 0)`, `g(x, 1)` a další kandidáty.
Po dokončení nenulového těla přejde k dalšímu kandidátovi. Při nulovém těle
vrátí zkoušený index. Například pro `g(x, z) = SUB(x, z)` na vstupu `x = 2`
dají kandidáti `0`, `1`, `2` postupně hodnoty `2`, `1`, `0`. Výsledkem
minimalizace je index `2`.

Vstup do uzlu `MINIMIZATION` stojí jeden krok. Každý pokus přidá
`MIN_CANDIDATE` v hloubce uzlu minimalizace a vyhodnotí tělo o jednu úroveň
hlouběji. Všechny pokusy čerpají ze společného rozpočtu. Čeká-li tělo na
vlastní výsledek, vnější hledání zůstává u stejného kandidáta.

```python
from prf_interpreter import EvaluationContext, Minimization, Successor, Zero, evaluate

for body, limit in ((Zero(1), 3), (Successor(), 9)):
    result = evaluate(Minimization(body), (), EvaluationContext(limit))
    print(result.status.value, result.value, result.steps, result.maximum_depth)
```

```text
RESULT 0 3 2
STEP_LIMIT_EXCEEDED None 9 2
```

Při limitu `2` by i minimalizace konstantní nuly vyčerpala rozpočet před
vyhodnocením těla. Stav `STEP_LIMIT_EXCEEDED` říká, že zvolený rozpočet
na dokončení běhu nestačil. Nedefinovanost hledání `z + 1 = 0` plyne
z matematického pravidla `z + 1 ≥ 1` pro všechna přirozená `z`.

Vnořené hledání může uváznout u prvního kandidáta i v případě, kdy tělo
pozdějšího kandidáta vrátí nulu. Například `g(z) = μt[SUB(1, z) = 0]`
je pro `z = 0` nedefinované a pro `z = 1` vrátí `0`. Vnější `μz[g(z) = 0]`
začne výpočtem `g(0)` a k výpočtu `g(1)` se nedostane. Stejná striktnost
platí u kompozice. Vyhodnocení násobení nulou čeká i na druhou podfunkci.

## Textový zápis

Funkční výraz používá stejné konstrukce jako Python API.

```text
ZERO(n)
SUCCESSOR
PROJECTION(n,i)
COMPOSITION(g,h1,...)
RECURSION(base,step)
MINIMIZATION(body)
COMBINE(f1,...)
REFERENCE(name)
```

Pro `COMBINE` je dostupný také zápis `COMBINATION`. Samotné jméno známé
funkce a `REFERENCE(name)` označují stejný uzel. `parse_expression` načte
právě jeden celý funkční výraz, případně s dodanou tabulkou jmen.

Program může obsahovat příkazy `DEFINE name = expression` a nejvýše po
jednom příkazu `EVALUATE name(arguments)` a `STEP_LIMIT n`. Jméno musí být
známé při použití. Identifikátory odpovídají `[A-Za-z_][A-Za-z_0-9]*`,
rozlišují velikost písmen a názvy příkazů a konstrukcí jsou rezervované.
Mezery a komentáře od `#` do konce řádku se ignorují. Příkazy i výrazy
mohou být na jednom řádku nebo rozdělené do více řádků.

Matematický předpis `x + y` lze zapsat pomocí primitivní rekurze.

```python
from prf_interpreter import EvaluationContext, evaluate
from prf_interpreter.parser import parse_program

program = parse_program("""
    DEFINE ADD = RECURSION(PROJECTION(1,1), COMPOSITION(SUCCESSOR, PROJECTION(3,3)))
    DEFINE F = REFERENCE(ADD)
    EVALUATE F(3, 2)
    STEP_LIMIT 10
""")
request = program.evaluation
assert request is not None and program.step_limit is not None
result = evaluate(
    program.environment[request.name], request.arguments, EvaluationContext(program.step_limit),
)
print(result.status.value, result.value, result.steps)
```

Výstup je `RESULT 5 10`. `parse_program` vrací vlastní tabulku definic
`environment`, volitelný požadavek `evaluation` a volitelný limit
`step_limit`. Volání `evaluate` použije argumenty a limit až po načtení.
Argumenty v `EVALUATE` mohou mít znaménko. Záporný argument se načte a při
volání `evaluate` způsobí stav `INVALID_ARGUMENTS`. Arity, indexy a
`STEP_LIMIT` mají neznaménkovaný zápis.

Chyby zápisu mají typ `ParseError` a uvádějí řádek a sloupec od jedné.
Validaci arit zajišťují konstruktory uzlů. Do limitu vnoření 128 se počítá
i nejhlouběji zapsaný uzel. Desetinné literály podléhají limitu převodu
Pythonu. Existující tabulka předaná parseru se při načtení zkopíruje.
[Testy parseru](../tests/test_parser.py) pokrývají také chybné vstupy.
