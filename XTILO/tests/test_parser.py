"""Testy textového rozhraní modulu `parser`.

Ověřují AST jednotlivých výrazů, pozice chyb a správu pojmenovaných uzlů
v programech. Vybrané výrazy spouštějí přes `evaluate` jako kontrolu
předání z parseru do evaluátoru.
"""

import sys
import unittest
from types import MappingProxyType

from prf_interpreter import (
    Combination,
    EvaluationContext,
    InvalidFunction,
    Projection,
    Status,
    Successor,
    Zero,
    evaluate,
)
from prf_interpreter.parser import EvaluationRequest, ParseError, parse_expression, parse_program


class ExpressionTests(unittest.TestCase):
    """Ověřuje konstruktory, diagnostiku a hranice textové syntaxe."""

    def test_expression_parses_primitives_and_nested_constructors(self):
        self.assertEqual(parse_expression("# nula\nZERO(0)"), Zero(0))
        self.assertEqual(parse_expression("PROJECTION(3, 2)"), Projection(3, 2))
        self.assertEqual(parse_expression("SUCCESSOR"), Successor())
        function = parse_expression("MINIMIZATION(RECURSION(PROJECTION(1,1), ZERO(3)))")
        result = evaluate(function, (5,))
        self.assertEqual((result.status, result.value), (Status.RESULT, 1))

    def test_combination_spellings_and_composition_preserve_order(self):
        pair = parse_expression("COMBINE(PROJECTION(2,2), PROJECTION(2,1))")
        alias = parse_expression("COMBINATION(PROJECTION(2,2), PROJECTION(2,1))")
        self.assertIsInstance(pair, Combination)
        self.assertEqual(pair, alias)
        composition = parse_expression("COMPOSITION(PROJECTION(2,1), PAIR)", {"PAIR": pair})
        self.assertIs(composition.inner[0], pair.parts[0])
        self.assertIs(composition.inner[1], pair.parts[1])
        self.assertEqual(evaluate(composition, (7, 8)).value, 8)

    def test_ast_errors_carry_the_position_of_the_whole_construction(self):
        with self.assertRaises(InvalidFunction) as invalid:
            parse_program("DEFINE F = PROJECTION(2,3) EVALUATE F(1,2)")
        self.assertIsInstance(invalid.exception, ParseError)
        self.assertEqual(str(invalid.exception), "Řádek 1, sloupec 26: Neplatná projekce P_3^2.")
        for expression, message in (
            ("COMPOSITION(SUCCESSOR, ZERO(0), ZERO(0))", "Počet vnitřních funkcí"),
            ("COMPOSITION(PROJECTION(2,1), ZERO(0), ZERO(1))", "stejnou vstupní aritu"),
            ("RECURSION(ZERO(1), ZERO(2))", "Krok rekurze"),
            ("MINIMIZATION(ZERO(0))", "alespoň jeden argument"),
            ("COMBINE(COMBINE(SUCCESSOR))", "skalární funkce"),
        ):
            with self.subTest(expression=expression):
                with self.assertRaisesRegex(ParseError, message):
                    parse_expression(expression)

    def test_lexical_error_has_multiline_position(self):
        for bad in ("@", ";", "á", "٤"):
            with self.subTest(bad=bad):
                with self.assertRaises(ParseError) as invalid:
                    parse_expression(f"# komentář \r\nZERO(\n  {bad}\n)")
                self.assertEqual(str(invalid.exception), "Řádek 3, sloupec 3: Nepovolený znak.")

    def test_single_expression_requires_end_of_input(self):
        for expression in ("ZERO(0) ZERO(0)", "SUCCESSOR()", "x+y"):
            with self.subTest(expression=expression):
                with self.assertRaises(ParseError):
                    parse_expression(expression, {"x": Successor(), "y": Successor()})
        with self.assertRaisesRegex(ParseError, r"Řádek 3, sloupec 1: .*<EOF>"):
            parse_expression("ZERO\n(1\n")

    def test_constructor_names_arguments_and_lists_are_checked(self):
        cases = (
            ("ZERO(+1)", "Očekáváno celé číslo"),
            ("PROJECTION(2,-1)", "Očekáváno celé číslo"),
            ("COMBINE()", "Očekávána konstrukce PRF"),
            ("COMPOSITION(SUCCESSOR)", "alespoň jednu vnitřní funkci"),
            ("RECURSION(SUCCESSOR)", "Očekáváno ','"),
            ("REFERENCE(DEFINE)", "Očekáván název uživatelské funkce"),
        )
        for expression, message in cases:
            with self.subTest(expression=expression):
                with self.assertRaisesRegex(ParseError, message):
                    parse_expression(expression)

    def test_depth_limit_allows_128_constructions_including_leaf(self):
        allowed = "MINIMIZATION(" * 127 + "ZERO(127)" + ")" * 127
        self.assertEqual(parse_expression(allowed).arity, 0)
        composition = "COMPOSITION(SUCCESSOR," * 127 + "ZERO(0)" + ")" * 127
        self.assertEqual(evaluate(parse_expression(composition), ()).value, 127)
        deep = "MINIMIZATION(" * 128 + "ZERO(128)" + ")" * 128
        with self.assertRaisesRegex(ParseError, r"sloupec 1665: .*128 konstrukcí"):
            parse_expression(deep)

    def test_python_decimal_conversion_limit_is_respected(self):
        configured_limit = getattr(sys, "get_int_max_str_digits", lambda: 0)()
        if configured_limit == 0:
            self.skipTest("Python neomezuje délku desetinného literálu.")
        limit_message = "Číselný literál překračuje limit převodu Pythonu."
        digits = "9" * (configured_limit + 1)
        with self.assertRaisesRegex(ParseError, limit_message):
            parse_expression(f"ZERO({digits})")
        with self.assertRaisesRegex(ParseError, limit_message):
            parse_program(f"EVALUATE F(-{digits})", {"F": Successor()})
        self.assertEqual(sys.get_int_max_str_digits(), configured_limit)


class ProgramTests(unittest.TestCase):
    """Ověřuje definice, požadavek na výpočet a sdílení pojmenovaných uzlů."""

    def test_structural_program_evaluates_sum_and_reuses_nodes(self):
        program = parse_program("""
            # Rekurzivní sčítání v zápisu PRF
            DEFINE ADD = RECURSION(PROJECTION(1,1),
                COMPOSITION(SUCCESSOR, PROJECTION(3,3)))
            DEFINE _Explicit = REFERENCE(ADD) DEFINE _Direct = ADD
            EVALUATE _Explicit(3, 2) STEP_LIMIT 10
        """)
        self.assertIs(program.environment["_Explicit"], program.environment["ADD"])
        self.assertIs(program.environment["_Direct"], program.environment["ADD"])
        self.assertEqual(program.evaluation, EvaluationRequest("_Explicit", (3, 2)))
        self.assertEqual(program.step_limit, 10)
        request = program.evaluation
        assert request is not None and program.step_limit is not None
        result = evaluate(
            program.environment[request.name], request.arguments, EvaluationContext(program.step_limit),
        )
        self.assertEqual((result.status, result.value, result.steps), (Status.RESULT, 5, 10))

    def test_program_can_omit_optional_statements_or_define_names_after_request(self):
        empty = parse_program("# prázdný program")
        self.assertEqual((empty.environment, empty.evaluation, empty.step_limit), ({}, None, None))
        program = parse_program(
            "STEP_LIMIT 0 EVALUATE known() DEFINE alias = known", {"known": Zero(0)},
        )
        self.assertEqual(program.evaluation, EvaluationRequest("known", ()))
        self.assertEqual(program.step_limit, 0)
        self.assertIs(program.environment["alias"], program.environment["known"])

    def test_signed_and_incorrect_arity_arguments_are_left_to_evaluator(self):
        prefix = "DEFINE F = SUCCESSOR EVALUATE F"
        for arguments, expected in (
            ("(-\n1)", (-1,)),
            ("(+ 1, -2, +0, -0)", (1, -2, 0, 0)),
        ):
            with self.subTest(arguments=arguments):
                program = parse_program(prefix + arguments)
                request = program.evaluation
                assert request is not None
                self.assertEqual(request.arguments, expected)
                result = evaluate(program.environment[request.name], request.arguments)
                self.assertEqual(result.status, Status.INVALID_ARGUMENTS)
        with self.assertRaisesRegex(ParseError, "Očekáváno celé číslo"):
            parse_program("STEP_LIMIT +1")

    def test_rejects_unknown_names_at_point_of_use(self):
        with self.assertRaises(ParseError) as invalid:
            parse_program("DEFINE A = MISSING")
        self.assertEqual(
            str(invalid.exception),
            "Řádek 1, sloupec 19: Neznámá funkce 'MISSING'. Definujte ji před použitím.",
        )
        for text in (
            "DEFINE X = Y DEFINE Y = SUCCESSOR", "DEFINE X = X", "EVALUATE X() DEFINE X = ZERO(0)",
        ):
            with self.subTest(text=text):
                with self.assertRaisesRegex(ParseError, "Neznámá funkce"):
                    parse_program(text)

    def test_names_are_case_sensitive_and_keywords_are_reserved(self):
        program = parse_program(
            "DEFINE successor = ZERO(0) DEFINE _X = SUCCESSOR DEFINE _x = successor",
        )
        self.assertEqual(program.environment["_X"], Successor())
        self.assertEqual(program.environment["_x"], Zero(0))
        with self.assertRaisesRegex(ParseError, "Očekáván název uživatelské funkce"):
            parse_program("DEFINE SUCCESSOR = ZERO(0)")
        with self.assertRaisesRegex(ParseError, "Neznámá funkce 'Successor'"):
            parse_expression("Successor", program.environment)

    def test_duplicate_definitions_requests_and_limits_are_rejected(self):
        cases = (
            ("DEFINE F = SUCCESSOR DEFINE F = ZERO(0)", "již definována"),
            ("DEFINE F = SUCCESSOR EVALUATE F(1) EVALUATE F(1)", "pouze jeden příkaz EVALUATE"),
            ("STEP_LIMIT 0 STEP_LIMIT 1", "Duplicitní STEP_LIMIT"),
        )
        for text, message in cases:
            with self.subTest(text=text):
                with self.assertRaisesRegex(ParseError, message):
                    parse_program(text)

    def test_environment_is_copied_on_success_and_failure(self):
        # Chyba po platném DEFINE nesmí propsat rozpracovanou definici do vstupu.
        original = {"A": Successor()}
        environment = MappingProxyType(original)
        parsed = parse_program("DEFINE B = A", environment)
        self.assertIs(parsed.environment["B"], original["A"])
        self.assertIs(parse_expression("REFERENCE(A)", environment), original["A"])
        self.assertEqual(tuple(original), ("A",))
        with self.assertRaisesRegex(ParseError, "již definována"):
            parse_program("DEFINE B = A DEFINE A = ZERO(0)", environment)
        self.assertEqual(tuple(original), ("A",))
