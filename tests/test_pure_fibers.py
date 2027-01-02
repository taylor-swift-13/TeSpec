"""A cancelled heap still needs every guard under the original binders."""
import os
import shutil
import subprocess
import time
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from spectest import auto_decide as decide, auto_fibers as fibers
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root

HEADER = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
"""
LIBRARY = HEADER + r"""
Definition limits (n i : Z) := 0 <= n /\ (0 <= i /\ i < n).
Definition recorded (n i : Z) := i <= n.
Lemma next_record : forall n i, limits n i -> recorded n (i + 1).
Proof. unfold limits, recorded. intros. lia. Qed.
Global Opaque recorded.
"""
APPEND = r"""
  (TT && emp |-- “ False ” && emp) \/
  (forall (xs : list Z) (n x : Z) (E : Zlength xs = n)
     (R : forall i, 0 <= i < n -> 1 <= Znth i xs 0 <= n)
     (L : 1 <= x) (U : x <= n + 1),
    TT && emp |-- “ Zlength (xs ++ x :: nil) = n + 1 ” &&
      “ forall i, 0 <= i < n + 1 -> 1 <= Znth i (xs ++ x :: nil) 0 <= n + 1 ” && emp)
"""
STEP = """forall (n i : Z) (H : limits n i), TT && emp |--
  “ 0 <= i + 1 ” && “ recorded n (i + 1) ” && emp"""


class PureFibers(unittest.TestCase):
    def test_shape_preserves_other_search_paths(self):
        self.assertTrue(fibers.eligible(APPEND))
        self.assertTrue(fibers.eligible(STEP))
        for other in (STEP.replace("TT && emp", "p # Int |-> i"),
                      STEP.replace("&& emp", "&& p # Int |-> i"),
                      STEP.replace("0 <= i + 1 ” && “ ", ""),
                      STEP.replace("|--", "|-- EX (y : Z),")):
            self.assertFalse(fibers.eligible(other))

    def test_kernel_checks_domain_endpoints_and_local_premises(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output([compiler, "-v"], text=True):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        goals = dict(extend_view=APPEND, missing_lower=APPEND.replace("1 <= x", "0 <= x"),
                     past_end=APPEND.replace("i < n + 1", "i <= n + 1"),
                     local_step=STEP, changed_step=STEP.replace("recorded n (i + 1)", "recorded n (i + 2)"))
        roots = list(goals)
        header = HEADER + "Require Import Facts.\n"
        raw = (header + "".join(f"Definition {n} := {b}.\n" for n, b in goals.items())).encode()
        with TemporaryDirectory() as temp:
            path = Path(temp) / "Facts.v"
            path.write_text(LIBRARY)
            dep = dict(module="Facts", source=str(path), staged=str(path), sha256=sha256(path.read_bytes()).hexdigest())
            manifest = dict(files={"goal": "Checks.v"}, coq_dependencies=[dep],
                            generated_coq_dependencies=[], runtime_dependencies=[], qcip_root=str(bundled_qcip_root()))
            hints = {"goal": "recorded(n,i)", "path": "limits(n,i)"}
            self.assertNotIn("Ltac fiber_fact ", imported_tactics(manifest, header.encode(), hints))
            read = (header + "Definition read_at (l : list Z) := Znth 0 l 0.\n").encode()
            shared = imported_tactics(manifest, read, dict(hints, goal="EX y recorded(n,y)"))
            self.assertIn("Ltac shared_conditions ", shared)
            self.assertIn("Ltac fiber_fact ", shared)
            imported = imported_tactics(manifest, raw, hints)
            self.assertIn("Facts.next_record", imported)
            self.assertIn("Ltac compact_entail ", imported)
            lemmas = [f"Lemma checked_{i} : {n}.\nProof. unfold {n}. compact_entail. Qed.\n"
                      for i, n in enumerate(roots)]
            program = decide._audited_program(decide._TACTICS + imported, lemmas, len(roots))
            log = _compile_original(manifest, None, raw, decide._batch_program(program, roots),
                                    time.monotonic() + 30)
            decide._verified_assumptions(log, len(roots))
            self.assertEqual(decide._batch_roots(log, roots), ["extend_view", "local_step"])
