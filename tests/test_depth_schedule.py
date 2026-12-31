import unittest

from tools.benchmark.depth_study import fits


class RetryScheduleTests(unittest.TestCase):
    def test_predict_only_exhausted_arms(self):
        short = {"status": "UNKNOWN", "reason": "loop_unroll_limit", "duration_seconds": 0.5}
        long = dict(short, duration_seconds=4)
        arms = {"inline": short, "modular": long}
        self.assertFalse(fits(arms, 4, 2))
        arms["modular"] = dict(long, status="PASS", reason="proved")
        self.assertTrue(fits(arms, 4, 2))
        self.assertFalse(fits(arms, 5, 2))
        arms["modular"] = dict(short, reason="residual_vc_requires_proof")
        self.assertFalse(fits(arms, 4, 2))

    def test_payload_is_complete_and_finite(self):
        bogus = {"status": "UNKNOWN", "reason": "loop_unroll_limit", "duration_seconds": float("nan")}
        for arms in ({"inline": bogus}, {"inline": bogus, "modular": bogus}):
            with self.assertRaises(ValueError):
                fits(arms, 4, 2)
