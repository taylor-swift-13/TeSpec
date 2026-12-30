"""Regressions for witness sharing on symbolic return heaps."""

import os
import shutil
import subprocess
import time
import unittest

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import _verified_assumptions
from spectest.auto_original_arm import _compile_original, _ground_support
from spectest.core import bundled_qcip_root

_SOURCE = r"""From SimpleC.Verification Require Import VCPrelude.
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
"""

_CHECKS = r"""Goal choices (-3).
Proof. unfold choices. solve [exit_reflect_bounded]. Qed.
Goal choices 8 <-> false = true.
Proof. unfold choices. solve [exit_reflect_bounded]. Qed.
Goal (exists i j : Z, 0 <= i < 4 /\ j = 17) <-> false = true.
Proof. Fail solve [exit_reflect_bounded]. Abort.
Goal choices (-3) <-> false = true.
Proof. unfold choices. Fail solve [exit_reflect_bounded]. Abort.
Goal snapshot 7 9.
Proof. unfold snapshot. Fail solve [guided_return]. Abort.
Goal written 1.
Proof. unfold written. Fail solve [guided_return]. Abort.
Goal forall p : Z, (p + 4) # Int |-> 2 ** p # Int |-> 1
  |-- EX xs : list Z, “ xs = (1 :: nil)%list ” && IntArray.full p 1 xs.
Proof. Fail solve [guided_return]. Abort.
"""


class ExitTests(unittest.TestCase):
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
        ]
        program = bound_post_program(roots, [], {}, {}, guided=True)
        # Exercise the cover proof directly, including failed coverage.
        program = program.replace("Lemma checked_0 :", _CHECKS + "Lemma checked_0 :")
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
