"""Základní aritmetické funkce složené z uzlů PRF."""

from .ast import Composition, Projection, Recursion, Successor, Zero

ADD = Recursion(
    Projection(1, 1),
    Composition(Successor(), (Projection(3, 3),)),
)

PRED = Recursion(Zero(0), Projection(2, 1))

SUB = Recursion(
    Projection(1, 1),
    Composition(PRED, (Projection(3, 3),)),
)

MULTIPLY = Recursion(
    Zero(1),
    Composition(ADD, (Projection(3, 1), Projection(3, 3))),
)
MUL = MULTIPLY

POWER = Recursion(
    Composition(Successor(), (Zero(1),)),
    Composition(MULTIPLY, (Projection(3, 3), Projection(3, 1))),
)
