"""Pure alternatives use the full original VC, shared deadline and assumption audit."""

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

from spectest.auto_decide import (
    _batch_program, _batch_roots, _proof_program, _verified_assumptions,
    check_original_decision, fair_search,
)
from spectest.auto_original_arm import _arm_term, _compile_original
from spectest.core import bundled_qcip_root
from spectest.heap_encoding import Unsupported


HEADER = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
Definition saved_input : Z := 7.
"""
PURE = "(forall (a: Z) (H : (a = 2)), TT && emp |-- “ (a = 2) ” && “ (saved_input = 7) ” && emp)"
HEAP = "(forall (x: Z), x # Int |-> 2 |-- x # Int |-> 3)"


class OriginalArmTest(unittest.TestCase):
    def test_ignores_heap_disjunct_only_by_disjunction_introduction(self):
        self.assertIsNone(_arm_term(HEAP))
        self.assertIn("or_intror", _arm_term(HEAP + r" \/ " + PURE))
        self.assertIn("or_introl", _arm_term(PURE + r" \/ " + HEAP))
        self.assertIsNone(_arm_term(HEAP + r" \/ " + HEAP))

    def test_failed_proposal_keeps_search_in_same_root_budget(self):
        s = fair_search("fallback", ["one", "two"], 9, body=PURE)
        self.assertTrue(s.startswith("timeout 3 (first [solve [timeout 1 (exact "))
        self.assertTrue(s.endswith(" | fallback])"))
        self.assertEqual(fair_search("fallback", [], None, body="forall ( TT && emp"), "fallback")

    def compile_group(self, definitions, roots):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the compiled QCP Coq 8.20.1 environment")
        raw = (HEADER + definitions).encode()
        manifest = {
            "files": {"goal": "Original.v"}, "runtime_dependencies": [],
            "coq_dependencies": [], "generated_coq_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        script = _proof_program(roots, raw=raw, structural=True, batch_seconds=12)
        self.assertIn("timeout 1 (exact ", script)
        return _compile_original(
            manifest, None, raw, _batch_program(script, roots), time.monotonic() + 25
        )

    def test_entire_original_root_is_typechecked(self):
        definitions = (
            f"Definition good := {HEAP} \\/ {PURE}.\n"
            f"Definition bad := {HEAP} \\/ {PURE.replace('= 7', '= 8')}.\n"
            f"Definition other := {PURE} \\/ {HEAP}.\n"
        )
        roots = ["good", "bad", "other"]
        log = self.compile_group(definitions, roots)
        self.assertEqual(_batch_roots(log, roots), ["good", "other"])
        _verified_assumptions(log, 3)

    def test_converted_equality_still_audits_opaque_parameters(self):
        target = PURE.replace("saved_input = 7", "arbitrary = arbitrary")
        log = self.compile_group(f"Parameter arbitrary : Z.\nDefinition root := {target}.\n", ["root"])
        self.assertEqual(_batch_roots(log, ["root"]), ["root"])
        with self.assertRaisesRegex(Unsupported, "original_decide_assumptions"):
            _verified_assumptions(log, 1)

    def test_valid_neighbor_does_not_hide_an_unaudited_dependency(self):
        target = PURE.replace("saved_input = 7", "arbitrary = arbitrary")
        roots = ["clean", "opaque_equality"]
        log = self.compile_group(
            f"Parameter arbitrary : Z.\nDefinition clean := {PURE}.\n"
            f"Definition opaque_equality := {HEAP} \\/ {target}.\n", roots
        )
        self.assertEqual(_batch_roots(log, roots), roots)
        with self.assertRaisesRegex(Unsupported, "original_decide_assumptions"):
            _verified_assumptions(log, len(roots))

    def test_missing_second_root_or_changed_goal_rejects_whole_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Original.v"
            path.write_text(HEADER + f"Definition good := {PURE}.\n"
                            "Module Type VC_Correct. Axiom proof_of_good : good. End VC_Correct.\n")
            manifest = {
                "files": {"goal": str(path)}, "target_layout": {},
                "manifest": str(path.with_suffix(".json")),
                "immutable_sha256": {"goal": sha256(path.read_bytes()).hexdigest()},
            }
            Path(manifest["manifest"]).write_text(json.dumps(manifest))
            case = {"vc": manifest}
            record = {"check_mode": "exact", "layout": {}, "vc": {"proof_roots": ["good", "missing"]}}
            with self.assertRaisesRegex(Unsupported, "original_decide_interface"):
                check_original_decision(case, record, time.monotonic() + 3)
            path.write_text("Definition good := True.\n")
            record["vc"]["proof_roots"].pop()
            with self.assertRaisesRegex(Unsupported, "definition_dependency_hash_mismatch"):
                check_original_decision(case, record, time.monotonic() + 3)
