"""A relation at entry can supply data but cannot prove a return obligation."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from spectest import core
from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import _verified_assumptions
from spectest.auto_exit_rows import proposals
from spectest.auto_original_arm import _compile_original

_REQUIRE = r"""Definition initial :=
  (“ (shape lhs left right) ” && “ (shape rhs first second) ”)
  || “ (shape unused first right) ”.
Definition unrelated := “ (other lhs right) ”.
"""

_EXIT = r"""From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
Definition shape (total x y : Z) := x * y = total /\ 0 < x.
Definition measure (v : Z) := exists i j k r,
  shape 91 r j /\ shape 77 i k /\ i + j + k + r = v.
Definition checked_return := emp |-- “ measure 38 ” && emp.
"""

_CHECKS = r"""
(* There are no bounds to enumerate, and the binders have all been
   reordered and renamed. Each argument is fixed by a relation atom. *)
Goal measure 38.
Proof. solve [exit_proposal (measure 38)]. Qed.
Goal exists a x y, shape a x y /\ a = 91 /\ x + y = 20.
Proof. solve [exit_proposal (exists a x y, shape a x y /\ a = 91 /\ x + y = 20)]. Qed.
Goal measure 39.
Proof. Fail solve [exit_proposal (measure 39)]. Abort.
(* An unused branch contains this application, but its tuple is invalid. *)
Goal exists x y, shape 42 x y.
Proof. Fail solve [exit_proposal (exists x y, shape 42 x y)]. Abort.
Goal exists x y z : Z, shape 77 x y.
Proof. Fail solve [exit_proposal (exists x y z : Z, shape 77 x y)]. Abort.
Goal exists x y, shape 78 x y.
Proof. Fail solve [exit_proposal (exists x y, shape 78 x y)]. Abort.
Goal exists x a b, shape 77 x a /\ shape 91 x b.
Proof. Fail solve [exit_proposal (exists x a b, shape 77 x a /\ shape 91 x b)]. Abort.
"""


class ReturnRowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.goal = Path(tmp.name) / "input_goal.v"
        self.goal.write_text(_REQUIRE)
        digest = core._sha256(self.goal)
        manifest = self.goal.with_suffix(".json")
        manifest.write_text(
            json.dumps(
                {
                    "files": {"goal": str(self.goal)},
                    "immutable_sha256": {"goal": digest},
                }
            )
        )
        self.attempt = {
            "original_manifest": str(manifest),
            "proof": {
                "certificate": "KERNEL_CHECKED",
                "proof_roots": ["initial"],
                "manifest_sha256": core._sha256(manifest),
                "goal_sha256": digest,
            },
        }
        self.entry = {"status": "MATCHED", "attempts": [self.attempt]}
        self.values = {
            "lhs": 77,
            "left": 7,
            "right": 11,
            "rhs": 91,
            "first": 13,
            "second": 7,
            "unused": 42,
        }

    def test_only_ground_data_in_the_selected_unchanged_root(self):
        rows = proposals(self.entry, self.values)
        self.assertIn("shape (91)%Z (13)%Z (7)%Z", rows)
        self.assertNotIn("other", rows)
        self.assertEqual(proposals({"status": "UNKNOWN"}, self.values), "")
        self.assertEqual(proposals(self.entry, {"lhs": "not a literal"}), "")
        self.goal.write_text(_REQUIRE + " ")
        self.assertEqual(proposals(self.entry, self.values), "")

    def test_unbounded_existentials_require_independent_exit_proofs(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        program = bound_post_program(
            ["checked_return"], [], self.values, {}, guided=True, entry=self.entry
        )
        program = program.replace("Lemma checked_0 :", _CHECKS + "Lemma checked_0 :")
        manifest = {
            "files": {"goal": "ReturnRows.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(core.bundled_qcip_root()),
        }
        log = _compile_original(
            manifest, None, _EXIT.encode(), program, time.monotonic() + 35
        )
        _verified_assumptions(log, 1)
