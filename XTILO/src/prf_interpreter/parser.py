"""Převod zdrojového textu PRF na objekty Pythonu.

Lexer dodá tokeny s pozicí ve vstupu. Parser z nich sestaví uzly z `ast`
a uloží je pod jmény do `Program.environment`. `cli` použije tuto tabulku
spolu s argumenty z `EvaluationRequest` a volitelným limitem.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TypeVar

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
)


class ParseError(InvalidFunction):
    """Chyba textového zápisu s pozicí ve vstupu."""


@dataclass(frozen=True, slots=True)
class EvaluationRequest:
    """Jméno uložené funkce a konkrétní vstupy z příkazu EVALUATE."""

    name: str
    arguments: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class Program:
    """Výsledek parsování definic, požadavku na výpočet a rozpočtu."""

    environment: dict[str, Function]
    evaluation: EvaluationRequest | None = None
    step_limit: int | None = None


@dataclass(frozen=True, slots=True)
class _Token:
    kind: str
    text: str
    line: int
    column: int


_TOKEN_PATTERN = re.compile(
    r"(?P<skip>\s+|#[^\n]*)"
    r"|(?P<identifier>[A-Za-z_][A-Za-z_0-9]*)"
    r"|(?P<integer>[0-9]+)"
    r"|(?P<punctuation>[(),=+-])"
)
_RESERVED = frozenset({
    "DEFINE", "EVALUATE", "STEP_LIMIT", "ZERO", "SUCCESSOR", "PROJECTION",
    "COMPOSITION", "RECURSION", "MINIMIZATION", "COMBINE", "COMBINATION", "REFERENCE",
})
_MAX_DEPTH = 128
_Item = TypeVar("_Item")


def _positioned_error(message: str, line: int, column: int) -> ParseError:
    return ParseError(f"Řádek {line}, sloupec {column}: {message}")


def _tokenize(text: str) -> list[_Token]:
    """Čte tokeny zleva doprava a zaznamenává jejich pozice pro diagnostiku."""
    tokens = []
    offset = line_start = 0
    line = 1
    while offset < len(text):
        column = offset - line_start + 1
        match = _TOKEN_PATTERN.match(text, offset)
        if match is None:
            raise _positioned_error("Nepovolený znak.", line, column)
        value = match.group()
        kind = match.lastgroup
        if kind == "skip":
            # Mezery a komentáře přeskočíme, ale nové řádky mění pozici chyby.
            newline_count = value.count("\n")
            if newline_count:
                line += newline_count
                line_start = offset + value.rfind("\n") + 1
        else:
            assert kind is not None
            tokens.append(_Token(kind, value, line, column))
        offset = match.end()
    tokens.append(_Token("end", "<EOF>", line, offset - line_start + 1))
    return tokens


class _Parser:
    """Čte tokeny od aktuální pozice a sestavuje jednu tabulku definic."""

    def __init__(self, text: str, environment: Mapping[str, Function] | None) -> None:
        self.tokens = _tokenize(text)
        self.index = 0
        # Kopie izoluje rozpracované definice a zachovává identitu známých uzlů.
        self.environment = dict(environment) if environment is not None else {}

    @property
    def current(self) -> _Token:
        return self.tokens[self.index]

    def _error(self, message: str, token: _Token | None = None) -> ParseError:
        if token is None:
            token = self.current
        return _positioned_error(message, token.line, token.column)

    def _take(self) -> _Token:
        token = self.current
        if token.kind == "end":
            raise self._error("Neočekávaný konec vstupu.")
        self.index += 1
        return token

    def _accept(self, text: str) -> bool:
        if self.current.text == text:
            self.index += 1
            return True
        return False

    def _expect(self, text: str) -> None:
        if not self._accept(text):
            raise self._error(f"Očekáváno '{text}', nalezeno '{self.current.text}'.")

    def _integer(self, *, signed: bool = False) -> int:
        sign = 1
        if signed:
            if self._accept("-"):
                sign = -1
            else:
                self._accept("+")
        if self.current.kind != "integer":
            raise self._error("Očekáváno celé číslo.")
        digits = self._take().text
        try:
            return sign * int(digits)
        except ValueError as error:
            raise self._error("Číselný literál překračuje limit převodu Pythonu.") from error

    def _name(self) -> str:
        token = self.current
        if token.kind != "identifier" or token.text in _RESERVED:
            raise self._error("Očekáván název uživatelské funkce.")
        return self._take().text

    def _resolve(self, name: str) -> Function:
        try:
            return self.environment[name]
        except KeyError:
            raise self._error(f"Neznámá funkce '{name}'. Definujte ji před použitím.") from None

    def _separated(self, read_item: Callable[[], _Item]) -> tuple[_Item, ...]:
        items = [read_item()]
        while self._accept(","):
            items.append(read_item())
        return tuple(items)

    def _expression(self, depth: int = 0) -> Function:
        # Vnořené konstruktory sestavujeme rekurzivně, proto omezujeme hloubku zápisu.
        if depth >= _MAX_DEPTH:
            raise self._error(f"Překročena maximální hloubka zápisu {_MAX_DEPTH} konstrukcí.")
        token = self._take()
        name = token.text
        if token.kind != "identifier":
            raise self._error(f"Očekávána konstrukce PRF, nalezeno '{name}'.")
        if name not in _RESERVED:
            return self._resolve(name)
        if name == "SUCCESSOR":
            return Successor()
        self._expect("(")
        try:
            return self._constructor(name, depth + 1)
        except ParseError:
            raise
        except InvalidFunction as error:
            # Konstruktor se volá po přečtení uzavírací závorky.
            raise self._error(str(error), self.tokens[self.index - 1]) from error

    def _constructor(self, name: str, child_depth: int) -> Function:
        if name == "ZERO":
            arity = self._integer()
            self._expect(")")
            return Zero(arity)
        if name == "PROJECTION":
            arity = self._integer()
            self._expect(",")
            index = self._integer()
            self._expect(")")
            return Projection(arity, index)
        if name == "REFERENCE":
            function = self._resolve(self._name())
            self._expect(")")
            return function
        if name == "RECURSION":
            base = self._expression(child_depth)
            self._expect(",")
            step = self._expression(child_depth)
            self._expect(")")
            return Recursion(base, step)
        if name == "MINIMIZATION":
            function = self._expression(child_depth)
            self._expect(")")
            return Minimization(function)
        if name == "COMPOSITION":
            outer = self._expression(child_depth)
            if not self._accept(","):
                raise self._error("COMPOSITION vyžaduje alespoň jednu vnitřní funkci.")
            inner = self._separated(lambda: self._expression(child_depth))
            self._expect(")")
            # Konstruktor AST ověří společnou aritu i počet vnitřních funkcí.
            return Composition(outer, inner)
        if name in ("COMBINE", "COMBINATION"):
            parts = self._separated(lambda: self._expression(child_depth))
            self._expect(")")
            return Combination(parts)
        raise self._error(f"'{name}' není konstrukce funkce.")

    def expression(self) -> Function:
        function = self._expression()
        if self.current.kind != "end":
            raise self._error("Za funkcí následují další tokeny.")
        return function

    def program(self) -> Program:
        evaluation = None
        step_limit = None
        while self.current.kind != "end":
            command = self._take().text
            if command == "DEFINE":
                name = self._name()
                if name in self.environment:
                    raise self._error(f"Funkce '{name}' je již definována.")
                self._expect("=")
                self.environment[name] = self._expression()
            elif command == "EVALUATE":
                if evaluation is not None:
                    raise self._error("Vstup smí obsahovat pouze jeden příkaz EVALUATE.")
                name = self._name()
                self._resolve(name)
                self._expect("(")
                arguments = ()
                if self.current.text != ")":
                    # Znaménko je součást syntaxe vstupu. Obor ověří evaluate.
                    arguments = self._separated(lambda: self._integer(signed=True))
                self._expect(")")
                evaluation = EvaluationRequest(name, arguments)
            elif command == "STEP_LIMIT":
                if step_limit is not None:
                    raise self._error("Duplicitní STEP_LIMIT.")
                step_limit = self._integer()
            else:
                raise self._error(f"Neznámý příkaz '{command}'.")
        return Program(self.environment, evaluation, step_limit)


def parse_expression(text: str, environment: Mapping[str, Function] | None = None) -> Function:
    """Načte jediný funkční výraz včetně odkazů na známé definice."""
    return _Parser(text, environment).expression()


def parse_program(text: str, environment: Mapping[str, Function] | None = None) -> Program:
    """Načte definice, volitelné vyhodnocení a limit do vlastní tabulky."""
    return _Parser(text, environment).program()
