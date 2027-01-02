"""Conservation, eligibility and evidence isolation for deferred proof work."""
import unittest
from unittest.mock import patch

from spectest.proof_credits import ProofCredits
from spectest.resource_relation import Residuals, retry_groups


def record(root, kind="return"):
    return dict(check_mode="exact", vc=dict(proof_roots=[root], kind=kind))


def receipt(root):
    return dict(status="VALID", certificate="KERNEL_CHECKED", goal_sha256="goal",
                proof_roots=[root], reason="original_decide_kernel_checked")


def sample(*stops):
    rows = []
    residuals = Residuals(dict(id="fresh", vc=dict(immutable_sha256={"goal": "goal"})), 5000)
    for index, (kind, reason) in enumerate(stops):
        root = "w" + str(index)
        r = record(root, kind)
        decision = {"status": "UNKNOWN", "original_decision": {"proof": {"reason": reason}}}
        rows.append((index, r, residuals.defer(r, decision if reason else receipt(root))))
    return residuals, rows


class ProofCreditTests(unittest.TestCase):
    def test_paid_subdivision_preserves_whole_vcs_and_each_kind(self):
        rows = [record(f"r{i}") for i in range(20)]
        rows[0]["vc"]["proof_roots"].append("another")
        rows[7] = record("s", "safety")
        for money, units in ((0, 2), (59999, 2), (60000, 3), (200000, 5)):
            parts = retry_groups(rows, money, 20000)
            self.assertEqual(sum(map(len, parts)), units)
            self.assertEqual(parts[1], [[7]])
            self.assertEqual([i for p in parts[0] for i in p], [i for i in range(20) if i != 7])
            self.assertTrue(all(packet for group in parts for packet in group))

    def test_spend_only_settled_time_and_stop_on_abstract_context(self):
        batch, rows = sample(("return", None), ("return", "batch_open_root"))
        initial = rows[1][2]["original_decision"]["proof"]
        initial["slack_attempt"] = dict(reason="batch_open_root", budget_ms=1400)
        self.assertIsNone(batch.interrupted(rows))
        rows[0][2]["recovered_with_slack_ms"] = 1400
        self.assertEqual(batch.interrupted(rows), (1, 1))
        initial["abstract_context"] = {"signatures": {"f": 1}}
        self.assertIsNone(batch.interrupted(rows))
        del initial["abstract_context"]
        initial["slack_attempt"]["reason"] = "original_statement_outside_policy"
        self.assertIsNone(batch.interrupted(rows))

    def test_subdivision_uses_one_reservation_and_preserves_first_evidence(self):
        batch, rows = sample(("return", "timeout"), ("return", None),
                             ("return", "group_budget_exhausted_before_start"))
        bank = ProofCredits(5000)
        bank.balance_ms = 9999
        with self.assertRaisesRegex(ValueError, "unfunded"), bank.reserve("fresh", 1, partitions=[2]):
            self.fail()
        bank.balance_ms = 11000
        with patch("spectest.proof_credits.monotonic_ns", side_effect=[0, 3_000_000_000]), \
             patch("spectest.auto_decide.prove_original_batch",
                   side_effect=[[receipt("w0")], [None]]) as check:
            batch.resume(bank, 1)
        self.assertEqual(bank.balance_ms, 8000)
        self.assertEqual([e["partitions"] for e in bank.events], [[2]])
        self.assertEqual([c.args[1] for c in check.call_args_list], [[record("w0")], [record("w2")]])
        self.assertEqual(check.call_args.kwargs["declarations"], [r for _, r, _ in rows])
        self.assertEqual(rows[0][2]["first_proof"]["reason"], "timeout")
        self.assertEqual(rows[1][2], receipt("w1"))
        self.assertEqual(rows[2][2]["status"], "UNKNOWN")

    def test_no_double_count_and_conservative_rounding(self):
        c = ProofCredits(5000)
        with patch("spectest.proof_credits.monotonic_ns", return_value=1_000_001):
            c.charge("a", "positive", 2, 0)
            self.assertEqual(c.balance_ms, 9998)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                c.charge("a", "positive", 2, 0)
            c.charge("a", "entry", 1, 0, earned=False)
            self.assertEqual(c.balance_ms, 9998)
        other = ProofCredits(5000)
        with other.reserve("b", 1) as allowance:
            self.assertEqual(allowance, 0)
        self.assertEqual(c.balance_ms, 9998)

    def test_reserve_all_or_none_and_settle_even_on_exception(self):
        c = ProofCredits(5000)
        with patch("spectest.proof_credits.monotonic_ns", side_effect=[1, 1, 3000000001, 1]):
            c.charge("a", "entry", 1, 0)
            with self.assertRaises(OSError), c.reserve("b", 2) as limit:
                self.assertEqual((limit, c.balance_ms), (2499, 1))
                raise OSError
            self.assertEqual(c.balance_ms, 1999)
            with c.reserve("c", 2) as limit:
                self.assertEqual(limit, 0)
            with self.assertRaisesRegex(ValueError, "duplicate"), c.reserve("b", 1):
                self.fail()

    def test_overrun_is_a_debit(self):
        c = ProofCredits(5000)
        with patch("spectest.proof_credits.monotonic_ns", side_effect=[0, 0, 5000000001, 1]):
            c.charge("a", "entry", 1, 0)
            with c.reserve("b", 1) as amount:
                self.assertEqual(amount, 5000)
            self.assertEqual(c.balance_ms, -1)
            with c.reserve("c", 1) as amount:
                self.assertEqual(amount, 0)

    def test_retry_only_when_all_open_goals_are_eligible(self):
        stop = ("return", "timeout")
        for reason in ("compiler_rejected", "missing_model", "batch_open_root"):
            batch, rows = sample(stop, ("safety", reason))
            self.assertIsNone(batch.interrupted(rows))
        batch, rows = sample(stop, ("safety", "group_budget_exhausted_before_start"),
                             ("safety", "batch_open_root"), ("safety", None))
        self.assertEqual(batch.interrupted(rows), (2, 3))
        for status in ("UNKNOWN", "INVALID"):
            self.assertIsNone(batch.interrupted(rows + [(4, {}, {"status": status})]))
        rows[0][2]["original_decision"]["proof"]["slack_attempt"] = {}
        self.assertIsNone(batch.interrupted(rows))

    def test_no_foreign_root_and_no_replacement_of_checked_sibling(self):
        for root in ("w1", "w0"):
            batch, rows = sample(("return", None), ("return", "timeout"))
            credits = ProofCredits(5000)
            with patch("spectest.proof_credits.monotonic_ns", return_value=0):
                credits.charge("donor", "positive", 2, 0)
            with patch("spectest.auto_decide.prove_original_batch", return_value=[receipt(root)]) as run:
                if root == "w0":
                    with self.assertRaisesRegex(ValueError, "foreign_resource_proof"):
                        batch.resume(credits, 1)
                else:
                    batch.resume(credits, 1)
                    self.assertEqual(rows[1][2]["first_proof"]["reason"], "timeout")
                    self.assertEqual(rows[1][2]["recovered_with_credit_ms"], 5000)
                self.assertEqual(rows[0][2], receipt("w0"))
                self.assertEqual(run.call_args.args[1:], ([record("w1")], 5000))
