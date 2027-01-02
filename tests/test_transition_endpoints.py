"""Apply an imported triple only to its own operation and valid initial state."""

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
from spectest.auto_transitions import _program_aliases
from spectest.core import bundled_qcip_root


class TransitionEndpoints(unittest.TestCase):
    def test_only_direct_program_aliases(self):
        self.assertEqual(_program_aliases(b"""
From A Require Model.
Definition wrap : Z -> program Z unit := Model.call.
Definition local_copy := Hidden.call.
Definition larger := Model.call 0.
Module Nested.
Definition inner := Model.other.
End Nested.
"""), {("A.Model", "call")})

    def test_observation_must_satisfy_the_entire_triple(self):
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
        model = (header + r"""
Definition op (n : Z) : program Z unit :=
  fun s r t => (0 <= n /\ s = 2) -> t = s+n.
Lemma spec : forall n, Hoare (fun s => 0 <= n /\ s = 2) (op n)
  (fun _ t => True /\ t = 2+n).
Proof. intros n s r t [H E] run. subst s. split; [trivial|apply run; auto]. Qed.
Global Opaque op.
""").encode()
        facade = (header + """
Require Model.
Definition wrap : Z -> program Z unit := Model.op.
Definition other (n : Z) : program Z unit := StateRelMonad.ret tt.
Lemma step : forall i j P X, i=j -> safeExec P (wrap i) X -> safeExec P (wrap j) X.
Proof. intros. subst. assumption. Qed.
""").encode()
        observation = r"""forall t : Z, safeExec (eq t) (StateRelMonad.ret tt)
          (fun r y => wrap 3 2 r y) -> (8 # Int |-> t) |--
          EX z : Z, “ z = 11 \/ z = 2+3 ” && (8 # Int |-> z)"""
        cases = {
            "project": observation,
            "wrong_state": observation.replace("wrap 3 2", "wrap 3 1"),
            "wrong_op": observation.replace("wrap 3", "other 3"),
            "wrong_output": observation.replace("2+3", "2+4"),
        }
        raw = (header + "Require Import Facade.\n" + "".join(
            f"Definition {name} := {body}.\n" for name, body in cases.items())).encode()
        root = Path(os.getenv("TESPEC_TEST_RUNTIME") or bundled_qcip_root())
        runtime = []
        for module in ("MonadLib.StateRelMonad.safeexec_lib", "MonadLib.StateRelMonad.StateRelMonad"):
            src = root / "SeparationLogic" / Path(*module.split(".")).with_suffix(".v")
            obj = src.with_suffix(".vo")
            runtime.append(dict(module=module, source=str(src), sha256=sha256(src.read_bytes()).hexdigest(),
                                compiled=str(obj), compiled_sha256=sha256(obj.read_bytes()).hexdigest()))
        with TemporaryDirectory() as folder:
            deps = []
            for name, data in (("Model", model), ("Facade", facade)):
                path = Path(folder) / (name + ".v")
                path.write_bytes(data)
                deps.append(dict(module=name, source=str(path), staged=str(path), sha256=sha256(data).hexdigest()))
            manifest = dict(files={"goal": "Goals.v"}, qcip_root=str(root), coq_dependencies=deps,
                            generated_coq_dependencies=[], runtime_dependencies=runtime)
            imported = imported_tactics(manifest, raw, {"path": "safeExec(P,wrap(i),X)"})
            self.assertIn("use Model.spec", imported)
            roots = list(cases)
            with patch.object(auto_decide, "fair_search", return_value="unshelve transition_search"):
                program = bound_post_program(roots, [], {}, {}, raw=raw, imported=imported)
            log = _compile_original(manifest, None, raw, auto_decide._batch_program(program, roots),
                                    time.monotonic() + 35)
            self.assertEqual(auto_decide._batch_roots(log, roots), ["project"])
            auto_decide._verified_assumptions(log, len(roots))
