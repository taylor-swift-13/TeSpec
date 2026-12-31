"""A cost comparison keeps the native observations and censored trials intact."""

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import permission_cost as cost


class PermissionCostTests(unittest.TestCase):
    def test_checked_in_control_covers_every_published_timeout(self):
        report = cost.read(cost.PANEL.with_name("sharing-permission-cost.json"))
        self.assertEqual(report["panel_sha256"], cost.sha(cost.PANEL))
        with cost.PANEL.open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(report["panel_inputs"], len(rows))
        expected = {
            (r["suite"] + "/" + r["task"], r["input"], arm): r
            for r in rows
            for arm in cost.ARMS
            if r[arm + "_reason"] == cost.REASON
        }
        actual = cost.unique(
            report["cases"], lambda r: (r["task"], r["input"], r["arm"])
        )
        self.assertEqual(expected.keys(), actual.keys())
        for key, case in actual.items():
            for attr in ("main_sha256", "entry_sha256", "source_sha256"):
                self.assertEqual(case[attr], expected[key][attr])
            self.assertEqual(tuple(t["version"] for t in case["trials"]), cost.ORDER)
            budget = case["original_budget_seconds"]
            self.assertTrue(all(t["budget_seconds"] == budget for t in case["trials"]))
            ref = case["diagnostic"]
            self.assertEqual(ref["version"], "old")
            self.assertGreater(ref["budget_seconds"], budget)
            for attr in ("goal_sha256", "spec_test_sha256", "instance_sha256"):
                self.assertTrue(case["all_completions_match_diagnostic"][attr])
                for t in case["trials"]:
                    if t["status"] == "COMPLETED":
                        self.assertEqual(t[attr], ref[attr])

    def test_both_arms_and_full_input_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            study = Path(tmp)
            work = study / "suite/task"
            work.mkdir(parents=True)
            row = {
                "suite": "suite",
                "task": "task",
                "input": "x",
                "driver": "main",
                "source_sha256": "src",
                "main_sha256": "c",
                "entry_sha256": "bind",
            }
            point = {
                "id": "x",
                "capture": "ok",
                **{k: v for k, v in row.items() if k.endswith("_sha256")},
            }
            group = {"task": "suite/task", "paired": {}, "inputs": [point]}
            (study / "manifest.json").write_text(json.dumps([group]))
            (work / "drivers.json").write_text(json.dumps(group))
            result = {"id": "x"}
            for arm in cost.ARMS:
                result[arm] = {"auto_status": "UNKNOWN", "reason": cost.REASON}
                row[arm], row[arm + "_reason"] = "UNKNOWN", cost.REASON
            (work / "report.json").write_text(json.dumps({"results": [result]}))
            self.assertEqual(
                cost.select(study, [row]), [(group, "x", m) for m in cost.ARMS]
            )
            for bad in (
                [],
                [row, row],
                [dict(row, inline_reason="ok")],
                [dict(row, entry_sha256="other")],
                [row, dict(row, input="missing")],
            ):
                with self.subTest(panel=bad), self.assertRaises(ValueError):
                    cost.select(study, bad)

    def test_fresh_locations_leave_goal_and_instance_untouched(self):
        def read_at(root, goal="Goal True.", result="42"):
            (root / "vc").mkdir(exist_ok=True)
            (root / "vc/input_goal.v").write_text(goal)
            payload = {
                "fileName": str(root / "input.c"),
                "spec_test": {
                    "execution_strategy": "inline",
                    "completed": True,
                    "precondition_result": "SAT",
                    "overall": "UNKNOWN",
                    "vc_results": [],
                    "instance": {"return_value": result, "final_memory": []},
                },
            }
            return cost.observation(json.dumps(payload), root, "inline")

        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            x, y = Path(a), Path(b)
            original = read_at(x)
            self.assertEqual(original, read_at(y))
            self.assertEqual(original["native_overall"], "UNKNOWN")
            self.assertNotEqual(
                original["goal_sha256"], read_at(y, "Goal True.\n")["goal_sha256"]
            )
            self.assertNotEqual(
                original["instance_sha256"], read_at(y, result="0")["instance_sha256"]
            )
            with self.assertRaisesRegex(ValueError, "path leak"):
                read_at(x, "(* " + a + " *)")

    @patch.object(cost, "trial")
    def test_preserve_censoring_and_diagnostic_separation(self, trial):
        timeout = {"version": "old", "status": "TIMEOUT"}
        ok = {
            "version": "new",
            "status": "COMPLETED",
            "goal_sha256": "same",
            "spec_test_sha256": "same",
            "instance_sha256": "same",
        }
        reference = dict(ok, version="old")
        trial.side_effect = [
            timeout,
            ok,
            dict(ok, goal_sha256="changed"),
            timeout,
            reference,
        ]
        record = {"arm": "modular", "original_budget_seconds": 4}
        args = (record, b"input", ["symexec"], {"old": "a", "new": "b"})
        with self.assertRaisesRegex(ValueError, "longer"):
            cost.compare(*args, 4)
        report = cost.compare(*args, 40)
        self.assertEqual(
            [c.args[1:3] for c in trial.call_args_list],
            [("a", 4), ("b", 4), ("b", 4), ("a", 4), ("a", 40)],
        )
        self.assertEqual(report["trials"][::3], [timeout, timeout])
        self.assertEqual(report["diagnostic"], reference)
        self.assertEqual(
            report["all_completions_match_diagnostic"],
            {"goal_sha256": False, "spec_test_sha256": True, "instance_sha256": True},
        )
        trial.side_effect = [timeout, ok, ok, timeout, timeout]
        self.assertIsNone(cost.compare(*args, 40)["all_completions_match_diagnostic"])
