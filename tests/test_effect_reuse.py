"""The ablation changes dependency reuse in both arms, never goal checks."""

import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import Mock, patch

from spectest import coq_objects
from tools.benchmark import effect_reuse as reuse


class EffectReuseTests(unittest.TestCase):
    def test_sampling_counts_jobs_once_and_uses_only_previous_kernel_evidence(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(reuse, "ROOT", Path(tmp)),
            patch("tools.benchmark.effect_study.SUITES", {"suite": "data"}),
        ):
            folder = Path(tmp) / "data"
            folder.mkdir()
            (folder / "effects.csv").write_text(
                "task,entry,after_inline_kernel_vcs,after_modular_kernel_vcs\n"
                "one,C,1,0\none,C,2,1\ntwo,C,0,2\nthree,callback,1,1\nfour,C,0,0\n"
            )
            jobs, meta = reuse.proof_sample(2)
            self.assertEqual(set(jobs), {"suite/one", "suite/two"})
            self.assertEqual(meta["suite"]["eligible_jobs"], 2)
            self.assertEqual(reuse.proof_sample(1)[0], jobs[:1])
            with self.assertRaises(ValueError):
                reuse.proof_sample(3)

    def test_switch_reaches_both_workers_and_restores_caller(self):
        barrier = Barrier(2, timeout=5)

        @coq_objects.entry_dependency_cache()
        def read():
            barrier.wait()
            return coq_objects.enabled.get()

        original = coq_objects.enabled
        for enabled in (True, False):
            with (
                patch.object(coq_objects, "enabled", reuse.Switch(enabled)),
                ThreadPoolExecutor(max_workers=2) as pool,
            ):
                jobs = [pool.submit(read) for _ in range(2)]
                self.assertEqual([j.result() for j in jobs], [enabled] * 2)
            self.assertIs(coq_objects.enabled, original)
            self.assertFalse(original.get())

    def test_profiles_exact_compiler_inputs_including_rejected_proof(self):
        with TemporaryDirectory() as folder:
            meter = reuse.Meter()
            meter.run = Mock(return_value=subprocess.CompletedProcess([], 0))
            for file in ("GroundIntervals.v", "Visibility.v", "A.v", "--version"):
                meter(["/bin/coqc", file])
            meter(["cc", "a.c"])
            goal = Path(folder, "input_goal.v")
            goal.write_text("Goal True.")
            meter(["coqc", goal.name], cwd=folder)
            goal.write_text("Goal False.")
            meter.run.side_effect = subprocess.CalledProcessError(1, [])
            with self.assertRaises(subprocess.CalledProcessError):
                meter(["opam", "exec", "--", "coqc", goal.name], cwd=folder)
            self.assertEqual(
                meter.calls,
                {
                    "goal": 2,
                    "definition": 1,
                    "proof_library": 1,
                    "namespace_probe": 1,
                    "compiler_query": 1,
                },
            )
            self.assertEqual(len(meter.goals), 2)
            self.assertEqual(meter.goals[reuse.study.sha(goal) + "/1"], 1)

    def test_compare_requires_same_observations_and_goal_multiset(self):
        evidence = {"results": {"case": "PASS"}, "goal_compile_multiset": {"hash/0": 2}}
        first = {
            "enabled": False,
            "coqc": {"goal": 2, "proof_library": 3},
            "wall_seconds": 2,
            "cpu_seconds": 3,
        }
        second = dict(first, enabled=True, coqc={"goal": 2, "proof_library": 1})
        report = reuse.compare([(first, evidence), (second, evidence)])
        self.assertEqual(report["summary"]["enabled"]["auxiliary_compiles"], 1)
        for change in [
            {"results": {"case": "UNKNOWN"}},
            {"goal_compile_multiset": {"hash/0": 1}},
            {"goal_compile_multiset": {"other/0": 2}},
        ]:
            with self.assertRaises(ValueError):
                reuse.compare([(first, evidence), (second, evidence | change)])

    def test_timing_does_not_mask_different_compiler_attempts(self):
        compiled = "a" * 64
        rows = [
            {"enabled": active, "coqc": {"goal": 1},
             "goal_compile_multiset": {compiled + "/0": 1},
             "cpu_seconds": 2, "wall_seconds": 1}
            for active in (False, True, True, False)
        ]
        rows[0]["goal_compile_multiset"] = {compiled + "/exception": 1}
        series = reuse.timed_series(rows)
        self.assertTrue(series["identical_scripts"])
        self.assertFalse(series["identical_compiler_outcomes"])
        self.assertEqual(series["times"]["disabled"]["exceptions"], 1)
        rows[2]["goal_compile_multiset"] = {"b" * 64 + "/0": 1}
        self.assertFalse(reuse.timed_series(rows)["identical_scripts"])
        with self.assertRaises(ValueError):
            reuse.timed_series(rows[:2])
        rows[0]["coqc"]["goal"] += 1
        with self.assertRaises(ValueError):
            reuse.timed_series(rows)

    def test_failed_capture_cannot_vanish_from_results(self):
        with self.assertRaisesRegex(ValueError, "incomplete C main capture"):
            reuse.observations({"task": "example", "inputs": [{"capture": "error"}]})


if __name__ == "__main__":
    unittest.main()
