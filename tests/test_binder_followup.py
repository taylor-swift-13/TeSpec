"""Follow-up comparison tests. All proof receipts here are synthetic."""
from copy import deepcopy
import unittest

from tools.benchmark import binder_followup as follow


def example():
    key = ("qcp", "a", "example", "modular")
    query = dict(index=7, kind="entailment", line=9, status="UNKNOWN", local="UNKNOWN",
                 certificate="NOT_CHECKED", proof="")
    root = follow.root_record("f", "forall (x: Z), emp |-- “ (x = 2) ” && emp", query)
    selected = {key: {"f": dict(index=7, kind="entailment", goal="old", hits=root["hits"])}}
    inputs = {k: "unchanged" for k in ("entry", "source", "main", "abi", "resolved", "memory")}
    study = dict(binary="a", cases=[dict(key=key, inputs=inputs, goal="old",
                                        interface=["f"], roots=[root])])
    after = deepcopy(study)
    after.update(binary="b")
    after["cases"][0].update(goal="new")
    return study, after, selected


class FollowupTest(unittest.TestCase):
    def test_no_query_index_or_module_identity_requirement(self):
        old, new, selected = example()
        new["cases"][0]["roots"][0]["query"]["index"] = 13
        ledger = follow.measure(old, new, selected)
        self.assertEqual(ledger["screen"], {"flagged": 1})
        self.assertEqual(ledger["statements"], {"same": 1})
        self.assertEqual(ledger["queries"], 1)

    def test_rewrite_does_not_imply_discharge(self):
        old, new, selected = example()
        target = new["cases"][0]["roots"][0]
        target.update(follow.root_record(
            "f", "forall (x: Z) (PreH1: x = 2), emp |-- “ (x = 2) ” && emp", target["query"]))
        counts = follow.measure(old, new, selected)
        self.assertEqual(counts["statements"], {"rewritten": 1})
        self.assertEqual(counts["screen"], {"clear": 1})
        self.assertEqual(counts["vc_status"], {"UNKNOWN": 1})
        self.assertEqual(counts["kernel_valid"], 0)
        target["query"].update(status="VALID", local=None, certificate=None)
        counts = follow.measure(old, new, selected)
        self.assertEqual(counts["auto_local"], {"native_only": 1})
        self.assertEqual(counts["kernel_valid"], 0)
        target["query"].update(local="VALID", certificate="KERNEL_CHECKED", proof="c" * 64)
        self.assertEqual(follow.measure(old, new, selected)["kernel_valid"], 1)

    def test_missing_new_and_unparsed_are_separate(self):
        old, new, selected = example()
        current = new["cases"][0]
        query = current["roots"][0]["query"]
        current["roots"] = [follow.root_record("f", "Unexpected.", query)]
        self.assertEqual(follow.measure(old, new, selected)["screen"], {"unparsed": 1})
        current["interface"] = ["other"]
        current["roots"][0]["name"] = "other"
        counts = follow.measure(old, new, selected)
        self.assertEqual(counts["missing"][0][-1], "missing_root")
        self.assertEqual(counts["new_roots"][0][-1], "other")
        self.assertFalse(counts["screen"])
        self.assertFalse(counts["vc_status"])

    def test_wrong_kind_or_location_never_reuses_a_result(self):
        for field, value in (("kind", "return"), ("line", 99)):
            old, new, selected = example()
            new["cases"][0]["roots"][0]["query"][field] = value
            counts = follow.measure(old, new, selected)
            self.assertEqual(len(counts["missing"]), 1)
            self.assertFalse(counts["vc_status"])

    def test_different_inputs_or_duplicate_roots_rejected(self):
        old, _, selected = example()
        for name in old["cases"][0]["inputs"]:
            other = deepcopy(old)
            other["cases"][0]["inputs"][name] = "different"
            with self.assertRaises(ValueError):
                follow.measure(old, other, selected)
        other = deepcopy(old)
        other["cases"][0]["roots"] *= 2
        with self.assertRaises(ValueError):
            follow.measure(old, other, selected)
