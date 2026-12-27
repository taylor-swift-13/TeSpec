"""Dependencies need checked clauses for every possible output size."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from spectest.contract_dependencies import infer_dependencies
from spectest.contract_order import order_keys
from spectest.contract_products import Products
from spectest.core import bundled_qcip_root

HEADER = r"""
Require Import Coq.ZArith.ZArith.
Require Import Coq.Lists.List.
Require Import Coq.Sorting.Permutation.
Require Import AUXLib.ListLib.
Local Open Scope Z_scope.
Definition stable (u v : list Z) (a b : Z) : Prop :=
 Zlength u = Zlength v /\ forall t, 0 <= t < Zlength u ->
 t < a \/ b < t -> Znth t v 0 = Znth t u 0.
"""
DIRECT = """
Definition sorted (u : list Z) (a b : Z) : Prop :=
 forall i j, a <= i -> i <= j -> j <= b -> Znth i u 0 <= Znth j u 0.
"""
FOLD = r"""
Definition divides (u : list Z) (a b p : Z) : Prop :=
 a <= p <= b /\
 Forall (fun k => k < Znth p u 0) (sublist a p u) /\
 Forall (fun k => Znth p u 0 <= k) (sublist (p + 1) (b + 1) u).
Inductive sorted (u : list Z) (a b : Z) : Prop :=
 | base : a >= b -> sorted u a b
 | join : forall m, a <= m <= b -> divides u a b m ->
 sorted u a (m - 1) -> sorted u (m + 1) b -> sorted u a b.
"""
FACTS = ["Permutation(src,dst)", "stable(src,dst,i,j)", "sorted(dst,i,j)"]


class OrderTests(unittest.TestCase):
    def interpret(self, program, facts=FACTS, entry=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Example.v").write_text(program)
            record = {}
            rules = SimpleNamespace(
                context=(
                    ["Example"],
                    root / "unit.c",
                    SimpleNamespace(qcip_root=bundled_qcip_root(), include_dirs=[root]),
                    record,
                ),
                entry_facts=entry,
            )
            infer_dependencies(*rules.context)
            return order_keys(rules, facts)

    def test_equal_exterior_and_determined_interior(self):
        self.assertEqual(
            self.interpret(HEADER + DIRECT),
            [("ordered_interval:sorted", ("src", "i", "j"), "dst")],
        )
        self.assertTrue(
            self.interpret(HEADER + DIRECT.replace("0 <= Znth", "0 > Znth"))
        )
        self.assertFalse(
            self.interpret(HEADER + DIRECT, [*FACTS[:2], "sorted(dst,j,i)"])
        )
        self.assertFalse(self.interpret(HEADER + DIRECT, FACTS[1:]))
        self.assertTrue(self.interpret(HEADER + DIRECT.replace("i <= j", "i < j")))
        self.assertFalse(self.interpret(HEADER + DIRECT.replace("i <= j", "i = j")))
        self.assertFalse(self.interpret(HEADER + DIRECT.replace("i j,", "i u,")))

    def test_rebound_indices_do_not_compare_the_original_pair(self):
        body = DIRECT.replace(
            "Znth i u 0 <= Znth j u 0",
            "let i := 0 in let j := 0 in (Znth i u 0) <= (Znth j u 0)",
        )
        self.assertFalse(self.interpret(HEADER + body))

    def test_inductive_partition_uses_every_child(self):
        self.assertTrue(self.interpret(HEADER + FOLD))
        self.assertFalse(
            self.interpret(HEADER + FOLD.replace("sorted u a (m - 1) ->", ""))
        )
        self.assertFalse(
            self.interpret(HEADER + FOLD.replace("sublist a p u", "sublist b p u"))
        )
        self.assertFalse(self.interpret(HEADER + FOLD.replace("a >= b ->", "")))

    def test_scalar_projection_must_distinguish_whole_product(self):
        def check(cmp):
            lib = Products()
            lib.declare(
                [
                    "Local Open Scope Z_scope",
                    "Record Node : Type := New { major : Z; minor : Z }",
                    "Definition le (a b : Node) : Prop := " + cmp,
                    "Definition canon (xs : list Node) : Prop := forall i j, 0 <= i -> i <= j -> j < Zlength xs -> le (Znth i xs empty) (Znth j xs empty)",
                ]
            )
            rules = SimpleNamespace(_order_scope=(lib, [], {}), context=({},))
            return order_keys(rules, ["Permutation(a,b)", "canon(b)"])

        self.assertTrue(
            check(r"major a < major b \/ (major a = major b /\ minor a <= minor b)")
        )
        self.assertFalse(check("major a <= major b"))
        self.assertFalse(check("major a * major a <= major b * major b"))

    def test_guarded_order_needs_shared_existence(self):
        program = (
            HEADER
            + DIRECT
            + r"""
Definition relates (x y : list Z) : Prop := x = y.
Definition source (x : list Z) : Prop := exists w, relates x w.
Definition target (x y : list Z) (a b : Z) : Prop :=
 forall w, relates x w -> Permutation w y /\ stable w y a b /\ sorted y a b.
"""
        )
        facts = ["relates(z,x)", "target(x,y,a,b)"]
        self.assertTrue(self.interpret(program, facts, ["source(x)"]))
        self.assertFalse(self.interpret(program, facts, ["source(z)"]))
        self.assertFalse(self.interpret(program, facts))
        self.assertFalse(
            self.interpret(
                program.replace(
                    "exists w, relates x w", "exists w, False \\/ relates x w"
                ),
                facts,
                ["source(x)"],
            )
        )

    def test_unverified_shadow_fails_closed(self):
        self.assertFalse(
            self.interpret(HEADER + "Definition Znth (k : Z) : Z := k." + DIRECT)
        )
        self.assertFalse(
            self.interpret(HEADER.replace("Local Open Scope Z_scope.", "") + DIRECT)
        )
