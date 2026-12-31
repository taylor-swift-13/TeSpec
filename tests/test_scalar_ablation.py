"""Compare the same modular call under two projection policies."""

import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import scalar_ablation as trial


class ScalarAblationTests(unittest.TestCase):
    def test_cli_default_and_explicit_cohort(self):
        for args, expected in (([], "modules"), (["--baseline", "streams"], "streams")):
            with (
                self.subTest(baseline=expected),
                patch.object(
                    trial.sys, "argv", ["study", "old", "release", "work", *args]
                ),
                patch.object(trial, "prepare", return_value=({}, [])) as prepare,
                patch.object(trial, "measure"),
                patch.object(trial, "read", return_value={}),
                patch.object(trial, "verify_runtime"),
                patch.object(trial, "analyze"),
            ):
                trial.main()
                prepare.assert_called_once_with(
                    Path("old").resolve(), Path("release").resolve(), expected
                )

    def test_preselection_uses_the_historical_cohort_and_checked_timeout(self):
        row = {
            "suite": "s",
            "task": "a",
            "input": "x",
            "arm": "modular",
            "timeout_after_proof": {"proof_roots": ["p"]},
        }
        rows = [
            dict(row, task="b"),
            dict(row, arm="inline"),
            dict(row, task="c"),
            row,
            dict(row, task="d", timeout_after_proof=None),
        ]
        evidence = {
            "arms": rows,
            "summary": {"external": {"modular": {"all": {"timeout_after_proof": 2}}}},
        }
        calls = {("s", k, "x"): {"external_cohort": int(k != "c")} for k in "abcd"}
        self.assertEqual(
            list(trial.selected(evidence, calls)), [("s", "a", "x"), ("s", "b", "x")]
        )
        rows.pop(0)
        with self.assertRaisesRegex(ValueError, "incomplete timeout cohort"):
            trial.selected(evidence, calls)
        self.assertEqual(
            Counter(trial.sequence(i) for i in range(16)),
            {("off", "on"): 8, ("on", "off"): 8},
        )

    def test_both_frozen_and_working_runtime_are_pinned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for prefix in (root, root / "study"):
                (prefix / "spectest").mkdir(parents=True)
                (prefix / "spectest/x.py").write_text("pass")
            (root / "study-frozen.sha256").write_text(
                trial.sha(root / "spectest/x.py") + "  spectest/x.py\n"
            )
            with patch.object(trial, "ROOT", root):
                trial.verify_runtime(root)
                for path in (root / "spectest/x.py", root / "study/spectest/x.py"):
                    path.write_text("changed")
                    with self.assertRaisesRegex(ValueError, "runtime differs"):
                        trial.verify_runtime(root)
                    path.write_text("pass")

    def test_worker_leaves_non_scalar_proposals_untouched(self):
        def fake_run(path, folder):
            self.assertEqual(trial.effect_words.propose(), {"word": "1,2"})
            self.assertEqual(trial.effect_queries.prepare(), "active")
            proposals.append(trial.effect_words.scalar_proposals())
            trial.save(folder / "report.json", {})
            return {"results": [{"status": "UNKNOWN"}]}

        proposals = []
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(trial, "run_job", fake_run),
            patch.object(
                trial.effect_words, "scalar_proposals", return_value={"Z:f(3)": "7"}
            ),
            patch.object(trial.effect_words, "propose", return_value={"word": "1,2"}),
            patch.object(trial.effect_queries, "prepare", return_value="active"),
        ):
            folder = Path(tmp)
            trial.save(folder / "job.json", {})
            for arm in ("off", "on"):
                trial.worker(folder, arm)
                m = trial.read(folder / "measurement.json")
                self.assertEqual(m["disabled_queries"], int(arm == "off"))
                self.assertNotIn("disabled_preparations", m)
        self.assertEqual(proposals, [{}, {"Z:f(3)": "7"}])

    def test_streams_disables_both_projection_channels_for_the_same_job(self):
        batch = {"B:b(1)": "1", "Z:f(2)": "3", "R:g(3,?)": "4"}
        actions = []

        def fake_run(path, folder):
            self.assertEqual(trial.effect_words.propose(), {"word": "1,2"})
            actions.append(
                (trial.effect_words.scalar_proposals(), trial.effect_queries.prepare())
            )
            trial.save(folder / "report.json", {})
            return {"results": [{"status": "UNKNOWN"}]}

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(trial, "run_job", fake_run),
            patch.object(trial.effect_words, "scalar_proposals", return_value=batch),
            patch.object(trial.effect_queries, "prepare", return_value="predicate"),
            patch.object(trial.effect_words, "propose", return_value={"word": "1,2"}),
        ):
            folder = Path(tmp)
            trial.save(folder / "job.json", {"binds": [{"id": "same"}]})
            fingerprint = trial.sha(folder / "job.json")
            for arm in ("off", "on"):
                trial.worker(folder, arm, "streams")
                measurement = trial.read(folder / "measurement.json")
                self.assertEqual(measurement["job_sha256"], fingerprint)
                for key in ("disabled_queries", "disabled_preparations"):
                    self.assertEqual(measurement[key], int(arm == "off"))
        self.assertEqual(actions, [({}, None), (batch, "predicate")])

    def test_receipt_must_match_both_historical_and_paired_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            goal, manifest = root / "goal.v", root / "manifest.json"
            goal.write_text("Definition entry := True.")
            trial.save(manifest, {"files": {"goal": str(goal)}})
            proof = {
                "proof_roots": ["entry"],
                "goal_sha256": trial.sha(goal),
                "proof_program_sha256": trial.sha256(b"exact I.").hexdigest(),
            }
            attempt = {
                "proof": dict(
                    proof,
                    certificate="KERNEL_CHECKED",
                    supported=True,
                    proof_program="exact I.",
                    manifest_sha256=trial.sha(manifest),
                ),
                "original_manifest": str(manifest),
            }
            case = {"entry_match": {"attempts": [attempt]}}
            point = {
                "prior": dict(proof, proof_roots=["unrelated"]),
                "order": trial.ARMS,
            }
            with self.assertRaisesRegex(ValueError, "changed Require"):
                trial.entry_identity(case, point, {})
            goal.write_text("Definition entry := False.")
            with self.assertRaisesRegex(ValueError, "unbound entry receipt"):
                trial.entry_identity(case, point, {})
            outcomes = [
                ({"input_sha256": "a"}, {}, 10),
                ({"input_sha256": "b"}, {}, 20),
            ]
            with (
                patch.object(trial, "outcome", side_effect=outcomes),
                self.assertRaisesRegex(ValueError, "mismatched pair entries"),
            ):
                trial.analyze(root, {}, [(point, {})])
            self.assertFalse((root / "scalars.json").exists())

    def test_final_inventory_cannot_replace_a_native_goal(self):
        with tempfile.TemporaryDirectory() as tmp:
            stdout = Path(tmp) / "executor.json"
            raw = {"kind": "return", "goal": "x = 1", "status": "UNKNOWN"}
            trial.save(stdout, {"spec_test": {"vc_results": [raw]}})
            case = {"stdout": str(stdout), "vc_results": [dict(raw, goal="x = x")]}
            with self.assertRaisesRegex(ValueError, "changed native VCs"):
                trial.raw_inventory({}, case)

    def test_proved_require_does_not_imply_a_return_inventory(self):
        timeout = {
            "status": "UNKNOWN",
            "timeout_after_proof": True,
            "execution_completed": False,
            "vc_ready": False,
            "raw_vcs": 0,
            "raw_by_kind": {},
            "guards_by_kind": {},
            "remaining_by_kind": {},
            "remaining_reasons": {},
            "raw_unknown": 0,
            "remaining_unknown": 0,
            "kernel_checked_vcs": 0,
            "guard_vcs": 0,
            "checked_guard_vcs": 0,
            "wall_seconds": 31,
            "cpu_seconds": 30,
        }
        ready = dict(
            timeout,
            timeout_after_proof=False,
            execution_completed=True,
            vc_ready=True,
            raw_vcs=5,
            raw_by_kind={"return": 1, "partial_solve": 1, "safety": 3},
            guards_by_kind={"B": 1},
            remaining_by_kind={"return": 1},
            remaining_reasons={"opaque_definition": 1},
            raw_unknown=2,
            remaining_unknown=1,
            kernel_checked_vcs=1,
            guard_vcs=1,
            checked_guard_vcs=1,
            wall_seconds=2,
        )
        cases = [
            (timeout, timeout),
            (timeout, ready),
            (timeout, dict(ready, checked_guard_vcs=0)),
            (ready, ready),
            (ready, timeout),
            (timeout, dict(ready, vc_ready=False)),
        ]
        rows = [
            {"order": trial.sequence(i), "off": a, "on": b}
            for i, (a, b) in enumerate(cases)
        ]
        result = trial.summarize(rows)
        self.assertEqual(result["both_timeout"], 1)
        self.assertEqual(result["timeout_to_ready"], 2)
        self.assertEqual(result["timeout_to_ready_with_checked_guards"], 1)
        self.assertEqual(result["ready_to_timeout"], 1)
        self.assertEqual(result["timeout_to_ready_status"], {"UNKNOWN": 2})
        self.assertEqual(result["on"]["execution_completed"], 4)
        self.assertEqual(result["on"]["vc_ready"], 3)
        self.assertEqual(result["on"]["remaining_by_kind"], {"return": 4})
        self.assertEqual(result["on"]["remaining_reasons"], {"opaque_definition": 4})
        self.assertNotIn("predicate_answers", result["on"])
        for row in rows:
            for arm in trial.ARMS:
                r = row[arm]
                used = int(r["guard_vcs"] > 0)
                r.update(
                    recorded_proposals=4 * used,
                    relation_proposals=used,
                    predicate_queries=2 * used,
                    predicate_answers=used,
                )
        counted = trial.summarize(rows)["on"]
        self.assertEqual(counted["recorded_proposals"], 16)
        self.assertEqual(counted["relation_proposals"], 4)
        self.assertEqual(counted["predicate_queries"], 8)
        self.assertEqual(counted["predicate_answers"], 4)
