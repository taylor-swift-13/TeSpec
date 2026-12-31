"""Kernel tests for shared output witnesses and permutations of mixed runs."""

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
From Coq Require Import Sorting.Sorted Sorting.Permutation.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.

Definition packet (xs : list Z) := (xs ++ (7 :: 8 :: nil))%list.
Definition sealed (xs : list Z) := True /\ (nil ++ xs)%list = (42 :: nil)%list.
Definition frame := forall p xs, sealed xs ->
  IntArray.full p 1 xs |-- IntArray.full p 1 (42 :: nil).

Definition mixed := 28 # Int |-> 8 ** 24 # Int |-> 7 **
   16 # Char |-> 1 ** 20 # Int |-> 42 ** 12 # Ptr |-> 20
   |-- EX xs : list Z, “ sealed xs ” &&
       12 # Ptr |-> 20 ** IntArray.full 20 3 (packet xs) ** 16 # Char |-> 1.

Definition alternatives (x y : Z) :=
  (exists i : Z, 0 <= i < 2 /\ i = x /\ y = i+1) \/ (True /\ y = 0).
Definition impossible := forall y, y <> 0 -> alternatives 3 y ->
  emp |-- “ False ” && emp.

Definition chosen (xs : list Z) (i v : Z) :=
  0 < i < Zlength xs /\ v = Znth i xs 0 /\ v > 0.
Definition pair_result n := exists i j x y,
  chosen (1 :: 3 :: nil) i x /\ chosen (2 :: 5 :: nil) j y /\ x+y = n.
Definition fields := emp |-- “ pair_result 8 ” && emp.

Definition parts (rows : list (list Z)) := exists u v,
  rows = (u :: v :: nil)%list /\ u <> nil /\ v <> nil /\
  (3 :: 4 :: nil)%list = (u ++ v)%list.
Definition nested := emp |-- “ exists rows, parts rows /\
  List.concat rows = (3 :: 4 :: nil)%list ” && emp.

Definition view := forall xs : list Z,
  Permutation (7 :: 2 :: nil) (sublist 0 2 xs) ->
  Sorted Z.le (sublist 0 2 xs) ->
  emp |-- EX ys : list Z, “ 2 = Zlength ys ” &&
    “ sublist 0 (Zlength ys) xs = ys ” && “ List.hd 0 ys = 2 ” && emp.

Definition ordered_pair x y := 2 <= x < y /\ y < 6.
Definition triangle := emp |-- “ forall i j, 1 <= i < j -> j < 5 ->
  exists x y, ordered_pair x y /\ x = i + 1 /\ y = j + 1 ” && emp.
"""

_CHECKS = r"""
Goal forall a b c : Assertion, a ** b ** c |-- c ** (a ** b).
Proof. intros. exit_permute. Qed.
Goal forall a b c : Assertion, a ** b ** c |-- c ** (a ** a).
Proof. intros. Fail solve [exit_permute]. Abort.
Goal forall a b : Assertion, a ** b |-- b.
Proof. intros. Fail solve [exit_permute]. Abort.
Goal forall a b : Assertion, a ** b |-- (“ 1 = 2 ” && b) ** a.
Proof. intros. Fail solve [exit_permute]. Abort.
Goal 12 # Int |-> 3 ** 16 # Ptr |-> 8 |-- 16 # Int |-> 8 ** 12 # Int |-> 3.
Proof. Fail solve [exit_permute]. Abort.
Goal 28 # Int |-> 0 ** 24 # Int |-> 7 ** 20 # Int |-> 42
   |-- EX xs : list Z, “ sealed xs ” && IntArray.full 20 3 (packet xs).
Proof. Fail solve [guided_return]. Abort.
Goal forall y, y <> 0 -> alternatives 1 y -> emp |-- “ False ” && emp.
Proof. Fail solve [guided_return]. Abort.
Goal exists i x, chosen (1 :: 3 :: nil) i x /\ x = 2.
Proof. Fail solve [exit_fields ltac:(exit_closed)]. Abort.
Goal exists x y, ordered_pair x y /\ x = 5.
Proof. Fail solve [exit_reflect_bounded]. Abort.
Goal exists rows, parts rows /\ List.concat rows = (4 :: 3 :: nil)%list.
Proof. Fail solve [unshelve exit_sequence]. Abort.
"""


class ExitPermutationTests(unittest.TestCase):
    def test_every_guard_and_every_occurrence_is_checked(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        roots = ["frame", "mixed", "impossible", "fields", "nested", "view", "triangle"]
        program = bound_post_program(roots, [], {}, {}, guided=True)
        program = program.replace("Lemma checked_0 :", _CHECKS + "Lemma checked_0 :")
        manifest = {
            "files": {"goal": "ExitPermutation.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        log = _compile_original(
            manifest,
            None,
            _SOURCE.encode(),
            program,
            time.monotonic() + 35,
        )
        _verified_assumptions(log, len(roots))
