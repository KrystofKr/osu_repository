"""Předpisy základní aritmetiky sestavené přímo z uzlů modulu `ast`.

Objekty umí spustit stejný `evaluator` jako funkce načtené z textových
definic. `test_arithmetic.py` porovnává tuto podobu s `functions/required.txt`.
"""

from .ast import Composition, Projection, Recursion, Successor, Zero

# Základ vrátí x, krok (x, j, v) zvětší předchozí hodnotu v o jednu.
ADD = Recursion(
    Projection(1, 1),
    Composition(Successor(), (Projection(3, 3),)),
)

# Bez pevných parametrů má krok tvar (j, v). Index j je předchůdcem j + 1.
PRED = Recursion(Zero(0), Projection(2, 1))

# Opakovaný PRED odečítá po jedné a při dosažení nuly na ní zůstane.
SUB = Recursion(
    Projection(1, 1),
    Composition(PRED, (Projection(3, 3),)),
)

# Každá iterace přičte stejný první argument x k průběžnému součtu.
MULTIPLY = Recursion(
    Zero(1),
    Composition(ADD, (Projection(3, 1), Projection(3, 3))),
)
MUL = MULTIPLY

# Prázdný součin je jednička. Každý krok vynásobí průběžný součin základem.
POWER = Recursion(
    Composition(Successor(), (Zero(1),)),
    Composition(MULTIPLY, (Projection(3, 3), Projection(3, 1))),
)
