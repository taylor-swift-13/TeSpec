"""Check specialization, finite guard elimination and the surviving footprint."""

import os
import shutil
import subprocess
import time
import unittest

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import _verified_assumptions
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root

_SOURCE = r"""From SimpleC.Verification Require Import VCPrelude.
From Coq Require Import Sorting.Permutation.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.

Definition law (R : Z -> Z -> Prop) (f : Z -> Z) (y : Z) :=
  forall i, R i y -> f y = i + 10.
Definition forward := forall R f x y, law R f y -> R x y ->
  emp |-- “ f y = x + 10 ”.
Definition backward := forall (R : Z -> Z -> Prop) (f : Z -> Z) x y,
  (forall j, R x j -> f x = j + 10) -> R x y ->
  emp |-- “ f x = y + 10 ”.

Definition descending (xs : list Z) :=
  forall i j, 0 <= i < j -> j < Zlength xs -> Znth j xs 0 <= Znth i xs 0.
Definition tied (xs : list Z) :=
  forall i j, 0 <= i < j -> j < Zlength xs ->
    Z.rem (Znth i xs 0) 2 = Z.rem (Znth j xs 0) 2.
Definition repeated := forall ys, descending ys ->
  Permutation ys (3 :: 1 :: 3 :: nil) ->
  emp |-- “ ys = (3 :: 3 :: 1 :: nil)%list ”.
Definition slice := forall ys, descending (sublist 1 3 ys) ->
  Permutation (2 :: 6 :: nil) (sublist 1 3 ys) ->
  emp |-- “ Znth 1 ys 0 = 6 ” && “ Znth 2 ys 0 = 2 ”.

Definition join_cells (last : Z) := forall p,
  IntArray.full p 2 (5 :: 7 :: nil) ** (p + 8) # Int |-> last
  |-- EX xs : list Z, “ Zlength xs = 2 ” &&
      IntArray.full p (Zlength xs + 1) (xs ++ 9 :: nil).
Definition joined := Eval cbv beta delta [join_cells] in (join_cells 9).
"""

_CHECKS = r"""
Goal forall R f x y z, law R f y -> R x z -> f y = x + 10.
Proof. intros. Fail solve [exit_instance]. Abort.
Goal forall ys, tied ys -> Permutation (2 :: 4 :: nil) ys -> ys = (2 :: 4 :: nil)%list.
Proof. intros. Fail progress exit_restrict. Abort.
Goal forall ys, sublist 1 3 ys = (2 :: 6 :: nil)%list -> Znth 3 ys 0 = 0.
Proof. intros. Fail progress exit_project. Abort.
Goal join_cells 8.
Proof. unfold join_cells. Fail solve [guided_return]. Abort.
"""


class RelationGuardTests(unittest.TestCase):
    def test_witnesses_require_an_applicable_law_or_a_checked_cover(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        roots = ["forward", "backward", "repeated", "slice", "joined"]
        program = bound_post_program(roots, [], {}, {}, guided=True)
        program = program.replace("Lemma checked_0 :", _CHECKS + "Lemma checked_0 :")
        manifest = {
            "files": {"goal": "RelationGuards.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        log = _compile_original(
            manifest, None, _SOURCE.encode(), program, time.monotonic() + 35
        )
        _verified_assumptions(log, len(roots))
