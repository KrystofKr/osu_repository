"""Textová knihovna odvozených funkcí a její konvence."""

import unittest
from pathlib import Path

from prf_interpreter import Composition, Recursion, Result, Status, evaluate
from prf_interpreter import arithmetic
from prf_interpreter.parser import parse_program


class RequiredLibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "functions" / "required.txt"
        cls.program = parse_program(path.read_text(encoding="utf-8"))
        cls.functions = cls.program.environment

    def test_library_defines_all_functions_with_expected_arities(self):
        self.assertIsNone(self.program.evaluation)
        self.assertIsNone(self.program.step_limit)
        expected = {
            "PRED": 1, "ONE_1": 1,
            "ADD": 2, "SUB": 2, "MULTIPLY": 2, "MUL": 2, "POWER": 2,
            "ONE_2": 2, "TWO_2": 2, "DIST": 2, "EQUIVALENCE": 2, "EQ": 2, "EQ0": 2,
            "Q_INTERNAL": 2, "QUOTIENT": 2, "MODULO": 2,
            "SIGMA": 3, "SUM3": 3, "PI": 3, "PRODUCT3": 3,
        }
        self.assertEqual({name: function.arity for name, function in self.functions.items()}, expected)

    def test_basic_arithmetic_definitions_match_python_nodes(self):
        for name in ("ADD", "PRED", "SUB", "MULTIPLY", "POWER"):
            with self.subTest(name=name):
                self.assertEqual(self.functions[name], getattr(arithmetic, name))

    def test_aliases_share_their_ast(self):
        for alias, name in (
            ("MUL", "MULTIPLY"), ("EQ", "EQUIVALENCE"), ("EQ0", "DIST"),
            ("SUM3", "SIGMA"), ("PRODUCT3", "PI"),
        ):
            with self.subTest(alias=alias):
                self.assertIs(self.functions[alias], self.functions[name])

    def test_constants_advance_from_zero_with_the_same_arity(self):
        for name, arguments, value, steps, depth in (
            ("ONE_1", (0,), 1, 3, 2),
            ("ONE_2", (7, 0), 1, 3, 2),
            ("TWO_2", (0, 7), 2, 5, 3),
        ):
            with self.subTest(name=name):
                self.assertEqual(
                    evaluate(self.functions[name], arguments), Result(Status.RESULT, value, steps, depth),
                )

    def test_equivalence_and_distance_use_distinct_zero_conventions(self):
        for arguments, eq, distance in (
            ((0, 0), 1, 0), ((4, 4), 1, 0), ((4, 7), 0, 3), ((7, 4), 0, 3),
        ):
            with self.subTest(arguments=arguments):
                self.assertEqual(evaluate(self.functions["EQ"], arguments).value, eq)
                self.assertEqual(evaluate(self.functions["EQ0"], arguments).value, distance)

    def test_quotient_and_remainder_match_divmod_with_defined_zero_divisor(self):
        for dividend in range(8):
            for divisor in range(5):
                arguments = (dividend, divisor)
                with self.subTest(arguments=arguments):
                    expected = divmod(dividend, divisor) if divisor else (0, dividend)
                    quotient = evaluate(self.functions["QUOTIENT"], arguments)
                    remainder = evaluate(self.functions["MODULO"], arguments)
                    self.assertEqual((quotient.value, remainder.value), expected)

    def test_quotient_uses_recursion_and_retains_reference_step_count(self):
        quotient = self.functions["QUOTIENT"]
        self.assertIsInstance(quotient, Composition)
        self.assertIsInstance(quotient.outer, Recursion)
        self.assertEqual(evaluate(quotient, (7, 3)), Result(Status.RESULT, 2, 1342, 11))
        remainder = self.functions["MODULO"]
        self.assertEqual(evaluate(remainder, (7, 3)), Result(Status.RESULT, 1, 1476, 13))

    def test_sigma_and_pi_combine_three_inputs(self):
        for name, arguments, value, steps, depth in (
            ("SIGMA", (2, 3, 4), 9, 37, 5), ("PI", (2, 3, 4), 24, 219, 7),
            ("PI", (4, 0, 2), 0, 21, 5),
        ):
            with self.subTest(name=name, arguments=arguments):
                self.assertEqual(
                    evaluate(self.functions[name], arguments), Result(Status.RESULT, value, steps, depth),
                )
