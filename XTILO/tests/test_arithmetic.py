"""Testy aritmetických uzlů z modulu `prf_interpreter.arithmetic`.

Porovnávají jejich strukturu s definicemi přeloženými z povinné knihovny
a pak přes `evaluate` ověřují hodnoty, počet kroků a krajní případy.
"""

import unittest
from pathlib import Path

from prf_interpreter import EvaluationContext, Result, Status, evaluate
from prf_interpreter.arithmetic import ADD, MUL, MULTIPLY, POWER, PRED, SUB
from prf_interpreter.parser import parse_program


class ArithmeticTests(unittest.TestCase):
    def test_python_nodes_match_text_library(self):
        path = Path(__file__).resolve().parents[1] / "functions" / "required.txt"
        functions = parse_program(path.read_text(encoding="utf-8")).environment
        for name, node in (
            ("ADD", ADD), ("PRED", PRED), ("SUB", SUB), ("MULTIPLY", MULTIPLY), ("POWER", POWER),
        ):
            with self.subTest(name=name):
                self.assertEqual(functions[name], node)

    def test_addition_values_and_step_formula(self):
        for x in (0, 4, 10**80):
            for y in range(5):
                with self.subTest(x=x, y=y):
                    result = evaluate(ADD, (x, y))
                    # Kořen a základ stojí dva kroky, každá iterace přidá čtyři.
                    expected_steps = 2 + 4 * y
                    expected_depth = 3 if y else 2
                    expected = Result(Status.RESULT, x + y, expected_steps, expected_depth)
                    self.assertEqual(result, expected)

    def test_addition_3000_iterations_at_exact_limit(self):
        result = evaluate(ADD, (1, 3000), EvaluationContext(12002))
        self.assertEqual(result, Result(Status.RESULT, 3001, 12002, 3, 12002))
        stopped = evaluate(ADD, (1, 3000), EvaluationContext(12001))
        self.assertEqual(stopped, Result(
            Status.STEP_LIMIT_EXCEEDED, steps=12001, maximum_depth=3, step_limit=12001,
        ))

    def test_predecessor_stops_at_zero(self):
        self.assertEqual(evaluate(PRED, (0,)), Result(Status.RESULT, 0, 2, 2))
        self.assertEqual(evaluate(PRED, (4,)), Result(Status.RESULT, 3, 10, 2))

    def test_subtraction_truncates_negative_difference(self):
        self.assertEqual(evaluate(SUB, (2, 5)), Result(Status.RESULT, 0, 33, 4))
        self.assertEqual(evaluate(SUB, (5, 2)), Result(Status.RESULT, 3, 30, 4))
        self.assertEqual(evaluate(SUB, (3, 0)), Result(Status.RESULT, 3, 2, 2))

    def test_multiplication_and_alias(self):
        self.assertIs(MUL, MULTIPLY)
        self.assertEqual(evaluate(MUL, (3, 4)), Result(Status.RESULT, 12, 98, 5))
        self.assertEqual(evaluate(MUL, (0, 4)), Result(Status.RESULT, 0, 26, 4))
        self.assertEqual(evaluate(MUL, (4, 0)), Result(Status.RESULT, 0, 2, 2))

    def test_power_and_zero_to_zero(self):
        self.assertEqual(evaluate(POWER, (0, 0)), Result(Status.RESULT, 1, 4, 3))
        self.assertEqual(evaluate(POWER, (2, 3)), Result(Status.RESULT, 8, 86, 7))
        self.assertEqual(evaluate(POWER, (0, 2)).value, 0)
