"""Check finite support, lexical binding, and inductive saturation on fresh rules."""

import itertools
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from spectest.contract_ground import Ground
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

    def test_all_nonempty_factorizations(self):
        lib = self.library(r"""
Definition blocks (l : list Z) (parts : list (list Z)) : Prop :=
 concat parts = l /\ Forall (fun ys => ys <> []) parts.
Definition count (l : list Z) (k : Z) : Prop :=
 exists parts, blocks l parts /\ Zlength parts = k.
""")
        self.assertTrue(lib.apply("count", [[0, 1, 2], 2]))
        self.assertFalse(lib.apply("count", [[0, 1, 2], 4]))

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
