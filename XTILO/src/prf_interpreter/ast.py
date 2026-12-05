"""Datový model funkcí PRF a pravidla jejich skládání.

`parser` zde vytváří neměnné uzly ze zápisu funkcí. Stejné konstruktory
jsou dostupné v Python API. `evaluator` si před výpočtem nechá ověřit celý
graf uzlů a pak podle jejich typu provádí jednotlivé operace.
"""

from __future__ import annotations

from dataclasses import dataclass, field


class InvalidFunction(ValueError):
    """Neplatná konstrukce nebo struktura funkce PRF."""


class Function:
    """Společný typ uzlů. Arita udává počet vstupních argumentů."""

    __slots__ = ()
    arity: int


@dataclass(frozen=True, slots=True)
class Zero(Function):
    """Konstantní nula se zadaným počtem vstupů, včetně nuly."""

    arity: int

    def __post_init__(self):
        _structure(self)


@dataclass(frozen=True, slots=True)
class Successor(Function):
    """Následník s pevnou aritou jedna."""

    arity: int = field(default=1, init=False)


@dataclass(frozen=True, slots=True)
class Projection(Function):
    """Výběr jednoho argumentu s matematickým indexem od jedné."""

    arity: int
    index: int

    def __post_init__(self):
        _structure(self)


@dataclass(frozen=True, slots=True)
class Composition(Function):
    """Vnější funkce nad uspořádanými výsledky vnitřních funkcí."""

    outer: Function
    inner: tuple[Function, ...]
    arity: int = field(init=False)

    def __post_init__(self):
        inner = _as_tuple(self.inner)
        flattened = []
        # Každá složka vektoru dodá vnější funkci jeden skalární argument.
        for node in inner:
            if type(node) is Combination:
                flattened.extend(node.parts)
            else:
                flattened.append(node)
        object.__setattr__(self, "inner", tuple(flattened))
        object.__setattr__(self, "arity", _structure(self)[0])


@dataclass(frozen=True, slots=True)
class Recursion(Function):
    """Základ a krok primitivní rekurze, kde krok přijímá i index a výsledek."""

    base: Function
    step: Function
    arity: int = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "arity", _structure(self)[0])


@dataclass(frozen=True, slots=True)
class Minimization(Function):
    """Hledání první nuly těla v jeho posledním argumentu."""

    function: Function
    arity: int = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "arity", _structure(self)[0])


@dataclass(frozen=True, slots=True)
class Combination(Function):
    """Neprázdná n-tice skalárních funkcí se společnými vstupy."""

    parts: tuple[Function, ...]
    arity: int = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "parts", _as_tuple(self.parts))
        object.__setattr__(self, "arity", _structure(self)[0])


_NODE_TYPES = (Zero, Successor, Projection, Composition, Recursion, Minimization, Combination)


def _natural(value: int, label: str) -> int:
    # Přesný typ int vyloučí i bool, který je v Pythonu podtřídou int.
    if type(value) is not int or value < 0:
        raise InvalidFunction(f"{label} musí být nezáporné celé číslo.")
    return value


def _as_tuple(nodes) -> tuple[Function, ...]:
    try:
        return tuple(nodes)
    except TypeError as error:
        raise InvalidFunction("Očekávána posloupnost funkcí.") from error


def _scalar_arity(node: Function) -> int:
    if type(node) not in _NODE_TYPES:
        raise InvalidFunction("Očekáván základní uzel PRF.")
    if type(node) is Combination:
        raise InvalidFunction("Na tomto místě je vyžadována skalární funkce.")
    return _natural(node.arity, "Arita")


def _common_arity(nodes: tuple[Function, ...]) -> int:
    if type(nodes) is not tuple or not nodes:
        raise InvalidFunction("Očekávána neprázdná n-tice funkcí.")
    arity = _scalar_arity(nodes[0])
    if any(_scalar_arity(node) != arity for node in nodes[1:]):
        raise InvalidFunction("Všechny podfunkce musí mít stejnou vstupní aritu.")
    return arity


def _structure(node: Function) -> tuple[int, tuple[Function, ...]]:
    """Ověří jeden uzel a přečte arity potomků bez průchodu podstromy."""
    kind = type(node)
    if kind is Zero:
        return _natural(node.arity, "Arita"), ()
    if kind is Successor:
        return 1, ()
    if kind is Projection:
        arity = _natural(node.arity, "Arita")
        index = _natural(node.index, "Index projekce")
        if not 1 <= index <= arity:
            raise InvalidFunction(f"Neplatná projekce P_{index}^{arity}.")
        return arity, ()
    if kind is Composition:
        outer_arity = _scalar_arity(node.outer)
        arity = _common_arity(node.inner)
        # Společná arita vnitřních funkcí určuje vstup celé kompozice.
        if len(node.inner) != outer_arity:
            raise InvalidFunction("Počet vnitřních funkcí neodpovídá aritě vnější funkce.")
        return arity, (node.outer, *node.inner)
    if kind is Recursion:
        arity = _scalar_arity(node.base)
        if _scalar_arity(node.step) != arity + 2:
            raise InvalidFunction("Krok rekurze musí mít o dva argumenty více než základ.")
        return arity + 1, (node.base, node.step)
    if kind is Minimization:
        arity = _scalar_arity(node.function)
        if arity == 0:
            raise InvalidFunction("Tělo minimalizace musí přijímat alespoň jeden argument.")
        return arity - 1, (node.function,)
    if kind is Combination:
        return _common_arity(node.parts), node.parts
    raise InvalidFunction("Očekáván základní uzel PRF.")


def validate_function(function: Function) -> None:
    """Ověří celý graf uzlů a odhalí případné cykly."""
    # Množina active drží identity uzlů na aktuální cestě. Množina finished
    # drží uzly s ověřenými potomky, na které smí vést další odkaz.
    active: set[int] = set()
    finished: set[int] = set()
    pending = [(function, False)]
    while pending:
        node, leaving = pending.pop()
        identity = id(node)
        if leaving:
            active.remove(identity)
            finished.add(identity)
            continue
        if identity in active:
            raise InvalidFunction("AST obsahuje cyklus.")
        if identity in finished:
            continue
        try:
            expected_arity, children = _structure(node)
            if _natural(node.arity, "Arita") != expected_arity:
                raise InvalidFunction("Arita uzlu neodpovídá jeho struktuře.")
        except AttributeError as error:
            raise InvalidFunction("Uzel PRF nemá všechny povinné atributy.") from error
        active.add(identity)
        # Záznam o opuštění se ze zásobníku vyzvedne až po všech potomcích.
        pending.append((node, True))
        pending.extend((child, False) for child in reversed(children))
