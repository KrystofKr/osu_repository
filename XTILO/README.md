# XTILO — interpret parciálně rekurzivních funkcí

Kryštof Kristuf - P26127

Projekt interpretu PRF v Pythonu 3.10+. Pro běh a testy používá pouze
standardní knihovnu. Balíček obsahuje neměnné uzly AST, odvozování arit
a validaci grafu. Python API vyhodnocuje nulu, následníka, projekci,
kompozici, kombinaci, primitivní rekurzi a minimalizaci s nastavitelným
limitem kroků. Modul `prf_interpreter.parser` převádí textový zápis na
AST a spravuje pojmenované definice.

## Spuštění a testy

Příkazy spouštěj z adresáře, ve kterém leží tento README. Přiložený
příklad spustíš přímo bez instalace balíčku.

```bash
python3 src/run.py --load functions/required.txt --load functions/individual.txt examples/input.txt
```

Výstup odpovídá [examples/output.txt](examples/output.txt). Každý `--load`
načte soubor s příkazy `DEFINE`. Přepínače se zpracují v uvedeném pořadí,
aby individuální definice mohly odkazovat na knihovnu. Stejné rozhraní
poskytuje `PYTHONPATH=src python3 -m prf_interpreter`.

Automatizované testy spustíš ze stejného adresáře.

```bash
python3 -m unittest discover -s tests -t . -v
```

| Co ověřuje | Kde to najít |
|---|---|
| Stejný výstup příkladu, oddělené proudy pro výsledek a trasu a pořadí načítání definic. | [test_cli.py](tests/test_cli.py), například `test_example_matches_saved_output` |
| Přesný limit a trasa, předávání argumentů rekurze, pořadí kandidátů minimalizace a aritmetika povinné knihovny. | [test_interpreter.py](tests/test_interpreter.py), například `test_twice_successor_exact_limit_and_trace` |
| Výběr předpisu podle číslic a spustitelný alternativní příklad. | [test_individual.py](tests/test_individual.py), například `test_alternative_reference_source_and_exact_limit` |

## Od vstupu k výsledku

1. [run.py](src/run.py) a modul [__main__.py](src/prf_interpreter/__main__.py)
   předají řízení funkci `main` z [cli.py](src/prf_interpreter/cli.py).
   Ta načte text a předá jej parseru.
2. [parser.py](src/prf_interpreter/parser.py) rozdělí text na tokeny a z
   `DEFINE` sestaví objekty z [ast.py](src/prf_interpreter/ast.py).
   Vrátí `Program` obsahující slovník `environment` s pojmenovanými uzly,
   požadavek `EvaluationRequest` s argumenty a případný limit.
3. CLI vybere z `environment` požadovaný kořen a předá jej spolu
   s argumenty a `EvaluationContext` do [evaluator.py](src/prf_interpreter/evaluator.py).
   Evaluátor ověří graf i argumenty a spustí výpočet.
4. `evaluate` vrátí `Result` s hodnotou nebo chybovým stavem, počtem kroků
   a hloubkou. CLI jej převede na text a zvolí návratový kód procesu.
   [__init__.py](src/prf_interpreter/__init__.py) zpřístupňuje stejné uzly
   a `evaluate` také při přímém použití z Pythonu.

U přiloženého příkladu nejprve vzniknou uzly povinné knihovny, například
`ADD` a `MULTIPLY`. Jejich jména má parser k dispozici při načítání
individuální funkce. `EVALUATE F(...)` pak označí už sestavený kořen
funkce `F` a dodá vstupy z [examples/input.txt](examples/input.txt).

### Kompozice na zásobnících

`DRUHY_PLUS(x, y)` vrací následníka druhého argumentu. Lze ji spustit
bez knihovny, protože obě podfunkce patří mezi základní konstrukce.

```bash
python3 src/run.py - --trace <<'PRF'
DEFINE DRUHY_PLUS = COMPOSITION(SUCCESSOR, PROJECTION(2,2))
EVALUATE DRUHY_PLUS(8,4)
STEP_LIMIT 3
PRF
```

Parser uloží pod jménem `DRUHY_PLUS` objekt
`Composition(Successor(), (Projection(2, 2),))`. Celá funkce má dva
vstupy podle arity projekce. Její jediný výsledek je vstupem následníka.
Argumenty `(8, 4)` jsou v požadavku `EvaluationRequest`.

Smyčka evaluátoru vybírá poslední úlohu z `tasks`. Do `values` ukládá hotové
skalární mezivýsledky. V tabulce je stav `values` vždy po popsané operaci.

| Úloha | Započtený krok | Stav `values` a čekající práce |
|---|---:|---|
| `_Call` pro kompozici | 1 | `[]`. Vloží `_Collect` a za něj volání projekce nad `(8, 4)`. |
| `_Call` pro projekci | 2 | `[4]`. Projekce vybere `args[index - 1]`. Na zásobníku čeká `_Collect`. |
| `_Collect` | žádný | `[]`. Odebere `4` a připraví volání následníka s argumenty `(4,)`. |
| `_Call` pro následníka | 3 | `[5]`. Zásobník úloh je prázdný a smyčka vrátí výslednou hodnotu. |

Výstup hlásí `RESULT`, hodnotu `5`, tři kroky a maximální hloubku `2`.
Při přepsání limitu přepínačem `--max-steps 2` kontrola zastaví běh před
vyhodnocením následníka. Mezivýsledek projekce `4` tak zůstane uvnitř výpočtu
a CLI vypíše `STEP_LIMIT_EXCEEDED`.

## Příkazové rozhraní

Znak `-` čte program ze standardního vstupu. Přepínač `--trace` vypisuje
jednotlivé kroky na standardní chybový výstup. Standardní výstup obsahuje
stav, hodnotu nebo diagnostiku a statistiky výpočtu.

```bash
printf '%s\n' 'DEFINE F = SUCCESSOR EVALUATE F(4)' | python3 src/run.py - --trace
```

`--max-steps N` má přednost před `STEP_LIMIT` ze vstupu, včetně `N = 0`.
Výchozí rozpočet je 100 000 kroků.

| Stav | Význam | Návratový kód |
|---|---|---|
| `RESULT` | Dokončený výpočet, hodnota je ve `VALUE` nebo `VALUES`. | `0` |
| `STEP_LIMIT_EXCEEDED` | Rozpočet se vyčerpal před dokončením. | `1` |
| `INVALID_ARGUMENTS` | Chybný počet argumentů nebo hodnota mimo přirozená čísla. | `1` |
| `INVALID_FUNCTION` | Chybný program, například neplatná projekce nebo chyba arity konstrukce. | `2` |

Chyby čtení souboru a přepínačů používají chybový výstup a kód `2`.

## AST a evaluátor

Neměnné uzly AST uchovávají konstrukci, aritu a odkazy na podfunkce.
Více jmen může odkazovat na stejný uzel. Evaluátor před výpočtem ověří
celý graf včetně arit. Validátor si při průchodu pamatuje uzly na aktuální
cestě a zvlášť ty dokončené. Návrat k uzlu na aktuální cestě odhalí cyklus.
Odkaz na dokončený uzel dovoluje sdílet stejný podstrom. Test
`test_invalid_graph_is_rejected_before_first_step` ověřuje, že chyba v
potomkovi zastaví běh před prvním započteným krokem. Funkce pracují
s přirozenými čísly včetně nuly. V tabulce značí `x` n-tici pevných argumentů.

| Konstruktor v textu | Matematické pravidlo a evaluace | Příklad a testované případy |
|---|---|---|
| `ZERO(n)` | Vrací `0` pro libovolných `n` vstupů. | `ZERO(0)` vrací `0` bez argumentů. Testy ověřují i nulový limit. |
| `SUCCESSOR` | Z jednoho vstupu vrací `x + 1`. | Z `4` vrátí `5`. Testuje se i výpočet s velmi velkým celým číslem. |
| `PROJECTION(n,i)` | Z `n` vstupů vybere `i`-tý, kde `1 ≤ i ≤ n`. | `PROJECTION(3,2)` vrátí z `(7,8,9)` hodnotu `8`. Testy odmítají index mimo aritu. |
| `COMPOSITION(g,h1,...)` | Spočítá `h1(x), …, hk(x)` zleva doprava a předá je `g`. Vnitřní funkce mají společnou aritu a `g` přijímá `k` výsledků. | `COMPOSITION(SUCCESSOR,SUCCESSOR)` vrátí z `3` hodnotu `5` za 3 kroky. Testuje se i pořadí a nekompatibilní arity. |
| `COMBINE(f1,...)` | Na stejných vstupech vyhodnotí zleva doprava neprázdnou posloupnost skalárních funkcí a vrátí uspořádanou n-tici. | Při složkách `PROJECTION(2,2)`, `ZERO(2)` a `PROJECTION(2,1)` vrátí z `(7,8)` vektor `(8,0,7)`. Testy ověřují i jednosložkový vektor a rozvinutí v kompozici. |
| `RECURSION(g,h)` | `f(x,0) = g(x)` a `f(x,j+1) = h(x,j,f(x,j))`. Pro základ arity `k` má `h` aritu `k+2` a `f` aritu `k+1`. | Níže uvedené `SUM(3,2)` vyjde `5`. Testy kontrolují předání pevných parametrů, indexu i předchozí hodnoty. |
| `MINIMIZATION(g)` | Zkouší `g(x,z)` pro `z = 0,1,…`. Vrací první `z`, u něhož vyjde nula po dokončení všech předchozích pokusů. Tělo má o jeden argument víc než vytvořená funkce. | `MINIMIZATION(ZERO(1))` vrátí `0` za 3 kroky. Testy ověřují i vyčerpání limitu a čekání na nedokončeného kandidáta. |

`COMBINE` je vektorové rozšíření skalárního modelu PRF. Uvnitř seznamu
vnitřních funkcí kompozice se rozvine na jednotlivé složky. Vnější funkce
kompozice, základ a krok rekurze a tělo minimalizace vyžadují skaláry.
Konstanty vznikají skládáním následníka s nulou. Například
`COMPOSITION(SUCCESSOR,ZERO(2))` je dvojargumentová jednička. Sčítání,
násobení a další aritmetika jsou předpisy složené z těchto uzlů.

Příklad `S(S(x))` lze sestavit i přes Python API. Python spusť
z kořene projektu příkazem `PYTHONPATH=src python3`.

```python
from prf_interpreter import Composition, EvaluationContext, Successor, evaluate

function = Composition(Successor(), (Successor(),))
result = evaluate(function, (3,), EvaluationContext(step_limit=3))
print(result.status.value, result.value, result.steps, result.maximum_depth)
```

Výstup je `RESULT 5 3 2`. Při limitu `2` běh vrátí `STEP_LIMIT_EXCEEDED`.

### Účtování kroků

Každý vstup do uzlu AST stojí jeden krok. Kompozice přičítá kroky všech
vnitřních funkcí a vnější funkce. Samostatná kombinace přičítá kroky všech
složek, při jejím rozvinutí uvnitř kompozice se vlastní krok kombinace
neúčtuje. Rekurze účtuje základ a u každé iterace jeden krok
`RECURSION_STEP` plus výpočet krokové funkce. Minimalizace účtuje u každého
kandidáta včetně nuly jeden krok `MIN_CANDIDATE` plus výpočet jeho těla.
Parser, validace a tisk výsledku mají nulovou cenu.

Všechny podvýpočty sdílejí jeden kontext. Kořen má hloubku 1 a podvýpočet
o jednu větší. Události `RECURSION_STEP` a `MIN_CANDIDATE` mají hloubku
příslušného uzlu.
Rozpočet se ověřuje před dalším krokem, takže dokončení přesně na hranici
limitu uspěje.

Vyčerpání rozpočtu popisuje průběh konkrétního běhu. Například u `S(S(3))`
stačí zvýšit limit ze 2 na 3. Naproti tomu `MINIMIZATION(SUCCESSOR)` je
matematicky nedefinovaná, protože `z + 1` je kladné pro každé přirozené `z`.
Při nedostatečném limitu mají oba výpočty stejný stav
`STEP_LIMIT_EXCEEDED`.

### Rekurze a minimalizace na zásobnících

U `ADD(3, 2)` vloží evaluátor nejdřív pokračování `_RecursionStep`
a za něj volání základu `PROJECTION(1,1)`. Základ uloží `3` do `values`.
Každé pokračování odebere předchozí hodnotu a připraví argumenty kroku.

| Iterace | Argumenty kroku | Výsledek kroku |
|---:|---|---:|
| 0 | `(3, 0, 3)` | 4 |
| 1 | `(3, 1, 4)` | 5 |

Z každé trojice krok vybere třetí složku a zvýší ji o jedna. Kořen a
základ spotřebují dva kroky a každá iterace čtyři. Běh tedy stojí deset
kroků a oba krokové výpočty začínají ve stejné hloubce.

U `M = MINIMIZATION(SUB)` se pro `M(2)` zkouší `SUB(2, 0) = 2`,
`SUB(2, 1) = 1` a `SUB(2, 2) = 0`. Úloha `_Minimize` se vloží
zpět s příznakem `awaiting_result=True` a za ni se uloží volání těla.
Po dokončení těla vyzvedne jeho hodnotu z `values`. U kladné hodnoty
zvýší kandidáta a u nuly vloží do `values` samotného kandidáta. Tento
běh vrátí `2` za 35 kroků. Stejnou posloupnost kandidátů ověřuje
`test_minimization_returns_first_candidate_with_zero_value`.

## Textový vstup

Textový program zapisuje AST pomocí konstruktorů z tabulky. Zápis
`COMBINATION` je alias pro `COMBINE`. Příkaz `DEFINE jméno = výraz`
pojmenuje uzel. Na dříve definovaný uzel odkazuje samotné jméno nebo
`REFERENCE(jméno)`. Jména rozlišují velikost písmen a mají tvar
`[A-Za-z_][A-Za-z_0-9]*`. Prázdné místo a komentáře od `#` do konce řádku
parser ignoruje.

Program smí obsahovat jeden příkaz `EVALUATE jméno(argumenty)` a jeden
`STEP_LIMIT n`. Příkazová řádka vyžaduje `EVALUATE` v hlavním vstupu.
Například zápis `x + y` vyjadřuje následující strukturální program.
Vypíše hodnotu `5` za `10` kroků. Krok zde zvětšuje předchozí výsledek,
který je třetím argumentem funkce kroku.

```bash
python3 src/run.py - <<'PRF'
DEFINE SUM = RECURSION(PROJECTION(1,1), COMPOSITION(SUCCESSOR, PROJECTION(3,3)))
EVALUATE SUM(3,2)
STEP_LIMIT 10
PRF
```

V Python API načte `parse_expression` jeden funkční výraz.
`parse_program` načte definice, požadavek na výpočet a limit.

## Povinné funkce

Soubor [functions/required.txt](functions/required.txt) obsahuje definice
základní aritmetiky, podílu, zbytku, ekvivalence a tříargumentového součtu
i součinu. `SIGMA(x,y,z)` vrací součet tří členů a `PI(x,y,z)` jejich
součin. `QUOTIENT(x,y)` a `MODULO(x,y)` dávají pro kladný dělitel
celočíselný podíl a zbytek. Pro `y = 0` vracejí podle zvolené definice
`0` a `x`. `EQUIVALENCE` (`EQ`) vrací při rovnosti 1 a jinak 0.
`EQ0` označuje absolutní rozdíl.

Knihovnu lze načíst z projektového adresáře přes `parse_program`.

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

## Individuální funkce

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

```bash
python3 src/run.py --max-steps 270 --load functions/required.txt --load functions/individual.txt examples/input.txt
python3 src/run.py --max-steps 269 --load functions/required.txt --load functions/individual.txt examples/input.txt
```

| Limit | Stav | Hodnota | Kroky | Maximální hloubka |
|---|---|---|---|---|
| 270 | `RESULT` | 16 | 270 | 11 |
| 269 | `STEP_LIMIT_EXCEEDED` | | 269 | 11 |

Druhý příkaz vrátí návratový kód `1`.

## Omezení

- Parser přijímá nejvýše 128 úrovní zanoření v textovém zápisu. Hloubku
  AST vytvořeného přes Python API tímto limitem evaluátor neomezuje.
- Desetinné vstupní literály podléhají limitu běžícího Pythonu. Vypočtené
  hodnoty nad touto hranicí se na výstupu i v trase tisknou po blocích.
- Kompozice vyžaduje alespoň jednu vnitřní funkci. Složky kombinace jsou
  skalární, takže vnořený vektor nelze zapsat.

## Generování individuálních variant

`prf_interpreter.individual.make_individual` sestaví definici pro zadané
studentské číslo a připojí odvození s popisem definičního oboru. Výchozí
`EQ` hledá první nerovnost, volba `equality="EQ0"` hledá první rovnost.
Pro rozporné řádky `b = 8/9` vyžaduje generátor výslovný argument
`r89="formula"` pro uvedený vzorec nebo `r89="recurrence"` pro uvedenou
rekurenci.

## Vytvoření odevzdání

Z adresáře `XTILO/` sestavíš osobní archiv následujícím příkazem.

```bash
python3 prepare.py P26127 --name 'Kryštof Kristuf'
```

Archiv se uloží jako `dist/PRF_P26127.zip`. Přepínač `--output` změní
umístění při zachování názvu podle studentského čísla. Existující archiv
skript odmítne přepsat.

Volby `--equality` a `--r89` se předávají generátoru variant. Přepínače
`--input X Y` a `--max-steps N` určují vstup a rozpočet ukázkového
výpočtu. ZIP vznikne, pokud ukázkový výpočet skončí s výsledkem.
