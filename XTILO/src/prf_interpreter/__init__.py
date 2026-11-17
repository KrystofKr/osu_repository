"""Strukturální interpret parciálně rekurzivních funkcí."""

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

__all__ = [
    "Combination",
    "Composition",
    "Function",
    "InvalidFunction",
    "Minimization",
    "Projection",
    "Recursion",
    "Successor",
    "Zero",
    "validate_function",
]
