"""Universally quantified Extern functions can only prove parametric goals."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from hashlib import sha256
from pathlib import Path

from spectest.auto_abstract_context import _signatures, prepare
from spectest.auto_decide import (
    _batch_roots,
    _verified_assumptions,
    prove_original_batch,
)
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root
from spectest.heap_encoding import Unsupported

_NAMES = ["client_return_wit_1", "client_return_wit_2"]
_GOAL = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.

(*----- Function client -----*)

Definition client_return_wit_1 :=
  TT && emp |-- “ forall (x : Z), (x = 4) -> measure x = measure 4 ” && emp.

Definition client_return_wit_2 :=
  TT && emp |-- “ forall (x : Z), 0 <= measure x ” && emp.

Module Type VC_Correct.

Axiom proof_of_client_return_wit_1 : client_return_wit_1.
Axiom proof_of_client_return_wit_2 : client_return_wit_2.

End VC_Correct.
""".encode()


class AbstractContextTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def context(self, raw=_GOAL, extern="measure"):
        source = self.root / "input.c"
        source.write_text(f"/*@ Extern ({extern}: Z -> Z) */\n")
        goal = self.root / "input_goal.v"
        goal.write_bytes(raw)
        manifest = {
            "files": {"goal": str(goal)},
            "immutable_sha256": {"goal": sha256(raw).hexdigest()},
            "source": str(source), "target_layout": {}, "coq_dependencies": [],
            "generated_coq_dependencies": [], "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        saved = self.root / "manifest.json"
        saved.write_text(json.dumps(manifest))
        return {
            "generated_source": str(source),
            "generated_source_sha256": sha256(source.read_bytes()).hexdigest(),
            "vc": dict(manifest, manifest=str(saved)),
        }

    def test_parser_accepts_only_declared_first_order_signatures(self):
        parsed = _signatures(
            '"/*@ Extern (ignored : Z -> Z) */"\n'
            "/*@ Extern Coq (f : list Z -> Z -> nat) (g : bool -> Prop) */"
        )
        self.assertEqual(set(parsed), {"f", "g"})
        for text in (
            "(f : Z -> False)", "(f : Z -> Z. Axiom bad : False.)",
            "(f: Z -> Z) (f: Z -> Z)", "(f : (Z -> Z) -> Z)", "(x.y: Z -> Z)",
            "Lean (f: Z -> Z)", "(f: Z -> Z) injected",
        ):
            with self.subTest(text=text), self.assertRaises(Unsupported):
                _signatures(f"/*@ Extern {text} */")

    def test_freezes_signature_and_definition_spine(self):
        case = self.context()
        prefix, _ = prepare(case, _GOAL, _NAMES)
        self.assertTrue(prefix.endswith(_GOAL[_GOAL.index(b"Definition "):_GOAL.index(b"Module Type")]))
        Path(case["generated_source"]).write_text("/*@ Extern (measure: Z -> Prop) */")
        with self.assertRaises(Unsupported):
            prepare(case, _GOAL, _NAMES)
        for bad in (
            _GOAL.replace(b"x : Z", b"measure : Z"),
            _GOAL.replace(b"Module Type", b"Axiom bad : False.\nModule Type"),
            _GOAL.replace(b"Import naive", b"Require Import Foreign.\nImport naive"),
            _GOAL.replace(b" : client_return_wit_1.", b" : client_return_wit_2."),
        ):
            with self.subTest(raw=bad), self.assertRaises(Unsupported):
                prepare(self.context(bad), bad, _NAMES)

    def test_kernel_proves_only_interpretation_independent_claims(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires QCP Coq 8.20.1")
        records = [
            {"vc": {"proof_roots": [name], "kind": "return"}, "layout": {}, "check_mode": "exact"}
            for name in _NAMES
        ]
        case = self.context()
        notes = [{}, {}]
        proved, open_root = prove_original_batch(case, records, 10000, diagnostics=notes)
        self.assertIsNotNone(proved, notes)
        self.assertIsNone(open_root)
        self.assertEqual(notes[1]["reason"], "batch_open_root")
        self.assertEqual(proved["assumptions"], [])
        self.assertEqual(proved["proof_roots"], _NAMES[:1])
        prefix, context = prepare(case, _GOAL, proved["batch_roots"])
        self.assertEqual(context, proved["compiler"]["abstract_context"])
        log = _compile_original(case["vc"], None, prefix, proved["proof_program"], time.monotonic() + 10)
        self.assertEqual(_batch_roots(log, _NAMES), _NAMES[:1])
        self.assertEqual(_verified_assumptions(log, 2), [])
        # Existing constants must never be shadowed by a Section variable.
        raw = _GOAL.replace(b"measure", b"Z")
        case = self.context(raw, "Z")
        prefix, _ = prepare(case, raw, _NAMES)
        with self.assertRaises(subprocess.CalledProcessError) as exc:
            _compile_original(case["vc"], None, prefix, proved["proof_program"], time.monotonic() + 10)
        self.assertIn(b"The command has not failed", exc.exception.stderr)
