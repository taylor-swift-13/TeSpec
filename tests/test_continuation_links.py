"""Check the actual Rocq terms for frames, relational prefixes and open choices."""

import os
import shutil
import subprocess
import time
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from spectest import auto_decide as ad
from spectest.auto_bound_entry import bound_post_program
from spectest.auto_imported_facts import OPEN_WITNESSES
from spectest.auto_original_arm import _compile_original
from spectest.auto_transitions import transition_rules
from spectest.core import bundled_qcip_root


_HEADER = r"""From SimpleC.Verification Require Import VCPrelude.
Require Import MonadLib.StateRelMonad.StateRelMonad.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.

Inductive sample := silent | output (channel : Z).
Definition slot (p : Z) (w : sample) : Assertion :=
  match w with silent => “ p = 0 ” && emp | output n => p # Int |-> n end.
Definition code (w : sample) := match w with silent => 0 | output n => n end.
Definition body (n : Z) : program unit (CntOrBrk Z Z) :=
  StateRelMonad.ret (match n with Z0 => by_continue 17 | _ => by_break n end).
Definition loop_at (n : Z) : program unit Z := repeat_break body n.
Definition choice : program unit Z := fun _ r _ => r = 1 \/ r = 2.
"""
_STATE = "MonadLib.StateRelMonad.StateRelMonad"
_IMAGE = "MonadLib.StateRelMonad.safeexec_lib.result_state"
# Isolate the prefix and cancellation rules. No imported equation discharges
# the loop. The actual library's repeat_break_unfold must provide every step.
_IMPORT = OPEN_WITNESSES + """
Ltac graph_equations use := fail.
Ltac forward_chain := fail.
Ltac apply_visible t := fail.
Ltac imported_step := fail.
Ltac checked_side := fail.
Ltac join_relations := fail.
Ltac rewrite_visible k := fail.
Ltac forward_search k := fail.
Ltac closed_fact p := is_ground p.
"""


class ContinuationLinks(unittest.TestCase):
    def test_public_state_module_exposes_the_same_triples(self):
        law = ("Example.run_step", ": Hoare P operation Q")
        manifest = dict(runtime_dependencies=[dict(module=_STATE)])
        self.assertIn("use Example.run_step", transition_rules([law], manifest, [], {"safeExec"}))
        manifest["runtime_dependencies"][0]["module"] = "Other.StateRelMonad"
        self.assertEqual(transition_rules([law], manifest, [], {"safeExec"}), "")

    def test_fold_and_resume_on_the_same_witness(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output([compiler, "-v"], text=True):
            self.skipTest("requires QCP Coq 8.20.1")
        exact = (
            "(12 # Int |-> 17) ** (16 # Int |-> 8) |-- EX w : sample, "
            f"“ safeExec ATrue (loop_at (code w)) ({_IMAGE} ATrue (loop_at 0)) ” "
            "&& slot 12 w ** (16 # Int |-> 8)"
        )
        framed = exact.replace("&& slot 12 w ** (16 # Int |-> 8)", "&& TT ** TT ** slot 12 w")
        # The premise needs a real member of the nondeterministic image.
        implication = (
            "TT && emp |-- “ safeExec ATrue "
            f"(fun s r t => {_IMAGE} ATrue choice 2 s -> r = 9) "
            "(fun r t => r = 9) ” && emp"
        )
        cases = {
            "resume_ok": exact,
            "open_frame": framed,
            "other_slot": exact.replace("slot 12", "slot 20"),
            "wrong_content": exact.replace("17", "19"),
            "missing_cell": exact.replace("(16 # Int |-> 8)", "emp", 1),
            "unspent": exact.replace(" ** (16 # Int |-> 8)", "").replace(
                "|--", "** (16 # Int |-> 8) |--"),
            "member": implication,
            "no_member": implication.replace("choice 2", "choice 3"),
            "wrong_return": implication.replace("=> r = 9) ”", "=> r = 8) ”"),
        }
        raw = (_HEADER + "".join(f"Definition {k} := {v}.\n" for k, v in cases.items())).encode()
        roots = list(cases)
        root = Path(os.getenv("TESPEC_TEST_RUNTIME") or bundled_qcip_root())
        src = root / "SeparationLogic" / Path(*_STATE.split(".")).with_suffix(".v")
        obj = src.with_suffix(".vo")
        runtime = dict(module=_STATE, source=str(src), sha256=sha256(src.read_bytes()).hexdigest(),
                       compiled=str(obj), compiled_sha256=sha256(obj.read_bytes()).hexdigest())
        manifest = dict(files={"goal": "Links.v"}, coq_dependencies=[], qcip_root=str(root),
                        generated_coq_dependencies=[], runtime_dependencies=[runtime])

        def isolate(search, *args, body, preferred, **kwargs):
            tactic = "image_cut" if "TT && emp" in body else "unshelve image_path"
            self.assertIn(tactic, preferred)
            return "timeout 1 (" + tactic + ")"

        with patch.object(ad, "fair_search", isolate):
            proof = bound_post_program(roots, [], {}, {}, raw=raw, imported=_IMPORT)
        try:
            log = _compile_original(manifest, None, raw, ad._batch_program(proof, roots),
                                    time.monotonic() + 35)
        except subprocess.CalledProcessError as err:
            self.fail(err.stderr.decode()[-900:])
        self.assertEqual(ad._batch_roots(log, roots), ["resume_ok", "open_frame", "member"])
        ad._verified_assumptions(log, len(roots))
