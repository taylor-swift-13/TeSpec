"""A budget retry never inherits a proof, verdict or partial job."""
from copy import deepcopy
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from tools.benchmark import budget_replay as br


class BudgetReplay(TestCase):
    def setUp(self):
        self.k = ("fe", "task", "one")
        self.facts = {name: "a" * 64 for name in br.FACTS}
        self.facts.update(suite="fe", task="task", input="one", entry="C", limits="16/16/60")
        self.old = dict(inline="UNKNOWN", modular="UNKNOWN", paired="UNKNOWN", complete=1,
                        same_entry=True, outcome_sha256="e" * 64,
                        inline_reason="residual", modular_reason="residual")
        self.inputs = {self.k: (self.facts, self.old)}
        self.arms, self.records = {}, {}
        for i, a in enumerate(br.ARMS):
            self.arms[(*self.k, a)] = ({"return": 1}, 1)
            self.records[(*self.k, a, 3)] = dict(
                kind="return", status="UNKNOWN", local="UNKNOWN",
                identity=str(i) * 64, goal="b" * 64, roots="root",
                reason=("group_budget_exhausted_before_start", "timeout")[i],
            )

    def plan(self, already=()):
        return br.select(self.inputs, self.arms, self.records, already)

    def replay(self):
        receipt = dict(status="VALID", local="VALID", proof="c" * 64, certificate="KERNEL_CHECKED")
        return [
            dict(suite="fe", task="task", input="one",
                 result=dict(self.plan()["primary"][0], inline="PASS", modular="PASS", paired="PASS"),
                 vcs=[dict(g, **receipt) for g in self.plan()["selected"][0]["goals"]])
        ]

    def account(self, rows):
        return br.summarize(self.plan(), rows, {"fe/task": 2.0})

    def test_each_arm_needs_all_original_submitted_vcs(self):
        self.assertEqual(len(self.plan()["selected"][0]["goals"]), 2)
        a = (*self.k, "inline")
        for inventory in [({}, 0), ({"return": 2}, 2), ({"other": 1}, 1), ({"return": 1}, 0)]:
            with patch.dict(self.arms, {a: inventory}):
                self.assertFalse(self.plan()["selected"])
        for change in ({"reason": "compiler_rejected"}, {"local": "INVALID"}, {"status": "VALID"}):
            with patch.dict(self.records[(*a, 3)], change):
                self.assertFalse(self.plan()["selected"])
        for change in ({"paired": "PASS"}, {"paired": "ERROR"}, {"modular": "FAIL"}):
            with patch.dict(self.old, change):
                self.assertFalse(self.plan()["selected"])
        self.facts["entry"] = "callback"
        self.assertFalse(self.plan()["selected"])

    def test_exclude_entire_other_policy_job_and_list_blocking_siblings(self):
        k = (*self.k[:2], "two")
        self.inputs[k] = (dict(self.facts, input="two"), dict(self.old, inline="PASS"))
        self.arms[(*k, "modular")] = ({}, 0)
        for reason, already in [("completion", [k]), ("depth", [])]:
            if reason == "depth":
                self.inputs[k][1]["modular_reason"] = "loop_unroll_limit"
            plan = self.plan(already)
            self.assertEqual(plan["replayed"], 0)
            self.assertEqual(plan["excluded"][0]["excluded_by"], [
                dict(input="two", policy=reason, sibling=True),
            ])
        self.assertFalse(self.plan([self.k])["excluded"][0]["excluded_by"][0]["sibling"])

    def test_charge_sibling_and_report_regression_without_credit(self):
        rows = self.replay()
        k = (*self.k[:2], "two")
        self.inputs[k] = (dict(self.facts, input="two"),
                          dict(self.old, paired="PASS", inline="PASS", modular="PASS"))
        with self.assertRaises(ValueError):
            self.account(rows)
        rows.append(dict(suite="fe", task="task", input="two", vcs=[],
                         result=dict(self.plan()["primary"][1], paired="UNKNOWN", inline="UNKNOWN")))
        report = self.account(rows)
        self.assertEqual((report["jobs"], report["seconds"], report["replayed"]), (1, 2.0, 2))
        self.assertEqual(report["credited"], 1)
        self.assertEqual(report["inputs"][1]["paired"], "UNKNOWN")
        self.assertFalse(report["inputs"][1]["credited"])
        for bad in ({}, {"fe/task": 0}, {"fe/task": 1, "extra": 2}):
            with self.assertRaises(ValueError):
                br.summarize(self.plan(), rows, bad)

    def test_partial_proofs_changed_goals_and_failed_runs_remain_visible(self):
        rows = self.replay()
        self.assertEqual(self.account(rows)["credited"], 1)
        for change, expected in [
            ({"goal": "d" * 64}, "CHANGED"), ({"roots": "other"}, "CHANGED"),
            ({"identity": "a" * 64}, "CHANGED"), ({"local": "UNKNOWN"}, "UNCONFIRMED"),
            ({"status": "UNKNOWN"}, "UNKNOWN"), ({"status": "INVALID"}, "INVALID"),
            ({"certificate": "NATIVE"}, "UNCONFIRMED"), ({"proof": ""}, "UNCONFIRMED"),
        ]:
            with patch.dict(rows[0]["vcs"][0], change):
                report = self.account(rows)
                self.assertEqual(report["credited"], 0)
                self.assertEqual(report["transitions"], {"PROVED": 1, expected: 1})
        rows[0].update(result=None, vcs=[None, None])
        self.assertEqual(self.account(rows)["results"], {"ERROR": 1})
        self.assertEqual(self.account(rows)["transitions"], {"ABSENT": 2})
        rows[0]["vcs"].pop()
        with self.assertRaises(ValueError):
            self.account(rows)

    def test_both_fresh_passes_and_same_main_heap_bind_and_exit_required(self):
        rows = self.replay()
        for field in ("inline", "modular", "paired", "main_sha256", "entry_sha256", "bind_sha256",
                      "limits", "runtime_sha256", "outcome_sha256"):
            with patch.dict(rows[0]["result"], {field: "UNKNOWN"}):
                self.assertEqual(self.account(rows)["credited"], 0)
        for change in ({"same_entry": False}, {"complete": 0}):
            with patch.dict(rows[0]["result"], change):
                self.assertEqual(self.account(rows)["credited"], 0)
        rows[0]["vcs"].reverse()
        with self.assertRaises(ValueError):
            self.account(rows)

    def test_native_only_success_cannot_substitute_for_proof(self):
        rows = self.replay()
        row = rows[0]["vcs"][0]
        arm = (*self.k, "inline")
        native = dict(status="VALID", kind="return", proof_roots=["root"])
        cases = [(arm, {}, {"vc_results": [native] * 4})]
        with patch.object(br.vc, "cases", return_value=cases), patch.object(br.vc, "records", return_value=[]):
            receipts = br.receipts(Path("."), {arm: {3}})
        self.assertEqual(list(receipts), [(*arm, 3)])
        rows[0]["vcs"][0] = dict(arm="inline", index=3, **receipts[(*arm, 3)])
        report = self.account(rows)
        self.assertEqual(report["credited"], 0)
        self.assertEqual(report["transitions"]["UNCONFIRMED"], 1)
        rows[0]["vcs"][0] = dict(row, status="PROVED")
        with self.assertRaises(ValueError):
            self.account(rows)

    def test_empty_selection_costs_nothing(self):
        self.records.clear()
        summary = br.summarize(self.plan(), [], {})
        self.assertEqual((summary["jobs"], summary["credited"], summary["seconds"]), (0, 0, 0))

    def test_offline_selection_ignores_historical_verdicts(self):
        root = Path(__file__).resolve().parents[1]
        original = br.table
        def unrelated(path):
            for row in original(path):
                changed = deepcopy(row)
                if path.stem.endswith("-reverse"):
                    changed.update(result="VALID", proof_sha256="x", after_identity="changed")
                else:
                    changed.update(before_paired="PASS", before_modular="PASS", before_inline="PASS")
                yield changed
        expected = br.public_plan(root, "conditions")
        with patch.object(br, "table", unrelated):
            self.assertEqual(br.public_plan(root, "conditions"), expected)
