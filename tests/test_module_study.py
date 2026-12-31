"""An ablation credits only the same VC checked in both repetitions."""

import copy
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.benchmark import projection_study
from tools.benchmark.module_study import ORDER, summarize


def row():
    obj = {"object_sha256": "a" * 64, "wrapper_sha256": "b" * 64, "reused": True}
    runs = [
        {"shared": enabled, "seconds": 2, "checked": [0, 1] if i == 1 else [0],
         "open": {} if i == 1 else {"timeout": 1},
         "receipts": {"a" * 64: obj if enabled else {}}}
        for i, enabled in enumerate(ORDER)
    ]
    return {"arm": ["fe", "problem", "test", "inline"], "indices": [7, 8], "groups": 2,
                "goal": "goal", "identities": ["x", "y"], "bytes": 300000, "runs": runs}


class ModuleStudyTests(unittest.TestCase):
    def test_stability_and_elapsed_cost(self):
        data = summarize([row()])
        self.assertEqual(data["shared"]["checked_twice"], 1)
        self.assertEqual(data["shared"]["checked_across_runs"], 3)
        self.assertEqual(data["shared"]["complete_twice"], 0)
        self.assertEqual(data["separate"]["checked_across_runs"], 2)
        self.assertEqual(data["separate"]["mean_seconds"], 2)

    def test_identical_goals_and_complete_populations(self):
        base = row()
        ledger = {(*base["arm"], str(i)): {"before_identity": h, "original_goal_sha256": "goal"}
                  for i, h in zip(base["indices"], base["identities"])}
        summarize([base], ledger)
        for key, value in (("indices", [7, 7]), ("goal", "new"),
                           ("identities", ["y", "x"]), ("runs", base["runs"][:-1])):
            with self.assertRaises(ValueError):
                summarize([dict(base, **{key: value})], ledger)
        with self.assertRaises(ValueError):
            summarize([base, base], ledger)
        for key, value in (("checked", [0, 0]), ("open", {}), ("receipts", {})):
            wrong = copy.deepcopy(base)
            wrong["runs"][0][key] = value
            with self.assertRaises(ValueError):
                summarize([wrong])


class ProjectionStudyTests(unittest.TestCase):
    def setUp(self):
        self.row = {
            "indices": [4, 7], "units": [[0, 1]], "roots": [["a", "b"], ["c"]],
            "bytes": 300000, "projected_bytes": 40000, "projection": {"definitions": 3},
        }
        self.runs = []
        for i, projected in enumerate(ORDER):
            names = ["a", "b", "c"]
            solved = names if i == 1 else ["a", "c"] if projected else ["a"]
            obj = {"module": "GoalModule", "wrapper_sha256": "f" * 64}
            if projected:
                obj["projection"] = self.row["projection"]
            proof = {
                "certificate": "KERNEL_CHECKED", "proof_roots": solved, "batch_roots": names,
                "compiler": {"declarations": obj},
            }
            checked = [0, 1] if i == 1 else [1] if projected else []
            self.runs.append({
                "projected": projected, "seconds": i + 1, "checked": checked,
                "open": {str(k): {"reason": "open"} for k in range(2) if k not in checked},
                "events": [{"roots": names, "program": "a" * 64, "receipt": proof}],
            })

    def test_partial_root_credit_never_counts_as_a_proved_vc(self):
        data = projection_study.summarize(self.row, self.runs)
        self.assertEqual(data["full_vcs_checked_twice"], 0)
        self.assertEqual(data["full_vcs_open_twice"], 2)
        self.assertEqual(data["full_roots_checked_twice"], 1)
        self.assertEqual(data["projected_vcs_checked_twice"], 1)
        self.assertEqual(data["projected_vcs_unstable"], 1)
        self.assertEqual(data["projected_roots_checked_twice"], 2)
        self.assertEqual(data["projected_vcs_open_across_runs"], 1)
        self.assertEqual(data["gained_twice"], 1)
        self.assertEqual(data["projected_mean_seconds"], 2.5)

    def test_another_unit_cannot_supply_a_missing_receipt(self):
        row = dict(self.row, units=[[0], [1]], roots=[["x"], ["x"]])
        proof = {"proof_roots": ["x"], "certificate": "KERNEL_CHECKED",
                 "compiler": {"declarations": {"module": "GoalModule"}}}
        run = {"projected": False, "seconds": 3, "checked": [0],
               "open": {"1": {"reason": "timeout"}},
               "events": [{"roots": ["x"], "receipt": proof}, {"roots": ["x"]}]}
        self.assertEqual(projection_study.outcomes(row, run), ({0}, {"x"}))
        with self.assertRaises(ValueError):
            projection_study.outcomes(row, dict(run, checked=[0, 1], open={}))

    def test_portable_ledger_recomputes_from_indexed_receipts(self):
        h = "a" * 64
        self.row.update(arm=["fe", "problem", "test", "inline"], groups=1, goal=h,
                        manifest=h, identities=[h, h])
        self.row["projection"].update(source_sha256=h, source_ranges=[[0, 40000]])
        plan = {
            "binary_sha256": h, "order": ORDER, "group_ms": projection_study.DEFAULT_ROCQ_TIMEOUT_MS,
            "min_bytes": 1000, "tools": {"compiler": {"sha256": h, "path": "/private/coqc"},
                                         "sources": {"local/path": h}},
            "arms": [self.row],
        }
        with TemporaryDirectory() as dirname:
            folder = Path(dirname)
            projection_study.write(folder / "plan.json", plan)
            for i, run in enumerate(self.runs):
                event = run["events"][0]
                event["log"] = h
                p = event["receipt"]
                p.update(goal_sha256=h, manifest_sha256=h, proof_program_sha256=h,
                         assumptions=[], proof_program="SECRET")
                p["compiler"].update(sha256=h, path="/private/coqc")
                p["compiler"]["declarations"].update(object_sha256=h)
                projection_study.write(folder / f"run-0-{i}.json", run)
            expected = projection_study.summarize(self.row, self.runs)
            projection_study.write(folder / "summary.json", {
                "inputs": {p.name: projection_study.sha(p) for p in folder.iterdir()},
                "summary": expected,
            })
            data = projection_study.compact(folder)
        self.assertNotIn("SECRET", json.dumps(data))
        self.assertNotIn("/", json.dumps(data))
        self.assertEqual(projection_study.audit_compact(data), expected)
        for change in (
            lambda d: d["summary"].update(vcs=100),
            lambda d: d["arms"][0]["runs"][2].update(checked=[0, 1]),
            lambda d: d["arms"][0]["runs"][1]["events"][0]["receipt"].update(goal_sha256="b" * 64),
        ):
            wrong = copy.deepcopy(data)
            change(wrong)
            del wrong["payload_sha256"]
            wrong["payload_sha256"] = projection_study.digest(wrong)
            with self.assertRaises(ValueError):
                projection_study.audit_compact(wrong)

    def test_changed_control_or_missing_evidence_cannot_enter_counts(self):
        for change in (
            lambda r: r.update(projected=False),
            lambda r: r.update(checked=[0, 1]),
            lambda r: r.update(open={}),
            lambda r: r["events"][0].update(program="b" * 64),
            lambda r: r["events"][0].pop("receipt"),
            lambda r: r["events"][0]["receipt"].update(proof_roots=["z"]),
            lambda r: r["events"][0]["receipt"]["compiler"]["declarations"].pop("projection"),
            lambda r: r["events"][0]["receipt"]["compiler"]["declarations"].update(
                wrapper_sha256="b" * 64),
        ):
            bad = copy.deepcopy(self.runs)
            change(bad[2])
            with self.assertRaises(ValueError):
                projection_study.summarize(self.row, bad)

    def test_artifact_corruption_is_rejected_even_on_timeout(self):
        with TemporaryDirectory() as dirname:
            path = Path(dirname)
            h = projection_study.artifact(path, "attempt", ".v")
            projection_study.audit_evidence(path, {}, {"program": h}, {}, {})
            (path / (h + ".v")).write_text("changed")
            with self.assertRaises(ValueError):
                projection_study.audit_evidence(path, {}, {"program": h}, {}, {})
