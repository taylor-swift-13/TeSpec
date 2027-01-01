"""Conservation, eligibility and evidence isolation for deferred proof work."""
import unittest
from unittest.mock import patch

from spectest.proof_credits import ProofCredits
from spectest.resource_relation import Residuals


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
