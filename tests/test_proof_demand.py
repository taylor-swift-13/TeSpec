"""Count demand in a single consequent, binding names within their disjunct."""
import unittest
from spectest.heap_encoding import Unsupported
from tools.benchmark.proof_demand import root_shape, spatial_demand


class ProofDemandTests(unittest.TestCase):
    def test_local_and_pure_mentions_do_not_count(self):
        self.assertFalse(spatial_demand("EX p\nPROP[p == 0] LOCAL[Temp x p] SEP[R(p2)]"))
        self.assertTrue(spatial_demand("EX a b\nPROP[] LOCAL[] SEP[R(x, f(b))]"))

    def test_occurrence_cannot_use_a_different_alternatives_binder(self):
        goal = "EX p\nPROP[] LOCAL[] SEP[]\nPROP[] LOCAL[] SEP[S(p)]"
        self.assertFalse(spatial_demand(goal))
        self.assertTrue(spatial_demand(goal + "\nEX q\nPROP[] LOCAL[] SEP[R(q)]"))

    def test_unparsed_fragment_cannot_be_counted(self):
        with self.assertRaises(Unsupported):
            spatial_demand("EX p\nPROP[] LOCAL[] SEP[R(p)] unexpected")


class RootShapeTests(unittest.TestCase):
    cell = "(p # Int |-> 1)"
    segment = "(ElementArray.seg p 0 1 xs)"

    def test_outer_disjuncts_are_compared_independently(self):
        hit = f"({self.cell} |-- EX xs, {self.segment})"
        drop_only = f"({self.cell} |-- emp)"
        grow_only = f"(emp |-- {self.segment})"
        self.assertEqual(root_shape(rf"{hit} \/ ({hit} \/ {hit})"), (True, True))
        self.assertEqual(root_shape(rf"{hit} \/ ({drop_only} \/ {grow_only})"), (False, False))
        self.assertEqual(root_shape(rf"{hit} \/ {drop_only}"), (True, False))

    def test_each_inner_alternative_must_show_the_change(self):
        left = f"({self.cell} || (p # Int |->_))"
        right = f"({self.segment} || (ElementArray.full p 1 xs))"
        self.assertEqual(root_shape(f"{left} |-- {right}"), (True, True))
        self.assertEqual(root_shape(f"(emp || {left}) |-- {right}"), (False, True))
        self.assertEqual(root_shape(f"{left} |-- ({right} || emp)"), (True, False))

    def test_only_strict_changes_outside_strings_and_pure_facts_count(self):
        source = f'{self.cell} ** (ElementArray.full p 1 xs) ** (tag "|->")'
        post = rf"“ (P \/ Q) ” && “ (FreshArray.seg p 1 2 ys) ” && {self.cell} ** {self.segment}"
        self.assertEqual(root_shape(f"{source} |-- {post}"), (False, False))
        self.assertEqual(root_shape(f"{self.cell} |-- (ZArray.undef_seg p 0 1)"), (True, False))

    def test_uncomparable_alternatives_exclude_the_entire_root(self):
        for body in (r"(emp |-- emp) \/ True", "P |-- (Q |-- R)", "P |-- ()",
                     "P |-- (A || B) ** C", "P |-- Q ||", "(P |-- Q"):
            with self.subTest(body=body):
                self.assertIsNone(root_shape(body))
