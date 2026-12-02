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
