"""Pair native branch counts only when both outcomes and original goals match."""

import unittest

from tools.benchmark.branch_queries import pairs, summarize


def _receipt(n, marker="a", goal="b"):
    return {
        "native": marker * 64,
        "goal": goal * 64,
        "pure_queries": str(n),
        "evaluated_true": str(n - 1),
        "evaluated_false": "0",
        "smt_fallback": "1",
    }


class BranchQueriesTests(unittest.TestCase):
    def setUp(self):
        self.calls = {("s", "a", "x"): {"entry": "C", "external_cohort": 1}}
        self.a = ("s", "a", "x", "inline")
        self.b = ("s", "a", "x", "modular")
        self.old = {self.a: _receipt(3), self.b: _receipt(7)}

    def test_changed_execution_or_root_excluded_and_counted(self):
        for other in (_receipt(5, marker="c"), _receipt(5, goal="c")):
            rows = pairs(self.old, {self.a: _receipt(2), self.b: other})
            totals = summarize(rows, self.calls)["all"]
            self.assertEqual(totals["arms"], 2)
            self.assertEqual(totals["changed"], 1)
            self.assertEqual(totals["before_pure_queries"], 3)
            self.assertEqual(totals["after_pure_queries"], 2)
            self.assertEqual(totals["fewer"], 1)

    def test_missing_report_never_counts_as_zero_cost(self):
        empty = dict.fromkeys(_receipt(1), "")
        rows = list(pairs(self.old, {self.a: _receipt(2), self.b: empty}))
        totals = summarize(rows, self.calls)["all"]
        self.assertEqual(totals["before_only"], 1)
        self.assertEqual(totals["before_pure_queries"], 3)
        for bad in (rows[1:], rows + rows, [dict(rows[0], after_smt_fallback=5), rows[1]]):
            with self.assertRaises(ValueError):
                summarize(bad, self.calls)
