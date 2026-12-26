"""Functional dependencies must survive changes of names but not of meaning."""

import unittest
from itertools import pairwise, product
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import z3

from spectest.contract_dependencies import branch_dependencies, infer_dependencies
from spectest.contract_library import load_reduction
from spectest.contract_quotient import Quotient
from spectest.contract_terms import Terms
from spectest.core import bundled_qcip_root
from spectest.heap_encoding import Unsupported

HEADER = """
Require Import Coq.ZArith.ZArith.
Require Import Coq.Lists.List.
Local Open Scope Z_scope.
"""

FOLD = r"""
Require Import Coq.Sorting.Permutation.
Definition bag : list Z -> list Z -> Prop := @Permutation Z.
Fixpoint step (x : Z) (xs : list Z) : Prop :=
  match xs with
  | nil => True
  | y :: tail => x <= y /\ step y tail
  end.
Definition acceptable (zs : list Z) : Prop :=
  match zs with
  | nil => True
  | head :: tail => step head tail
  end.
"""

ELEMENTS = r"""
From AUXLib Require Import ListLib.
Definition link (x k z : Z) : Prop := z = k + x.
Definition columns (x : Z) (result : list Z) (n : Z) : Prop :=
  0 <= n /\ Zlength result = n /\
  (forall k, 0 <= k < n -> link x k (Znth k result 0) /\ True).
"""


class DependencyTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = SimpleNamespace(
            include_dirs=[self.root], qcip_root=bundled_qcip_root()
        )

    def analyze(self, text):
        (self.root / "Rules.v").write_text(HEADER + text)
        self.report = {}
        self.result = infer_dependencies(
            ["Rules"], self.root / "program.c", self.config, self.report
        )
        self.info = self.report.get("functional_dependencies", {})
        return self.result

    def test_facts_inside_a_literal_are_not_asserted(self):
        fd = self.analyze(r"""
        Import ListNotations.
        Definition r (x y : Z) : Prop :=
          List.length [True /\ y = x /\ True] = S O.
        """)
        self.assertEqual(fd, {})

    def test_graph_and_composition_have_no_converse(self):
        fd = self.analyze(r"""
        Definition A (u r : Z) : Prop := r = u * u.
        Definition B (y u : Z) : Prop := True /\ (A (u + 1) y /\ 0 <= y).
        """)
        self.assertEqual(fd, {"A": [((0,), 1)], "B": [((1,), 0)]})
        self.assertEqual(self.info["rules"][-1]["rule"], "composition:A")
        self.assertTrue(self.info["definitions"]["Rules"])

    def test_negation_disjunction_binders_and_feedback_are_not_graphs(self):
        for body in (
            r"(x = y) -> False",
            r"x = y \/ True",
            r"x = y /\ True \/ True",
            r"~ x = y",
            r"y = y + x",
            r"exists w, y = w",
            r"True /\ forall x, True -> y = x \/ True",
            r"True /\ ((x = y) -> False)",
            r"y = x <-> True",
            r"if Z.eq_dec y 0 then True else y = x",
        ):
            with self.subTest(body=body):
                self.assertEqual(
                    self.analyze(f"Definition R (x y : Z) : Prop := {body}."), {}
                )

    def test_extremal_value_requires_a_fixed_measure_and_domain(self):
        header = "From MaxMinLib Require Import MaxMin.\n"
        decl = """Definition measure (x v : Z) : Prop :=
            max_value_of_subset Z.le (fun w => w <= x) (fun w => w) v."""
        self.assertEqual(self.analyze(header + decl), {"measure": [((0,), 1)]})
        self.assertIn("MaxMinLib.MaxMin", self.info["definitions"])
        for bad in (
            decl.replace("w <= x", "w <= v"),
            decl.replace("=> w) v", "=> v) v"),
            decl.replace("Z.le", "Z.lt"),
        ):
            self.assertEqual(self.analyze(header + bad), {})
        self.assertEqual(self.analyze(decl), {})

    def test_pointwise_needs_a_fixed_domain_and_every_coordinate(self):
        arrow = ((0, 2), 1)
        self.assertIn(arrow, self.analyze(ELEMENTS)["columns"])
        for bad in (
            ELEMENTS.replace("0 <= k", "1 <= k"),
            ELEMENTS.replace("Zlength result = n", "Zlength result >= n"),
            ELEMENTS.replace("Znth k", "Znth n"),
            ELEMENTS.replace("link x k", "link (Znth n result 0) k"),
            ELEMENTS.replace("k < n", "k < x"),
            ELEMENTS.replace("k < n ->", "k < n -> k <> x ->"),
            ELEMENTS.replace(
                "forall k, 0 <= k < n -> link x k (Znth k",
                "forall x, 0 <= x < n -> link x x (Znth x",
            ),
        ):
            self.assertNotIn(arrow, self.analyze(bad).get("columns", []))

    def test_compose_a_renamed_fold_with_multiset_equality(self):
        for direction in ("<", "<=", ">", ">="):
            self.analyze(FOLD.replace("<=", direction))
            self.assertEqual(self.info["order"], {"acceptable": direction})
            facts = ["bag(xs,ys)", "acceptable(ys)"]
            self.assertEqual(
                branch_dependencies(facts, self.report),
                [("ordered_multiset:" + direction, ("xs",), "ys")],
            )
            for fact in facts:
                self.assertEqual(branch_dependencies([fact], self.report), [])
            seen = {}
            for values in product(range(3), repeat=3):
                if all(
                    {"<": x < y, "<=": x <= y, ">": x > y, ">=": x >= y}[direction]
                    for x, y in pairwise(values)
                ):
                    key = tuple(sorted(values))
                    self.assertEqual(values, seen.setdefault(key, values))

    def test_fold_must_compare_neighbors_and_have_no_hidden_guard(self):
        for bad in (
            FOLD.replace("step y tail", "step x tail"),
            FOLD.replace("step y tail", "step y tail /\\ x <> 0"),
            FOLD.replace("x <= y", "x <= x"),
            FOLD.replace("x <= y", "x <> y"),
            FOLD.replace("nil => True", "nil => False"),
            FOLD.replace("step head tail", "step 0 tail"),
        ):
            self.analyze(bad)
            self.assertNotIn("acceptable", self.info["order"])

    def test_import_collision_invalidates_both_upper_and_lower_views(self):
        (self.root / "Rules.v").write_text(
            HEADER + "Definition increasing (xs : list Z) : Prop := xs = nil."
        )
        for modules in (["Rules", "AUXLib.ListLib"], ["AUXLib.ListLib", "Rules"]):
            report = {}
            context = (modules, self.root / "p.c", self.config, report)
            self.assertEqual(infer_dependencies(*context), {})
            self.assertNotIn("functional_dependencies", report)
            self.assertIn("ambiguous_prelude_symbol", report["dependency_error"])
            with self.assertRaisesRegex(Unsupported, "ambiguous_prelude_symbol"):
                load_reduction(*context, {}, pure=True)

    def test_local_shadowing_blocks_library_meaning(self):
        self.analyze("""From AUXLib Require Import ListLib.
                        Definition increasing (x : list Z) : Prop := True.""")
        self.assertNotIn("increasing", self.info["order"])
        (self.root / "ListLib.v").write_text("Definition ignored := 0.")
        self.assertEqual(self.analyze(ELEMENTS), {})
        self.assertIn("shadowed_dependency", self.report["dependency_error"])

    def test_only_opaque_non_effectful_proofs_are_ignored(self):
        good = "Lemma p : True. Proof. exact I. Qed."
        self.analyze(FOLD + good)
        self.assertIn("acceptable", self.info["order"])
        for bad in (
            good.replace("Qed", "Admitted"),
            good.replace("Qed", "Defined"),
            good.replace("exact I", "Local Notation foo := True. exact I"),
            good.replace("exact I", "Import Other. exact I"),
            good.replace("Qed.", ""),
            "Axiom bad : False.",
        ):
            self.analyze(FOLD + bad)
            self.assertNotIn("functional_dependencies", self.report)

    def test_upper_bound_identifies_only_forced_equal_results(self):
        def upper(text, facts):
            (self.root / "Rules.v").write_text(HEADER + text)
            terms = Terms({}, ["Rules"], self.root / "program.c", self.config, {})
            post = {
                "return_type": "int",
                "return_binder": {"symbol": "r"},
                "result": "r",
                "ensure": [
                    {"exists": [], "text": f"PROP[{fact}]\nLOCAL[]\nSEP[]\n"}
                    for fact in facts
                ],
            }
            solver = z3.Solver()
            solver.add(Quotient({"x"}, {}, terms).necessary(post, "return", {}, None))
            return solver.check()

        graph = "Definition A (x r: Z) : Prop := r = x * x."
        self.assertEqual(upper(graph, ["A(x,r)"]), z3.unsat)
        self.assertEqual(upper(graph, ["A(x,r)", "A(1,r)"]), z3.sat)
        self.assertEqual(upper(graph, ["A(x,r)", "r == 1"]), z3.sat)
        self.assertEqual(upper(graph.replace("r =", "r >="), ["A(x,r)"]), z3.sat)
        graph += " Definition B (x r: Z) : Prop := r = x + 1."
        self.assertEqual(upper(graph, ["A(x,r)", "B(x,r)"]), z3.sat)

    def test_old_receipts_and_spelling_do_not_license_a_rule(self):
        self.analyze(FOLD)
        self.assertIn("acceptable", self.info["order"])
        (self.root / "Rules.v").write_text(
            HEADER + "Definition acceptable (l:list Z): Prop := True."
        )
        infer_dependencies(["Rules"], self.root / "program.c", self.config, self.report)
        self.assertEqual(
            branch_dependencies(["Permutation(x,y)", "acceptable(y)"], self.report), []
        )
        self.assertEqual(self.report["functional_dependencies"]["order"], {})

    def test_opaque_qcp_tactics_keep_computational_declarations(self):
        text = (
            FOLD
            + r"""
        Lemma witness : forall x : Z, let y := x in exists z, z = y.
        Proof. Intros x. Exists x. reflexivity. Qed.
        """
        )
        self.analyze(text)
        self.assertIn("acceptable", self.info["order"])
        for step in (
            "Intros_p H. 2: { Local Open Scope list. }",
            "Intros H. Notation dup := True.",
            "Intros_p H. Declare Scope fresh.",
        ):
            self.analyze(text.replace("Intros x.", step))
            self.assertEqual(
                self.report.get("dependency_error"), "unsafe_dependency_proof"
            )

    def test_unrelated_import_preserves_completed_but_not_open_folds(self):
        (self.root / "One.v").write_text(HEADER + FOLD)
        (self.root / "Two.v").write_text(HEADER + "Require Import One.")
        info = {}
        infer_dependencies(["One", "Two"], self.root / "prog.c", self.config, info)
        self.assertEqual(info["functional_dependencies"]["order"], {"acceptable": "<="})
        text = FOLD.replace(
            "Definition acceptable",
            "Require Import Coq.Bool.Bool. Definition acceptable",
        )
        self.analyze(text)
        self.assertEqual(self.info["order"], {})

    def test_ambiguous_alias_and_shadowed_prelude_are_rejected(self):
        (self.root / "One.v").write_text(HEADER + FOLD)
        (self.root / "Two.v").write_text(HEADER + FOLD.replace(" <= ", " >= "))
        info = {}
        self.assertEqual(
            infer_dependencies(["One", "Two"], self.root / "prog.c", self.config, info),
            {},
        )
        self.assertEqual(info["dependency_error"], "ambiguous_dependency_name")
        self.analyze(FOLD + "From AUXLib Require Import ListLib.")
        self.assertEqual(self.report["dependency_error"], "late_dependency_prelude")
        (self.root / "Permutation.v").write_text("Definition dummy := True.")
        self.analyze(FOLD)
        self.assertEqual(self.report["dependency_error"], "shadowed_dependency_prelude")
