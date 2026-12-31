"""Only contradictions in original path hypotheses can discard a return."""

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
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.

Definition within (x width limit : Z) :=
  forall j, 0 <= j < width -> x + j <= limit.
Definition possible (x width limit : Z) :=
  exists i, -2 <= i /\ i + width <= 5 /\ i = x /\ within i width limit.
Definition missed := ~ possible 3 2 4 -> emp |-- “ 1 = 0 ”.
Definition blocked := possible 3 2 3 -> emp |-- “ 1 = 0 ”.
Definition empty := (exists i : Z, 2 <= i <= 1 /\ i = 2) -> emp |-- “ 1 = 0 ”.
Definition absent := List.In 4 (3 :: 3 :: 6 :: nil) -> emp |-- “ 1 = 0 ”.
"""

_CHECKS = r"""
Goal ~ possible 3 2 3.
Proof. solve [exit_quantified]. Qed.
Goal possible 3 2 4.
Proof. solve [exit_quantified]. Qed.
Goal ~ possible 3 2 4.
Proof. Fail solve [exit_quantified]. Abort.
Goal possible 3 2 3.
Proof. Fail solve [exit_quantified]. Abort.
Goal blocked.
Proof. unfold blocked; intro; solve [exit_impossible]. Qed.
Goal missed.
Proof. unfold missed; intro; solve [exit_impossible]. Qed.
Goal absent.
Proof. unfold absent; intro; solve [exit_impossible]. Qed.
Goal (exists i : Z, 0 <= i /\ 2 + i - 1 < 5 /\ i = 4) -> False.
Proof. intro; solve [exit_impossible]. Qed.
(* The only possible witness is the inclusive upper endpoint. *)
Goal possible 3 2 4 -> False.
Proof. intro. Fail solve [exit_impossible]. Abort.
Goal ~ possible 3 2 3 -> False.
Proof. intro. Fail solve [exit_impossible]. Abort.
(* A universal over no points holds, even with a false body. *)
Goal possible (-2) 0 (-100) -> False.
Proof. intro. Fail solve [exit_impossible]. Abort.
Goal List.In 6 (3 :: 3 :: 6 :: nil) -> False.
Proof. intro. Fail solve [exit_impossible]. Abort.
(* An unknown atom, a missing bound or a search cutoff proves nothing. *)
Goal forall P : Z -> Prop, (exists i, 0 <= i <= 1 /\ P i) -> False.
Proof. intros. Fail solve [exit_impossible]. Abort.
Goal (exists i : Z, 0 <= i /\ i = 500) -> False.
Proof. intro. Fail solve [exit_impossible]. Abort.
Goal (exists i : Z, 0 <= i <= 128 /\ i = 129) -> False.
Proof. intro. Fail solve [exit_impossible]. Abort.
(* A negative coefficient makes the proposed upper endpoint invalid. *)
Goal (exists i : Z, 0 <= i /\ 1 - i <= 3 /\ i = 4) -> False.
Proof. intro. Fail solve [exit_impossible]. Abort.
"""


class ExitContradictionTests(unittest.TestCase):
    def test_only_checked_contradictions_discharge_unreachable_returns(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        roots = ["missed", "blocked", "empty", "absent"]
        program = bound_post_program(roots, [], {}, {}, guided=True)
        program = program.replace("Lemma checked_0 :", _CHECKS + "Lemma checked_0 :")
        manifest = {
            "files": {"goal": "ExitContradictions.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        log = _compile_original(
            manifest, None, _SOURCE.encode(), program, time.monotonic() + 35
        )
        _verified_assumptions(log, len(roots))
