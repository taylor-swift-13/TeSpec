import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import z3

from spectest.contract_pure import lower_pure
from spectest.finite_qcp_terms import pure_terms
from spectest.heap_encoding import Expressions, Unsupported
from spectest.qcp_import import assertion_parts

HEADER = """
Require Import Coq.ZArith.ZArith.
Require Import Coq.Lists.List.
Import ListNotations.
Local Open Scope Z_scope.
"""


class PureContracts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "prototype.c"
        self.config = SimpleNamespace(qcip_root=self.root, include_dirs=())
        self.record = {}

    def library(self, body, name="Sample"):
        path = self.root / (name + ".v")
        path.write_text(HEADER + body)
        return path

    def lower(
        self, proposition, *, numbers=None, lists=None, modules=("Sample",), prefix=""
    ):
        text = (
            prefix + "PROP[" + proposition + "]\nLOCAL[]\nSEP[store(p, x, signed int)]"
        )
        out = lower_pure(
            text,
            numbers or {},
            lists or {},
            modules,
            self.source,
            self.config,
            self.record,
        )
        self.assertTrue(out.endswith("LOCAL[]\nSEP[store(p, x, signed int)]"))
        return assertion_parts(out)[0]["pure"]

    def test_typed_arithmetic_and_source_identity(self):
        path = self.library("""
            Definition bias (n : Z) := n - 3 - 1.
            Definition step (x y : Z) : Z :=
              if Z.eq_dec x 0 then y
              else if Z_ge_lt_dec (x - 2 * y) 0 then bias x
              else bias y.
        """)
        p = self.lower("step(n, 5) == expected")
        expr = Expressions()
        body = expr.parse(pure_terms(p)[0])
        n, expected = expr.variables["n"], expr.variables["expected"]
        reference = expected == z3.If(n == 0, 5, z3.If(n >= 10, n - 4, 1))
        self.assertEqual(z3.Solver().check(body != reference), z3.unsat)
        self.assertEqual(self.record["pure_expanded"], ["bias", "step"])
        self.assertEqual(
            self.record["definitions"]["Sample"], sha256(path.read_bytes()).hexdigest()
        )
        self.library("Definition step (x y : Z) := x.")
        with self.assertRaisesRegex(Unsupported, "hash_mismatch"):
            self.lower("step(n, 5) == 0")

    def test_let_quotient_sign_and_zero(self):
        self.library("""
            Definition ratio (x y : Z) :=
              if Z.eq_dec y 0 then 17 else let q := x ÷ y in q.
        """)
        for x, y, expected in (
            (7, 2, 3),
            (-7, 2, -3),
            (7, -2, -3),
            (-7, -2, 3),
            (2, 0, 17),
        ):
            p = self.lower(f"ratio(a, b) == {expected}", numbers={"a": x, "b": y})
            self.assertEqual(pure_terms(p), ["True"])
        with self.assertRaisesRegex(Unsupported, "nonconcrete"):
            self.lower("ratio(1, d) == 0")

    def test_structural_recursion_symbolic_element_and_prop(self):
        self.library("""
            Fixpoint score (xs : list Z) : Z :=
              match xs with | [] => 0
              | h :: t => (if Z_gt_le_dec h 0 then 1 else 0) + score t end.
            Definition allpos (xs : list Z) : Prop :=
              score xs = Z.of_nat (length xs).
        """)
        p = self.lower("allpos(data)", lists={"data": ["x", "1"]})
        expr = Expressions()
        body = expr.parse(pure_terms(p)[0])
        self.assertEqual(z3.Solver().check(body != (expr.variables["x"] > 0)), z3.unsat)
        self.assertEqual(
            pure_terms(self.lower("allpos(data)", lists={"data": []})), ["True"]
        )
        with self.assertRaisesRegex(Unsupported, "nonfinite_list"):
            self.lower("allpos(data)", lists={"data": None})

    def test_primed_binders_and_list_choice(self):
        self.library("""
            Fixpoint clamp (xs : list Z) : list Z :=
              match xs with | nil => nil
              | h :: xs' => if h >? 2 then 2 :: clamp xs' else h :: clamp xs' end.
        """)
        p = self.lower("clamp(a) == b", lists={"a": ["5", "1"]})
        self.assertEqual(pure_terms(p, {"b": ["2", "1"]}), ["True"])
        self.assertEqual(pure_terms(p, {"b": ["5", "1"]}), ["False"])

    def test_private_dependency_not_exposed(self):
        self.library("Definition private (x : Z) := x + 2.", "Internal")
        self.library("Require Import Internal. Definition public (n : Z) := private n.")
        self.assertEqual(pure_terms(self.lower("public(1) == 3")), ["True"])
        self.assertEqual(self.lower("private(1) == 3"), "private(1) == 3")

    def test_nested_cell_argument_leaves_predicate_intact(self):
        self.library("Definition bump (x : Z) := x + 1.")
        text = "PROP[]\nLOCAL[]\nSEP[store(p, bump(bump(a)), signed int)]"
        out = lower_pure(
            text, {"a": 4}, {}, ["Sample"], self.source, self.config, self.record
        )
        atom = assertion_parts(out)[0]["spatial"]
        self.assertTrue(atom.startswith("store(p, "))
        self.assertTrue(atom.endswith(", signed int)"))
        self.assertEqual(pure_terms(atom.split(",")[1].strip() + " == 6"), ["True"])
        self.assertEqual(self.record["pure_expanded"], ["bump"])

    def test_reject_ambiguous_operator_scope(self):
        self.library("Definition mix (x : Z) := x * if x >? 0 then 0 else x + 1.")
        with self.assertRaisesRegex(Unsupported, "unsupported_pure_scope"):
            self.lower("mix(3) == 0")

    def test_ambiguous_providers_and_missing_symbols(self):
        self.library("Definition op (x : Z) := x.")
        self.library("Definition op (x : Z) := x - 1.", "Other")
        p = self.lower("op(4) == 3", modules=("Sample", "Other"))
        self.assertEqual(p, "op(4) == 3")
        self.assertIn("ambiguous", self.record["pure_context_error"])
        self.assertNotIn("pure_expanded", self.record)
        with self.assertRaisesRegex(Unsupported, "unsupported_finite_function"):
            pure_terms(p)
        self.assertEqual(self.lower("missing(1)"), "missing(1)")

    def test_no_capture_or_interpretation_of_unknown_code(self):
        self.library("Definition shift (x : Z) := x - 1.")
        for prefix, prop in (
            ("EX x \n", "shift(x) == 0"),
            ("", "forall (x : Z), shift(x) == 0"),
        ):
            with self.assertRaisesRegex(Unsupported, "binder"):
                self.lower(prop, prefix=prefix, numbers={"x": 1})
        self.library("Definition absval (x : Z) := let x := x in x.")
        with self.assertRaisesRegex(Unsupported, "invalid_pure_binder"):
            self.lower("absval(1) == 1")
        self.library("Definition op (x : Z) := if unknown x then 1 else 2.")
        with self.assertRaisesRegex(Unsupported, "unsupported_pure_condition"):
            self.lower("op(4) == 2")

    def test_reserved_decision_shadowed_by_definition(self):
        self.library("""
            Definition Z_gt_le_dec (x y : Z) := x <? y.
            Definition cmp (x : Z) := if Z_gt_le_dec x 0 then 1 else 0.
        """)
        with self.assertRaisesRegex(Unsupported, "shadowed_pure_primitive"):
            self.lower("cmp(2) == 1")
