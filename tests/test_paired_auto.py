"""The unit of measurement is a distinct QCP execution with a checked outcome."""

import unittest

from tools.benchmark.paired_auto import checked_execution_digest, summary


class PairedAutoTests(unittest.TestCase):
    def test_only_a_missing_candidate_can_have_no_source(self):
        rejected = {
            "status": "UNKNOWN",
            "reason": "no_concrete_candidate",
            "execution_completed": False,
            "scope": "NOT_REPORTED",
        }
        self.assertIsNone(checked_execution_digest(rejected))
        for change in (
            {"status": "PASS"},
            {"reason": "unavailable"},
            {"scope": "inline"},
            {"execution_completed": True},
            {"command": ["symexec"]},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                checked_execution_digest(rejected | change)

    def test_recovery_and_regression_do_not_cancel(self):
        rows = [
            {
                "strategy": "inline",
                "effective_status": "CRASH",
                "expected_match": True,
                "completed": False,
                "seconds": 0.1,
                "archive_mismatch": "ERROR",
                "before": {"status": "CRASH", "match": True, "completed": False},
            },
            {
                "strategy": "modular",
                "effective_status": "CRASH",
                "expected_match": False,
                "completed": False,
                "seconds": 0.2,
                "before": {"status": "CRASH", "match": True, "completed": False},
            },
            {
                "strategy": "inline",
                "effective_status": "FAIL",
                "expected_match": True,
                "completed": True,
                "seconds": 0.3,
                "archive_mismatch": "PASS",
                "before": {"status": "PASS", "match": False, "completed": True},
            },
        ]
        counts = summary(rows)
        self.assertEqual(counts["executions"], 3)
        self.assertEqual(counts["completed"], 1)
        self.assertEqual(counts["matches"], 2)
        self.assertEqual(counts["statuses"], {"CRASH": 2, "FAIL": 1})
        self.assertEqual(counts["strategies"]["modular"]["matches"], 0)
        self.assertEqual(counts["archive"]["recovered"], 2)
        self.assertEqual(counts["archive"]["regressions"], 1)
        self.assertEqual(counts["archive"]["transitions"]["PASS"], {"FAIL": 1})
        self.assertEqual(counts["before"]["archive_already_matched"], 1)
        self.assertEqual(counts["before"]["recovered"], 1)
        self.assertEqual(counts["before"]["regressions"], 1)
        del rows[0]["before"]
        with self.assertRaisesRegex(ValueError, "partial baseline"):
            summary(rows)

    def test_missing_baseline_does_not_imply_a_matching_run(self):
        rows = [
            {
                "strategy": "inline",
                "effective_status": "UNKNOWN",
                "expected_match": False,
                "completed": True,
                "seconds": 0.5,
                "archive_mismatch": "UNKNOWN",
            }
        ]
        counts = summary(rows)
        self.assertNotIn("before", counts)
        self.assertEqual(counts["matches"], 0)
        self.assertEqual(counts["archive"]["recovered"], 0)
        self.assertEqual(counts["archive"]["regressions"], 0)
