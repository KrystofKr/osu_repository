"""Generátor individuálních funkcí podle posledních tří číslic ID.

`make_individual` vrací text definic a jejich matematické odvození. Při
balení odevzdání se text uloží jako `functions/individual.txt`. Jeho AST
vznikne v parseru po načtení povinné knihovny a vyhodnotí ho společný
evaluátor.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


_STUDENT_ID = re.compile(r"[A-Za-z][A-Za-z0-9]*[0-9]{3}")
_EXAMPLE_ARGUMENTS = ((4, 1), (4, 1), (6, 1), (4, 1), (4, 1), (4, 1), (6, 2), (3, 1), (3, 1), (4, 1))
_ALL_INPUTS = "Funkce je definovaná pro všechny dvojice přirozených čísel."


@dataclass(frozen=True)
class Individual:
    """Výstup generátoru se zdrojovým textem, parametry a rozborem pro README."""

    student_id: str
    parameters: tuple[int, int, int]
    source: str
    formula: str
    domain: str
    notes: tuple[str, ...]
    derivation: str

    @property
    def example_arguments(self) -> tuple[int, int]:
        """Dvojice z definičního oboru podle třetí číslice."""
        return _EXAMPLE_ARGUMENTS[self.parameters[2]]


def projection(n: int, i: int) -> str:
    """Zapíše projekci ve stejném pořadí arity a indexu jako parser."""
    return f"PROJECTION({n},{i})"


def composition(outer: str, *inner: str) -> str:
    """Zapíše vnější funkci před vnitřní funkce v pořadí předávání hodnot."""
    return f"COMPOSITION({outer}, {', '.join(inner)})"


def constant(n: int, value: int) -> str:
    """Složí následníky nad nulou stejné vstupní arity."""
    source = f"ZERO({n})"
    for _ in range(value):
        source = composition("SUCCESSOR", source)
    return source


@dataclass(frozen=True)
class _Recurrence:
    """Textové předpisy základu a kroku i jejich matematický rozbor."""

    base: str
    step: str
    initial: str
    transition: str
    formula: str
    proof: str


def _additive_recurrence(
    base: str, initial: str, increment: str, increment_value: str, formula: str,
) -> _Recurrence:
    """Sestaví krok, který k dosavadní hodnotě přičte zadaný přírůstek."""
    return _Recurrence(
        base,
        composition("ADD", projection(3, 3), increment),
        initial,
        f"R(x,y)+({increment_value})",
        formula,
        f"Základ je `{initial}` a každý krok přičte `{increment_value}`. "
        f"Po `y` krocích tedy indukcí dostaneme `({initial})+y*({increment_value}) = {formula}`.",
    )


def _recurrence(b: int, r89: str | None) -> _Recurrence:
    # Základ dostane pouze x, krok dostane trojici (x, j, předchozí R).
    base_x = projection(1, 1)
    previous = projection(3, 3)
    x = projection(3, 1)
    next_x = composition("SUCCESSOR", x)
    two = constant(3, 2)

    # Doslovná rekurze v obou rozporných řádcích přičítá index j.
    if b in (8, 9) and r89 == "recurrence":
        return _Recurrence(
            "ZERO(1)", composition("ADD", previous, projection(3, 2)),
            "0", "R(x,y)+y", "y*(y-1)/2",
            "Základ odpovídá prázdnému součtu. Krok z `y` na `y+1` přidá `y`, "
            "takže po `y` krocích je výsledkem `0+1+…+(y-1) = y*(y-1)/2`.",
        )

    variants = (
        _Recurrence(
            base_x, composition("SUCCESSOR", previous), "x", "R(x,y)+1", "x+y",
            "Počáteční hodnota je `x`. Každý krok přidá jedničku, takže po `y` krocích vyjde `x+y`.",
        ),
        _additive_recurrence("ZERO(1)", "0", x, "x", "x*y"),
        _Recurrence(
            base_x, composition("PRED", previous), "x", "PRED(R(x,y))", "max(x-y,0)",
            "V základu platí `R(x,0)=x`. Je-li předchozí hodnota `max(x-y,0)`, "
            "následující krok vrátí `PRED(max(x-y,0)) = max(x-(y+1),0)`.",
        ),
        _additive_recurrence("ZERO(1)", "0", next_x, "x+1", "x*y+y"),
        _additive_recurrence("ZERO(1)", "0", next_x, "x+1", "(x+1)*y"),
        _additive_recurrence(base_x, "x", two, "2", "x+2*y"),
        _additive_recurrence(base_x, "x", x, "x", "x*(y+1)"),
        _additive_recurrence(base_x, "x", x, "x", "x*y+x"),
        _additive_recurrence(
            composition("MULTIPLY", constant(1, 2), base_x), "2*x", two, "2", "2*(x+y)",
        ),
        _additive_recurrence(composition("SUCCESSOR", base_x), "x+1", two, "2", "2*y+x+1"),
    )
    return variants[b]


def _auxiliary(b: int) -> tuple[str, str]:
    """Vrátí zápis H a odpovídající vzorec pro řádek b."""
    x, y = projection(2, 1), projection(2, 2)
    next_x = composition("SUCCESSOR", x)
    next_y = composition("SUCCESSOR", y)
    two = constant(2, 2)
    sum_xy = composition("ADD", x, y)
    return (
        (next_x, "x+1"),
        (next_y, "y+1"),
        (sum_xy, "x+y"),
        (composition("MULTIPLY", x, two), "2*x"),
        (composition("MULTIPLY", y, two), "2*y"),
        (composition("PRED", sum_xy), "max(x+y-1,0)"),
        (composition("SUB", x, y), "max(x-y,0)"),
        (composition("SUB", y, x), "max(y-x,0)"),
        (composition("SUCCESSOR", composition("MULTIPLY", x, y)), "x*y+1"),
        (composition("MULTIPLY", next_x, next_y), "(x+1)*(y+1)"),
    )[b]


def _search_body(c: int, equality: str) -> tuple[str, str, str]:
    """Sestaví G a rovnici stran, z níž se odvozuje ukončení hledání."""
    # Obě porovnávané strany sdílejí vstupy (x, y, z).
    x, y, z = (projection(3, index) for index in (1, 2, 3))
    sum_xy = composition("ADD", x, y)
    twice_z = composition("MULTIPLY", z, constant(3, 2))
    square_z = composition("MULTIPLY", z, z)
    left, right, left_formula, right_formula = (
        (z, sum_xy, "z", "x+y"),
        (twice_z, x, "2*z", "x"),
        (composition("MULTIPLY", z, constant(3, 3)), x, "3*z", "x"),
        (square_z, x, "z*z", "x"),
        (composition("MULTIPLY", z, y), x, "z*y", "x"),
        (composition("ADD", z, y), x, "z+y", "x"),
        (composition("MULTIPLY", z, composition("SUCCESSOR", y)), x, "z*(y+1)", "x"),
        (composition("SUCCESSOR", twice_z), x, "2*z+1", "x"),
        (square_z, sum_xy, "z*z", "x+y"),
        (square_z, composition("MULTIPLY", x, y), "z*z", "x*y"),
    )[c]
    return (
        composition(equality, left, right),
        f"{equality}({left_formula}, {right_formula})",
        f"{left_formula}={right_formula}",
    )


# Rozbor existence a hodnoty nejmenšího řešení pro jednotlivá těla G.
_EQ0_MINIMA = (
    ("x+y", _ALL_INPUTS),
    ("x/2", "Právě když je x sudé."),
    ("x/3", "Právě když je x dělitelné 3."),
    ("sqrt(x)", "Právě když je x úplný čtverec."),
    ("x/y pro y>0, jinak 0 při x=0", "Pro y>0 právě když y dělí x. Pro y=0 právě když x=0."),
    ("x-y", "Právě když x>=y."),
    ("x/(y+1)", "Právě když (y+1) dělí x."),
    ("(x-1)/2", "Právě když je x kladné liché číslo."),
    ("sqrt(x+y)", "Právě když je x+y úplný čtverec."),
    ("sqrt(x*y)", "Právě když je x*y úplný čtverec."),
)


def _minimum(c: int, equality: str, equation: str) -> tuple[str, str, str]:
    """Vrátí matematický popis M pro dokumentaci generované varianty."""
    if equality == "EQ0":
        value, domain = _EQ0_MINIMA[c]
        return (
            value, domain,
            f"`EQ0` je absolutní rozdíl. Hledaná nula je nejmenší přirozené řešení rovnice "
            f"`{equation}`. Existence řešení určuje obor a v něm vychází `{value}`. "
            "Když rovnice řešení nemá, tělo zůstává kladné pro každé `z` "
            "a hledání pokračuje bez výsledku.",
        )
    if c == 4:
        return (
            "0 pro x>0, 1 pro x=0 a y>0", "Všechna x,y z N kromě x=y=0.",
            "`EQ` vrací nulu při nerovnosti. Pro `x>0` se už při `z=0` porovnává "
            "nula s kladným `x`. Pro `x=0` a `y>0` se čísla poprvé liší při `z=1`. Při `x=y=0` "
            "se oba argumenty rovnají pro každé `z`, takže hledání nulu nenajde.",
        )

    condition = {
        0: "x+y=0", 1: "x=0", 2: "x=0", 3: "x=0", 5: "x=y", 6: "x=0",
        7: "x=1", 8: "x+y=0", 9: "x*y=0",
    }[c]
    return (
        f"1 při {condition}, jinak 0", _ALL_INPUTS,
        f"`EQ` vrací nulu při nerovnosti. Při `z=0` nastává shoda právě při `{condition}`. "
        "První argument `EQ` má pro `z=0` a `z=1` různé hodnoty a druhý je pevný. "
        "Při počáteční shodě tedy hledání skončí u `z=1`, v ostatních případech u `z=0`.",
    )


def _final_function(a: int) -> tuple[str, str]:
    """Složí pojmenované funkce R, M a H podle topologie určené číslicí a."""
    r_plus_m = composition("ADD", "R", "M")
    one = constant(2, 1)
    m_plus_one = composition("ADD", "M", one)
    twice_r = composition("MULTIPLY", "R", constant(2, 2))
    return (
        (composition("ADD", r_plus_m, "H"), "R+M+H"),
        (composition("MULTIPLY", composition("ADD", twice_r, "M"), "H"), "(2*R+M)*H"),
        (composition("ADD", "R", composition("MULTIPLY", "M", "H")), "R+M*H"),
        (composition("MULTIPLY", r_plus_m, "H"), "(R+M)*H"),
        (composition("ADD", composition("MULTIPLY", "R", "H"), "M"), "R*H+M"),
        (composition("SUB", r_plus_m, "H"), "max(R+M-H,0)"),
        (composition("ADD", "R", composition("ADD", "M", "H")), "R+(M+H)"),
        (composition("MULTIPLY", r_plus_m, composition("ADD", "H", one)), "(R+M)*(H+1)"),
        (composition("ADD", composition("MULTIPLY", "R", "M"), "H"), "R*M+H"),
        (composition("ADD", "R", composition("MULTIPLY", m_plus_one, "H")), "R+(M+1)*H"),
    )[a]


def make_individual(student_id: str, *, equality: str = "EQ", r89: str | None = None) -> Individual:
    """Odvodí textový AST, obor a analýzu pro poslední tři číslice ID."""
    if _STUDENT_ID.fullmatch(student_id) is None:
        raise ValueError("Studentské číslo musí začínat písmenem a končit alespoň třemi číslicemi.")
    if equality not in ("EQ", "EQ0"):
        raise ValueError("Zvolte EQ0 (nula při rovnosti) nebo doslovné EQ (jedna při rovnosti).")
    if r89 not in (None, "formula", "recurrence"):
        raise ValueError("r89 musí být formula nebo recurrence.")

    a, b, c = (int(digit) for digit in student_id[-3:])
    if b in (8, 9) and r89 is None:
        raise ValueError(
            "Řádky b=8/9 mají rozporný vzorec a rekurenci. Zvolte --r89 formula/recurrence.",
        )

    recursion = _recurrence(b, r89)
    g_source, g_formula, equation = _search_body(c, equality)
    h_source, h_formula = _auxiliary(b)
    f_source, f_formula = _final_function(a)
    m_value, domain, m_proof = _minimum(c, equality, equation)

    notes = ()
    if b in (8, 9):
        notes = (f"Pro rozporný řádek b={b} je zvolena varianta {r89}.",)
    if equality == "EQ":
        notes += ("EQ vrací nulu při nerovnosti. Minimalizace hledá první nerovnost.",)
    else:
        notes += ("EQ0 vrací absolutní rozdíl. Minimalizace hledá první rovnost.",)

    # Parser vyhledává jména při čtení, proto musí být G před M a R, M, H před F.
    source = "\n".join((
        f"# Student ID: {student_id}",
        f"# Parameters: a={a}, b={b}, c={c}",
        "# Načíst po functions/required.txt.",
        *(f"# {note}" for note in notes),
        f"DEFINE R = RECURSION({recursion.base}, {recursion.step})",
        f"DEFINE G = {g_source}",
        "DEFINE M = MINIMIZATION(G)",
        f"DEFINE H = {h_source}",
        f"DEFINE F = {f_source}",
        "",
    ))
    formula = (
        f"R(x,y) = {recursion.formula}. H(x,y) = {h_formula}. G(x,y,z) = {g_formula}. "
        f"M(x,y) = μz[G(x,y,z)=0] = {m_value}. F(x,y) = {f_formula}."
    )
    final_equations = f"F(x,y) = {f_formula}"
    personal_formula = (a, b, c) == (1, 2, 7) and equality == "EQ"
    if personal_formula:
        # Uzavřený vzorec patří do odvození. Evaluace používá definice ze source.
        final_equations += "\nF(x,y) = (2*max(x-y,0)+[x=1])*(x+y)"
    derivation = f"""Poslední tři číslice určují `(a,b,c)=({a},{b},{c})`.

### Rekurze R a pomocná funkce H

```text
R(x,0) = {recursion.initial}
R(x,y+1) = {recursion.transition}
R(x,y) = {recursion.formula}
H(x,y) = {h_formula}
```

{recursion.proof}

Základ `R` dostává `x` a krok dostává `(x, y, R(x,y))`. Obě části jsou totální.
`R` tedy skončí po daném počtu iterací a `H` je kompozice totálních funkcí.

### Minimalizace M

```text
G(x,y,z) = {g_formula}
M(x,y) = μz[G(x,y,z)=0]
M(x,y) = {m_value}
```

Tělo `G` je totální. {m_proof}

### Výsledná funkce F

```text
{final_equations}
```

`R`, `M` a `H` ve vzorci označují hodnoty na stejném vstupu `(x,y)`.
Kompozice potřebuje všechny tyto hodnoty, i když se některá násobí nulou.
Definiční obor `F` je proto oborem `M`. {domain}
"""
    if personal_formula:
        derivation += "\nZápis `[x=1]` má hodnotu jedna právě pro `x=1` a nula pro ostatní vstupy.\n"
    if b in (8, 9):
        derivation += f"\nPro rozporný řádek `b={b}` je použita výslovná volba `{r89}`.\n"
    return Individual(student_id, (a, b, c), source, formula, domain, notes, derivation)
