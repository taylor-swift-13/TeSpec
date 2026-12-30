"""The negative control must be blind to the expected output."""

import unittest

from tools.benchmark.word_controls import change_one, summary


class ProposalControlTests(unittest.TestCase):
    def test_selection_and_integer_range(self):
        def change(head):
            batches = [
                {"first": "99"},
                {"z": "11", "a": f"{head},2"},
                {"empty": ""},
            ]
            picked = change_one(batches)
            self.assertEqual(batches[1]["a"], f"{head},2")
            return picked

        self.assertEqual(change(0), (1, "a", "1,2"))
        self.assertEqual(change(-128), (1, "a", "-127,2"))
        self.assertEqual(change(255), (1, "a", "254,2"))
        with self.assertRaises(ValueError):
            change_one([{"empty": ""}])

    def test_keep_all_queries_in_the_denominator(self):
        row = {"requests": 1, "proposals": 2, "inline": "PASS", "guards": [{}]}
        control = {"status": "UNKNOWN", "reason": "unverified_external_call", "complete": False}
        stats = summary([dict(row, control=control), dict(row, inline="UNKNOWN", guards=[])])
        self.assertEqual(stats["inputs"], 2)
        self.assertEqual(stats["controls"], 1)
        self.assertEqual(stats["post_guards"], 1)
        self.assertEqual(stats["control_complete"], 0)
