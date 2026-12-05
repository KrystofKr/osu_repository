"""Testy variant generovaných modulem `individual`.

Výstup načítají přes `parser` nad povinnou textovou knihovnou. `evaluate`
pak ověřuje vybrané hodnoty, náklady a případy mimo definiční obor.
"""

import unittest
from pathlib import Path

from prf_interpreter import EvaluationContext, Minimization, Recursion, Result, Status, evaluate
from prf_interpreter.individual import composition, constant, make_individual, projection
from prf_interpreter.parser import parse_expression, parse_program


class IndividualVariantsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "functions" / "required.txt"
        cls.library = parse_program(path.read_text(encoding="utf-8")).environment

    def functions(self, variant):
        """Načte čerstvý individuální předpis do prostředí povinných funkcí."""
        return parse_program(variant.source, self.library).environment

    def test_building_helpers_emit_structural_expressions(self):
        node = parse_expression(composition("ADD", projection(2, 1), constant(2, 3)), self.library)
        self.assertEqual(node.arity, 2)
        self.assertEqual(evaluate(node, (2, 7)).value, 5)
        self.assertEqual(constant(0, 0), "ZERO(0)")

    def test_student_id_and_option_validation(self):
        for invalid in ("", "P12", "1234", "P2-6127", "P26127\n", "Ž127", "A12٢"):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(ValueError, "Studentské číslo"):
                    make_individual(invalid)
        with self.assertRaisesRegex(ValueError, "EQ0"):
            make_individual("P26127", equality="eq")
        with self.assertRaisesRegex(ValueError, "r89"):
            make_individual("P26127", r89="jiná")
        for student_id in ("P26084", "P26094"):
            with self.subTest(student_id=student_id):
                with self.assertRaisesRegex(ValueError, "--r89"):
                    make_individual(student_id)
        item = make_individual("abc1234", r89="formula")
        self.assertEqual((item.student_id, item.parameters), ("abc1234", (2, 3, 4)))
        self.assertEqual(item.source, make_individual("abc1234", r89="recurrence").source)

    def test_all_topologies_of_final_function(self):
        # Pro b=0 a c=7 na (1,2) platí R=3, M=1 a H=2.
        expected = (6, 14, 5, 8, 7, 2, 6, 12, 5, 7)
        for a, value in enumerate(expected):
            with self.subTest(a=a):
                functions = self.functions(make_individual(f"P26{a}07"))
                result = evaluate(functions["F"], (1, 2))
                self.assertEqual((result.status, result.value), (Status.RESULT, value))

    def test_each_b_builds_the_recurrence_and_auxiliary_function(self):
        expected = (
            (5, 4), (6, 3), (1, 5), (8, 6), (8, 4),
            (7, 4), (9, 1), (9, 0), (10, 7), (8, 12),
        )
        for b, values in enumerate(expected):
            with self.subTest(b=b):
                variant = make_individual(f"P260{b}7", r89="formula" if b in (8, 9) else None)
                functions = self.functions(variant)
                self.assertIsInstance(functions["R"], Recursion)
                actual = tuple(evaluate(functions[name], (3, 2)).value for name in ("R", "H"))
                self.assertEqual(actual, values)

    def test_each_c_builds_the_search_body_under_both_conventions(self):
        samples = (
            ((5, 2, 2), (5, 1, 1, 1, 1, 1, 1, 0, 3, 6)),
            ((11, 5, 4), (12, 3, 1, 5, 9, 2, 13, 2, 0, 39)),
        )
        for c in range(10):
            for equality in ("EQ", "EQ0"):
                functions = self.functions(make_individual(f"P2600{c}", equality=equality))
                self.assertIsInstance(functions["M"], Minimization)
                self.assertIs(functions["M"].function, functions["G"])
                for arguments, distances in samples:
                    with self.subTest(c=c, equality=equality, arguments=arguments):
                        expected = distances[c] if equality == "EQ0" else int(distances[c] == 0)
                        self.assertEqual(evaluate(functions["G"], arguments).value, expected)

    def test_eq0_domains_and_default_example_inputs(self):
        cases = (
            ((4, 1), 5, None),       # z = x+y má řešení pro všechny vstupy
            ((4, 1), 2, (3, 1)),     # dělitelnost 2
            ((6, 1), 2, (4, 1)),     # dělitelnost 3
            ((4, 1), 2, (2, 1)),     # x je čtverec
            ((4, 1), 4, (3, 2)),     # y dělí x
            ((4, 1), 3, (1, 2)),     # x >= y
            ((6, 2), 2, (3, 1)),     # y+1 dělí x
            ((3, 1), 1, (2, 1)),     # x je kladné a liché
            ((3, 1), 2, (2, 1)),     # x+y je čtverec
            ((4, 1), 2, (2, 1)),     # x*y je čtverec
        )
        for c, (arguments, value, outside_domain) in enumerate(cases):
            with self.subTest(c=c):
                variant = make_individual(f"P2600{c}", equality="EQ0")
                self.assertEqual(variant.example_arguments, arguments)
                functions = self.functions(variant)
                result = evaluate(functions["M"], arguments)
                self.assertEqual((result.status, result.value), (Status.RESULT, value))
                self.assertEqual(evaluate(functions["F"], arguments).status, Status.RESULT)
                if outside_domain is not None:
                    limited = evaluate(functions["F"], outside_domain, EvaluationContext(3000))
                    self.assertEqual(
                        (limited.status, limited.value), (Status.STEP_LIMIT_EXCEEDED, None),
                    )

    def test_eq_c4_exception_and_zero_divisor_under_eq0(self):
        # a=8 násobí R*M. Pro (0,0) je R nula, ale M se stále vyhodnocuje.
        eq = make_individual("P26824")
        eq0 = make_individual("P26824", equality="EQ0")
        self.assertIn("kromě x=y=0", eq.domain)
        self.assertIn("y=0 právě když x=0", eq0.domain)
        functions = self.functions(eq)
        limit = EvaluationContext(2000)
        self.assertEqual(evaluate(functions["F"], (0, 0), limit).status, Status.STEP_LIMIT_EXCEEDED)
        self.assertEqual(evaluate(functions["M"], (0, 2)).value, 1)
        self.assertEqual(evaluate(functions["M"], (2, 0)).value, 0)
        alternative = self.functions(eq0)
        self.assertEqual(evaluate(alternative["F"], (0, 0)).value, 0)
        self.assertEqual(evaluate(alternative["M"], (2, 0), limit).status, Status.STEP_LIMIT_EXCEEDED)

    def test_conflicting_b_rows_have_both_explicit_interpretations(self):
        for b, formula_r, formula_f, recurrence_f in ((8, 8, 12, 4), (9, 6, 14, 8)):
            with self.subTest(b=b):
                formula = make_individual(f"P260{b}4", r89="formula")
                recurrence = make_individual(f"P260{b}4", r89="recurrence")
                self.assertTrue(any("formula" in note for note in formula.notes))
                self.assertTrue(any("recurrence" in note for note in recurrence.notes))
                formula_functions = self.functions(formula)
                recurrence_functions = self.functions(recurrence)
                self.assertEqual(evaluate(formula_functions["R"], (3, 1)).value, formula_r)
                self.assertEqual(evaluate(recurrence_functions["R"], (3, 1)).value, 0)
                self.assertEqual(evaluate(recurrence_functions["R"], (3, 3)).value, 3)
                self.assertEqual(evaluate(formula_functions["F"], (3, 1)).value, formula_f)
                self.assertEqual(evaluate(recurrence_functions["F"], (3, 1)).value, recurrence_f)

    def test_alternative_reference_source_and_exact_limit(self):
        # Alternativní příklad má vlastní předpis, nezávislý na ID odevzdání.
        variant = make_individual("P26016", equality="EQ0")
        functions = self.functions(variant)
        reference = Path(__file__).with_name("fixtures") / "individual-example.txt"
        fixture = parse_program(reference.read_text(encoding="utf-8"), self.library)
        self.assertEqual(functions, fixture.environment)
        self.assertEqual(variant.example_arguments, (6, 2))
        success = evaluate(functions["F"], (6, 2), EvaluationContext(548))
        self.assertEqual(success, Result(Status.RESULT, 17, 548, 10, 548))
        limited = evaluate(functions["F"], (6, 2), EvaluationContext(547))
        self.assertEqual(limited, Result(
            Status.STEP_LIMIT_EXCEEDED, steps=547, maximum_depth=10, step_limit=547,
        ))

    def test_generated_p26127_uses_default_eq_and_personal_formula(self):
        variant = make_individual("P26127")
        self.assertEqual(variant.parameters, (1, 2, 7))
        self.assertEqual(variant.example_arguments, (3, 1))
        self.assertIn("(2*max(x-y,0)+[x=1])*(x+y)", variant.derivation)
        function = self.functions(variant)["F"]
        self.assertEqual(evaluate(function, (3, 1)), Result(Status.RESULT, 16, 270, 11))
