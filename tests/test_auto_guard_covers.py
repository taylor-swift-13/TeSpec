"""Kernel regressions for finite covers inside pure call obligations."""

import os
import shutil
import subprocess
import time
import unittest

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import _verified_assumptions
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root

# Do not import Sorting.Permutation in the input. An unrelated local definition
# must never be treated as the library relation.
_SOURCE = r"""From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
Definition Permutation (xs ys : list bool) := True.
Definition predicate (d i : Z) :=
  -2 <= i <= 3 /\ forall j, 0 <= j < 2 -> (i + j) * 2 = d + 2 * j.
Definition earliest d r :=
  (exists i, predicate d i /\ (forall k, -2 <= k < i -> ~ predicate d k) /\ r = i) \/
  ((forall k, -2 <= k <= 3 -> ~ predicate d k) /\ r = -3).
Definition hit := TT && emp |-- “ earliest 4 2 ”.
Definition miss := TT && emp |-- “ earliest 5 (-3) ”.
Definition endpoint := TT && emp |--
  “ exists i : Z, -3 <= i <= 2 /\ (forall j, -3 <= j < i -> j <> 2) /\ i = 2 ”.
Definition flags := (true :: false :: true :: nil)%list.
Definition tally (xs : list bool) := List.length (List.filter (fun b => b) xs).
"""

_CHECKS = r"""
Goal forall ys, Coq.Sorting.Permutation.Permutation ys flags -> tally ys = 2%nat.
Proof. exit_closed. Qed.
Goal forall ys, Coq.Sorting.Permutation.Permutation flags ys -> tally ys = 2%nat.
Proof. exit_closed. Qed.
Goal forall ys, Coq.Sorting.Permutation.Permutation ys (@nil bool) -> tally ys = 0%nat.
Proof. exit_closed. Qed.
Goal forall ys, Coq.Sorting.Permutation.Permutation ys flags -> List.hd false ys = true.
Proof. Fail solve [exit_closed]. Abort.
Goal forall ys, Permutation ys flags -> tally ys = 2%nat.
Proof. Fail solve [exit_closed]. Abort.
Goal earliest 4 (-3).
Proof. Fail solve [exit_closed]. Abort.
Goal earliest 4 1.
Proof. Fail solve [exit_closed]. Abort.
"""


class GuardCoverTests(unittest.TestCase):
    def test_original_roots_and_failed_witnesses(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        roots = ["hit", "miss", "endpoint"]
        program = bound_post_program(roots, [], {}, {}, guided=True, check_return=False)
        program = program.replace("Lemma checked_0 :", _CHECKS + "Lemma checked_0 :")
        manifest = {
            "files": {"goal": "GuardCovers.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        log = _compile_original(
            manifest, None, _SOURCE.encode(), program, time.monotonic() + 35
        )
        self.assertEqual(_verified_assumptions(log, len(roots)), [])
