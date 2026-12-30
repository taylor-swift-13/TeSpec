"""Negative evidence cannot count as a detection or a covered call."""

import unittest

from tools.benchmark.comparison import control_checks
from tools.benchmark.composition_study import inspect


class EvidenceTests(unittest.TestCase):
    def test_rejection_requires_negative_evidence_on_the_entry(self):
        proof = {
            "status": "UNSAT",
            "targets": ["proof_of_entry"],
            "certificate": "KERNEL_CHECKED",
            "goal_sha256": "a" * 64,
            "proof_program_sha256": "b" * 64,
        }
        result = {
            "status": "INVALID",
            "reason": "bindings_violate_require",
            "entry_match": "REJECTED",
            "entry": "UNSAT",
            "rejection": proof,
        }
        inspect(result, "entry")
        self.assertFalse(control_checks(result, {"status": "FAIL"})["detect"])
        for change in (
            {"status": "SAT"},
            {"targets": []},
            {"certificate": "NOT_CHECKED"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                inspect(dict(result, rejection=proof | change), "entry")

    def test_proved_returns_do_not_excuse_an_open_call(self):
        result = {"status": "PASS", "events": [], "transfers": [], "open": {}}
        inspect(result, "case")
        with self.assertRaises(ValueError):
            inspect(dict(result, open={"partial_solve": 1}), "case")

    def test_single_root_cannot_be_counted_twice(self):
        receipt = {
            "vc": 5,
            "program": "a" * 64,
            "goal": "b" * 64,
            "batch": 1,
            "roots": ["root"],
        }
        result = {"status": "UNKNOWN", "proved": [receipt]}
        inspect(result, "case")
        with self.assertRaises(ValueError):
            inspect(dict(result, proved=[receipt, receipt]), "case")
