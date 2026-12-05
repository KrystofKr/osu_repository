"""Testy konkrétního předpisu P26127 z `functions/individual.txt`.

Načítají knihovnu a osobní funkci ve stejném pořadí jako CLI. Evaluaci
porovnávají s matematickým vzorcem a s výsledkem na přesném limitu.
"""

import unittest
from pathlib import Path

from prf_interpreter import (
    Composition, EvaluationContext, Minimization, Recursion, Result, Status, evaluate,
)
from prf_interpreter.parser import parse_program


class PersonalFunctionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = Path(__file__).resolve().parents[1] / "functions"
        required = (directory / "required.txt").read_text(encoding="utf-8")
        cls.library = parse_program(required).environment
        cls.source = (directory / "individual.txt").read_text(encoding="utf-8")
        cls.program = parse_program(cls.source, cls.library)
        cls.functions = cls.program.environment

    def test_definitions_use_personal_parameters_and_structural_operators(self):
        self.assertEqual(self.source.splitlines()[:2], [
            "# Student ID: P26127", "# Parameters: a=1, b=2, c=7",
        ])
        self.assertIsNone(self.program.evaluation)
        self.assertIsNone(self.program.step_limit)
        definition_names = self.functions.keys() - self.library.keys()
        self.assertEqual({name: self.functions[name].arity for name in definition_names}, {
            "R": 2, "G": 3, "M": 2, "H": 2, "F": 2,
        })
        self.assertIsInstance(self.functions["R"], Recursion)
        self.assertIsInstance(self.functions["M"], Minimization)
        self.assertIs(self.functions["M"].function, self.functions["G"])
        self.assertIsInstance(self.functions["F"], Composition)
        self.assertIs(self.functions["F"].outer, self.library["MULTIPLY"])

    def test_recursion_and_auxiliary_function_on_boundary_inputs(self):
        for x, y in ((0, 0), (0, 3), (3, 0), (3, 1), (3, 3), (3, 4)):
            with self.subTest(x=x, y=y):
                self.assertEqual(evaluate(self.functions["R"], (x, y)).value, max(x - y, 0))
                self.assertEqual(evaluate(self.functions["H"], (x, y)).value, x + y)

    def test_body_uses_equivalence_of_odd_number_and_first_input(self):
        for arguments, expected in (
            ((1, 0, 0), 1), ((1, 4, 1), 0), ((3, 0, 0), 0),
            ((3, 4, 1), 1), ((5, 0, 2), 1), ((4, 0, 2), 0),
        ):
            with self.subTest(arguments=arguments):
                self.assertEqual(evaluate(self.functions["G"], arguments).value, expected)

    def test_minimization_returns_first_inequality(self):
        for arguments, value, candidates in (
            ((0, 1), 0, [0]), ((1, 0), 1, [0, 1]), ((1, 3), 1, [0, 1]), ((3, 2), 0, [0]),
        ):
            with self.subTest(arguments=arguments):
                events = []
                context = EvaluationContext(trace=events.append)
                result = evaluate(self.functions["M"], arguments, context)
                self.assertEqual((result.status, result.value), (Status.RESULT, value))
                attempted = [event.arguments for event in events if event.operation == "MIN_CANDIDATE"]
                self.assertEqual(attempted, [(*arguments, candidate) for candidate in candidates])

    def test_function_matches_closed_formula_on_small_inputs(self):
        # Uzavřený vzorec slouží jako nezávislý výpočet očekávané hodnoty.
        for x in range(6):
            for y in range(6):
                with self.subTest(x=x, y=y):
                    expected = (2 * max(x - y, 0) + int(x == 1)) * (x + y)
                    result = evaluate(self.functions["F"], (x, y))
                    self.assertEqual((result.status, result.value), (Status.RESULT, expected))

    def test_personal_result_at_exact_step_limit(self):
        function = self.functions["F"]
        self.assertEqual(evaluate(function, (3, 1)), Result(Status.RESULT, 16, 270, 11))
        self.assertEqual(
            evaluate(function, (3, 1), EvaluationContext(270)), Result(Status.RESULT, 16, 270, 11, 270),
        )
        self.assertEqual(
            evaluate(function, (3, 1), EvaluationContext(269)),
            Result(Status.STEP_LIMIT_EXCEEDED, steps=269, maximum_depth=11, step_limit=269),
        )
        self.assertEqual(evaluate(function, (1, 2)), Result(Status.RESULT, 3, 236, 11))
