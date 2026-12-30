"""Every projection control keeps the same batch and denominator."""

import copy
import unittest

from tools.benchmark.guard_study import ORDER, split_summary, summarize


def sample():
    return {
        "indices": [3, 5],
        "arm": ["suite", "example", "x", "modular"],
        "identities": ["a" * 64, "b" * 64],
        "roots": [["left", "right"], ["left"]],
        "proposals": 1,
        "uses": 2,
        "affected": 2,
        "runs": [
            {
                "enabled": enabled, "seconds": 3.5 if enabled else 20,
                "open": {"timeout": 2} if not enabled else {"batch_open_root": 1},
                "checked": [1] if enabled else [],
                "programs": ["c" * 64] if enabled else [],
            }
            for enabled in ORDER
        ],
    }


class GuardStudyTests(unittest.TestCase):
    def test_splits_cover_each_query_once_with_a_separate_budget(self):
        batch = sample()
        batch["runs"] = [
            {**s, "offset": i, "checked": [0], "open": {}}
            for i, s in enumerate(batch["runs"][1:3])
        ]
        report = split_summary([batch], 1)
        self.assertEqual(report["complete_batches"], 1)
        self.assertEqual(report["checked"], 2)
        batch["runs"][1]["offset"] = 0
        with self.assertRaises(ValueError):
            split_summary([batch], 1)

    def test_count_stable_checks_separately_from_any_success(self):
        batch = sample()
        batch["runs"][2].update(open={}, checked=[0, 1])
        report = summarize([batch])
        self.assertEqual((report["roots"], report["queries"]), (2, 2))
        self.assertEqual((report["on_both"], report["on_either"]), (1, 2))
        self.assertEqual((report["off_both"], report["off_either"]), (0, 0))
        self.assertEqual(report["on_seconds"], 3.5)
        self.assertEqual(report["off_seconds"], 20)

    def test_no_partial_or_unattributed_results(self):
        for changes in (
            {"checked": [1, 1]}, {"checked": [3]}, {"open": {}}, {"programs": []},
            {"enabled": False},
        ):
            batch = sample()
            batch["runs"][2].update(changes)
            with self.assertRaises(ValueError):
                summarize([batch])
        batch = sample()
        with self.assertRaises(ValueError):
            summarize([batch, copy.deepcopy(batch)])
