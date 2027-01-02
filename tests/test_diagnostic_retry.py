import csv
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools.benchmark.diagnostic_retry import candidates, combined


class DiagnosticRetry(unittest.TestCase):
    def setUp(self):
        self.r = dict(suite="suite", task="task", input="id", driver="main", selected="False",
                      joint_complete="1", inline="PASS", modular="UNKNOWN",
                      modular_pending_vcs="1", modular_queries="1", modular_signatures="",
                      modular_outside="", modular_resource_law="", modular_vc_roots='{"3":["a","b"]}')

    def test_uses_whole_root_groups(self):
        self.assertEqual(candidates([self.r]),
                         {("suite", "task", "id"): {("modular", 3): ["a", "b"]}})

    def test_no_retry_for_known_blockers_or_partial_submission(self):
        for k, value in dict(selected="True", joint_complete="0", inline="FAIL",
                             modular_signatures="opaque", modular_outside="untrusted",
                             modular_resource_law="law", modular_queries="0",
                             modular_vc_roots='{"3":[]}').items():
            with self.subTest(k=k):
                self.assertFalse(candidates([dict(self.r, **{k: value})]))

    def test_decline_whole_call_if_one_arm_blocked(self):
        both = {k.replace("modular", "inline"): v for k, v in self.r.items() if k.startswith("modular")}
        row = dict(self.r, **both)
        self.assertEqual(len(next(iter(candidates([row]).values()))), 2)
        self.assertFalse(candidates([dict(row, inline_outside="untrusted")]))

    def test_deferred_guards_and_complete_exits_are_disjoint(self):
        provisional = dict(self.r, input="delayed", joint_complete="0")
        rows = [self.r, provisional]
        self.assertEqual(list(candidates(rows)), [("suite", "task", "id")])
        self.assertEqual(list(candidates(rows, guarded=True)), [("suite", "task", "delayed")])


class RetryAccounting(unittest.TestCase):
    def setUp(self):
        evidence = Path(__file__).resolve().parents[1] / "paper" / "evidence"
        self.args = SimpleNamespace(panel=evidence / "signatures-resumed-c-main.csv",
                                    frontier=evidence / "signatures-frontier.csv")
        with self.args.frontier.open() as stream:
            self.rows = list(csv.DictReader(stream))
        self.groups = [json.loads((evidence / f"signatures-{name}.json").read_text())
                       for name in ("retry", "guarded")]

    def test_only_credited_calls_change_but_every_sibling_is_charged(self):
        result = combined(self.args, self.rows, *self.groups)
        self.assertEqual(result["replayed"], sum(len(g["replay"]) for g in self.groups))
        self.assertAlmostEqual(result["extra_job_seconds"],
                               sum(sum(g["times"].values()) for g in self.groups), places=6)
        self.assertEqual(result["counts"]["all"]["UNKNOWN"], len(self.rows) - len(result["credited"]))
        self.assertLess(len(result["credited"]), result["replayed"])

    def test_guarded_return_cannot_be_replaced_after_proof(self):
        pending = self.groups[1]["plan"]["selected"][0]
        pending["proposal_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "changed conditional return"):
            combined(self.args, self.rows, *self.groups)
