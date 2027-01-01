"""The transfer experiment requires identical inputs and proof contexts."""

import unittest
from copy import deepcopy

from tools.benchmark import effect_study, view_evidence


class ViewEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = effect_study.ROOT
        evidence = root / "paper/evidence"
        cls.raw = effect_study.read(evidence / "views-factorial.json")
        cls.binaries = effect_study.read(evidence / "views.json")["binary_sha256"]
        cls.implementations = [
            effect_study.read(evidence / (name + "-cost.json"))["implementation_sha256"]
            for name in ("segments", "views")
        ]
        cls.calls = {
            (r["suite"], r["task"], r["input"]): r
            for folder in effect_study.SUITES.values()
            for r in effect_study.rows_at(root / folder / "views.csv")
        }

    def verify(self, data):
        return view_evidence.verify(data, self.calls, self.binaries, self.implementations)

    def test_complete_cohort(self):
        self.assertEqual(self.raw["summary"], self.verify(self.raw))
        short = deepcopy(self.raw)
        short["rows"].pop()
        with self.assertRaises(ValueError):
            self.verify(short)

    def test_context_and_certification_are_not_interchangeable(self):
        sample = deepcopy(self.raw)
        row = next(r for r in sample["rows"] if r["cells"]["after"]["paired"] == "PASS")
        post = row["cells"]["after"]["modular_vc"]
        proof = next(r for r in post["roots"] if r["by"] == "KERNEL_CHECKED")
        for record, field, replacement in (
            (row, "entry_sha256", "0" * 64),
            (row["cells"]["match"]["modular_vc"], "context_sha256", "0" * 64),
            (post, "vcs_sha256", "0" * 64),
            (proof, "assumptions", ["unverified"]),
            (proof, "roots", ["other_wit_1"]),
            (sample["runs"]["proof"], "implementation_sha256", self.implementations[0]),
        ):
            with self.subTest(field=field):
                saved = record[field]
                record[field] = replacement
                with self.assertRaises(ValueError):
                    self.verify(sample)
                record[field] = saved
