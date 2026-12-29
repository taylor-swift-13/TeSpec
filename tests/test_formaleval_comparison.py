"""Counting checks for the two matched studies."""

import unittest

from tools.benchmark import comparison as counts


class ComparisonTests(unittest.TestCase):
    def test_task_and_input_denominators(self):
        rows = [
            {"task": "a", "ok": True},
            {"task": "b", "ok": True},
            {"task": "a", "ok": False},
            {"task": "c", "ok": False},
        ]
        self.assertEqual(counts.task_hits(rows, lambda t: t["ok"]), [2, 2, 1])
        self.assertEqual(counts.task_hits([], bool), [0, 0, 0])
        with self.assertRaises(ValueError):
            counts.unique(rows, "task")

    def test_failed_harness_does_not_reject(self):
        cases = [
            {"x": "PASS", "y": "CRASH"},
            {"x": "RUNTIME_FAILURE", "y": "FAIL"},
            {"x": "FAIL", "y": "UNKNOWN"},
            {"x": "FAIL", "y": "CRASH"},
        ]
        a = counts.pair_summary(cases, "x", "y")
        self.assertEqual(a["joint"], 2)
        self.assertEqual(a["different"], 1)
        self.assertEqual(a["cn_qcp"]["open_reject"], 1)

    def test_a_failure_must_reach_the_original_return(self):
        pos = {"status": "PASS", "returns": [{"status": "VALID"}]}
        neg = {
            "status": "FAIL",
            "phases": {"postcondition": "FAIL"},
            "returns": [{"status": "INVALID", "false_in_all_branches": True}],
        }
        self.assertTrue(counts.control_checks(pos, neg)["detect"])
        self.assertFalse(counts.control_checks(pos, neg)["closed_phases"])
        self.assertFalse(counts.control_checks(pos | {"returns": []}, neg)["detect"])
        self.assertFalse(
            counts.control_checks(pos, neg | {"phases": {"safety": "FAIL"}})["detect"]
        )
        neg["returns"][0]["false_in_all_branches"] = False
        self.assertFalse(counts.control_checks(pos, neg)["detect"])

    def test_detection_is_stricter_than_a_negative_verdict(self):
        rows, stats = counts.transfer()
        for m in counts.MODES:
            eligible = [x for x in rows if x["cn"] and x[m + "_detect"]]
            self.assertTrue(eligible)
            for x in eligible:
                self.assertEqual(x[m], "PASS")
                self.assertEqual(x["negative_" + m], "FAIL")
                self.assertTrue(x[m + "_return_refuted"])
            group = stats["pairs"]
            self.assertLess(group[m + "_detect"][0], group[m + "_negative"]["FAIL"])
            self.assertLessEqual(group[m + "_closed"][0], group[m + "_detect"][0])
        self.assertLess(stats["same"]["points"], stats["pairs"]["points"])
        self.assertLess(stats["pairs"]["tasks"], stats["all"]["tasks"])
