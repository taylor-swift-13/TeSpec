"""Original-VC proofs for nested observations and shared existential choices."""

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

Fixpoint runs (ps : list Z) (vs : list (list Z)) : Assertion :=
  match ps, vs with
  | p :: more, xs :: tail =>
     IntArray.full p (Zlength xs) xs ** runs more tail
  | _, _ => emp
  end.

Definition indirect (last : Z) := forall p q : Z,
  (q + 4) # Int |-> 6 ** q # Int |-> 3 ** IntArray.full p 1 (1 :: nil)
  |-- EX vs : list (list Z),
    “ List.concat vs = (1 :: 3 :: last :: nil)%list ” && runs (p :: q :: nil) vs.

Definition readback := Eval cbv beta delta [indirect] in (indirect 6).

Definition directory (p n : Z) (rows : list (list Z)) : Assertion :=
  EX ps : list Z, “ Zlength ps = n /\ Zlength rows = n ” &&
  PtrArray.full p n ps ** runs ps rows.

(* Only the second occurrence of true satisfies both guards. *)
Definition terminal (x : bool) :=
  exists l r, (true :: false :: true :: nil)%list = List.app l (x :: r) /\
              l <> nil /\ r = nil.
Definition selected (out : bool) := exists x, terminal x /\ Some out = Some x.

Definition composite (v : Z) := forall p : Z,
  48 # Int |-> 11 ** (p + 4) # Int |-> 9 ** 24 # Ptr |-> 48 **
  ((p + 1 * sizeof(INT)) + 4) # Int |-> 3 ** p # Int |-> 1
  |-- EX ys : list Z, “ List.rev ys = (3 :: 9 :: 1 :: nil)%list ” &&
      “ selected true ” && IntArray.full p 3 ys **
      directory 24 1 ((v :: nil) :: nil).
Definition nested := Eval cbv beta delta [composite] in (composite 11).

Definition region := 20 # Int |->_ ** 16 # Int |->_ ** 12 # Int |-> 9
  |-- EX p : Z, “ p = 8 + 4 ” &&
      p # Int |-> 9 ** IntArray.undef_seg p 1 3.

Definition branches := 16 # Int |-> 2 ** 4 # Char |-> 6
  |-- (8 # Int |-> 2 || 16 # Int |-> 2) ** 4 # Char |-> 6.

Definition collection := emp |-- EX ys : list (list Z),
  “ ((5 :: nil) :: nil)%list = ys ” && “ List.concat ys = (5 :: nil)%list ” && emp.

Definition residue (a : Z) := exists rest : list Z,
   Permutation ((7 :: 7 :: nil) ++ rest) (7 :: 2 :: a :: 7 :: nil) /\
   (forall x y : Z, List.In x (7 :: 7 :: nil) -> List.In y rest -> y < x).

Definition graph (xs : list (Z * Z)) := xs = ((8, 9) :: (4, 2) :: nil)%list.

Definition relations := emp |--
  “ residue 4 ” &&
  “ exists xs, graph xs /\ List.map (@fst Z Z) xs = (8 :: 4 :: nil)%list ” &&
  “ exists (v : Z) (i : nat),
     Some 8 = Some v /\ (i < 3)%nat /\ List.nth_error (0 :: 2 :: 8 :: nil) i = Some v ” &&
  “ forall i x, (i < 2)%nat ->
       List.nth_error (5 :: 7 :: nil) i = Some x -> x <> 0 ” &&
  “ List.Forall2 (fun a b : Z => exists i : Z, 0 <= i < 3 /\ a + i = b)
     (3 :: 1 :: nil) (5 :: 2 :: nil) ” && emp.
"""

_CHECKS = r"""
Goal selected true.
Proof. solve [exit_pivot]. Qed.
Goal selected false.
Proof. Fail solve [exit_pivot]. Abort.
Goal composite 12.
Proof. unfold composite. Fail solve [guided_return]. Abort.
Goal 24 # Ptr |-> 48 ** 48 # Int |-> 11
  |-- directory 24 1 ((11 :: nil) :: nil).
Proof. progress exit_nested_view; exit_reduce; exit_reduce; exit_permute. Qed.
(* runs stops at the shorter list. Only the length guard rules out the extra row. *)
Goal 24 # Ptr |-> 48 ** 48 # Int |-> 11
  |-- directory 24 1 ((11 :: nil) :: (22 :: nil) :: nil).
Proof. Fail solve [guided_return]. Abort.
Goal 24 # Ptr |-> 48 ** 48 # Int |-> 11 ** 56 # Int |-> 0
  |-- directory 24 1 ((11 :: nil) :: nil).
Proof. Fail solve [guided_return]. Abort.
Goal indirect 4.
Proof. unfold indirect. Fail solve [guided_return]. Abort.
Goal 16 # Int |-> 2 ** 4 # Char |-> 6
  |-- (8 # Int |-> 2 || 16 # Ptr |-> 2) ** 4 # Char |-> 6.
Proof. Fail solve [guided_return]. Abort.
Goal 20 # Int |->_ ** 12 # Int |->_
   |-- EX p : Z, IntArray.undef_seg p 0 3.
Proof. Fail solve [guided_return]. Abort.
Goal 4 # Int |-> 5 |-- (“ 0 = 1 ” && emp) ** 4 # Int |-> 5.
Proof. Fail solve [guided_return]. Abort.
Goal residue 7.
Proof. unfold residue. Fail solve [exit_relation]. Abort.
Goal exists rest : list Z,
  Permutation ((4 :: 4 :: nil) ++ rest) (4 :: 2 :: nil) /\ True.
Proof. Fail solve [exit_relation]. Abort.
Goal exists (v : Z) (i : nat),
     Some 8 = Some v /\ (i < 2)%nat /\ List.nth_error (0 :: 2 :: 8 :: nil) i = Some v.
Proof. Fail solve [exit_relation]. Abort.
"""


class ReadbackProofTests(unittest.TestCase):
    def test_shared_values_guards_and_full_heap_are_required(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        roots = ["readback", "nested", "region", "branches", "collection", "relations"]
        program = bound_post_program(roots, [], {}, {}, guided=True)
        program = program.replace("Lemma checked_0 :", _CHECKS + "Lemma checked_0 :")
        manifest = {
            "files": {"goal": "Readback.v"},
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
