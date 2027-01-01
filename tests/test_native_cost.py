import unittest
from copy import deepcopy
from unittest.mock import patch

from tools.benchmark import native_cost as cost


def observation(path):
    return dict(vc_results=[dict(name="V", path=path, goal="x = 0", status="VALID")],
                instance=dict(initial_memory=[]), result_scope="inline",
                abstraction_events=[], branch_evaluation={})


def recorded():
    a, b = observation("x = 0"), observation("x < 1")
    diff = cost.difference(a, b)
    trials = [dict(version=label, code=1, vcs=1, spec_sha256=diff[label]["spec_sha256"],
                   wall=1.0, cpu=0.4) for order in cost.ORDERS for label in order]
    arm = dict(key=["suite/task", "I", "inline"], spec_sha256=cost.digest(a), trials=trials,
               vcs=1, code=1, difference=diff)
    return dict(binaries=dict(before="old", after="new"), rows=[arm])


class NativeCostTest(unittest.TestCase):
    def audit(self, data):
        with patch.object(cost, "read", return_value={"binary_sha256": "old"}), \
                patch.object(cost, "points", return_value={("suite/task", "I", "inline"): {}}):
            return cost.audit(data, "new")

    def test_path_change_separated_even_for_equal_goal_text_and_status(self):
        data = recorded()
        self.assertEqual(list(self.audit(data)), ["changed"])
        row = data["rows"][0]
        for trial in row["trials"]:
            trial["spec_sha256"] = row["spec_sha256"]
        del row["difference"]
        self.assertEqual(list(self.audit(data)), ["identical"])

    def test_reject_changed_entry_target_or_unstable_run(self):
        for field in ("targets", "entry"):
            data = recorded()
            data["rows"][0]["difference"]["after"][field] = "other"
            with self.assertRaises(ValueError):
                self.audit(data)
        for field, value in (("vcs", 3), ("version", "after"), ("spec_sha256", "other"),
                             ("wall", float("nan")), ("cpu", 0)):
            data = recorded()
            data["rows"][0]["trials"][3][field] = value
            with self.assertRaises(ValueError):
                self.audit(data)

    def test_no_unreported_changes_or_dropped_arms(self):
        data = recorded()
        del data["rows"][0]["difference"]
        with self.assertRaises(ValueError):
            self.audit(data)
        data = recorded()
        data["rows"].append(deepcopy(data["rows"][0]))
        with self.assertRaises(ValueError):
            self.audit(data)
        data["rows"].clear()
        with self.assertRaises(ValueError):
            self.audit(data)
