"""Require both measured arms and a one-to-one open-VC ledger."""

import unittest
from unittest.mock import patch

from tools.benchmark import automation, effect_study, owned_evidence


class RelationSeriesTests(unittest.TestCase):
    def test_policy_identity_allows_different_observed_calls(self):
        policies = {}
        limits = {"loop_unroll_limit": 16, "call_depth_limit": 16}
        for arm in ("inline", "modular"):
            policy = dict(
                limits,
                execution_strategy=arm,
                call_vc=True,
                assertion_vc=arm == "modular",
                invariant_vc=True,
                backend="auto",
            )
            for calls in (
                "not_reported_by_executor",
                "checked_concrete_models_or_symbolic",
            ):
                branch = {"vc_policy": dict(policy, declaration_calls=calls)}
                case = {"id": "a", "call_vc": True}
                report = {**branch, "results": [case]}
                effect_study.record_policy(policies, arm, branch, report, limits)
                case["call_vc"] = False
                with self.assertRaises(ValueError):
                    effect_study.record_policy(policies, arm, branch, report, limits)
        effect_study.check_policies(policies, policies)
        for arm, policy in policies.items():
            changed = {**policies, arm: dict(policy, invariant_vc=False)}
            with self.assertRaises(ValueError):
                effect_study.check_policies(policies, changed)
            with self.assertRaises(ValueError):
                effect_study.check_policies(changed, changed)

    def test_reverse_receipt_must_match_source_and_coverage(self):
        key = ("suite", "task", "id", "inline", 5)
        shared = {"reason": "timeout", "kind": "entailment", "roots": "goal"}
        record = dict(shared, identity="i", goal="g", local="UNKNOWN")
        row = dict(
            shared,
            before_identity="i",
            original_goal_sha256="g",
            before_local="UNKNOWN",
        )
        with (
            patch.object(automation, "cases", return_value=[]),
            patch.object(automation, "records", return_value=[(key, record)]),
        ):
            with patch.object(automation, "reverse_index", return_value={key: row}):
                self.assertFalse(automation.extract(None, {}, reverse="ledger"))
            for ledger in (
                {},
                {key: dict(row, before_identity="changed")},
                {key: dict(row, kind="return")},
                {key: row, (*key[:-1], 2): row},
            ):
                with (
                    patch.object(automation, "reverse_index", return_value=ledger),
                    self.assertRaises(ValueError),
                ):
                    automation.extract(None, {}, reverse="ledger")

    def test_replayed_baseline_requires_its_own_receipt(self):
        original = {"id": "a", "generated_source": "entry/input.c"}
        projection = dict(original, generated_source="entry/owned/input.c")
        match = {"attempts": [{"kind": "owned-heap-replay"}]}
        self.assertFalse(owned_evidence.replayed(original))
        self.assertTrue(owned_evidence.replayed(dict(projection, entry_match=match)))
        for case in (projection, dict(original, entry_match=match)):
            with self.assertRaises(ValueError):
                owned_evidence.replayed(case)


if __name__ == "__main__":
    unittest.main()
