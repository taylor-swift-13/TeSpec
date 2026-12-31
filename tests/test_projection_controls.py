"""Adversarial checks for the archived projection study."""

import json
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

from spectest.auto_vc import path_record
from tools.benchmark import projection_controls as study


class ProjectionControlTests(unittest.TestCase):
    def test_guard_must_check_its_own_original_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            manifest, artifact = folder / "manifest.json", folder / "receipt.json"
            manifest.write_text("{}")
            vc = {
                "kind": "partial_solve",
                "status": "UNKNOWN",
                "path": "emp",
                "goal": "f(9) == 11",
                "proof_roots": ["wit"],
            }
            p = {"term": "Z:f(9)", "value": "11", "guard_vc": 0}
            decision = {
                "status": "VALID",
                "vc_index": 0,
                "artifact": str(artifact),
                "certificate": "KERNEL_CHECKED",
            }
            case = {
                "vc_results": [dict(vc, status="VALID", auto_decision=decision)],
                "target_layout": {},
                "auto_route": {"results": [decision]},
                "vc": {"manifest": str(manifest), "immutable_sha256": {"goal": "abc"}},
            }
            proof = {
                **decision,
                "reason": "original_decide_kernel_checked",
                "prior_reason": "result_projection",
                "decision_backend": "auto-decide",
                "goal_sha256": "abc",
                "manifest_sha256": study.sha(manifest),
                "proof_program": "proof",
                "proof_program_sha256": sha256(b"proof").hexdigest(),
                "compiler": {"sha256": "a" * 64},
                "assumptions": [],
                "supported": True,
                "proof_roots": ["wit"],
                "input": path_record({}, vc),
            }

            def checked(**updates):
                artifact.write_text(json.dumps(proof | updates))
                decision["sha256"] = study.sha(artifact)
                return study.guard_receipt(case, [vc], {"proof_of_wit": 0}, p)

            self.assertEqual(checked()["roots"], ["wit"])
            for change in [
                {"proof_roots": ["other"]},
                {"vc_index": 1},
                {"proof_program": "changed"},
                {"goal_sha256": "def"},
                {"certificate": "NOT_CHECKED"},
                {"prior_reason": "ordinary_vc"},
                {"input": path_record({}, dict(vc, goal="other"))},
            ]:
                with self.subTest(change=change), self.assertRaises(ValueError):
                    checked(**change)

    def test_an_unused_or_decided_mutant_is_not_a_negative_control(self):
        p = {"term": "B:p(3)", "value": "0", "guard_vc": 0}
        sample = {
            "instance": {
                "result_projections": [p],
                "pending_effect_vcs": [0],
                "complete": False,
            },
            "execution_completed": True,
            "satisfied": None,
            "status": "UNKNOWN",
            "test_result": "UNKNOWN",
            "overall": "UNKNOWN",
            "vc_results": [
                {"kind": "partial_solve", "status": "UNKNOWN", "proof_roots": ["wit"]}
            ],
        }
        self.assertEqual(study.verify_rejection(sample, p["term"], "0"), [0])
        with self.assertRaises(ValueError):
            study.verify_rejection(sample, p["term"], "1")
        for change in [
            {"status": "FAIL"},
            {"overall": "PASS"},
            {"test_result": "FAIL"},
            {"satisfied": False},
            {"execution_completed": False},
            {"instance": dict(sample["instance"], pending_effect_vcs=[])},
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                study.verify_rejection(sample | change, p["term"], "0")

    def test_summary_separates_candidates_occurrences_and_proof_roots(self):
        g = {
            "term": "Z:f(2)",
            "roots": ["w"],
            "certificate": "KERNEL_CHECKED",
            "guard_vc": 0,
        }
        row = {
            "entry": "C",
            "task": "qcp/1",
            "input": "c",
            "mode": "modular",
            "query_seconds": 0.1,
            "proposals": 3,
            "status": "PASS",
            "original_vcs": 4,
        }
        rows = [
            row,
            dict(row, input="b", guards=[g, dict(g, guard_vc=1, roots=["w2"])]),
            dict(row, input="d", guards=[g]),
            {"entry": "callback", "status": "NOT_RUN"},
        ]
        stats = study.summary(rows)
        self.assertEqual(stats["inputs"], 4)
        self.assertEqual(stats["projected_inputs"], 2)
        self.assertEqual(stats["proposals"], 9)
        self.assertEqual(stats["query_seconds"], 0.3)
        self.assertEqual(stats["guard_vcs"], 3)
        self.assertEqual(stats["kernel_checked_guard_roots"], 3)
        self.assertEqual(study.select(rows, "Z")[0]["input"], "d")
        with self.assertRaises(ValueError):
            study.select(rows, "B")

    def test_missing_native_guard_is_detected_even_if_query_was_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "executor.json"
            path.write_text(
                json.dumps({"spec_test": {"instance": {"result_projections": [{}]}}})
            )
            with self.assertRaisesRegex(ValueError, "changed native projections"):
                study.audit({"instance": {"entry_only": True}, "stdout": str(path)}, {})
