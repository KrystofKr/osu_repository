"""Vyhodnocování AST funkcí PRF se společným limitem kroků.

Uzly pocházejí z modulu `ast`. `evaluate` ověří jejich strukturu a
argumenty a spustí smyčku nad zásobníky úloh a mezivýsledků. `cli` převádí
vrácený `Result` a volitelné události `TraceEvent` na textové výstupy.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import Enum

from .ast import (
    Combination,
    Composition,
    Function,
    InvalidFunction,
    Minimization,
    Projection,
    Recursion,
    Successor,
    Zero,
    validate_function,
)


class Status(str, Enum):
    """Stav, se kterým skončil jeden běh evaluace."""

    RESULT = "RESULT"
    STEP_LIMIT_EXCEEDED = "STEP_LIMIT_EXCEEDED"
    INVALID_FUNCTION = "INVALID_FUNCTION"
    INVALID_ARGUMENTS = "INVALID_ARGUMENTS"


@dataclass(frozen=True, slots=True)
class TraceEvent:
    """Jeden započtený krok s argumenty a hloubkou pro trasování."""

    step: int
    depth: int
    operation: str
    arguments: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class Result:
    """Hodnota nebo diagnostika spolu s konečnými statistikami běhu."""

    status: Status
    value: int | tuple[int, ...] | None = None
    steps: int = 0
    maximum_depth: int = 0
    step_limit: int = 100_000
    error: str | None = None
    expected_arity: int | None = None
    received_arity: int | None = None


class _StepLimitExceeded(Exception):
    pass


@dataclass(slots=True)
class EvaluationContext:
    """Rozpočet a statistiky sdílené podvýpočty jednoho běhu."""

    step_limit: int = 100_000
    trace: Callable[[TraceEvent], None] | None = None
    number_of_steps: int = field(default=0, init=False)
    maximum_depth: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        self._check_limit()

    def _check_limit(self) -> None:
        if type(self.step_limit) is not int or self.step_limit < 0:
            raise ValueError("Limit kroků musí být nezáporné celé číslo.")

    def _reset(self) -> None:
        self.number_of_steps = 0
        self.maximum_depth = 0
        self._check_limit()

    def _tick(self, depth: int, operation: str, arguments: tuple[int, ...]) -> None:
        # Kontrola před operací umožňuje dokončit výpočet přesně na hranici.
        if self.number_of_steps >= self.step_limit:
            raise _StepLimitExceeded
        self.number_of_steps += 1
        self.maximum_depth = max(self.maximum_depth, depth)
        if self.trace is not None:
            self.trace(TraceEvent(self.number_of_steps, depth, operation, arguments))


@dataclass(frozen=True, slots=True)
class _Call:
    """Úloha vyhodnotit konkrétní uzel na zadaných argumentech."""

    function: Function
    arguments: tuple[int, ...]
    depth: int


@dataclass(frozen=True, slots=True)
class _Collect:
    """Navázání na hotové podvýpočty kompozice nebo kombinace."""

    count: int
    child_depth: int
    outer: Function | None = None


@dataclass(frozen=True, slots=True)
class _RecursionStep:
    """Úloha sestavit vstup další iterace z posledního mezivýsledku."""

    function: Function
    parameters: tuple[int, ...]
    index: int
    iterations: int
    depth: int


@dataclass(frozen=True, slots=True)
class _Minimize:
    """Stav minimalizace před zkouškou kandidáta nebo po výpočtu těla."""

    function: Function
    parameters: tuple[int, ...]
    depth: int
    candidate: int = 0
    awaiting_result: bool = False


def _run(
    function: Function,
    arguments: tuple[int, ...],
    context: EvaluationContext,
) -> int | tuple[int, ...]:
    # Úlohy se vybírají od konce. Skalární podvýpočty přidávají hodnoty
    # na konec values, kde je vyzvednou příslušné navazující úlohy.
    tasks: list[_Call | _Collect | _RecursionStep | _Minimize] = [_Call(function, arguments, 1)]
    values: list[int] = []
    while tasks:
        task = tasks.pop()
        if isinstance(task, _Collect):
            # Složky přidaly posledních count hodnot v pořadí výpočtu.
            # Sběr jen přesouvá hotové hodnoty a neúčtuje krok.
            collected = tuple(values[-task.count:])
            if task.outer is None:
                # Samostatná Combination je po rozvinutí vnitřních kombinací vždy kořen.
                return collected
            del values[-task.count:]
            tasks.append(_Call(task.outer, collected, task.child_depth))
            continue

        if isinstance(task, _RecursionStep):
            # Krok h dostává pevné parametry x, index j a hodnotu f(x, j).
            previous = values.pop()
            step_arguments = (*task.parameters, task.index, previous)
            context._tick(task.depth, "RECURSION_STEP", step_arguments)
            next_index = task.index + 1
            # Další iterace počká na výsledek aktuálního kroku.
            if next_index < task.iterations:
                tasks.append(_RecursionStep(
                    task.function, task.parameters, next_index, task.iterations, task.depth,
                ))
            tasks.append(_Call(task.function, step_arguments, task.depth + 1))
            continue

        if isinstance(task, _Minimize):
            candidate = task.candidate
            if task.awaiting_result:
                # Nula z těla potvrzuje kandidáta, kterého vrátí minimalizace.
                if values.pop() == 0:
                    values.append(candidate)
                    continue
                candidate += 1

            body_arguments = (*task.parameters, candidate)
            context._tick(task.depth, "MIN_CANDIDATE", body_arguments)
            # Pokračování se vyzvedne až po dokončení těla pro tento kandidát.
            tasks.append(_Minimize(
                task.function, task.parameters, task.depth, candidate, awaiting_result=True,
            ))
            tasks.append(_Call(task.function, body_arguments, task.depth + 1))
            continue

        node, args, depth = task.function, task.arguments, task.depth
        context._tick(depth, type(node).__name__.upper(), args)
        if isinstance(node, Zero):
            values.append(0)
        elif isinstance(node, Successor):
            values.append(args[0] + 1)
        elif isinstance(node, Projection):
            # Matematický index začíná jedničkou, index v Pythonu nulou.
            values.append(args[node.index - 1])
        elif isinstance(node, Recursion):
            parameters, iterations = args[:-1], args[-1]
            if iterations:
                tasks.append(_RecursionStep(node.step, parameters, 0, iterations, depth))
            # Základ vytvoří první mezivýsledek i v případě nulového počtu iterací.
            tasks.append(_Call(node.base, parameters, depth + 1))
        elif isinstance(node, Minimization):
            tasks.append(_Minimize(node.function, args, depth))
        else:
            child_depth = depth + 1
            if isinstance(node, Composition):
                children = node.inner
                # Sběr vložíme první, aby ho zásobník vydal po vnitřních funkcích.
                tasks.append(_Collect(len(children), child_depth, node.outer))
            else:
                assert isinstance(node, Combination)
                children = node.parts
                tasks.append(_Collect(len(children), child_depth))
            # Opačné pořadí při uložení zajistí zpracování zleva doprava.
            tasks.extend(_Call(child, args, child_depth) for child in reversed(children))
    return values.pop()


def _result(
    context: EvaluationContext,
    status: Status,
    *,
    value: int | tuple[int, ...] | None = None,
    error: str | None = None,
    expected_arity: int | None = None,
    received_arity: int | None = None,
) -> Result:
    """Pořídí snímek statistik před případným dalším použitím kontextu."""
    return Result(
        status=status,
        value=value,
        steps=context.number_of_steps,
        maximum_depth=context.maximum_depth,
        step_limit=context.step_limit,
        error=error,
        expected_arity=expected_arity,
        received_arity=received_arity,
    )


def evaluate(
    function: Function,
    arguments: Iterable[int],
    context: EvaluationContext | None = None,
) -> Result:
    """Ověří vstupy a vyhodnotí funkci v rámci jednoho rozpočtu kroků."""
    if context is None:
        context = EvaluationContext()
    # I při opětovném použití kontextu začíná měření nového výpočtu od nuly.
    context._reset()
    try:
        validate_function(function)
    except InvalidFunction as error:
        return _result(context, Status.INVALID_FUNCTION, error=str(error))

    try:
        args = tuple(arguments)
    except TypeError:
        return _result(context, Status.INVALID_ARGUMENTS, error="Očekávána posloupnost argumentů.")
    if len(args) != function.arity:
        return _result(
            context,
            Status.INVALID_ARGUMENTS,
            error="Nesprávný počet argumentů.",
            expected_arity=function.arity,
            received_arity=len(args),
        )
    if any(type(value) is not int or value < 0 for value in args):
        return _result(
            context,
            Status.INVALID_ARGUMENTS,
            error="Argumenty musí být přirozená čísla včetně nuly.",
        )

    try:
        value = _run(function, args, context)
    except _StepLimitExceeded:
        return _result(context, Status.STEP_LIMIT_EXCEEDED)
    return _result(context, Status.RESULT, value=value)
