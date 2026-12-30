import json
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

from tools.benchmark.automation import checked_timeout, summarize
from tools.benchmark.effect_study import sha


class AutomationEvidenceTests(unittest.TestCase):
    def test_timeout_needs_checked_entry_and_unchanged_proof(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            goal = folder / "goal.v"
            goal.write_text("Definition R := True.")
            manifest = folder / "manifest.json"
            manifest.write_text(json.dumps({"files": {"goal": str(goal)}}))
            proof = {
                "certificate": "KERNEL_CHECKED",
                "proof_roots": ["R"],
                "goal_sha256": sha(goal),
                "manifest_sha256": sha(manifest),
                "proof_program": "exact I.",
                "proof_program_sha256": sha256(b"exact I.").hexdigest(),
            }
            attempt = {
                "reason": "qcp_timeout",
                "execution_error": "timeout",
                "original_manifest": str(manifest),
            }
            case = {"entry_match": {"attempts": [attempt]}}
            self.assertIsNone(checked_timeout(case))
            attempt["proof"] = proof
            self.assertEqual(checked_timeout(case)["proof_roots"], ["R"])
            proof["proof_program"] = "auto."
            with self.assertRaises(ValueError):
                checked_timeout(case)
            proof["proof_program"] = "exact I."
            goal.write_text("Definition R := False.")
            with self.assertRaises(ValueError):
                checked_timeout(case)

    def test_only_one_arm_left_and_dual_failures_are_distinct(self):
        subject = {
            "after_paired": "UNKNOWN",
            "after_modular": "UNKNOWN",
            "after_inline": "PASS",
            "after_inline_reason": "open",
            "after_modular_reason": "open",
            "external_cohort": 1,
            "entry": "C",
        }
        calls = {
            ("s", "t", "1"): subject,
            ("s", "t", "2"): dict(subject, after_inline="UNKNOWN"),
            ("s", "t", "3"): dict(subject, entry="callback"),
            ("s", "t", "4"): dict(subject, after_inline="FAIL", after_paired="FAIL"),
        }
        a = {
            "suite": "s",
            "task": "t",
            "input": "1",
            "arm": "modular",
            "cause": "open",
            "queries": {"return": 2},
        }
        rows = [a, dict(a, input="2"), dict(a, input="2", arm="inline")]
        result = summarize(calls, rows)
        self.assertEqual(result["external"], result["s"])
        self.assertEqual(result["s"]["modular"]["other_passed"], {"open": 1})
        self.assertEqual(result["s"]["inline"]["other_passed"], {})
        self.assertEqual(result["s"]["modular"]["open_queries"], {"return": 4})
        for broken in (rows[1:], [*rows, a], [dict(a, cause="missing"), *rows[1:]]):
            with self.assertRaises(ValueError):
                summarize(calls, broken)
