"""Resource ownership, branch accounting, and per-root proof isolation."""

import os
import unittest
from unittest.mock import patch

from spectest.auto_resource_match import _prove
from spectest.native_obligations import _checked_events
from spectest.resource_relation import Residuals, _prove_with_slack, valid_accounting
from tests.test_modular_spatial_boundaries import symbolic_sample


def split():
    case, raw = symbolic_sample()
    native = raw["spec_test"]
    for state in (case, native):
        state["abstraction_events"][-1]["count"] = 2
        state["resource_transfers"] = [
            {
                "function": "helper",
                "line": 9,
                "cell_view": True,
                "required": 1,
                "frame": 2,
                "observed": 3,
                "inferred": 1,
                "opened": 3,
                "surviving": 2,
            }
        ]
    return case, native


class ResourceRelationTests(unittest.TestCase):
    def test_one_call_two_states_and_a_pruned_alternative(self):
        case, native = split()
        self.assertTrue(_checked_events(case, native, "inspect"))
        self.assertTrue(
            valid_accounting(native["abstraction_events"], native["resource_transfers"])
        )
        case["resource_transfers"][0]["frame"] = 1
        self.assertFalse(_checked_events(case, native, "inspect"))

    def test_lost_or_impossible_branches_are_not_coverage(self):
        for change in (
            {"function": "other"},
            {"opened": 1},
            {"surviving": 0},
            {"surviving": 1},
            {"inferred": True},
            {"required": -1},
        ):
            case, native = split()
            for state in (case, native):
                state["resource_transfers"][0].update(change)
            self.assertFalse(_checked_events(case, native, "inspect"), change)
        case, native = split()
        for state in (case, native):
            state["resource_transfers"] *= 2
        self.assertFalse(_checked_events(case, native, "inspect"))

    def test_permutation_does_not_require_factorial_search(self):
        xs = [f"({i} # Int |-> p)" for i in range(25)]
        prefix = "forall (p: Z), " + " ** ".join(xs) + " |-- "
        self.assertTrue(_prove(prefix + " ** ".join(reversed(xs)), {}, set(), 500))
        self.assertFalse(
            _prove(prefix + " ** ".join(xs[:-1] + [xs[0]]), {}, set(), 500)
        )

    def test_same_witness_across_resources_and_guards(self):
        lhs = "forall (p: Z) (q: Z), (0 # Int |-> p) ** (4 # Int |-> q) |-- EX (w: Z), "
        rhs = "(4 # Int |-> w) ** (0 # Int |-> p)"
        self.assertTrue(_prove(lhs + "“ (w = q) ” && " + rhs, {}, set(), 500))
        self.assertFalse(_prove(lhs + "“ (w = p) ” && " + rhs, {}, set(), 500))

    def test_final_root_share_keeps_fractional_remainder(self):
        from spectest.auto_decide import _batch_seconds, _root_seconds, last_attempt
        roots = ("a", "b", "c")
        self.assertEqual(_root_seconds(roots, _batch_seconds(4.1)), 1)
        with last_attempt():
            self.assertEqual(_root_seconds(roots, _batch_seconds(4.1)), 2)
            self.assertEqual(_root_seconds(roots, _batch_seconds(4.0)), 1)
        self.assertEqual(_batch_seconds(4.1), 4)

    def test_integer_retry_shares_stay_local(self):
        from spectest.auto_decide import _root_seconds, last_attempt
        roots = ["a", "b", "c", "d"]
        self.assertEqual(_root_seconds(roots, 8), 1)
        with last_attempt():
            self.assertEqual(_root_seconds(roots, 8), 2)
            self.assertEqual(_root_seconds(roots, 10), 2)
            self.assertEqual(_root_seconds(roots, 2), 1)
            self.assertIsNone(_root_seconds(roots[:1], 8))
            self.assertIsNone(_root_seconds(roots, None))
        self.assertEqual(_root_seconds(roots, 8), 1)

    def test_reuse_only_unspent_group_time_on_remaining_roots(self):
        records = [
            {"vc": {"proof_roots": [root], "kind": kind}}
            for root, kind in (("a", "return"), ("b", "safety"), ("c", "return"))
        ]
        cert = {"proof_roots": ["c"]}
        for elapsed, allowance in ((0.5, 4000), (6.25, 1750), (7.5, None)):
            diagnostics = [{}, {}, {"reason": "batch_open_root"}]
            with patch("spectest.resource_relation.monotonic", side_effect=[0, elapsed]), patch(
                "spectest.auto_decide.prove_original_batch",
                side_effect=[[{"a": 1}, {"b": 2}, None], [cert]],
            ) as run:
                result = _prove_with_slack({}, records, 4000, diagnostics)
            self.assertEqual(result[:2], [{"a": 1}, {"b": 2}])
            if allowance is None:
                self.assertEqual(run.call_count, 1)
                self.assertIsNone(result[2])
            else:
                self.assertEqual(run.call_args.args[1:], ([records[2]], allowance))
                self.assertEqual(result[2], dict(cert, recovered_with_slack_ms=allowance))

    def test_no_retry_on_timeout_or_a_group_without_progress(self):
        rows = [{"vc": {"kind": k, "proof_roots": [name]}}
                for name, k in (("a", "return"), ("b", "return"), ("c", "entailment"))]
        for outcomes, reason in (
            ([True, None, True], "timeout"),
            ([True, True, None], "batch_open_root"),
            ([True, None, None], "batch_open_root"),
        ):
            with patch("spectest.auto_decide.prove_original_batch", return_value=outcomes) as run:
                notes = [{"reason": reason} for _ in rows]
                self.assertEqual(_prove_with_slack({}, rows, 4000, notes), outcomes)
                run.assert_called_once()

    def test_productive_groups_split_one_deadline(self):
        rows = [{"vc": {"kind": k, "proof_roots": [name]}} for name, k in
                (("a", "return"), ("b", "entailment"), ("c", "return"), ("d", "entailment"))]
        for elapsed, allowance in ((0.4, 3800), (5, 1500), (6.5, None)):
            notes = [{}, {}, {"reason": "batch_open_root"}, {"reason": "batch_open_root"}]
            initial = [{"a": 1}, {"b": 2}, None, None]
            with patch("spectest.resource_relation.monotonic", side_effect=[0, elapsed]), patch(
                "spectest.auto_decide.prove_original_batch",
                side_effect=[initial.copy(), [{"proof_roots": ["c"]}, None]],
            ) as run:
                result = _prove_with_slack({}, rows, 4000, notes)
            if allowance is None:
                self.assertEqual(result, initial)
                run.assert_called_once()
                continue
            self.assertEqual(run.call_count, 2)
            self.assertEqual(run.call_args.args[1:], (rows[2:], allowance))
            self.assertLessEqual(elapsed * 1000 + 2 * allowance, 8000)
            self.assertEqual(result[2], dict(proof_roots=["c"], recovered_with_slack_ms=allowance))
            self.assertEqual(notes[3]["slack_attempt"]["budget_ms"], allowance)
            self.assertIsNone(result[3])

    def test_one_proof_cannot_authorize_its_sibling(self):
        shared = {"status": "UNKNOWN", "reason": "pending"}
        cert = {
            "status": "VALID",
            "certificate": "KERNEL_CHECKED",
            "proof_roots": ["a"],
            "goal_sha256": "immutable",
        }
        for first in ("a", "foreign"):
            queue = Residuals({"vc": {"immutable_sha256": {"goal": "immutable"}}}, 500)
            a, b = [
                queue.defer({"vc": {"proof_roots": [key]}}, shared)
                for key in (first, "b")
            ]
            with (
                patch(
                    "spectest.auto_decide.prove_original_batch",
                    return_value=[cert, None],
                ),
                patch(
                    "spectest.auto_decide_negative.refute_original_decide",
                    return_value=None,
                ),
            ):
                if first == "foreign":
                    with self.assertRaises(ValueError):
                        queue.discharge()
                    continue
                queue.discharge()
            self.assertEqual((a["status"], b["status"]), ("VALID", "UNKNOWN"))
            self.assertEqual(shared, {"status": "UNKNOWN", "reason": "pending"})

    @unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires the paired executor")
    def test_a_second_callee_outcome_can_refute_the_caller(self):
        from tests.test_execution_strategies import NativeExecutionStrategyTests

        for equation, expected in (
            ("__return == 1 || __return == 2", "PASS"),
            ("__return == 1", "FAIL"),
        ):
            program = f"""
            int coin(void) /*@ Require emp
              Ensure (__return == 1 && emp) || (__return == 2 && emp) */;
            int sample(void) /*@ Require emp Ensure ({equation}) && emp */
            {{ return coin(); }}
            """
            case, raw = NativeExecutionStrategyTests().run_source(
                program, "modular", "all-boundaries"
            )
            self.assertEqual(case["status"], expected)
            self.assertTrue(_checked_events(case, raw["spec_test"], "sample"))
            self.assertEqual(len(case["vc_results"]), 2)
            self.assertEqual(case["resource_transfers"][0]["surviving"], 2)
