"""An input exclusion needs more evidence than a failed substitution."""

import json
import tempfile
import unittest
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import ground_rejections as audit


class GroundRejectionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.manifest = self.base / "manifest.json"
        goal, source = self.base / "goal.v", self.base / "input.c"
        goal.write_text("Definition pre := False.")
        source.write_text("int f(int x);")
        vc = {
            "case_id": "one",
            "function": "f",
            "target_layout": {},
            "source": str(source),
            "files": {"goal": str(goal)},
            "immutable_sha256": {"goal": audit.sha(goal)},
            "residual_goals": ["proof_of_pre"],
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
        }
        self.manifest.write_text(json.dumps(vc))
        self.case = {
            "entry_match": {
                "status": "UNKNOWN",
                "attempts": [{"candidate": 0, "reason": "compiler_rejected"}],
            },
            "reason": "concrete_entry_unavailable",
            "status": "UNKNOWN",
            "preconditions": [{"goal": "pre", "status": "UNKNOWN"}],
            "arguments": {"x": 5},
            "bindings": {"y": 6},
            "type_bindings": {},
            "spec": None,
            "id": "one",
            "generated_source": str(source),
            "generated_source_sha256": audit.sha(source),
            "target_layout": {},
            "vc": dict(vc, manifest=str(self.manifest)),
        }
        self.key = self.instance()
        self.proof = {
            "certificate": "KERNEL_CHECKED",
            "status": "UNSAT",
            "entry_decision": "UNSAT",
            "targets": ["proof_of_pre"],
            "proof_roots": ["pre"],
            "goal_sha256": self.key["goal_sha256"],
            "manifest_sha256": audit.sha(self.manifest),
            "proof_program": "check",
            "proof_program_sha256": sha256(b"check").hexdigest(),
            "compiler": {"sha256": "a" * 64, "proof_dependencies": {}},
            "assumptions": [],
        }

    def instance(self):
        return audit.instance(self.case, self.base, "f", {"args": {"x": 5}})

    def test_exact_negative_receipt_does_not_overwrite_verdict(self):
        with patch.object(audit, "decide_entry", return_value=self.proof) as decide:
            row = audit.refute(self.case, self.key, 100)
        decide.assert_called_once_with(
            self.case, {"proof_of_pre"}, 100, diagnostics={}, refute_ground=True
        )
        self.assertEqual(row["decision"], "BINDING_UNSAT")
        self.assertEqual(self.case["status"], "UNKNOWN")
        self.assertNotIn(str(self.base), json.dumps(row))

    def test_input_exclusion_replays_captured_values_and_both_proofs(self):
        capture = {"memory": [{"address": 128, "type": "int", "value": -3}]}
        memory = audit.Memory.from_binding(32, capture["memory"])
        native = dict(
            self.case,
            target_layout={"architecture_bits": 32},
            generated_inputs=["y"],
            memory_search={"fixed": True, "plan": memory.receipt()},
            preconditions=[{"goal": "pre", "status": "UNKNOWN", "proof": "manual"}],
        )
        self.proof["compiler"]["qcp_prelude_object_sha256"] = "e" * 64
        self.proof.update(
            reason="no_compatible_word",
            observation={"array": "IntArray", "base": 128, "count": 1},
        )
        pair = []
        for arm in audit.ARMS:
            folder = self.base / arm
            (folder / "native").mkdir(parents=True)
            (folder / "native/report.json").write_text(
                json.dumps({"results": [native]})
            )
            proof = deepcopy(self.proof)
            proof["compiler"]["paired_entry"] = {
                "owner": "inline",
                "shared": arm != "inline",
                "request_sha256": "d" * 64,
            }
            matching = dict(self.case["entry_match"], status="REJECTED", proof=proof)
            pair.append((dict(native, status="INVALID", entry_match=matching), folder))
        with patch.object(audit, "refute_input", return_value=self.proof) as replay:
            result = audit.domain_refutation(pair, capture, 500)
            self.assertEqual(result["decision"], "INPUT_UNSAT")
            self.assertEqual(replay.call_count, 1)
            altered = deepcopy(capture)
            altered["memory"][0]["value"] = 3
            with self.assertRaises(ValueError):
                audit.domain_refutation(pair, altered, 500)
            with self.assertRaises(ValueError):
                audit.domain_refutation(pair[:1], capture, 500)
            pair[1][0]["entry_match"]["proof"]["observation"]["count"] += 1
            with self.assertRaises(ValueError):
                audit.domain_refutation(pair, capture, 500)

    def test_inconclusive_attempts_are_never_refutations(self):
        def missing(*args, diagnostics, **kwargs):
            diagnostics.update(
                reason="compiler_rejected", compiler_message=str(self.base)
            )

        with patch.object(audit, "decide_entry", side_effect=missing):
            row = audit.refute(self.case, self.key, 100)
        self.assertEqual(row, {"decision": "UNKNOWN", "reason": "compiler_rejected"})

    def test_wrong_root_sign_or_proof_fails_closed(self):
        for field in (
            "certificate",
            "entry_decision",
            "status",
            "targets",
            "goal_sha256",
            "proof_roots",
            "manifest_sha256",
            "proof_program",
        ):
            with (
                self.subTest(field=field),
                patch.object(
                    audit, "decide_entry", return_value={**self.proof, field: "other"}
                ),
                self.assertRaises(ValueError),
            ):
                audit.refute(self.case, self.key, 100)

    def test_different_substitutions_and_stale_goal(self):
        self.case["bindings"]["y"] = 5
        self.assertNotEqual(self.key, self.instance())
        (self.base / "goal.v").write_text("Definition pre := True.")
        with self.assertRaises(ValueError):
            self.instance()

    def test_ambiguous_attempt_history_is_rejected(self):
        self.case["entry_match"]["attempts"] *= 2
        with self.assertRaises(ValueError):
            self.instance()
