"""A translated first request must follow from the same main, entry and function body."""

import os
import shutil
import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from spectest import auto_safety as safety
from spectest import safety_access as access
from spectest import safety_entry

from spectest.core import bundled_qcip_root
from tools.benchmark import check_prefix as cp

RUNTIME = Path(os.environ.get("TESPEC_TEST_RUNTIME") or bundled_qcip_root())

# Closed controls. Omitting either the allocation discipline or the
# initialization observation would make an unconditional rejection false.
CONTROLS = r"""
Import AccessPrefix.

Lemma checked_0 : exists h, undef_store_int 16 h /\
                             (request true FET_int 16 ** TT) h.
Proof.
  assert (X : exists h, store_int 16 7 h).
  { eexists. make_heap. Unshelve. all: apart. }
  destruct X as [h H]. exists h. split.
  - destruct H as [[V _] A]. exact (conj V (word_forget _ _ _ A)).
  - destruct (unit_join h) as [e [_ J]]. exists h,e. split; [exact J|].
    split; [exists 7; exact H | exact I].
Qed.

Lemma checked_1 : exists o l a, emp o /\ store_ptr 0 0 l /\ join o l a /\
                                (request true FET_int 0 ** TT) a.
Proof.
  assert (X : exists l, store_ptr 0 0 l).
  { eexists. make_heap. Unshelve. all: apart. }
  destruct X as [l H]. destruct (unit_join l) as [o [E J]].
  exists o,l,l. split; [assumption|]. split; [assumption|].
  split; [exact (join_comm _ _ _ J)|]. exists l,o.
  split; [assumption|]. split; [|exact I]. exists 0.
  destruct H as [[V _] A]. split; [split; [exact V|vm_compute; split; congruence]|exact A].
Qed.

Lemma checked_2 :
  first false 16 (Put (Bin Add (Lit false 0) Deref)) = Some true /\
  first false 16 (Put (Lit false 0)) = Some false /\
  first false 16 (Ret (Bin Add Deref Deref)) = None /\
  first false 16 (Ret (Bin Add Deref (Bin Add (Lit false 2147483647) (Lit false 1)))) = None /\
  first false 0 (Put (Lit false 0)) = None /\
  call false 16 (Object 4%nat 4%nat None) = None /\
  call true 16 (Object 1%nat 0%nat (Some (Lit false 0))) = None.
Proof. repeat split; reflexivity. Qed.
"""


class PrefixTests(unittest.TestCase):
    def test_countermodels_and_order(self):
        theory = (
            access.THEORY.read_text()
            + access._SPLIT.read_text()
            + cp.THEORY.read_text()
        )
        prog = theory + safety._audited_program(
            safety.RULES + access.EXTRA, [CONTROLS], 3
        )
        try:
            safety_entry._check(RUNTIME, safety.HEADER, prog, 3, time.monotonic() + 30)
        except subprocess.CalledProcessError as e:
            self.fail(e.stderr.decode())

    @classmethod
    def setUpClass(cls):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output([compiler, "-v"], text=True):
            raise unittest.SkipTest("requires the QCP Coq 8.20.1 environment")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "unit.c"
        self.body = "int f(int *x) {return 7 + *x;}"
        self.main = "int f(int *x); int main(void) {int y=3; f(&y); return 0;}"
        self.capture = {
            "args": {"x": 16},
            "memory": [{"address": 16, "value": 3, "type": "int"}],
        }
        self.replay = {
            "slots": {"x": {"type": "ptr", "address": 4, "value": 16}},
            "private": [],
            "frame": self.capture["memory"],
            "steps": [],
            "operation": {
                "type": "int",
                "address": 16,
                "kind": "Foreign",
                "op": "read",
            },
        }
        self.raw = (
            safety.HEADER
            + """
Definition f_precondition_wit_1 :=
exists (x: Z) ,
~ ((  “ (x = 16) ”
  &&  emp) |-- “ False ”).

Module Type VC_Correct.

Axiom proof_of_f_precondition_wit_1 : f_precondition_wit_1.

End VC_Correct.
"""
        )

    def check(self, body=None, main=None):
        self.path.write_text(body or self.body)
        syntax = cp.syntax(self.path, main or self.main, RUNTIME, "f")
        item = {
            "capture": json.dumps(self.capture),
            "receipt": {"replay": self.replay},
            "syntax": syntax,
        }
        proof = cp.program("f", self.raw, [item])
        return safety_entry._check(RUNTIME, self.raw, proof, 1, time.monotonic() + 30)

    def test_different_identifiers_and_address(self):
        try:
            self.assertEqual(self.check()["assumptions"], [])
        except subprocess.CalledProcessError as e:
            self.fail(e.stderr.decode())

    def test_wrong_initializer_rejected_by_kernel(self):
        with self.assertRaises(subprocess.CalledProcessError) as failure:
            self.check(main=self.main.replace("y=3", "y=5"))
        self.assertIn("Unable to unify", failure.exception.stderr.decode())

    def test_wrong_operation_rejected_by_kernel(self):
        with self.assertRaises(subprocess.CalledProcessError) as failure:
            self.check(body=self.body.replace("return 7 + *x;", "*x=7;return 0;"))
        self.assertIn("Unable to unify", failure.exception.stderr.decode())

    def test_unsupported_effect(self):
        with self.assertRaises(ValueError):
            self.check(body=self.body.replace("7 + *x", "(*x)++"))

    def test_untied_argument(self):
        with self.assertRaises(ValueError):
            self.check(main=self.main.replace("&y", "&z"))
