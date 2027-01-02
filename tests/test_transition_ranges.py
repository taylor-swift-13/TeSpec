"""A relation on a suffix can observe its prefix, indices and read defaults."""

import os
import shutil
import subprocess
import time
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from spectest import auto_decide
from spectest.auto_bound_entry import bound_post_program
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_original_arm import _compile_original
from spectest.auto_transitions import transition_rules
from spectest.core import bundled_qcip_root


_STATE = "MonadLib.StateRelMonad.safeexec_lib"


class TransitionRanges(unittest.TestCase):
    def test_negative_guard_before_index_cutoff(self):
        manifest = {"runtime_dependencies": [{"module": _STATE}]}
        noise = [(f"Unused.rule{i}", f"x <= 0 -> ~ unused{i} x") for i in range(22)]
        rule = ("Steps.update", "~ valid x -> safeExec P c X -> safeExec P d X")
        guard = ("Steps.guard", "x <= 0 -> ~ valid x")
        hints = transition_rules([rule, *noise, guard], manifest, [], {"safeExec"})
        self.assertIn("use Steps.guard", hints)
        self.assertNotIn("Unused.rule21", hints)

    def test_suffix_requires_a_stable_prefix_and_a_valid_read(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
                [compiler, "-v"], text=True):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        header = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Require Import MonadLib.StateRelMonad.StateRelMonad.
Local Open Scope sac.
Local Open Scope Z_scope.
"""
        library = (header + """
Definition observe (p inputs : list Z) (i : Z) : program (list Z) unit :=
  fun s r t => t = (i + Zlength s :: p)%list.
Lemma shift : forall p i (a : Z) xs X, 1 <= i -> i <= Zlength xs ->
  safeExec (eq (a :: nil)%list) (observe p xs i) X ->
  safeExec (eq (Znth (i-1) xs 0 :: a :: nil)%list) (observe p xs (i-1)) X.
Proof.
 intros p i a xs X L U [s [E H]]. subst s.
 eexists. split; [reflexivity|]. intros r t F. apply H.
 change (t = (i-1+2 :: p)%list) in F. change (t = (i+1 :: p)%list).
 replace (i+1) with (i-1+2) by lia. exact F.
Qed.
Definition keep (p : list Z) : program (list Z) unit := fun s r t => t = p.
Lemma shrink : forall p a b xs X,
  safeExec (eq (a :: b :: xs)%list) (keep p) X ->
  safeExec (eq (b :: xs)%list) (keep p) X.
Proof.
 intros p a b xs X [s [E H]]. eexists. split; [reflexivity|]. exact H.
Qed.
Global Opaque observe keep.
""").encode()
        extend = """forall (xs ys : list Z) i j (X : unit -> list Z -> Prop),
          0 <= i -> i+1 = Zlength xs -> 0 <= j -> j < Zlength ys ->
          safeExec (eq (rev (sublist i (Zlength xs) xs)))
             (observe (sublist 0 (i+1) xs) ys (j+1)) X ->
          TT && emp |-- “ safeExec
             (eq (rev (sublist i (Zlength (xs ++ Znth j ys 9 :: nil))
                                 (xs ++ Znth j ys 9 :: nil))))
             (observe (sublist 0 (i+1) (xs ++ Znth j ys 9 :: nil)) ys j) X ” && emp"""
        shrink = """forall (xs : list Z) x i (X : unit -> list Z -> Prop),
          0 <= i -> i < Zlength xs -> Znth i xs 0 <= 100 ->
          safeExec (eq (rev (sublist i (Zlength (xs ++ x :: nil)) (xs ++ x :: nil))))
             (keep (sublist 0 i (xs ++ x :: nil))) X ->
          TT && emp |-- “ safeExec (eq (rev (sublist i (Zlength xs) xs)))
             (keep (sublist 0 i xs)) X ” && emp"""
        cases = {
            "push": extend,
            "wrong_offset": extend.replace("(j+1)", "(j+2)"),
            "out_of_range": extend.replace("j < Zlength", "j <= Zlength"),
            "changed_prefix": extend.replace("(i+1) (xs ++", "(i+2) (xs ++"),
            "pop": shrink,
            "possibly_empty": shrink.replace("i < Zlength", "i <= Zlength"),
        }
        raw = (header + "Require Import Slices.\n" + "".join(
            f"Definition {name} := {body}.\n" for name, body in cases.items())).encode()
        root = Path(os.getenv("TESPEC_TEST_RUNTIME") or bundled_qcip_root())
        runtime = []
        for module in (_STATE, "MonadLib.StateRelMonad.StateRelMonad"):
            src = root / "SeparationLogic" / Path(*module.split(".")).with_suffix(".v")
            obj = src.with_suffix(".vo")
            runtime.append(dict(module=module, source=str(src), sha256=sha256(src.read_bytes()).hexdigest(),
                                compiled=str(obj), compiled_sha256=sha256(obj.read_bytes()).hexdigest()))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "Slices.v"
            path.write_bytes(library)
            manifest = {
                "files": {"goal": "Goals.v"}, "qcip_root": str(root),
                "coq_dependencies": [dict(module="Slices", source=str(path), staged=str(path),
                                          sha256=sha256(library).hexdigest())],
                "generated_coq_dependencies": [], "runtime_dependencies": runtime,
            }
            hints = {"path": "safeExec(P,observe(p,i),X) && safeExec(Q,keep(p),X)",
                     "goal": "safeExec(P,observe(p,j),X) && safeExec(Q,keep(p),X)"}
            imported = imported_tactics(manifest, raw, hints)
            roots = list(cases)
            with patch.object(auto_decide, "fair_search", return_value="intros; entailer!; rel_slice"):
                program = bound_post_program(roots, [], {}, {}, raw=raw, imported=imported)
            log = _compile_original(manifest, None, raw, auto_decide._batch_program(program, roots),
                                    time.monotonic() + 35)
            self.assertEqual(auto_decide._batch_roots(log, roots), ["push", "pop"])
            auto_decide._verified_assumptions(log, len(roots))
