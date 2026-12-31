"""Forward chaining must check the original goal, side conditions and heap."""

import os
import shutil
import subprocess
import time
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from spectest.auto_decide import (
    _batch_program,
    _batch_roots,
    _proof_program,
    _verified_assumptions,
)
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_induction import _rule_head
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root

_LIBRARY = b"""Require Import Coq.ZArith.ZArith.
Local Open Scope Z_scope.
Inductive pulse (x : Z) : Z -> Z -> Prop :=
  | start : pulse x 0 x
  | tick : forall i a, i < 2 -> pulse x i a -> pulse x (i+1) (2*a+3).
Lemma initial : forall x, pulse x 0 x.
Proof. constructor. Qed.
Lemma next : forall x i a, i < 2 -> pulse x i a -> pulse x (i+1) (2*a+3).
Proof. intros. now apply tick. Qed.
Inductive descends (limit : Z) : Z -> Prop :=
  | at_zero : descends limit 0
  | lower : forall n m, m >= n -> m <= limit ->
            descends limit (m-1) -> descends limit n.
"""
_SOURCE = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Require Import TraceModel.
Local Open Scope sac.
Local Open Scope Z_scope.
Definition reached := (32 # Int |-> 5) |-- “ pulse 5 2 29 ” && (32 # Int |-> 5).
Definition blocked := emp |-- “ pulse 5 3 61 ” && emp.
Definition wrong := emp |-- “ pulse 5 2 28 ” && emp.
Definition altered := (32 # Int |-> 5) |-- “ pulse 5 2 29 ” && (32 # Int |-> 7).
Definition within := False \\/ (TT && emp |-- “ descends 4 3 ” && emp).
Definition beyond := False \\/ (TT && emp |-- “ descends 2 3 ” && emp).
Definition sibling := False \\/ (TT && emp |-- “ descends 4 3 ” && “ 2 = 3 ” && emp).
""".encode()


class ForwardRules(unittest.TestCase):
    def test_guarded_transition_preserves_only_the_unchanged_prefix(self):
        s = ": forall l y i a, (forall j, j < i -> T j) -> R l y i a -> R l y (i+1) (g i a)"
        self.assertEqual(_rule_head(s, {"R"}), ("R", 4, 2))
        self.assertIsNone(_rule_head(s, {"T"}))
        self.assertEqual(_rule_head(": forall z, R z 0 1", {"R"}), ("R", 3, None))
        self.assertIsNone(_rule_head(": forall z", {"R"}))

    def test_closed_transition_checks_the_bound_and_heap(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "TraceModel.v"
            path.write_bytes(_LIBRARY)
            manifest = {
                "files": {"goal": "Goals.v"},
                "coq_dependencies": [
                    {
                        "module": "TraceModel",
                        "source": str(path),
                        "staged": str(path),
                        "sha256": sha256(_LIBRARY).hexdigest(),
                    }
                ],
                "generated_coq_dependencies": [],
                "runtime_dependencies": [],
                "qcip_root": str(bundled_qcip_root()),
            }
            roots = ["reached", "blocked", "wrong", "altered", "within", "beyond", "sibling"]
            imported = imported_tactics(
                manifest, _SOURCE, {"goal": "pulse(x,n,a) && descends(bound,k)"}
            )
            self.assertIn("extend_chain", imported)
            self.assertIn("constructor_image", imported)
            self.assertNotIn("constructor_image", imported_tactics(
                manifest, _SOURCE, {"goal": "unrelated(k)"}
            ))
            program = _proof_program(roots, structural=True, imported=imported)
            log = _compile_original(
                manifest, None, _SOURCE, _batch_program(program, roots), time.monotonic() + 30
            )
            self.assertEqual(_batch_roots(log, roots), ["reached", "within"])
            _verified_assumptions(log, len(roots))
