"""Control runs measure work, while only original roots authorize decisions."""

import unittest

from tools.benchmark.projection_controls import proposal_channels
from tools.benchmark.zero_study import ORDER, summarize


def sample():
    return {
        "arm": ["s", "task", "x", "modular"],
        "goal_sha256": "a" * 64,
        "status": "PASS",
        "guards": [
            {
                "term": "N:can(?,0)",
                "value": "0",
                "guard_vc": 3,
                "status": "VALID",
                "roots": ["guard"],
                "certificate": "KERNEL_CHECKED",
                "compiler_sha256": "b" * 64,
                "receipt_sha256": "c" * 64,
                "proof_sha256": "d" * 64,
            }
        ],
        "runs": [
            {
                "enabled": True,
                "guards": 1,
                "vcs": 4,
                "paths": 1,
                "returns": 1,
                "timeout": False,
                "goal_sha256": "a" * 64,
                "seconds": 1,
            }
            if enabled
            else {"enabled": False, "timeout": True, "seconds": 30}
            for enabled in ORDER
        ],
    }


class BitStudy(unittest.TestCase):
    def test_transcripts_separate_the_return_slot_from_truth_queries(self):
        answers = {"N:y(1,?)": False, "P:y(1,0)": True, "N:y(?,0)": None}
        values, counts = proposal_channels({"predicate_queries": answers})
        self.assertEqual(values, {"N:y(1,?)": "0", "P:y(1,0)": "1"})
        self.assertEqual(counts["predicate_queries"], 3)
        for k in ("N:y(1,0)", "N:y(?,?)", "N:y([?],0)"):
            with self.assertRaises(ValueError):
                proposal_channels({"predicate_queries": {k: False}})

    def test_timeouts_contribute_time_and_no_invented_counts(self):
        stats = summarize([sample()])
        self.assertEqual(stats["off_timeouts"], 2)
        self.assertEqual(stats["off_seconds"], 30)
        self.assertNotIn("off_vcs", stats)
        self.assertEqual(stats["on_vcs"], 4)
        self.assertEqual(stats["checked"], 1)

    def test_missing_receipts_and_changed_goals(self):
        for mutate in (
            lambda r: r["guards"][0].update(status="UNKNOWN"),
            lambda r: r["guards"][0].update(proof_sha256=""),
            lambda r: r["runs"][1].update(goal_sha256="f" * 64),
            lambda r: r["runs"][2].update(guards=0),
            lambda r: r["runs"].pop(),
        ):
            row = sample()
            mutate(row)
            with self.assertRaises(ValueError):
                summarize([row])
