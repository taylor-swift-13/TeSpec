"""Metamorphic tests for class representatives and minimum witnesses."""

import unittest
from types import SimpleNamespace

import z3

from spectest.contract_representatives import _Prefix


class Representatives(unittest.TestCase):
    def setUp(self):
        columns = ["face", "color", "note"]
        self.lib = SimpleNamespace(
            aliases={},
            types={"Card": ("Mk", columns)},
            selectors={x: ("Card", i) for i, x in enumerate(columns)},
            functions={},
            unsafe_arithmetic=set(),
        )
        self.declare("same", "(a b : Card)", "face a = face b")
        self.declare("weak", "(a b : Card)", "color a <= color b")
        self.declare(
            "valid",
            "(xs ys : list Card) (k p : Z)",
            r"@Permutation Card xs ys /\ separate ys k /\ covered ys k /\ least ys k p",
        )
        self.declare(
            "separate",
            "(ys : list Card) (k : Z)",
            "forall i j, 0 <= i < j -> j < k -> ~ same (Znth i ys arbitrary) (Znth j ys arbitrary)",
        )
        self.declare(
            "covered",
            "(ys : list Card) (k : Z)",
            r"forall i, 0 <= i < Zlength ys -> exists j, 0 <= j < k /\ same (Znth j ys arbitrary) (Znth i ys arbitrary)",
        )
        self.declare(
            "least",
            "(ys : list Card) (k p : Z)",
            "forall i, 0 <= i < k -> weak (Znth p ys arbitrary) (Znth i ys arbitrary)",
        )

    def declare(self, name, binders, body):
        self.lib.functions[name] = (binders, "Prop", body, "")

    def check(self):
        n, k, p = z3.Ints("n k p")
        checker = _Prefix(
            self.lib,
            "Card",
            "src",
            "dst",
            n,
            k,
            p,
            [n > 0, k > 0, k <= n, p >= 0, p < k],
        )
        checker.unfold("valid", ["src", "dst", k, p])
        return checker.equiv, checker.order

    def test_independent_relations(self):
        self.assertEqual(self.check(), ("same", "weak"))
        self.declare("same", "(a b : Card)", r"color a = color b /\ note a = note b")
        self.assertEqual(self.check(), ("same", "weak"))

    def test_disjunction_with_distinct_unused_relation(self):
        self.declare("similar", "(a b : Card)", "note a = note b")
        binders, _, body, _ = self.lib.functions["separate"]
        self.declare("other", binders, body.replace("same", "similar"))
        args, _, spec, _ = self.lib.functions["valid"]
        for choice in [
            r"(other ys k /\ k < 0) \/ separate ys k",
            r"separate ys k \/ k < 0",
        ]:
            self.declare("valid", args, spec.replace("separate ys k", f"({choice})"))
            self.assertEqual(self.check(), ("same", "weak"))

    def test_invalid_hypotheses(self):
        for name, old, new in [
            ("same", "=", "<="),
            ("weak", "<=", "="),
            ("weak", "<=", "<"),
            ("separate", "j < k", "j < Zlength ys"),
            ("covered", "0 <= j", "1 <= j"),
            ("covered", "same ", "weak "),
            ("least", "Znth p", "Znth 0"),
            ("least", "i < k", "i < Zlength ys"),
            ("valid", "separate ys", "separate xs"),
            ("separate", "forall i j", "forall k i j"),
        ]:
            with self.subTest(change=(name, old, new)):
                original = self.lib.functions[name]
                try:
                    self.declare(name, original[0], original[2].replace(old, new))
                    with self.assertRaises(ValueError):
                        self.check()
                finally:
                    self.lib.functions[name] = original
