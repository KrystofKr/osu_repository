"""Testy konstruktorů a validace grafu z modulu `prf_interpreter.ast`.

První skupina ověřuje místní pravidla uzlů a odvozenou aritu. Druhá používá
`validate_function`, kterou volá evaluátor před prvním krokem výpočtu.
"""

from dataclasses import FrozenInstanceError
import unittest

from prf_interpreter import (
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


class ConstructionTests(unittest.TestCase):
    """Kontroluje arity, skalární pozice a neměnnost po vytvoření uzlu."""

    def test_basic_arities_and_projection_index(self):
        for arity in (0, 1, 3, 10**30):
            with self.subTest(arity=arity):
                node = Zero(arity)
                self.assertEqual(node.arity, arity)
                validate_function(node)
        self.assertEqual(Successor().arity, 1)
        projection = Projection(3, 2)
        self.assertEqual(projection.arity, 3)
        self.assertEqual(projection.index, 2)
        validate_function(projection)

    def test_arities_and_indices_require_exact_nonnegative_ints(self):
        class IntegerSubclass(int):
            pass

        for value in (-1, True, False, 1.0, "1", None, IntegerSubclass(1)):
            for constructor in (Zero, lambda n: Projection(n, 1), lambda i: Projection(3, i)):
                with self.subTest(value=value, constructor=constructor):
                    with self.assertRaises(InvalidFunction):
                        constructor(value)

    def test_projection_rejects_missing_positions(self):
        for arity, index in ((0, 0), (0, 1), (2, 0), (2, 3)):
            with self.subTest(arity=arity, index=index):
                with self.assertRaises(InvalidFunction):
                    Projection(arity, index)
        with self.assertRaisesRegex(InvalidFunction, r"^Neplatná projekce P_3\^2\.$"):
            Projection(2, 3)

    def test_composition_derives_arity_from_inner_functions(self):
        node = Composition(Projection(2, 1), (Zero(3), Projection(3, 2)))
        self.assertEqual(node.arity, 3)
        validate_function(node)
        nullary = Composition(Successor(), (Zero(0),))
        self.assertEqual(nullary.arity, 0)
        validate_function(nullary)

    def test_composition_checks_counts_and_input_arities(self):
        invalid = (
            (Successor(), ()),
            (Zero(0), ()),
            (Successor(), (Zero(1), Zero(1))),
            (Projection(2, 1), (Zero(1), Zero(2))),
            (Successor(), None),
            (object(), (Zero(1),)),
            (Successor(), (object(),)),
        )
        for outer, inner in invalid:
            with self.subTest(outer=type(outer), inner=inner):
                with self.assertRaises(InvalidFunction):
                    Composition(outer, inner)

    def test_combination_requires_nonempty_scalar_parts_with_common_arity(self):
        node = Combination((Zero(2), Projection(2, 1)))
        self.assertEqual(node.arity, 2)
        validate_function(node)
        for parts in ((), None, (Zero(1), Zero(2)), (object(),), (node,)):
            with self.subTest(parts=parts):
                with self.assertRaises(InvalidFunction):
                    Combination(parts)

    def test_single_component_combination_remains_a_vector_node(self):
        scalar = Zero(0)
        vector = Combination((scalar,))
        self.assertIsInstance(vector, Combination)
        self.assertEqual(vector.arity, 0)
        self.assertEqual(vector.parts, (scalar,))
        validate_function(vector)
        composition = Composition(Successor(), (vector,))
        self.assertIs(composition.inner[0], scalar)
        self.assertEqual(composition.arity, 0)

    def test_composition_flattens_mixed_vector_and_scalar_inputs_in_order(self):
        first, second, last = Projection(2, 1), Projection(2, 2), Zero(2)
        vector = Combination((first, second))
        node = Composition(Projection(4, 1), (first, vector, last))
        self.assertEqual(node.arity, 2)
        self.assertEqual(len(node.inner), 4)
        for actual, expected in zip(node.inner, (first, first, second, last)):
            self.assertIs(actual, expected)
        self.assertIs(vector.parts[0], first)
        validate_function(node)

    def test_composition_counts_components_after_expansion(self):
        vector = Combination((Zero(1), Successor()))
        with self.assertRaises(InvalidFunction):
            Composition(Successor(), (vector,))

    def test_vectors_are_rejected_in_scalar_positions(self):
        vector = Combination((Zero(1),))
        constructions = (
            lambda: Composition(vector, (Zero(1),)),
            lambda: Recursion(vector, Zero(3)),
            lambda: Recursion(Zero(1), Combination((Zero(3),))),
            lambda: Minimization(vector),
        )
        for construction in constructions:
            with self.subTest(construction=construction):
                with self.assertRaises(InvalidFunction):
                    construction()

    def test_recursion_derives_arity_including_a_nullary_base(self):
        base = Projection(1, 1)
        step = Composition(Successor(), (Projection(3, 3),))
        addition = Recursion(base, step)
        self.assertEqual((base.arity, step.arity, addition.arity), (1, 3, 2))
        validate_function(addition)
        nullary_base = Recursion(Zero(0), Projection(2, 2))
        self.assertEqual(nullary_base.arity, 1)
        validate_function(nullary_base)
        for arity in (0, 1, 2, 4):
            with self.subTest(arity=arity):
                with self.assertRaises(InvalidFunction):
                    Recursion(base, Zero(arity))

    def test_minimization_removes_the_candidate_argument(self):
        for arity in (1, 3):
            with self.subTest(arity=arity):
                node = Minimization(Zero(arity))
                self.assertEqual(node.arity, arity - 1)
                validate_function(node)
        with self.assertRaises(InvalidFunction):
            Minimization(Zero(0))

    def test_input_sequences_are_copied_into_tuples(self):
        source = [Projection(1, 1)]
        composition = Composition(Successor(), source)
        vector = Combination(source)
        source.clear()
        self.assertEqual(len(composition.inner), 1)
        self.assertEqual(len(vector.parts), 1)
        self.assertIsInstance(composition.inner, tuple)
        self.assertIsInstance(vector.parts, tuple)
        from_iterator = Composition(Successor(), iter(vector.parts))
        self.assertIs(from_iterator.inner[0], vector.parts[0])

    def test_all_node_types_are_immutable(self):
        nodes = (
            Zero(0), Successor(), Projection(1, 1),
            Composition(Successor(), (Zero(1),)),
            Recursion(Zero(1), Zero(3)), Minimization(Zero(1)),
            Combination((Zero(1),)),
        )
        for node in nodes:
            with self.subTest(node=type(node).__name__):
                self.assertIsInstance(node, Function)
                with self.assertRaises(FrozenInstanceError):
                    node.arity = 99

    def test_constant_is_a_structure_of_successors_over_zero(self):
        zero = Zero(2)
        one = Composition(Successor(), (zero,))
        two = Composition(Successor(), (one,))
        self.assertEqual(two.arity, 2)
        self.assertIs(two.inner[0], one)
        self.assertIs(one.inner[0], zero)
        validate_function(two)


class GraphValidationTests(unittest.TestCase):
    """Rozlišuje sdílené podstromy, cykly a poškozené uzly."""

    def test_shared_subtree_is_allowed_and_keeps_identity(self):
        shared = Composition(Successor(), (Projection(1, 1),))
        branch = Composition(Projection(2, 1), (shared, shared))
        root = Combination((branch, shared, branch))
        validate_function(root)
        self.assertIs(branch.inner[0], branch.inner[1])
        self.assertIs(root.parts[0], root.parts[2])

    def test_self_reference_is_a_cycle(self):
        node = Composition(Successor(), (Projection(1, 1),))
        # Test obejde neměnnost datové třídy, aby ověřil obranu validátoru.
        object.__setattr__(node, "inner", (node,))
        with self.assertRaisesRegex(InvalidFunction, "cyklus"):
            validate_function(node)

    def test_indirect_cycle_is_rejected(self):
        first = Composition(Successor(), (Projection(1, 1),))
        second = Composition(Successor(), (first,))
        object.__setattr__(first, "inner", (second,))
        with self.assertRaisesRegex(InvalidFunction, "cyklus"):
            validate_function(second)

    def test_unknown_roots_and_children_are_rejected(self):
        class CustomFunction(Function):
            arity = 1

        for node in (None, object(), Function(), CustomFunction()):
            with self.subTest(node=type(node)):
                with self.assertRaises(InvalidFunction):
                    validate_function(node)
        parent = Composition(Successor(), (Projection(1, 1),))
        object.__setattr__(parent, "inner", (object(),))
        with self.assertRaises(InvalidFunction):
            validate_function(parent)

    def test_validation_rechecks_descendants_and_cached_arities(self):
        projection = Projection(1, 1)
        parent = Composition(Successor(), (projection,))
        object.__setattr__(projection, "index", 2)
        with self.assertRaises(InvalidFunction):
            validate_function(parent)
        for arity in (True, -1, 2):
            node = Composition(Successor(), (Zero(1),))
            object.__setattr__(node, "arity", arity)
            with self.subTest(arity=arity):
                with self.assertRaises(InvalidFunction):
                    validate_function(node)
        successor = Successor()
        object.__setattr__(successor, "arity", 2)
        with self.assertRaises(InvalidFunction):
            validate_function(successor)

    def test_malformed_sequences_and_incomplete_nodes_are_rejected(self):
        vector = Combination((Zero(1),))
        parent = Composition(Successor(), (Zero(1),))
        object.__setattr__(parent, "inner", (vector,))
        with self.assertRaises(InvalidFunction):
            validate_function(parent)
        object.__setattr__(parent, "inner", [Zero(1)])
        with self.assertRaises(InvalidFunction):
            validate_function(parent)
        object.__setattr__(vector, "parts", ())
        with self.assertRaises(InvalidFunction):
            validate_function(vector)
        with self.assertRaises(InvalidFunction):
            validate_function(object.__new__(Composition))

    def test_deep_graph_and_deep_cycle_do_not_use_python_recursion(self):
        leaf = Composition(Successor(), (Projection(1, 1),))
        root = leaf
        successor = Successor()
        for _ in range(2500):
            root = Composition(successor, (root,))
        validate_function(root)
        self.assertEqual(root.arity, 1)
        object.__setattr__(leaf, "inner", (root,))
        with self.assertRaisesRegex(InvalidFunction, "cyklus"):
            validate_function(root)
