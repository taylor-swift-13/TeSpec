"""Admission is a per-activation comparison, never an old-VC credit."""

import unittest
from copy import deepcopy

from tools.benchmark.scoped_calls import blocked, summarize, time_total


class CallStudy(unittest.TestCase):
    def setUp(self):
        self.keys = blocked(
            {
                "pending": [
                    dict(
                        suite="q",
                        task="t",
                        input="x",
                        arm="inline",
                        unfinished={"kinds": {"return": 1}},
                        queries={},
                    ),
                    dict(
                        suite="q",
                        task="t",
                        input="x",
                        arm="modular",
                        unfinished={"kinds": {"return": 1}},
                        queries={"return": 1},
                    ),
                ]
            }
        )
        self.assertEqual(len(self.keys), 1)
        before = dict(
            entry="same",
            result="value",
            status="UNKNOWN",
            complete=False,
            phases={"postcondition": "UNKNOWN"},
            unsubmitted={"return": 1},
            vcs=[
                dict(
                    kind="return",
                    status="UNKNOWN",
                    guard=False,
                    named=False,
                    decision=None,
                    kernel=False,
                )
            ],
        )
        after = deepcopy(before)
        after.update(complete=True, unsubmitted={}, status="PASS")
        after["vcs"][0].update(
            status="VALID", decision="checked", kernel=True, named=True
        )
        self.row = dict(key=next(iter(self.keys)), before=before, after=after)

    def test_unsubmitted_and_replacement_use_different_denominators(self):
        report = summarize([self.row], self.keys)
        self.assertEqual(report["totals"]["before"]["unsubmitted"], 1)
        self.assertEqual(report["totals"]["after"]["kernel_valid"], 1)
        self.assertEqual(report["totals"]["before"]["kernel_valid"], 0)

    def test_no_credit_for_a_different_entry_or_terminal_state(self):
        for field in ("entry", "result"):
            row = deepcopy(self.row)
            row["after"][field] = "changed"
            with self.assertRaises(ValueError):
                summarize([row], self.keys)

    def test_replay_needs_original_root_and_every_open_obligation(self):
        for field, value in (("named", False), ("status", "UNKNOWN")):
            row = deepcopy(self.row)
            row["after"]["vcs"][0][field] = value
            with self.assertRaises(ValueError):
                summarize([row], self.keys)

    def test_never_count_a_timer_twice_or_charge_an_unrelated_input(self):
        record = dict(key=["q", "t", "inline"], inputs=["x"], after_entry_us=9)
        self.assertEqual(time_total([record], self.keys)["after_entry_us"], 9)
        for records in (
            [record, record],
            [dict(record, after_entry_us=-1)],
            [dict(record, inputs=["x", "y"])],
        ):
            with self.assertRaises(ValueError):
                time_total(records, self.keys)
