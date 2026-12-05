"""Příkazové rozhraní interpretu sdílené vstupními body balíčku.

`main` čte text ze souborů nebo ze standardního vstupu. `parser` dodá AST,
argumenty a volitelný limit pro `evaluator`. `format_result` převádí výsledek
na text pro terminál i generátor odevzdání.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .ast import InvalidFunction
from .evaluator import EvaluationContext, Result, Status, TraceEvent, evaluate
from .parser import ParseError, parse_program


_DECIMAL_BASE = 10**9


def _format_integer(value: int) -> str:
    """Převede výsledek na desetinný zápis i nad limitem Pythonu."""
    try:
        return str(value)
    except ValueError:
        # Devítimístné bloky se vejdou pod limit desetinného převodu Pythonu.
        remaining = abs(value)
        blocks = []
        while remaining >= _DECIMAL_BASE:
            remaining, block = divmod(remaining, _DECIMAL_BASE)
            blocks.append(f"{block:09d}")
        sign = "-" if value < 0 else ""
        return sign + str(remaining) + "".join(reversed(blocks))


def _write_trace(event: TraceEvent) -> None:
    """Zapíše jednu událost na stderr a zachová zápis n-tice argumentů."""
    arguments = ", ".join(_format_integer(value) for value in event.arguments)
    if len(event.arguments) == 1:
        arguments += ","
    print(f"STEP {event.step}: depth={event.depth} {event.operation}({arguments})", file=sys.stderr)


def format_result(result: Result) -> str:
    """Převede výsledek na výstupní formát interpretu."""
    lines = [f"STATUS: {result.status.value}"]
    if result.status is Status.RESULT:
        value = result.value
        if isinstance(value, tuple):
            values = ", ".join(_format_integer(item) for item in value)
            lines.append(f"VALUES: [{values}]")
        else:
            assert value is not None
            lines.append(f"VALUE: {_format_integer(value)}")
    if result.status is Status.STEP_LIMIT_EXCEEDED:
        lines.append(f"STEP_LIMIT: {result.step_limit}")
    if result.expected_arity is not None:
        lines.append(f"EXPECTED_ARITY: {result.expected_arity}")
    if result.received_arity is not None:
        lines.append(f"RECEIVED_ARITY: {result.received_arity}")
    if result.error is not None:
        lines.append(f"ERROR: {result.error}")
    lines.append(f"STEPS: {result.steps}")
    lines.append(f"MAXIMUM_DEPTH: {result.maximum_depth}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Načte program, provede jeden omezený běh a vrátí návratový kód."""
    parser = argparse.ArgumentParser(description="Interpret parciálně rekurzivních funkcí nad AST")
    parser.add_argument("input", help="Vstupní soubor s EVALUATE. Znak - čte standardní vstup.")
    parser.add_argument(
        "--load", action="append", default=[], metavar="FILE",
        help="Načíst definice ze souboru. Lze opakovat v pořadí závislostí.",
    )
    parser.add_argument("--max-steps", type=int, help="Přepsat STEP_LIMIT ze vstupu")
    parser.add_argument("--trace", action="store_true", help="Vypsat každý krok na stderr")
    options = parser.parse_args(argv)
    if options.max_steps is not None and options.max_steps < 0:
        parser.error("--max-steps musí být nezáporné")

    try:
        environment = {}
        for path in options.load:
            # Každá další knihovna dostane jména z dosud načtených souborů.
            definitions = parse_program(Path(path).read_text(encoding="utf-8"), environment)
            if definitions.evaluation is not None or definitions.step_limit is not None:
                raise ParseError(f"Soubor --load {path} smí obsahovat pouze DEFINE.")
            environment = definitions.environment
        if options.input == "-":
            source = sys.stdin.read()
        else:
            source = Path(options.input).read_text(encoding="utf-8")
        program = parse_program(source, environment)
        request = program.evaluation
        if request is None:
            raise ParseError("Vstup neobsahuje EVALUATE.")
    except InvalidFunction as error:
        print(format_result(Result(Status.INVALID_FUNCTION, error=str(error))))
        return 2
    except (OSError, UnicodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    # Nula je výslovný rozpočet, proto rozlišujeme nulu a chybějící hodnotu.
    limit = options.max_steps if options.max_steps is not None else program.step_limit
    trace = _write_trace if options.trace else None
    context = EvaluationContext(trace=trace) if limit is None else EvaluationContext(limit, trace=trace)
    result = evaluate(program.environment[request.name], request.arguments, context)
    print(format_result(result))
    if result.status is Status.RESULT:
        return 0
    if result.status is Status.INVALID_FUNCTION:
        return 2
    return 1
