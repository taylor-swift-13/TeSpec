"""The diagnostic controls do not upgrade the functional outcome."""

import copy
import unittest
from collections import Counter
from unittest.mock import patch

from tools.benchmark import denial_evidence as d


class DenialEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Earlier controls predate automatic receipts. Use them as independent
        # fixtures, without claiming that the old run emitted these receipts.
        folder = d.ROOT / "benchmark/comparison/guarded"
        cls.panel = folder / "legacy.csv"
        with patch("subprocess.Popen", side_effect=AssertionError("external call")):
            cls.rows, cls.expected = d.reference(folder, d.ROOT / "paper/evidence")

    def test_join_preserves_repeated_pairs_and_stops(self):
        extra = next(r for r in self.rows if r["latest_paired"] == "CRASH")
        rows = self.rows + [dict(extra, pair_id="second")]
        result = d.publication(self.panel, rows, self.expected, self.expected)
        self.assertEqual(result["paired"], Counter(r["latest_paired"] for r in rows))
        self.assertEqual(sum(result["diagnostic_pairs"].values()), result["paired"]["CRASH"])
        self.assertEqual(sum(result["diagnostic_inputs"].values()), len(self.expected))
        self.assertGreater(result["paired"]["CRASH"], len(self.expected))

    def test_changed_context_or_missing_diagnostic(self):
        key = next(k for k, r in self.expected.items() if r["kind"] == "denied_access")
        access = self.expected[key]
        for replacement in (None, dict(access, assumptions=[d.safety.PARAMETER]),
                            dict(access, compiler_sha256="0" * 64),
                            dict(access, witness=dict(access["witness"], raw=0)),
                            dict(access, witness=dict(access["witness"], private_slots=0))):
            changed = self.expected.copy()
            if replacement is None:
                del changed[key]
            else:
                changed[key] = replacement
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                d.publication(self.panel, self.rows, self.expected, changed)

    def test_neither_arm_can_supply_the_other_receipt(self):
        key = next(k for k, r in self.expected.items() if r["kind"] == "safety_vc")
        receipt = self.expected[key]
        data = dict(status="CRASH", reason=receipt["reason"], safety_evidence=receipt)
        branches = {a: {key: dict(data, id=key, execution_strategy=a,
                                  generated_source_sha256=receipt["source_sha256"])}
                    for a in d.access.ARMS}
        point = dict(id=key, same_entry=True, status="CRASH",
                     **{a: dict(data, auto_status="CRASH") for a in d.access.ARMS})
        self.assertEqual(d.paired_receipt(point, branches), receipt)
        for field, value in (("status", "FAIL"), ("safety_evidence", None),
                             ("safety_evidence", dict(receipt, goal_sha256="0" * 64))):
            other = copy.deepcopy(branches)
            other["modular"][key][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                d.paired_receipt(point, other)


if __name__ == "__main__":
    unittest.main()
