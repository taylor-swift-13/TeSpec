"""A CN launch has an execution stage, independent of the verdict."""

import unittest

from tools.benchmark.effects_comparison import launched_workload


class LaunchedCost(unittest.TestCase):
    def test_excludes_partial_jobs_but_counts_abnormal_exits(self):
        rows, jobs = [], {}
        for task, uid, stage, outcome in (
            ("whole", "a", "execute", "PASS"),
            ("whole", "b", "execute", "abnormal_exit"),
            ("partial", "a", "execute", "PASS"),
            ("partial", "b", "link", "link_failed"),
            ("missing", "a", "", "no_cn"),
        ):
            rows.append({"task": task, "id": uid, "cn": outcome, "same_code": bool(stage)})
            if stage:
                jobs[task, uid] = {
                    "status": "PASS" if outcome == "PASS" else "RUNTIME_FAILURE",
                    "reason": outcome, "stage": stage,
                    "stages": [{"stage": stage, "seconds": 2.75}],
                }
        entries = launched_workload(rows, jobs)
        self.assertEqual([(r["task"], r["id"]) for r in entries], [("whole", "a"), ("whole", "b")])
        self.assertEqual(sum(r["stage_seconds"]["execute"] for r in entries), 5.5)
