"""An ablation credits only the same VC checked in both repetitions."""

import copy
import unittest

from tools.benchmark.module_study import ORDER, summarize


def row():
    obj = {"object_sha256": "a" * 64, "wrapper_sha256": "b" * 64, "reused": True}
    runs = [
        {"shared": enabled, "seconds": 2, "checked": [0, 1] if i == 1 else [0],
         "open": {} if i == 1 else {"timeout": 1},
         "receipts": {"a" * 64: obj if enabled else {}}}
        for i, enabled in enumerate(ORDER)
    ]
    return {"arm": ["fe", "problem", "test", "inline"], "indices": [7, 8], "groups": 2,
                "goal": "goal", "identities": ["x", "y"], "bytes": 300000, "runs": runs}


class ModuleStudyTests(unittest.TestCase):
    def test_stability_and_elapsed_cost(self):
        data = summarize([row()])
        self.assertEqual(data["shared"]["checked_twice"], 1)
        self.assertEqual(data["shared"]["checked_across_runs"], 3)
        self.assertEqual(data["shared"]["complete_twice"], 0)
        self.assertEqual(data["separate"]["checked_across_runs"], 2)
        self.assertEqual(data["separate"]["mean_seconds"], 2)

    def test_identical_goals_and_complete_populations(self):
        base = row()
        ledger = {(*base["arm"], str(i)): {"before_identity": h, "original_goal_sha256": "goal"}
                  for i, h in zip(base["indices"], base["identities"])}
        summarize([base], ledger)
        for key, value in (("indices", [7, 7]), ("goal", "new"),
                           ("identities", ["y", "x"]), ("runs", base["runs"][:-1])):
            with self.assertRaises(ValueError):
                summarize([dict(base, **{key: value})], ledger)
        with self.assertRaises(ValueError):
            summarize([base, base], ledger)
        for key, value in (("checked", [0, 0]), ("open", {}), ("receipts", {})):
            wrong = copy.deepcopy(base)
            wrong["runs"][0][key] = value
            with self.assertRaises(ValueError):
                summarize([wrong])
