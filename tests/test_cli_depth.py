"""Audit the CLI's per-input native budget independently of the paired verdict."""

import unittest
from copy import deepcopy

from tools.benchmark.cli_depth import ARMS, HASHES, audit


def sample(name, duration, elapsed, selected):
    ref = dict(task="unit", input=name, original_limit=64, timeout_seconds=10,
               call_depth_limit=16, **dict.fromkeys(HASHES, "a" * 64))
    first = dict(status="UNKNOWN", reason="loop_unroll_limit",
                 duration_seconds=duration, native_elapsed_seconds=elapsed)
    arms = {m: dict(first, batch_elapsed_seconds=3.0) for m in ARMS}
    base = dict(entry="1" * 64, context="2" * 64, call_depth_limit=16,
                job_sha256="3" * 64, report_sha256="4" * 64)
    receipts = dict(
        first={m: dict(base, **first, loop_unroll_limit=64, timeout_seconds=10) for m in ARMS},
        retry_timeout_seconds=7,
        retry={m: dict(base, status="PASS", reason="proved", loop_unroll_limit=2048,
                       duration_seconds=4.5, native_elapsed_seconds=5.0, timeout_seconds=7,
                       job_sha256="5" * 64, report_sha256="6" * 64) for m in ARMS} if selected else {},
    )
    result = "PASS" if selected else "UNKNOWN"
    return ref, dict(ref, arms=arms, native=receipts, first="UNKNOWN", selected=selected,
                     paired=result, inline=result, modular=result, complete=selected,
                     first_entry=base["entry"], final_entry=base["entry"], same_entry=True)


class NativeCliAudit(unittest.TestCase):
    def setUp(self):
        # Both qualify alone. The second charge leaves seven seconds in a
        # common batch, less than the first input's estimate of eight.
        refs, rows = zip(sample("a", 0.25, 0.5, False), sample("b", 0.125, 3, True))
        self.previous = {"inputs": refs}
        self.rows = rows

    def test_joint_selection_and_unclipped_time(self):
        self.rows[1]["native"]["retry"]["inline"]["native_elapsed_seconds"] = 7.25
        summary = audit(self.rows, self.previous)
        self.assertEqual(summary["selected"], 1)
        charges = summary["native_seconds"]
        self.assertEqual(charges["inline"], {"first": 3.5, "retry": 7.25})
        self.assertEqual(charges["modular"], {"first": 3.5, "retry": 5.0})
        self.assertEqual(charges["overruns"], [dict(task="unit", input="b", arm="inline",
                                                   total_excess=0.25, retry_excess=0.25)])

    def test_derived_limits_and_actual_arm_reports_cannot_disagree(self):
        for stage, field, wrong in (
            ("first", "duration_seconds", 0.13), ("first", "native_elapsed_seconds", 2),
            ("first", "timeout_seconds", 11), ("retry", "timeout_seconds", 8),
            ("retry", "call_depth_limit", 17), ("retry", "loop_unroll_limit", 1024),
            ("retry", "entry", "8" * 64), ("retry", "context", "9" * 64),
            ("retry", "status", "UNKNOWN"), ("retry", "native_elapsed_seconds", 4),
            ("retry", "native_elapsed_seconds", float("inf")),
        ):
            modified = deepcopy(self.rows)
            modified[1]["native"][stage]["inline"][field] = wrong
            with self.subTest(stage=stage, field=field), self.assertRaises(ValueError):
                audit(modified, self.previous)

    def test_recomputes_batch_reserve_and_retry_debit(self):
        for field in ("reserve", "allocation", "missing_charge"):
            modified = deepcopy(self.rows)
            if field == "reserve":
                for r in modified:
                    for arm in r["arms"].values():
                        arm["batch_elapsed_seconds"] = 3.5
            elif field == "allocation":
                for r in modified:
                    r["native"]["retry_timeout_seconds"] = 10
                for arm in modified[1]["native"]["retry"].values():
                    arm["timeout_seconds"] = 10
            else:
                del modified[0]["native"]
            with self.subTest(field=field), self.assertRaises(ValueError):
                audit(modified, self.previous)
