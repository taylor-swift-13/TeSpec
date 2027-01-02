"""Adversarial receipts for the second pass of a multi-input proof job."""

import unittest
from copy import deepcopy
from unittest.mock import patch

from tools.benchmark.credit_study import account, verify_branch


def example():
    return dict(limit_ms=5000, events=[
        dict(id="one", phase="entry", groups=1, cost_ms=1521, saved_ms=3479, balance_ms=3479),
        dict(id="one", phase="positive", groups=1, cost_ms=3200, saved_ms=1800, balance_ms=5279),
        dict(id="two", phase="positive", groups=2, cost_ms=9600, saved_ms=0, balance_ms=5279),
        dict(id="two", phase="retry", groups=2, cost_ms=5200, per_group_ms=2639, balance_ms=79)
    ], balance_ms=79)


class AccountingTests(unittest.TestCase):
    def charge(self, ledger):
        return account(ledger, {"one", "two"}, 5000)

    def test_conservation_includes_forfeited_time(self):
        result = self.charge(example())
        self.assertEqual(result["forfeited_ms"], 400)
        self.assertEqual(result["authorized_ms"], 20000)
        self.assertEqual(sum(result[x+"_ms"] for x in
                             ("entry", "positive", "retry", "forfeited", "balance")), 20000)

    def test_reject_unpaid_extra_groups_or_credit(self):
        for i, field in [(0, {"groups": 2}), (1, {"saved_ms": 1801}), (2, {"id": "one"}),
                         (3, {"groups": 3}), (3, {"id": "other"}), (3, {"per_group_ms": 2640}),
                         (3, {"cost_ms": -1})]:
            ledger = example()
            ledger["events"][i].update(field)
            with self.subTest(i=i, field=field), self.assertRaises(ValueError):
                self.charge(ledger)

    def test_expired_reservation_and_overrun_remain_visible(self):
        ledger = example()
        ledger["events"][-1].update(cost_ms=5280, balance_ms=-1)
        ledger["balance_ms"] = -1
        result = self.charge(ledger)
        self.assertEqual(result["retry_overrun_ms"], 2)
        self.assertEqual(result["negative_arms"], 1)

    def test_packets_cannot_multiply_an_existing_grant(self):
        ledger = example()
        for parts in ([1], [1, True], [2, 1], [0, 2]):
            ledger["events"][-1]["partitions"] = parts
            with self.subTest(parts=parts), self.assertRaisesRegex(ValueError, "proof subdivision"):
                self.charge(ledger)
        ledger["events"][-1]["partitions"] = [1, 1]
        self.assertEqual(self.charge(ledger)["retry_packets"], 2)

    def test_no_transfers_from_another_arm(self):
        ledger = deepcopy(example())
        ledger["events"] = ledger["events"][2:]
        with self.assertRaises(ValueError):
            self.charge(ledger)

    def test_completed_batch_cannot_reopen_at_its_own_expense(self):
        ledger = example()
        ledger["events"] = [
            dict(id="two", phase="positive", groups=1, cost_ms=500, saved_ms=4500, balance_ms=4500),
            dict(id="two", phase="retry", groups=1, cost_ms=4421, per_group_ms=4500, balance_ms=79)
        ]
        with self.assertRaisesRegex(ValueError, "unfunded group"):
            self.charge(ledger)

    def test_interruption_requires_an_identical_query_and_a_real_timeout(self):
        events = [
            dict(id="one", phase="entry", groups=1, cost_ms=500, saved_ms=4500, balance_ms=4500),
            dict(id="two", phase="positive", groups=1, cost_ms=5100, saved_ms=-100, balance_ms=4400),
            dict(id="two", phase="retry", groups=1, cost_ms=4200, per_group_ms=4400, balance_ms=200)
        ]
        entry = dict(id="one", entry_match=dict(status="MATCHED", attempts=[
            dict(proof=dict(certificate="KERNEL_CHECKED"))]))
        root = dict(path=[], kind="return", goal="claim", proof_roots=["r"])
        item = dict(vc_index=0, status="UNKNOWN", artifact="receipt", sha256="hash")
        case = dict(id="two", vc=dict(manifest="manifest"), auto_route=dict(results=[item]),
                    vc_results=[dict(root, auto_decision=item)])
        branch = dict(proof_credits=dict(limit_ms=5000, events=events, balance_ms=200),
                      results=[entry, case], vc_policy=dict(rocq_timeout_ms=5000), provenance={})
        first = dict(reason="timeout", credit_attempt=dict(budget_ms=4400))
        receipt = dict(vc_index=0, input=dict(vc=root), original_decision=dict(proof=first), status="UNKNOWN")
        with patch("tools.benchmark.credit_study.vc.context", return_value=("goal", "key")), \
             patch("tools.benchmark.credit_study.sha", return_value="hash"), \
             patch("tools.benchmark.credit_study.read", return_value=receipt):
            self.assertEqual(verify_branch(branch)["balance_ms"], 200)
            first["reason"] = "compiler_rejected"
            with self.assertRaisesRegex(ValueError, "unjustified retry"):
                verify_branch(branch)
            first["reason"], root["goal"] = "timeout", "changed"
            with self.assertRaisesRegex(ValueError, "wrong original VC"):
                verify_branch(branch)

    def test_uncharged_native_match_cannot_fund_proofs(self):
        ledger = example()
        first = dict(id="one", entry_match={"status": "MATCHED", "attempts": []})
        branch = dict(proof_credits=ledger, vc_policy={"rocq_timeout_ms": 5000},
                      results=[first, {"id": "two"}])
        with self.assertRaisesRegex(ValueError, "no checked entry"):
            verify_branch(branch)
