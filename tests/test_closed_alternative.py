"""Check which proof of an existential disjunction the exit solver constructs."""

import os
import shutil
import subprocess
import time
import unittest

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import _audited_program, _verified_assumptions
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root

_SOURCE = rb"""From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.

Definition alternatives (wanted limit : Z) :=
  (exists i : Z, 0 <= i < 12 /\ i = wanted) \/
  (forall j : Z, 0 <= j < 3 -> j < limit).
Definition both := alternatives 11 3.
Definition only_right := alternatives 12 3.
Definition only_left := alternatives 11 2.
Definition neither := alternatives 12 2.
"""

_CHECKS = r"""
(* The last point of the interval is a witness. The original whole-goal
   tactic visits it before considering the universal on the right. *)
Lemma checked_0 : both.
Proof.
  let old := constr:(ltac:(hnf; exit_closed) : both) in
  lazymatch old with
  | @or_introl _ _ _ => idtac
  | _ => fail "control did not use the bounded witness"
  end;
  let chosen := constr:(ltac:(exit_fact both) : both) in
  lazymatch chosen with
  | @or_intror _ _ _ => exact chosen
  | _ => fail "closed alternative lost priority"
  end.
Qed.
Lemma checked_1 : only_left.
Proof.
  let chosen := constr:(ltac:(exit_fact only_left) : only_left) in
  lazymatch chosen with @or_introl _ _ _ => exact chosen end.
Qed.
Goal neither.
Proof. Fail solve [exit_fact neither]. Abort.
Lemma checked_2 : ~ neither.
Proof.
  intros [[i [bounds E]] | H]; [lia | specialize (H 2); lia].
Qed.

(* A high failure level makes enumeration observable even when the
   candidate search would normally backtrack to the right branch. *)
Section NoEnumeration.
Local Ltac try_numbers k limit action ::= fail 100 "unexpected witness search".
Goal only_right.
Proof. Fail solve [hnf; exit_closed]. Abort.
Lemma checked_3 : only_right.
Proof. solve [exit_fact only_right]. Qed.
End NoEnumeration.
"""


class ClosedAlternativeTests(unittest.TestCase):
    def test_closed_branch_precedes_witness_search_and_preserves_fallback(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        manifest = {
            "files": {"goal": "Alternatives.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        # Use the production exit tactics but inspect the proof constructors
        # before they are hidden by opaque Qed declarations.
        program = bound_post_program(["both"], [], {}, {}, guided=True, raw=_SOURCE)
        tactics = program.split("Lemma checked_0 :", 1)[0]
        log = _compile_original(
            manifest, None, _SOURCE, _audited_program(tactics, [_CHECKS], 4),
            time.monotonic() + 30,
        )
        _verified_assumptions(log, 4)
