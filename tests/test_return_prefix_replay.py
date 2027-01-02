"""A shorter hint list can only remove work on an identical request."""
from copy import deepcopy
import unittest

from tools.benchmark import return_prefix_replay as replay


class ReturnPrefixReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = replay.read(replay.DEFAULT)

    def test_one_compilation_per_shared_pair(self):
        stats = replay.summary(self.data["plan"], self.data["trials"])
        self.assertEqual(stats, self.data["summary"])
        self.assertEqual(stats["per_cohort"]["base"]["compilations"], 2 * stats["calls"])
        self.assertEqual(stats["per_cohort"]["norm"]["compilations"], stats["calls"])

    def test_receipts_are_for_the_same_observation_and_program(self):
        for change in (lambda p, t: p.update(returned=-1),
                       lambda p, t: p["scripts"].reverse(),
                       lambda p, t: t.pop(),
                       lambda p, t: t[1].update(mode="norm"),
                       lambda p, t: t[2]["left"].update(request_sha256="0" * 64),
                       lambda p, t: t[3]["right"].update(compiler_sha256="1" * 64),
                       lambda p, t: t[3].update(cpu=float("nan"))):
            data = deepcopy(self.data)
            plan, trials = data["plan"], data["trials"]
            change(plan[trials[0]["id"]], trials)
            with self.assertRaises(ValueError):
                replay.summary(plan, trials)
