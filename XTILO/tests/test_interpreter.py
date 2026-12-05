"""Testy evaluátoru a povinné textové knihovny.

Přímé případy sestavují uzly z `ast` a sledují výsledek, limit i pořadí
událostí. Knihovní případy překládají `functions/required.txt` stejným
parserem jako CLI a ověřují výsledné arity, hodnoty a vybrané ceny.
"""

import unittest
from pathlib import Path

from prf_interpreter import (
    Combination,
    Composition,
    EvaluationContext,
    Minimization,
    Projection,
    Recursion,
    Result,
    Status,
    Successor,
    Zero,
    evaluate,
)
from prf_interpreter.evaluator import TraceEvent
from prf_interpreter.parser import parse_program


REQUIRED = Path(__file__).resolve().parents[1] / "functions" / "required.txt"


class EvaluationTests(unittest.TestCase):
    """Ověřuje výsledek, hloubku a pořadí výpočtu základních konstrukcí."""

    def test_basic_nodes_and_unbounded_integers(self):
        large = 10**80
        cases = (
            (Zero(2), [2, 3], 0),
            (Successor(), iter((large,)), large + 1),
            (Projection(3, 2), (7, 8, 9), 8),
        )
        for node, arguments, value in cases:
            with self.subTest(node=node):
                self.assertEqual(evaluate(node, arguments), Result(Status.RESULT, value, 1, 1))

    def test_twice_successor_exact_limit_and_trace(self):
        node = Composition(Successor(), (Successor(),))
        events = []
        expected = [
            TraceEvent(1, 1, "COMPOSITION", (3,)),
            TraceEvent(2, 2, "SUCCESSOR", (3,)),
            TraceEvent(3, 2, "SUCCESSOR", (4,)),
        ]
        result = evaluate(node, (3,), EvaluationContext(3, trace=events.append))
        self.assertEqual(result, Result(Status.RESULT, 5, 3, 2, 3))
        self.assertEqual(events, expected)

        # Bez třetího kroku se poslední následník neprovede ani neobjeví v trase.
        events.clear()
        stopped = evaluate(node, (3,), EvaluationContext(2, trace=events.append))
        self.assertEqual(
            stopped, Result(Status.STEP_LIMIT_EXCEEDED, steps=2, maximum_depth=2, step_limit=2),
        )
        self.assertEqual(events, expected[:2])

    def test_nullary_function_at_zero_and_one_step(self):
        events = []
        context = EvaluationContext(0, trace=events.append)
        self.assertEqual(
            evaluate(Zero(0), (), context), Result(Status.STEP_LIMIT_EXCEEDED, step_limit=0),
        )
        self.assertEqual(events, [])
        context.step_limit = 1
        self.assertEqual(evaluate(Zero(0), (), context), Result(Status.RESULT, 0, 1, 1, 1))
        self.assertEqual(events, [TraceEvent(1, 1, "ZERO", ())])

    def test_unentered_child_does_not_increase_depth(self):
        node = Composition(Successor(), (Successor(),))
        result = evaluate(node, (0,), EvaluationContext(1))
        self.assertEqual(
            result, Result(Status.STEP_LIMIT_EXCEEDED, steps=1, maximum_depth=1, step_limit=1),
        )

    def test_standalone_combination_returns_ordered_tuple(self):
        node = Combination((Projection(2, 2), Zero(2), Projection(2, 1)))
        events = []
        result = evaluate(node, (7, 8), EvaluationContext(4, trace=events.append))
        self.assertEqual(result, Result(Status.RESULT, (8, 0, 7), 4, 2, 4))
        self.assertEqual(events, [
            TraceEvent(1, 1, "COMBINATION", (7, 8)),
            TraceEvent(2, 2, "PROJECTION", (7, 8)),
            TraceEvent(3, 2, "ZERO", (7, 8)),
            TraceEvent(4, 2, "PROJECTION", (7, 8)),
        ])
        singleton = evaluate(Combination((Zero(0),)), (), EvaluationContext(2))
        self.assertEqual(singleton, Result(Status.RESULT, (0,), 2, 2, 2))
        stopped = evaluate(node, (7, 8), EvaluationContext(3))
        self.assertEqual(
            stopped, Result(Status.STEP_LIMIT_EXCEEDED, steps=3, maximum_depth=2, step_limit=3),
        )

    def test_composition_expands_combination_and_evaluates_children_before_outer(self):
        inner_composition = Composition(Successor(), (Projection(2, 2),))
        vector = Combination((inner_composition, Projection(2, 1)))
        node = Composition(Projection(3, 2), (Zero(2), vector))
        events = []
        result = evaluate(node, (7, 8), EvaluationContext(7, trace=events.append))
        self.assertEqual(result, Result(Status.RESULT, 9, 7, 3, 7))
        self.assertEqual(events, [
            TraceEvent(1, 1, "COMPOSITION", (7, 8)),
            TraceEvent(2, 2, "ZERO", (7, 8)),
            TraceEvent(3, 2, "COMPOSITION", (7, 8)),
            TraceEvent(4, 3, "PROJECTION", (7, 8)),
            TraceEvent(5, 3, "SUCCESSOR", (8,)),
            TraceEvent(6, 2, "PROJECTION", (7, 8)),
            TraceEvent(7, 2, "PROJECTION", (0, 9, 7)),
        ])

    def test_shared_node_is_evaluated_for_each_use(self):
        successor = Successor()
        node = Combination((successor, successor))
        result = evaluate(node, (3,), EvaluationContext(3))
        self.assertEqual(result, Result(Status.RESULT, (4, 4), 3, 2, 3))

    def test_1500_nested_compositions(self):
        node = Projection(1, 1)
        successor = Successor()
        for _ in range(1500):
            node = Composition(successor, (node,))
        result = evaluate(node, (0,), EvaluationContext(3001))
        self.assertEqual(result, Result(Status.RESULT, 1500, 3001, 1501, 3001))

    def test_recursion_with_zero_iterations_only_evaluates_base(self):
        node = Recursion(Projection(2, 2), Projection(4, 3))
        events = []
        result = evaluate(node, (7, 8, 0), EvaluationContext(2, trace=events.append))
        self.assertEqual(result, Result(Status.RESULT, 8, 2, 2, 2))
        self.assertEqual(events, [
            TraceEvent(1, 1, "RECURSION", (7, 8, 0)),
            TraceEvent(2, 2, "PROJECTION", (7, 8)),
        ])

    def test_recursion_passes_fixed_parameters_index_and_previous_value(self):
        node = Recursion(Projection(2, 2), Projection(4, 3))
        events = []
        result = evaluate(node, (7, 8, 2), EvaluationContext(6, trace=events.append))
        self.assertEqual(result, Result(Status.RESULT, 1, 6, 2, 6))
        self.assertEqual(events, [
            TraceEvent(1, 1, "RECURSION", (7, 8, 2)),
            TraceEvent(2, 2, "PROJECTION", (7, 8)),
            TraceEvent(3, 1, "RECURSION_STEP", (7, 8, 0, 8)),
            TraceEvent(4, 2, "PROJECTION", (7, 8, 0, 8)),
            TraceEvent(5, 1, "RECURSION_STEP", (7, 8, 1, 0)),
            TraceEvent(6, 2, "PROJECTION", (7, 8, 1, 0)),
        ])

    def test_recursion_spends_budget_before_each_step_body(self):
        node = Recursion(Zero(0), Projection(2, 2))
        arguments = (10**80,)
        events = []
        context = EvaluationContext(2, trace=events.append)
        stopped_before_iteration = evaluate(node, arguments, context)
        self.assertEqual(stopped_before_iteration, Result(
            Status.STEP_LIMIT_EXCEEDED, steps=2, maximum_depth=2, step_limit=2,
        ))
        initial_events = [TraceEvent(1, 1, "RECURSION", arguments), TraceEvent(2, 2, "ZERO", ())]
        self.assertEqual(events, initial_events)

        events.clear()
        context.step_limit = 3
        stopped_before_body = evaluate(node, arguments, context)
        self.assertEqual(stopped_before_body, Result(
            Status.STEP_LIMIT_EXCEEDED, steps=3, maximum_depth=2, step_limit=3,
        ))
        self.assertEqual(events, [*initial_events, TraceEvent(3, 1, "RECURSION_STEP", (0, 0))])


class MinimizationTests(unittest.TestCase):
    """Sleduje pořadí kandidátů, výpočet těla a sdílení rozpočtu."""

    @classmethod
    def setUpClass(cls):
        cls.functions = parse_program(REQUIRED.read_text(encoding="utf-8")).environment

    def test_zero_candidate_at_exact_step_limit(self):
        node = Minimization(Zero(1))
        events = []
        context = EvaluationContext(3, trace=events.append)
        expected = [
            TraceEvent(1, 1, "MINIMIZATION", ()),
            TraceEvent(2, 1, "MIN_CANDIDATE", (0,)),
            TraceEvent(3, 2, "ZERO", (0,)),
        ]
        self.assertEqual(evaluate(node, (), context), Result(Status.RESULT, 0, 3, 2, 3))
        self.assertEqual(events, expected)

        events.clear()
        context.step_limit = 2
        self.assertEqual(evaluate(node, (), context), Result(
            Status.STEP_LIMIT_EXCEEDED, steps=2, maximum_depth=1, step_limit=2,
        ))
        self.assertEqual(events, expected[:2])

    def test_minimization_returns_first_candidate_with_zero_value(self):
        node = Minimization(self.functions["SUB"])
        events = []
        result = evaluate(node, (2,), EvaluationContext(35, trace=events.append))
        self.assertEqual(result, Result(Status.RESULT, 2, 35, 5, 35))
        candidates = [event.arguments for event in events if event.operation == "MIN_CANDIDATE"]
        self.assertEqual(candidates, [(2, 0), (2, 1), (2, 2)])

    def test_search_without_zero_runs_until_limit(self):
        events = []
        result = evaluate(Minimization(Successor()), (), EvaluationContext(9, trace=events.append))
        self.assertEqual(result, Result(
            Status.STEP_LIMIT_EXCEEDED, steps=9, maximum_depth=2, step_limit=9,
        ))
        self.assertEqual(events[0], TraceEvent(1, 1, "MINIMIZATION", ()))
        for candidate in range(4):
            with self.subTest(candidate=candidate):
                offset = 1 + 2 * candidate
                self.assertEqual(events[offset:offset + 2], [
                    TraceEvent(offset + 1, 1, "MIN_CANDIDATE", (candidate,)),
                    TraceEvent(offset + 2, 2, "SUCCESSOR", (candidate,)),
                ])

    def test_unfinished_candidate_prevents_later_zero(self):
        one = Composition(Successor(), (Zero(2),))
        body = Minimization(Composition(self.functions["SUB"], (one, Projection(2, 1))))
        # Tělo na vstupu 1 vrací 0, na vstupu 0 jeho vlastní hledání pokračuje.
        later = evaluate(body, (1,), EvaluationContext(60))
        self.assertEqual((later.status, later.value), (Status.RESULT, 0))

        events = []
        result = evaluate(Minimization(body), (), EvaluationContext(60, trace=events.append))
        self.assertEqual(
            (result.status, result.value, result.steps), (Status.STEP_LIMIT_EXCEEDED, None, 60),
        )
        candidates = [event for event in events if event.operation == "MIN_CANDIDATE"]
        self.assertEqual([event.arguments for event in candidates if event.depth == 1], [(0,)])
        inner_candidates = [event.arguments for event in candidates if event.depth == 2]
        self.assertGreater(len(inner_candidates), 1)
        self.assertEqual({args[0] for args in inner_candidates}, {0})

    def test_composition_evaluates_both_factors_when_first_is_zero(self):
        node = Composition(self.functions["MULTIPLY"], (Zero(0), Minimization(Successor())))
        events = []
        result = evaluate(node, (), EvaluationContext(9, trace=events.append))
        self.assertEqual(result, Result(
            Status.STEP_LIMIT_EXCEEDED, steps=9, maximum_depth=3, step_limit=9,
        ))
        operations = [event.operation for event in events]
        self.assertEqual(operations[:3], ["COMPOSITION", "ZERO", "MINIMIZATION"])
        self.assertNotIn("RECURSION", operations)


class EvaluationValidationTests(unittest.TestCase):
    """Ověřuje chyby před výpočtem a použitelnost kontextu pro další běh."""

    def test_bad_arguments_are_rejected_before_first_step(self):
        class IntegerSubclass(int):
            pass

        events = []
        context = EvaluationContext(0, trace=events.append)
        for arguments in (None, (-1,), (True,), (1.0,), (IntegerSubclass(1),)):
            with self.subTest(arguments=arguments):
                result = evaluate(Successor(), arguments, context)
                self.assertEqual(result.status, Status.INVALID_ARGUMENTS)
                self.assertIsNone(result.value)
                self.assertIsNotNone(result.error)
                self.assertEqual((result.steps, result.maximum_depth), (0, 0))
        arity_error = evaluate(Successor(), (3, 4), context)
        self.assertEqual(arity_error, Result(
            Status.INVALID_ARGUMENTS,
            step_limit=0,
            error="Nesprávný počet argumentů.",
            expected_arity=1,
            received_arity=2,
        ))
        self.assertEqual(events, [])

    def test_invalid_graph_is_rejected_before_first_step(self):
        projection = Projection(1, 1)
        node = Composition(Successor(), (projection,))
        object.__setattr__(projection, "index", 2)
        events = []
        result = evaluate(node, (3,), EvaluationContext(0, trace=events.append))
        self.assertEqual(
            result, Result(Status.INVALID_FUNCTION, step_limit=0, error="Neplatná projekce P_2^1."),
        )
        self.assertEqual(events, [])

    def test_context_reuse_resets_statistics_and_keeps_previous_results(self):
        events = []
        context = EvaluationContext(3, trace=events.append)
        first = evaluate(Composition(Successor(), (Successor(),)), (0,), context)
        second = evaluate(Successor(), (0,), context)
        self.assertEqual(first, Result(Status.RESULT, 2, 3, 2, 3))
        self.assertEqual(second, Result(Status.RESULT, 1, 1, 1, 3))
        self.assertEqual((context.number_of_steps, context.maximum_depth), (1, 1))
        self.assertEqual([event.step for event in events], [1, 2, 3, 1])
        evaluate(Successor(), (), context)
        self.assertEqual((context.number_of_steps, context.maximum_depth), (0, 0))

    def test_invalid_limits_are_rejected_at_creation_and_at_each_run(self):
        context = EvaluationContext(1)
        for limit in (-1, True, 1.0):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    EvaluationContext(limit)
                context.step_limit = limit
                with self.assertRaises(ValueError):
                    evaluate(Successor(), (0,), context)


class RequiredLibraryTests(unittest.TestCase):
    """Porovnává textové předpisy s očekávanými aritami a hodnotami."""

    @classmethod
    def setUpClass(cls):
        cls.program = parse_program(REQUIRED.read_text(encoding="utf-8"))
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
