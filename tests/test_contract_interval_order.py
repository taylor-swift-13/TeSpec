"""Symbolic lengths and duplicate-sensitive obligations over arbitrary slices."""

import unittest
from types import SimpleNamespace

import z3

from spectest.contract_ground import Var
from spectest.contract_interval_order import derive
from spectest.heap_encoding import Unsupported


def read(i, seq="target"):
    return ("Znth", i, seq, 0)


def segment(left, right, op="Permutation"):
    return (op, ("sublist", left, right, "target"), ("sublist", left, right, "source"))


def ordered(left, right, comparison="<="):
    i, j = Var("x"), Var("y")
    guard = ("/\\", ("<=", left, i), ("/\\", ("<", i, j), ("<", j, right)))
    return ("forall", (i, j), ("->", guard, (comparison, read(i), read(j))))


def minimum(left, right, answer, seq="target"):
    k = Var("k")
    guard = ("/\\", ("<=", left, k), ("<", k, right))
    return ("=", ("min_value_of_subset", k, guard, read(k, seq)), answer)


class OrderedInterval(unittest.TestCase):
    def setUp(self):
        n, l, r, k = z3.Ints("count start stop pos")
        self.solver = z3.Solver()
        self.solver.add(0 <= l, l <= r, r <= n)
        self.ctx = SimpleNamespace(
            env={"count": n, "start": l, "stop": r, "pos": k},
            lengths={"source": n, "target": n},
            size=n,
            bounds={"source": (z3.IntVal(-12), z3.IntVal(12))},
            layout=None,
            storage=(-12, 12),
            src="source",
            inputs={"source"},
            out="target",
            ret=None,
            pre=SimpleNamespace(facts=[]),
            post=SimpleNamespace(
                facts=[
                    segment("start", "stop"),
                    segment(0, "start", "="),
                    segment("stop", "count", "="),
                ]
            ),
            prove=lambda *goals: self.solver.check(z3.Not(z3.And(*goals))) == z3.unsat,
            ast=lambda term: term,
        )
        self.l, self.r, self.k = l, r, k
        self.goals = self.ctx.post.facts

    def test_arbitrary_slice_and_empty_extremum(self):
        self.goals.extend(
            [
                ordered("start", "stop"),
                ("->", ("<", "start", "stop"), minimum("start", "stop", read("start"))),
            ]
        )
        d = derive(self.ctx)
        self.assertEqual(d["orientation"], "ascending")
        self.assertEqual(d["interval"], ["start", "stop"])
        self.goals[-1] = self.goals[-1][2]
        with self.assertRaises(Unsupported):
            derive(self.ctx)

    def test_strict_order_is_not_a_permutation_law(self):
        self.goals.append(ordered("start", "stop", "<"))
        with self.assertRaises(Unsupported):
            derive(self.ctx)

    def test_extract_designated_occurrence_and_transport_input_minimum(self):
        self.solver.add(self.l <= self.k, self.k < self.r)
        self.ctx.ret, self.ctx.layout = "chosen", (-12, 12)
        old = read("pos", "source")
        self.ctx.pre.facts.append(minimum("start", "stop", old, "source"))
        self.goals.extend(
            [
                ("=", "chosen", old),
                minimum("start", "stop", "chosen", "source"),
                ("=", read("start"), "chosen"),
                ordered(("+", "start", 1), "stop", ">="),
            ]
        )
        d = derive(self.ctx)
        self.assertEqual(d["extracted"], ["pos", "first"])
        self.assertEqual(d["orientation"], "descending")
        self.ctx.layout = (0, 12)
        with self.assertRaises(Unsupported):
            derive(self.ctx)
        self.ctx.layout = (-12, 12)
        self.ctx.pre.facts.clear()
        with self.assertRaises(Unsupported):
            derive(self.ctx)

    def test_interval_comparison_via_signed_quotient(self):
        i = Var("sample")
        left = ("+", "start", ("Z.quot", ("-", "start", i), -3))
        guard = ("/\\", ("<=", "start", i), ("<", i, "stop"))
        self.goals.append(("forall", (i,), ("->", guard, (">=", read(left), read(i)))))
        self.assertEqual(derive(self.ctx)["orientation"], "descending")
        # The same comparison outside the sorted segment is unconstrained.
        self.goals[-1] = (
            "forall",
            (i,),
            ("->", ("<=", i, "count"), (">=", read(left), read(i))),
        )
        with self.assertRaises(Unsupported):
            derive(self.ctx)

    def test_unsupported_circular_slice(self):
        self.goals[:] = [segment(0, read(0))]
        with self.assertRaises(Unsupported):
            derive(self.ctx)

    def test_overlapping_unchanged_slice(self):
        self.goals.append(segment("start", "stop", "="))
        self.goals.append(ordered("start", "stop"))
        with self.assertRaises(Unsupported):
            derive(self.ctx)
