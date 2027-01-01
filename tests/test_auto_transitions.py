"""Relation rules are hints. Each state, frame and premise remains a kernel goal."""

import os
import re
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
from spectest.auto_transitions import eligible, transition_rules
from spectest.core import bundled_qcip_root

_STATE = "MonadLib.StateRelMonad.safeexec_lib"


class RelationalSteps(unittest.TestCase):
    def test_index_only_predecessors_and_visible_steps(self):
        self.assertTrue(eligible("safeExec P c Q -> emp |-- emp"))
        self.assertFalse(eligible("emp |-- safeExec P c Q"))
        self.assertFalse(eligible("unsafeExec P c Q -> emp |-- emp"))
        state = {"runtime_dependencies": [{"module": _STATE}]}
        stmt = ": safeExec P c Q -> safeExec P c' Q"
        terms = [("Lib.advance'", stmt), ("Lib.x. Abort.", stmt)]
        self.assertEqual(transition_rules(terms, {}, [], {"safeExec"}), "")
        self.assertEqual(transition_rules(terms, state, [], set()), "")
        single = [("Lib.one", ": safeExec P c Q")]
        self.assertEqual(transition_rules(single, state, [], {"safeExec"}), "")
        index = transition_rules(terms, state, [], {"safeExec"})
        self.assertIn("use Lib.advance'", index)
        self.assertNotIn("Abort", index)
        self.assertNotIn(stmt, index)

    def test_symbolic_step_and_initialization(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        header = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Require Import MonadLib.StateRelMonad.StateRelMonad.
Local Open Scope sac.
Local Open Scope Z_scope.
"""
        library = (header + """
Definition label (i : Z) : program Z Z := StateRelMonad.ret i.
Definition dispatch (i : Z) := if Z.eq_dec i 0 then label 0 else label (i+1).
Lemma step : forall (i : Z) P X, i <> 0 ->
  safeExec P (dispatch i) X -> safeExec P (label (i+1)) X.
Proof. intros. unfold dispatch in *. destruct (Z.eq_dec i 0); auto. contradiction. Qed.
Global Opaque dispatch.
""").encode()
        step = """forall (i : Z) (P : Z -> Prop) (X Y : Z -> Z -> Prop),
          0 < i -> safeExec P (dispatch i) X -> TT && emp |--
          “ safeExec P (label (i+1)) X ” && emp"""
        seed = """safeExec (fun s : Z => s = 7) (label 4)
          (fun r s => Monad.bind (update' (fun _ : Z => 7)) (fun _ => label 4) 2 r s)"""
        def folded(guard):
            return ("(8 # Int |-> 3) |-- EX (xs : list Z), "
                    f"“ {guard} ” && IntArray.full 8 1 xs")

        cases = {
            "advance": step,
            "bad_guard": step.replace("0 < i", "i = 0"),
            "bad_output": step.replace("i+1", "i+2"),
            "bad_post": step.replace("(i+1)) X", "(i+1)) Y"),
            "bad_frame": step.replace("” && emp", "” && (8 # Int |-> 2)"),
            "init": seed,
            "bad_init": seed.replace("s = 7", "s = 3"),
            "closed_package": folded(seed),
            # A valid proof under a binder cannot export its local relation.
            "local_package": "forall z : Z, " + folded(seed.replace("7", "z")),
            "wrong_package": folded(seed.replace("s = 7", "s = 3")),
        }
        raw = (header + "Require Import Channels.\n" + "".join(
            f"Definition {name} := {goal}.\n" for name, goal in cases.items()
        )).encode()
        root = bundled_qcip_root()
        runtime = []
        for module in (_STATE, "MonadLib.StateRelMonad.StateRelMonad"):
            src = root / "SeparationLogic" / Path(*module.split(".")).with_suffix(".v")
            obj = src.with_suffix(".vo")
            runtime.append({
                "module": module, "source": str(src), "sha256": sha256(src.read_bytes()).hexdigest(),
                "compiled": str(obj), "compiled_sha256": sha256(obj.read_bytes()).hexdigest(),
            })
        with TemporaryDirectory() as folder:
            path = Path(folder) / "Channels.v"
            path.write_bytes(library)
            manifest = {
                "files": {"goal": "Goals.v"},
                "coq_dependencies": [{
                    "module": "Channels", "source": str(path), "staged": str(path),
                    "sha256": sha256(library).hexdigest(),
                }],
                "generated_coq_dependencies": [],
                "runtime_dependencies": runtime,
                "qcip_root": str(root),
            }
            roots = list(cases)
            hints = {"path": "safeExec(P,dispatch(i),X)", "goal": "safeExec(P,label(i+1),X)"}
            imported = imported_tactics(manifest, raw, hints)
            self.assertIn("use Channels.step", imported)

            def isolate(search, *args, body, **kwargs):
                if "IntArray.full" in body:
                    step = re.search(r"let k := constr:\(tespec_package_\d+\) in exact \(proj1 k\)", search)
                    self.assertIsNotNone(step)
                    return step[0]
                if eligible(body):
                    self.assertIn("unshelve transition_search", search)
                    return "unshelve transition_search"
                return "unshelve transition_seed"

            with patch.object(auto_decide, "fair_search", isolate):
                proof = bound_post_program(roots, [], {}, {}, raw=raw, imported=imported)
            log = _compile_original(
                manifest, None, raw, auto_decide._batch_program(proof, roots),
                time.monotonic() + 35,
            )
            self.assertEqual(auto_decide._batch_roots(log, roots), ["advance", "init", "closed_package"])
            auto_decide._verified_assumptions(log, len(roots))
