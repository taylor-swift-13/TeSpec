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

    def test_same_conclusion_on_distinct_paths_keeps_both_obligations(self):
        from tools.benchmark.branch_queries import fanout

        case = {
            "vc_results": [{"kind": "return", "goal": "x", "path": p} for p in ("a", "b")],
            "auto_route": {"wall_seconds": 0.75},
        }
        observed = fanout(case)
        self.assertEqual(observed["return_paths"], "2")
        self.assertEqual(observed["return_goals"], "1")
        new = {self.a: _receipt(3) | observed, self.b: _receipt(7) | fanout({})}
        rows = list(pairs(new, new))
        timing = summarize(rows, self.calls)["downstream"]
        self.assertEqual(timing["after_timed_arms"], 1)
        self.assertEqual(timing["after_auto_ms"], 750)
        self.assertEqual(timing["after_returns"], 2)
        for field in ("after_return_goals", "after_return_paths"):
            with self.assertRaises(ValueError):
                summarize([dict(rows[0], **{field: "3"}), rows[1]], self.calls)
