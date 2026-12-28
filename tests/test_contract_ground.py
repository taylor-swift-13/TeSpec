"""Check finite support, lexical binding, and inductive saturation on fresh rules."""

import itertools
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from spectest.contract_ground import Ground
from spectest.contract_terms import Terms
from spectest.core import bundled_qcip_root
from spectest.heap_encoding import Unsupported

HEADER = """
Require Import Coq.ZArith.ZArith.
Require Import Coq.Lists.List.
Require Import Coq.Sorting.Permutation.
From AUXLib Require Import ListLib.
From MaxMinLib Require Import MaxMin Interface.
Import ListNotations.
Local Open Scope Z_scope.
"""


class GroundTests(unittest.TestCase):
    def library(self, text, header=HEADER, imports=()):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        (folder / "LocalRules.v").write_text(header + text)
        config = SimpleNamespace(qcip_root=bundled_qcip_root(), include_dirs=[folder])
        return Ground(["LocalRules", *imports], folder / "entry.c", config, {})

    def test_prelude_cannot_shadow_local_definition(self):
        with self.assertRaisesRegex(Unsupported, "ambiguous_prelude_symbol"):
            self.library(
                "Definition increasing (xs : list Z) : Prop := 0 = 0.",
                imports=("AUXLib.ListLib",),
            )

    def test_order_of_nested_indexes(self):
        lib = self.library(r"""
Definition valid (x : list Z) : Prop :=
 forall a b, 0 <= a /\ a < b /\ b < Zlength x -> Znth a x 0 >= Znth b x 0.
Definition width (k : Z) : Z := Z.pow 3 k.
Definition bounded (n k : Z) : Prop :=
 forall i j, 0 <= i /\ 0 <= j /\ j < k /\ i + width j <= n -> i < 2.
""")
        for xs in itertools.product([-2, 0, 1], repeat=3):
            self.assertIs(
                lib.apply("valid", [list(xs)]), list(xs) == sorted(xs, reverse=True)
            )
        self.assertTrue(lib.apply("bounded", [2, 2]))
        self.assertFalse(lib.apply("bounded", [3, 2]))

    def test_membership_and_multiplicity(self):
        lib = self.library(r"""
Definition bag : list Z -> list Z -> Prop := @Permutation Z.
Definition tail (l : list Z) (b : Z) : Prop :=
  Forall (fun x => b < x) (sublist 1 (Zlength l) l).
""")
        self.assertTrue(lib.apply("bag", [[1, 0, 1], [1, 1, 0]]))
        self.assertFalse(lib.apply("bag", [[1, 0, 1], [1, 0, 0]]))
        self.assertTrue(lib.apply("tail", [[1, 4, 3], 2]))
        self.assertFalse(lib.apply("tail", [[3, 2], 2]))

    def test_nested_extrema_project_hidden_coordinates(self):
        lib = self.library(r"""
Definition picks (l : list Z) (a : Z) : Prop :=
 exists j, 0 <= j < Zlength l /\ a = Znth j l 0 /\ j > 0.
Definition least (l : list Z) (a : Z) : Prop :=
 min_value_of_subset Z.le (fun x => picks l x) (fun x => x) a.
""")
        self.assertTrue(lib.apply("least", [[0, 4, 3], 3]))
        self.assertFalse(lib.apply("least", [[0, 4, 3], 0]))
        with self.assertRaises(Unsupported):
            lib.apply("least", [[5], 5])

    def test_sequences_need_finite_support(self):
        lib = self.library(r"""
Definition injective (xs : list Z) : Prop :=
 forall i j, 0 <= i < j -> j < Zlength xs -> Znth i xs 0 <> Znth j xs 0.
Definition sets (n a : Z) : Prop :=
 max_value_of_subset Z.le (fun xs => Forall (fun x => 1 <= x < n) xs /\ injective xs) (fun xs => sum xs) a.
Definition repeats (n a : Z) : Prop :=
 max_value_of_subset Z.le (fun xs => Forall (fun x => 1 <= x < n) xs) (fun xs => sum xs) a.
""")
        self.assertTrue(lib.apply("sets", [4, 6]))
        self.assertFalse(lib.apply("sets", [4, 5]))
        with self.assertRaises(Unsupported):
            lib.apply("repeats", [4, 6])

    def test_product_extremum_uses_both_axes_and_all_guards(self):
        source = r"""
Definition score (n v : Z) : Prop :=
  max_value_of_subset Z.le
    (fun p : Z * Z => let '(a, b) := p in
       0 <= a /\ a < b /\ b <= n /\ b - a <> 1)
    (fun q : Z * Z => let '(x, y) := q in 10 * x + y) v.
"""
        lib = self.library(source)
        self.assertEqual(lib.determine("score", [5, None]), 35)
        self.assertFalse(lib.apply("score", [5, 45]))
        with self.assertRaisesRegex(Unsupported, "empty_ground_extremum"):
            lib.determine("score", [1, None])
        for before, after in [
            ("(x, y)", "(x, x)"),
            ("(a, b)", "(n, b)"),
            (":= p", ":= q"),
            ("Z.le", "Z.ge"),
            ("b <= n", "a <= n"),
        ]:
            with self.subTest(after=after), self.assertRaises(Unsupported):
                self.library(source.replace(before, after)).apply("score", [4, 24])

    def test_distinct_selection_and_integer_map(self):
        lib = self.library(r"""
Definition chosen (n score : Z) : Prop :=
  max_value_of_subset Z.le
    (fun xs => NoDup xs /\ Forall (fun i => 0 <= i < n) xs /\
       forall i j, In i xs -> In j xs -> i <> j -> 2 <= Z.abs (i - j))
    (fun xs => sum (map (fun i => n - i) xs)) score.
Definition norm (xs : list Z) : Z :=
  sum (map (fun x => Z.abs x) xs).
Definition unique (xs : list Z) : Prop := NoDup xs.
""")
        self.assertEqual(lib.determine("chosen", [3, None]), 4)
        self.assertEqual(lib.determine("chosen", [0, None]), 0)
        self.assertEqual(lib.apply("norm", [[-5, 3, 3]]), 11)
        self.assertFalse(lib.apply("unique", [[2, 1, 2]]))
        self.assertTrue(lib.apply("unique", [[2, 1]]))
        with self.assertRaisesRegex(Unsupported, "ground_alphabet_budget"):
            lib.apply("chosen", [7, 16])

    def test_new_primitives_require_lexical_scope(self):
        for name, body in [
            ("NoDup", "NoDup xs"),
            ("map", "map (fun i => i) xs = xs"),
            ("abs", "Z.abs 0 = 0"),
        ]:
            with self.subTest(name=name), self.assertRaises(Unsupported):
                lib = self.library(
                    f"Definition p (xs : list Z) : Prop := {body}.",
                    header="Local Open Scope Z_scope. ",
                )
                lib.apply("p", [[1]])

    def test_all_nonempty_factorizations(self):
        lib = self.library(r"""
Definition blocks (l : list Z) (parts : list (list Z)) : Prop :=
 concat parts = l /\ Forall (fun ys => ys <> []) parts.
Definition count (l : list Z) (k : Z) : Prop :=
 exists parts, blocks l parts /\ Zlength parts = k.
""")
        self.assertTrue(lib.apply("count", [[0, 1, 2], 2]))
        self.assertFalse(lib.apply("count", [[0, 1, 2], 4]))

    def test_extrema_over_factorizations_use_exact_cut_count(self):
        lib = self.library(r"""
Definition score (xs : list Z) (width score : Z) : Prop :=
  exists rows, xs = concat rows /\ rows <> [] /\
    Forall (fun r => r <> []) rows /\ width = Zlength rows /\
    max_value_of_subset Z.le (fun r => In r rows) (fun r => sum r) score.
Definition optimum (v : Z) (xs : list Z) (k : Z) : Prop :=
  min_value_of_subset Z.le (fun s => score xs k s) (fun s => s) v.
""")
        xs = list(range(1, 33))
        for k, expected in ((1, sum(xs)), (2, 275), (len(xs), max(xs))):
            with self.subTest(k=k):
                self.assertEqual(lib.determine("optimum", [None, xs, k]), expected)
                self.assertTrue(lib.apply("optimum", [expected, xs, k]))
        for k in [0, 16, 33]:
            with self.subTest(k=k), self.assertRaises(Unsupported):
                lib.determine("optimum", [None, xs, k])

    def test_solution_projection_checks_the_full_graph(self):
        lib = self.library(r"""
Definition value (l : list Z) (x : Z) : Prop :=
  exists i, 0 <= i < Zlength l /\ i > 0 /\ x = Znth i l 0.
Definition nested (n a : Z) : Prop :=
  (exists a, a = n + 3) /\ a = n - 1.
""")
        self.assertEqual(lib.determine("value", [[8, 2, 2], None]), 2)
        self.assertEqual(lib.determine("nested", [0, None]), -1)
        for args in [([3, 4, 5], None), ([1], None), (None, 3), (None, None)]:
            with self.assertRaises(Unsupported):
                lib.determine("value", args)

    def test_only_verified_single_value_atoms_lower_to_equations(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            config = SimpleNamespace(qcip_root=bundled_qcip_root(), include_dirs=[])
            path = folder / "Metric.v"
            path.write_text(
                HEADER
                + r"""
Definition peak (xs : list Z) (v : Z) : Prop :=
  max_value_of_subset Z.le (fun x => In x xs) (fun x => x) v.
"""
            )
            rec = {}
            rules = Terms({}, ["Metric"], folder / "demo.c", config, rec)
            lists = {"points": ["3", "-9", "7"]}
            self.assertEqual(rules.pure("peak(points, out)", lists), ["out == (7)"])
            self.assertEqual(rec["ground_reductions"], ["peak"])
            for fact, values in [
                ("peak(points, peak)", lists),
                ("peak(points, Zlength)", lists),
                ("peak(points, out)", {"points": ["3", "i"]}),
                ("peak(points, out)", {"points": []}),
            ]:
                with self.subTest(fact=fact), self.assertRaises(Unsupported):
                    rules.pure(fact, values)
            path.write_text(path.read_text().replace("max_value", "min_value"))
            with self.assertRaises(Unsupported):
                rules.pure("peak(points, out)", lists)

    def test_closed_inductive_relation_requires_saturation(self):
        lib = self.library(r"""
Inductive Walk (n : Z) : Z -> Z -> Prop :=
 | start : Walk n 0 7
 | next : forall i j, i < n -> Walk n i j -> Walk n (i + 1) (j - 2).
Definition end_at (n ans : Z) : Prop :=
 forall v, Walk n n v -> v = ans.
""")
        self.assertTrue(lib.apply("Walk", [3, 2, 3]))
        self.assertFalse(lib.apply("Walk", [2, 3, 1]))
        self.assertTrue(lib.apply("end_at", [3, 1]))
        self.assertFalse(lib.apply("end_at", [3, 0]))
        with self.assertRaises(Unsupported):
            lib.apply("end_at", [100, 0])

    def test_empty_support_and_lexical_shadowing(self):
        lib = self.library(r"""
Definition nested (i : Z) : Prop :=
  (forall i, 0 <= i < 2 -> i < 2) /\ i = 4.
Definition vacuous (n : Z) : Prop := forall i, 0 <= i < n -> False.
Definition feasible (n : Z) : Prop := exists i, 0 <= i < n.
""")
        self.assertTrue(lib.apply("nested", [4]))
        self.assertFalse(lib.apply("nested", [3]))
        self.assertTrue(lib.apply("vacuous", [0]))
        self.assertFalse(lib.apply("feasible", [0]))
        with self.assertRaises(Unsupported):
            lib.apply("nested", [[4]])
        with self.assertRaises(Unsupported):
            lib.apply("nested", [True])

    def test_syntax_does_not_authorize_external_primitives(self):
        lib = self.library(
            "Definition cost (l : list Z) : Z := sum l.",
            header="Local Open Scope Z_scope. ",
        )
        with self.assertRaisesRegex(Unsupported, "unverified_ground_list"):
            lib.apply("cost", [[3]])

    def test_scope_restrictions(self):
        with self.assertRaises(Unsupported):
            self.library("Definition Znth (n : Z) : Z := 0.")
        with self.assertRaises(Unsupported):
            self.library('Notation "bogus" := 0.')
        lib = self.library("Definition step (n : Z) : Z := n + 1.", header="")
        with self.assertRaises(Unsupported):
            lib.apply("step", [1])
        lib = self.library(
            "Definition bad (n : Z) : Prop := forall x, x < n -> x <= 0."
        )
        with self.assertRaises(Unsupported):
            lib.apply("bad", [0])
