"""Check constructive lower bounds independently of a benchmark predicate."""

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
From Coq Require Import Strings.String.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.

Definition visible xs := List.firstn 2 xs = (8 :: 9 :: nil)%list /\ List.last xs 0 = 1.
Definition span := emp |-- “ forall xs, visible xs -> 3 <= Zlength xs ” && emp.

Inductive itinerary := Stop | Fork (label : Z) (l r : itinerary).
Fixpoint trace t := match t with
  | Stop => nil
  | Fork k l _ => k :: trace l
  end.
Fixpoint cost t := match t with
  | Stop => O
  | Fork _ l _ => S (S (cost l))
  end.
Definition required t := List.firstn 2 (trace t) = (12 :: 7 :: nil)%list /\
                         List.last (trace t) 0 = 19.
Definition optimal := emp |-- “ forall t, required t -> 6 <= Z.of_nat (cost t) ” && emp.
Definition cutoff := emp |-- “ forall n, Nat.min 3 n = 3%nat -> (3 <= n)%nat ” && emp.

Definition code s := String.prefix "AB"%string s = true /\
  String.get 1 s = String.get (String.length s - 2)%nat s.
Definition size := emp |-- “ forall s, code s -> (3 <= String.length s)%nat ” && emp.
(* Recover both coordinates once, then prove a universally quantified
   relation at those coordinates before considering other assignments. *)
Definition envelope (a b : Z) :=
  forall x y, List.In x (3 :: 4 :: nil) -> List.In y (6 :: 8 :: nil) ->
    a <= y - x <= b.
Definition fixed_coordinates := emp |-- “ exists a b,
  (a :: b :: nil)%list = (2 :: 5 :: nil)%list /\ envelope a b ” && emp.
Definition safe n := 0 <= n /\ forall i, 0 <= i < n -> i < 2.
Definition rejected := safe 3 -> emp |-- “ False ” && emp.
Definition required_guard := ~ safe 2 -> emp |-- “ False ” && emp.
"""

_CHECKS = r"""
Goal forall xs, visible xs -> 4 <= Zlength xs.
Proof. Fail solve [exit_lower_bound]. Abort.
Goal exists xs, visible xs /\ Zlength xs < 4.
Proof. exists (8 :: 9 :: 1 :: nil)%list; split; [split;reflexivity|reflexivity]. Qed.
Goal forall t, required t -> 7 <= Z.of_nat (cost t).
Proof. Fail solve [exit_lower_bound]. Abort.
Goal exists t, required t /\ Z.of_nat (cost t) < 7.
Proof. exists (Fork 12 (Fork 7 (Fork 19 Stop Stop) Stop) Stop).
       split; [split;reflexivity|reflexivity]. Qed.
Goal forall s, code s -> (4 <= String.length s)%nat.
Proof. Fail solve [exit_lower_bound]. Abort.
Goal code "ABC"%string /\ (String.length "ABC"%string < 4)%nat.
Proof. split; [split;reflexivity|constructor]. Qed.
Goal ~ envelope 2 4.
Proof.
  intro H. specialize (H 3 8). cbn in H. intuition lia.
Qed.
Goal safe 2 -> False.
Proof. intro. Fail solve [exit_impossible]. Abort.
Goal ~ safe 3 -> False.
Proof. intro. Fail solve [exit_impossible]. Abort.
Goal forall n, safe n -> False.
Proof. intros. Fail solve [exit_impossible]. Abort.
"""


class RankTests(unittest.TestCase):
    def test_short_candidates_and_both_guard_polarities(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        roots = ["span", "optimal", "cutoff", "size", "rejected", "required_guard", "fixed_coordinates"]
        program = bound_post_program(roots, [], {}, {}, guided=True)
        program = program.replace("Lemma checked_0 :", _CHECKS + "Lemma checked_0 :")
        manifest = {
            "files": {"goal": "ExitRank.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        log = _compile_original(
            manifest, None, _SOURCE.encode(), program, time.monotonic() + 35
        )
        _verified_assumptions(log, len(roots))
