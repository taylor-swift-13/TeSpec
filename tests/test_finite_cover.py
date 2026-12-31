"""Check finite closure independently of the reachability probe."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from spectest.auto_bound_entry import _FINITE_COVER


@unittest.skipUnless(shutil.which("coqc"), "requires coqc")
class FiniteCoverTests(unittest.TestCase):
    def test_cycle_false_claim_and_unbounded_frontier(self):
        goals = r"""
Inductive Step : nat -> bool -> Prop :=
| enter : Step 2 true
| swap : forall n b, Step n b -> Step (3 - n) (negb b).

Theorem closed : forall x y, Step x y -> x = 1 \/ x = 2.
Proof. finite_invariants. Qed.
Print Assumptions closed.

Goal forall x y, Step x y -> y = true.
Proof. Fail solve [finite_invariants]. Abort.

Inductive Grow : nat -> bool -> Prop :=
| start : Grow 0 false
| advance : forall n b, Grow n b -> Grow (S n) b.

Goal forall x y, Grow x y -> y = false.
Proof. Fail solve [finite_invariants]. Abort.
"""
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / "Cover.v"
            source.write_text(
                "From Coq Require Import List Arith.\n" + _FINITE_COVER + goals
            )
            run = subprocess.run(
                ["coqc", "-q", source.name],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("Closed under the global context", run.stdout)
