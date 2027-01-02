"""Only give proof credit to a new decision on the same original VC."""

import unittest
from typing import ClassVar

from tools.benchmark import vc_transitions as vc


class TransitionTests(unittest.TestCase):
    key = ("suite", "task", "input", "modular", 0)
    before: ClassVar[dict] = {
        "kind": "return",
        "roots": "root_a root_b",
        "reason": "other",
        "goal": "a" * 64,
        "identity": "b" * 64,
        "status": "UNKNOWN",
        "certificate": "NOT_CHECKED",
        "proof": "",
    }
    after: ClassVar[dict] = dict(
        before, status="VALID", certificate="KERNEL_CHECKED", proof="c" * 64
    )

    def compare(self, new):
        return list(vc.compare({self.key: self.before}, new))

    def test_local_countermodel_cannot_discharge_the_parent(self):
        decision = {"vc_index": 4, "status": "INVALID", "certificate": "NOT_CHECKED"}
        case = {"status": "UNKNOWN", "auto_route": {}}
        source = {
            "original_status": "UNKNOWN",
            "status": "UNKNOWN",
            "auto_decision": decision,
        }
        self.assertEqual(vc.parent_status(case, source, decision), "UNKNOWN")
        rows = self.compare({self.key: dict(self.before, local="INVALID")})
        self.assertEqual(vc.summary(rows), {"UNKNOWN": 1})
        case["auto_route"]["refuted_roots"] = {"root_a": 4}
        with self.assertRaises(ValueError):
            vc.parent_status(case, source, decision)
        other = dict(decision, status="VALID")
        with self.assertRaises(ValueError):
            vc.parent_status(case, dict(source, auto_decision=other), other)

    def test_proof_covers_all_roots(self):
        rows = self.compare({self.key: self.after})
        self.assertEqual(vc.summary(rows), {"VALID": 1})
        self.assertEqual(rows[0]["roots"], "root_a root_b")
        self.assertEqual(rows[0]["proof_sha256"], "c" * 64)

    def test_changed_context_or_missing_index_does_not_close_a_vc(self):
        for other, expected in [
            ({self.key: dict(self.after, identity="d" * 64)}, "CHANGED"),
            ({(*self.key[:-1], 1): self.after}, "ABSENT"),
        ]:
            rows = self.compare(other)
            self.assertEqual(vc.summary(rows), {expected: 1})
            self.assertFalse(rows[0]["proof_sha256"])
            self.assertFalse(rows[0]["certificate"])
            rows[0]["result"] = "VALID"
            with self.assertRaises(ValueError):
                vc.summary(rows)

    def test_no_credit_for_misattributed_proofs(self):
        for edit in [{"status": "UNKNOWN"}, {"certificate": "NOT_CHECKED"}]:
            with self.assertRaises(ValueError):
                vc.summary(self.compare({self.key: dict(self.after, **edit)}))

    def test_duplicate_native_vc_fails_on_input_and_release(self):
        with self.assertRaises(ValueError):
            vc.inventory([(self.key, self.before)] * 2)
        with self.assertRaises(ValueError):
            vc.summary(self.compare({self.key: self.after}) * 2)

    def test_isolation_only_selects_an_identical_previously_checked_query(self):
        def selected(rows):
            return vc.reopened({"current_only": self.compare(rows)})
        self.assertEqual(list(selected({self.key: self.after})), [self.key])
        self.assertEqual(selected({self.key: self.before}), {})
        self.assertEqual(selected({self.key: dict(self.after, identity="d" * 64)}), {})
        self.assertEqual(selected({}), {})
        self.assertEqual(selected({self.key: dict(self.after, proof="", certificate="NOT_CHECKED")}), {})
