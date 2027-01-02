"""The alignment comparison must preserve a complete original batch."""
import unittest
from copy import deepcopy

from tools.benchmark import alignment_replay as replay


class AlignmentReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = replay.read(replay.ROOT / "paper/evidence/boundaries-alignment.json")

    def test_single_regression_and_original_batch(self):
        self.assertEqual(replay.summary(self.data), self.data["summary"])
        plan = self.data["plan"]
        self.assertEqual(plan["offered"], plan["roots"])
        for trial in self.data["trials"]:
            missing = [r for r in plan["roots"] if r not in trial["checked"]]
            self.assertEqual(missing, plan["pending"] if trial["mode"] == "baseline" else [])

    def test_no_extra_or_uncapped_tactic(self):
        control = f"Definition checked_0 := (unfold r; timeout 2 (timeout 1 ({replay.BASE})))."
        self.assertEqual(replay.programs(control, ["r"])["offered"], ["r"])
        for altered in (control + replay.BASE, control.replace("timeout 1", "timeout 2"),
                        control.replace(replay.BASE, replay.EXTRA)):
            with self.assertRaises(ValueError):
                replay.programs(altered, ["r"])

    def test_reject_changed_batch_or_trials_even_with_new_digest(self):
        for mutate in (lambda p, t: p["target"].pop(), lambda p, t: p["indices"].pop(),
                       lambda p, t: p.update(root_s=4), lambda p, t: p["offered"].clear(),
                       lambda p, t: t.pop(0), lambda p, t: t[0].update(cache=True),
                       lambda p, t: t[1].update(program_sha256=t[2]["program_sha256"]),
                       lambda p, t: t[4]["checked"].reverse(), lambda p, t: t[2]["assumptions"].pop(),
                       lambda p, t: t[3].update(wall=-1)):
            with self.subTest(mutate=mutate):
                data = deepcopy(self.data)
                parts = [data["plan"], data["trials"]]
                mutate(*parts)
                data["sha256"] = replay.digest(parts)
                with self.assertRaises(ValueError):
                    replay.summary(data)
