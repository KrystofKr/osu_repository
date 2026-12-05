"""Veřejné Python API interpretu parciálně rekurzivních funkcí.

Zpřístupňuje konstruktory a validaci z modulu `ast` spolu s funkcí
`evaluate` a typy vstupu a výstupu z modulu `evaluator`. Textové programy
načítá samostatný modul `parser`.
"""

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
from .evaluator import EvaluationContext, Result, Status, evaluate

__all__ = [
    "Combination",
    "Composition",
    "EvaluationContext",
    "Function",
    "InvalidFunction",
    "Minimization",
    "Projection",
    "Recursion",
    "Result",
    "Status",
    "Successor",
    "Zero",
    "evaluate",
    "validate_function",
]
