"""Regressions for witness sharing on symbolic return heaps."""

import os
import shutil
import subprocess
import time
import unittest

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import _exit_hints, _verified_assumptions
from spectest.auto_original_arm import _compile_original, _ground_support
from spectest.core import bundled_qcip_root

_SOURCE = r"""From SimpleC.Verification Require Import VCPrelude.
From Coq Require Import Sorting.Sorted Sorting.Permutation.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.

Definition snapshot (a b : Z) := forall p q : Z,
  (q + 8) # Int |-> (-3) ** q # Int |-> 9 **
  (q + 1 * sizeof(INT)) # Int |-> 7 **
  (p + 0) # Ptr |-> q ** (p + 4) # Int |-> 3
  |-- EX data : Z, EX size : Z, EX xs : list Z,
      “ Zlength xs = size ” && “ xs = (a :: b :: -3 :: nil)%list ” &&
      (p + 0) # Ptr |-> data ** (p + 4) # Int |-> size **
      IntArray.full data size xs.
Definition result := Eval cbv beta delta [snapshot] in (snapshot 9 7).

Definition written (endbyte : Z) := forall (p : Z) (old : list Z),
  CharArray.full p 2 (replace_Znth 1 endbyte (replace_Znth 0 65 old))
  |-- EX xs : list Z, “ xs = (65 :: nil)%list ” &&
      CharArray.full p 2 (app xs (0 :: nil)).

Definition replaced := Eval cbv beta delta [written] in (written 0).
Definition empty_part := forall p : Z, IntArray.undef_full p 3
  |-- EX xs : list Z, “ Zlength xs = 0 ” &&
      IntArray.seg p 0 0 xs ** IntArray.undef_seg p 0 3.
Definition framed := forall p : Z,
  (p + 4) # Int |-> 7 ** p # Int |-> 9 **
  72 # Int |-> 5 ** 76 # Int |-> 4 ** 80 # Int |-> 3
  |-- EX x : Z, EX y : Z, EX xs : list Z,
      “ x - y = 2 ” && “ xs = (5 :: 4 :: 3 :: nil)%list ” &&
      IntArray.full 72 3 xs ** IntArray.full p 2 (x :: y :: nil).

Definition choices (v : Z) :=
  exists i j : Z, -2 <= i < 2 /\ -1 <= j < 2 /\ i <> j /\ i - j = v.
Definition covered := emp |-- “ choices (-3) ” && “ choices 8 <-> false = true ” && emp.

Definition nat_bound := emp |--
  “ forall i : nat, (0 < i < 15)%nat -> (15 mod i = 0)%nat -> (i <= 5)%nat ” && emp.

Definition window := forall p : Z,
  (p + 12) # Int |-> 5 ** (p + 8) # Int |-> 6
  |-- EX xs : list Z, “ xs = (6 :: 5 :: nil)%list ” && IntArray.seg p 2 4 xs.

Definition adjacent (x y : Z) := x + 1 = y.
Definition candidate :=
  TT && emp |--
    “ Sorted adjacent (0 :: 1 :: 2 :: nil) ” &&
    “ StronglySorted Z.le (List.rev (4 :: 4 :: 2 :: nil)) ” &&
    “ HdRel Z.lt 3 (4 :: 0 :: nil) ” &&
    “ Permutation (4 :: 2 :: 4 :: nil) (2 :: 4 :: 4 :: nil) ”.
Definition ordered (xs : list Z) := Sorted Z.le xs.
Definition forced := forall (ys zs : list Z),
   3 = Zlength zs -> sublist 0 3 zs = ys ->
   Permutation (3 :: 1 :: 3 :: nil) ys -> ordered ys ->
   emp |-- “ zs = (1 :: 3 :: 3 :: nil)%list ” && emp.

Fixpoint descend (steps : nat) : list Z :=
  match steps with
  | O => nil
  | S k => Z.of_nat k :: descend k
  end.
Definition generated (xs : list Z) :=
  exists k : nat, descend k = xs /\ (k < 8)%nat.
Definition reordered (ys : list Z) :=
  exists xs, generated xs /\ Permutation ys xs /\ Sorted Z.le ys.
Definition image_return := forall (ys : list Z),
  Permutation (2 :: 0 :: 1 :: nil) ys -> Sorted Z.le ys ->
  TT && emp |-- “ reordered ys ” && emp.
"""

_CHECKS = r"""
(* A disjunct can determine a witness, but its siblings must still hold
   for that same witness and index. Both positions and branches matter. *)
Definition observations (k : nat) := exists v i : nat,
   (i < 3)%nat /\ (v = i \/ v = S i) /\ v = k /\ (i < v)%nat.
Goal observations 3.
Proof. solve [unshelve exit_nat_witness (observations 3)]. Qed.
Goal observations 4.
Proof. Fail solve [unshelve exit_nat_witness (observations 4)]. Abort.
Goal observations 0.
Proof. Fail solve [unshelve exit_nat_witness (observations 0)]. Abort.
Goal emp |-- EX x : Z, “ 5 <= x ” && “ x <= 5 ” && emp.
Proof. solve [guided_return]. Qed.
Goal emp |-- EX x : Z, “ 5 <= x ” && “ x <= 4 ” && emp.
Proof. Fail solve [guided_return]. Abort.
Goal choices (-3).
Proof. unfold choices. solve [exit_reflect_bounded]. Qed.
Goal choices 8 <-> false = true.
Proof. unfold choices. solve [exit_reflect_bounded]. Qed.
Goal (exists i j : Z, 0 <= i < 4 /\ j = 17) <-> false = true.
Proof. Fail solve [exit_reflect_bounded]. Abort.
Goal choices (-3) <-> false = true.
Proof. unfold choices. Fail solve [exit_reflect_bounded]. Abort.
Goal exists p : nat * nat,
  (exists n : nat, p = (n,S n) /\ (0 < n)%nat) /\ snd p = 5%nat.
Proof. solve [exit_generated]. Qed.
(* The first index satisfying the guard produces the wrong value.
   Another index produces that value but violates the guard. *)
Goal exists xs, generated xs /\ xs = descend 8%nat.
Proof. Fail solve [exit_generated]. Abort.
Goal TT && emp |-- “ reordered (1 :: 0 :: nil) ” && emp.
Proof. Fail solve [guided_return]. Abort.
Definition chunks (v : Z) :=
  exists xs : list (list Z),
    List.Forall (fun ys => ys <> nil /\ List.Forall (fun x : Z => x <> 0) ys) xs /\
    List.length xs = 2%nat /\ List.concat xs = (2 :: v :: nil)%list.
Goal chunks 3.
Proof. solve [exit_fact (chunks 3)]. Qed.
Goal chunks 0.
Proof. Fail solve [exit_sequence]. Abort.
Goal exists xs : list nat,
  List.app xs (3%nat :: nil) = (1%nat :: 2%nat :: 3%nat :: nil)%list /\
  List.length xs = 2%nat.
Proof. solve [exit_sequence]. Qed.
Goal snapshot 7 9.
Proof. unfold snapshot. Fail solve [guided_return]. Abort.
Goal written 1.
Proof. unfold written. Fail solve [guided_return]. Abort.
Goal forall p : Z, (p + 4) # Int |-> 2 ** p # Int |-> 1
  |-- EX xs : list Z, “ xs = (1 :: nil)%list ” && IntArray.full p 1 xs.
Proof. Fail solve [guided_return]. Abort.
Goal StronglySorted adjacent (0 :: 1 :: 2 :: nil).
Proof. Fail solve [ordered_spine ltac:(ground_leaf)]. Abort.
Goal Sorted Z.le (3 :: 2 :: nil).
Proof. Fail solve [ordered_spine ltac:(ground_leaf)]. Abort.
Goal forall ys, StronglySorted Z.le ys ->
     Permutation ys (2 :: -1 :: 3 :: nil) -> ys = (-1 :: 2 :: 3 :: nil)%list.
Proof. intros; normalize_order; reflexivity. Qed.
Goal forall ys, Sorted (fun x y : Z => x - x <= y - y) ys ->
     Permutation (2 :: 1 :: nil) ys -> ys = (1 :: 2 :: nil)%list.
Proof. intros. Fail solve [normalize_order; reflexivity]. Abort.
Goal forall ys, Sorted adjacent ys ->
     Permutation (0 :: 1 :: 2 :: nil) ys -> ys = (0 :: 1 :: 2 :: nil)%list.
Proof. intros. Fail solve [normalize_order; reflexivity]. Abort.
Goal 12 # Int |->_ ** 8 # Int |-> 3 ** 4 # Int |-> 1
  |-- IntArray.seg 4 0 2 (1 :: 3 :: nil) ** IntArray.undef_seg 4 2 3.
Proof. exit_reduce; exit_reduce; solve [checked_range]. Qed.
Goal 4 # Int |-> 1 ** (8 # Int |-> 3 ** 12 # Char |-> 9)
  |-- (4 # Int |-> 1 ** 8 # Int |-> 3) ** (“ 0 = 0 ” && 12 # Char |-> 9).
Proof. solve [checked_stream]. Qed.
Goal 4 # Ptr |-> 1 |-- 4 # Int |-> 1.
Proof. Fail solve [checked_stream]. Abort.
Goal 4 # Int |->_ |-- 4 # Int |-> 1.
Proof. Fail solve [checked_stream]. Abort.
Goal 4 # Int |-> 1 |-- 4 # Int |-> 1 ** 4 # Int |-> 1.
Proof. Fail solve [checked_stream]. Abort.
Goal 4 # Int |-> 1 |-- “ 1 = 2 ” && 4 # Int |-> 1.
Proof. Fail solve [checked_stream]. Abort.
"""


def _block_checks():
    # Nonzero start and a different stride than a 32-bit word. The source
    # contains no explicit sequence or equality giving away the witness.
    cells = [f"({128 + i} # Char |-> {i})" for i in range(71, 4, -1)]

    def trial(block, *, end=72, first=5, valid=False):
        tactic = "solve" if valid else "Fail solve"
        return f"""Goal {" ** ".join(block)} |-- EX xs : list Z,
          “ Znth 0 xs 0 = {first} ” && CharArray.seg 128 5 {end} xs.
        Proof.
          apply naive_C_Rules.exp_exp_right; eexists.
          {tactic} [exit_read_block; exit_ranges].
        {"Qed." if valid else "Abort."}
        """

    return "".join((
        trial(cells, valid=True),
        trial(cells, first=6),
        trial(cells, end=73),
        trial([cells[1], *cells[1:]]),
        trial([cells[0].replace("Char", "Int"), *cells[1:]]),
    ))


class ExitTests(unittest.TestCase):
    def test_provisional_cells_suggest_terms_without_marking_completion(self):
        instance = {"complete": False, "final_memory": []}
        self.assertFalse(_exit_hints(instance))
        instance["pending_effect_vcs"] = [3]
        self.assertTrue(_exit_hints(instance))
        self.assertFalse(instance["complete"])
        self.assertEqual(instance["pending_effect_vcs"], [3])
        self.assertFalse(_exit_hints(dict(instance, final_memory=None)))

    def test_execution_proof_reuses_the_audited_ground_library(self):
        guided = bound_post_program(["result"], [], {}, {}, guided=True)
        self.assertEqual(
            list(_ground_support(guided)),
            ["GroundIntervals", "GroundRelations", "OutputWitnesses"],
        )
        self.assertIn("Ltac guided_return :=", guided)
        self.assertNotIn("Ltac entry_fact ::=", guided)
        self.assertIn("Print Assumptions checked_0.", guided)
        other = bound_post_program(["result"], [], {}, {}, check_return=False)
        self.assertEqual(_ground_support(other), {})
        self.assertNotIn("guided_return", other)

    def test_local_search_does_not_override_the_general_resource_matcher(self):
        local = bound_post_program(
            ["result"], [], {}, {}, check_return=False,
            raw=b"Definition result := x |-> 0 |-- EX v, x |-> v.",
        )
        self.assertIn("Ltac guided_return :=", local)
        self.assertNotIn("Ltac entry_resource ::=", local)
        self.assertNotIn("Ltac fold_observed_cells ::=", local)
        guided = bound_post_program(["g"], [], {}, {}, guided=True)
        self.assertIn("Ltac entry_resource := fold_observed_cells.", guided)
        self.assertIn("Ltac fold_observed_cells ::=\n", guided)

    def test_spatial_reads_precede_unfolding_a_model_equation(self):
        program = bound_post_program(["result"], [], {}, {}, guided=True)
        search = program.split("Ltac exit_binding :=", 1)[1].split("Lemma exit_rotate", 1)[0]
        self.assertLess(search.index("exit_list heap"), search.index("eval hnf in P"))

    def test_abstract_base_and_offset_require_the_same_payload_and_all_cells(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        roots = [
            "result",
            "replaced",
            "window",
            "empty_part",
            "framed",
            "covered",
            "nat_bound",
            "candidate",
            "forced",
            "image_return",
        ]
        program = bound_post_program(roots, [], {}, {}, guided=True)
        # Exercise the cover proof directly, including failed coverage.
        program = program.replace("Lemma checked_0 :", _CHECKS + _block_checks() + "Lemma checked_0 :")
        manifest = {
            "files": {"goal": "ExitTest.v"},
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
