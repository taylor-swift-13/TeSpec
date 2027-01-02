"""Check projection, substitution and permissions on the original propositions."""

import os
import shutil
import subprocess
import time
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from spectest import auto_decide as decide
from spectest.auto_bound_entry import bound_post_program
from spectest.auto_domain_steps import expand, registrations, selection
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root
from tests.test_pure_fibers import HEADER

THEORY = (
    HEADER
    + r"""
Definition covered (xs:list Z) (n k:Z) := Zlength xs = n /\ 0 <= k < n.
Definition inside (xs:list Z) (k:Z) := k < Zlength xs.
Lemma bounds : forall xs n k, covered xs n k -> 0 <= k /\ k < n.
Proof. unfold covered. intros. tauto. Qed.
Lemma access_ok : forall xs n k, covered xs n k -> inside xs k.
Proof. unfold covered, inside. intros. lia. Qed.
Global Opaque covered inside.
Definition strict_edges (xs:list Z) (i j n:Z) :=
  i < j /\ (Znth i xs 0 = Znth j xs 0 -> j < n /\ 0 < i).
Definition agrees (xs ys:list Z) (n:Z) :=
  n <= Zlength xs /\ forall k, 0 <= k < n -> Znth k xs 0 = Znth k ys 0.
"""
)
PURE = r"""False \/ (forall (xs:list Z) (n k:Z) (E:Zlength xs = n) (R:covered xs n k),
  TT && emp |-- “ 0 <= k ” && “ k < n ” && “ inside xs k ” && emp)"""

READ = r"""False \/ (forall (xs:list Z) (n k v:Z) (E:Zlength xs = n)
  (F:forall j, 0 <= j < n -> Znth j xs 0 <> 0) (L:0 <= k) (U:k < n) (V:Znth k xs 0 = v),
  TT && emp |-- “ Znth k xs 0 <> 0 ” && “ k < n ” && emp)"""

UPDATE = r"""False \/ (forall (xs pre:list Z) (p n v:Z) (E:Zlength xs = n + 1)
  (L:0 <= n) (P:sublist 0 n xs = pre),
  IntArray.seg p 0 (n+1) (replace_Znth n v xs) |--
  EX (ys:list Z), “ sublist 0 n ys = pre ” && “ Znth n ys 0 = v ” &&
  IntArray.seg p 0 (n+1) ys)"""

RETIRE = r"""False \/ (forall (xs:list Z) (p n m:Z) (E:Zlength xs = n) (L:0 <= n <= m),
  (8 # Int |-> 7) ** (IntArray.seg p 0 n xs) ** (IntArray.undef_seg p n m) |--
  EX (ys:list Z), “ Zlength ys = n ” &&
  (8 # Int |-> 7) ** (IntArray.undef_full p m))"""


EDGE = r"""False \/ (forall (xs:list Z) (i j n u v:Z) (E:Zlength xs = n+1)
  (L:0 <= i) (R:j <= n) (O:i < j) (A:Znth 0 xs 0 = u) (B:Znth n xs 0 = v)
  (F:forall k, 0 <= k < n -> Znth k xs 0 <> v)
  (G:forall k, 0 < k < n -> Znth k xs 0 <> u),
  TT && emp |-- “ i < j ” && “ strict_edges xs i j n ” && emp)"""

EXTEND = r"""False \/ (forall (xs ys:list Z) (n:Z) (E:n < Zlength xs)
  (I:agrees xs ys n) (A:Znth n xs 0 = Znth n ys 0),
  TT && emp |-- “ n < Zlength xs ” && “ agrees xs ys (n+1) ” && emp)"""


class DomainSteps(unittest.TestCase):
    def test_admission_preserves_scope_and_resource_identity(self):
        self.assertEqual(selection(READ), ("right; ", set()))
        self.assertEqual(selection(RETIRE), ("right; ", {"IntArray"}))
        self.assertIsNone(selection(UPDATE.replace("seg p 0 (n+1) ys", "seg 99 0 (n+1) ys")))
        self.assertNotIn("Unsafe.", registrations([("Unsafe. bad", ": forall n, P n -> Q n")]))
        self.assertNotIn("alias", registrations([("Facts.alias", ": P -> H |-- K")]))

    def test_kernel_requires_the_guard_and_all_resources(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires QCP Coq 8.20.1")
        goals = {
            "included": PURE,
            "no_fact": PURE.replace("(R:covered xs n k)", ""),
            "readable": READ,
            "at_end": READ.replace("(U:k < n)", "(U:k <= n)").replace("“ k < n ”", "“ k <= n ”"),
            "overwrite": UPDATE,
            "wrong_cell": UPDATE.replace("ys 0 = v", "ys 0 = v + 1"),
            "forget": RETIRE,
            "strict_guard": EDGE,
            "weak_guard": EDGE.replace("(G:forall k, 0 < k < n -> Znth k xs 0 <> u)", ""),
            "induction_step": EXTEND,
            "without_step": EXTEND.replace("(A:Znth n xs 0 = Znth n ys 0)", ""),
            "outside": RETIRE.replace("undef_full p m", "undef_full p (m+1)"),
            "stale": RETIRE.replace("7) ** (IntArray.undef_full", "6) ** (IntArray.undef_full"),
        }
        roots = list(goals)
        raw = (
            HEADER
            + "Require Import Facts.\n"
            + "".join(f"Definition {key} := {goal}.\n" for key, goal in goals.items())
        ).encode()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "Facts.v"
            path.write_text(THEORY)
            dep = {
                "module": "Facts",
                "source": str(path),
                "staged": str(path),
                "sha256": sha256(path.read_bytes()).hexdigest(),
            }
            manifest = {
                "files": {"goal": "Checks.v"},
                "coq_dependencies": [dep],
                "generated_coq_dependencies": [],
                "runtime_dependencies": [],
                "qcip_root": os.environ.get("TESPEC_TEST_RUNTIME") or str(bundled_qcip_root()),
            }
            hints = {"goal": "EX y inside(xs,k)", "path": "covered(xs,n,k)"}
            imported = imported_tactics(manifest, raw, hints)
            program = bound_post_program(
                roots, [], {}, {}, raw=raw, imported=imported, batch_seconds=10
            )
            # Isolate the new rules from the general search and counterexample path.
            setup = program.partition("Lemma checked_0")[0]
            _, steps = expand(goals)
            self.assertEqual(set(steps), set(roots))
            proofs = [
                f"Lemma checked_{i} : {name}.\nProof. unfold {name}. {steps[name]}. Qed.\n"
                for i, name in enumerate(roots)
            ]
            script = decide._audited_program(setup, proofs, len(roots))
            log = _compile_original(
                manifest, None, raw, decide._batch_program(script, roots), time.monotonic() + 20
            )
            decide._verified_assumptions(log, len(roots))
            self.assertEqual(
                decide._batch_roots(log, roots),
                ["included", "readable", "overwrite", "forget", "strict_guard", "induction_step"],
            )
