"""Independent controls for declaration caching and shared entry checks."""

import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import Mock, patch

from spectest import coq_objects, paired_entry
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

    def test_request_cost_requires_matching_owner_and_source_counts(self):
        program = "a" * 64
        rows = []
        for pid, on in enumerate((False, True, True, False)):
            requests = []
            if on:
                for arm in ("inline", "modular"):
                    requests.append({
                        "task": "suite/task", "arm": arm, "kind": "projection",
                        "marker": {
                            "owner": "inline", "shared": arm == "modular",
                            "program_sha256": program, "log_sha256": "b" * 64,
                        },
                    })
            rows.append({
                "enabled": on, "pid": pid, "requests": requests,
                "coqc": {"goal": 2 - on}, "wall_seconds": 1, "cpu_seconds": 1,
                "goal_compile_multiset": {program + "/0": 2 - on},
            })
        costs = reuse.request_cost(rows)["times"]
        self.assertEqual(costs["enabled"]["shared_requests"], [1, 1])
        self.assertEqual(costs["disabled"]["shared_requests"], [0, 0])
        for key, value in (("owner", "modular"), ("log_sha256", "c" * 64),
                           ("program_sha256", "d" * 64)):
            wrong = deepcopy(rows)
            wrong[1]["requests"][1]["marker"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                reuse.request_cost(wrong)
        wrong = deepcopy(rows)
        wrong[2]["goal_compile_multiset"] = {program + "/1": 1}
        with self.assertRaisesRegex(ValueError, "unexplained change"):
            reuse.request_cost(wrong)
        refusals = deepcopy(rows)
        for row in refusals:
            calls = row["goal_compile_multiset"]
            calls[program + "/1"] = calls.pop(program + "/0")
            for item in row["requests"]:
                item["kind"] = "refusal"
                marker = item["marker"]
                marker["diagnostic_sha256"] = marker.pop("log_sha256")
        self.assertEqual(reuse.request_cost(refusals)["times"], costs)
        refusals[1]["requests"][1]["marker"]["diagnostic_sha256"] = "c" * 64
        with self.assertRaisesRegex(ValueError, "missing matching"):
            reuse.request_cost(refusals)
        rows[1]["pid"] = rows[0]["pid"]
        with self.assertRaisesRegex(ValueError, "fresh workers"):
            reuse.request_cost(rows)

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

    def test_entry_switch_only_disables_cross_arm_sharing(self):
        seen = []
        original = coq_objects.enabled

        @coq_objects.entry_dependency_cache()
        def trial(group, out):
            with paired_entry.Admissions().arm("inline"), paired_entry.admission():
                self.assertIs(coq_objects.enabled, original)
                self.assertTrue(original.get())
                seen.append(paired_entry.current() is not None)
            return {"task": group}

        with (
            TemporaryDirectory() as tmp,
            patch.object(reuse.study, "trial", trial),
            patch.object(reuse, "observations", return_value={}),
        ):
            for enabled in (False, True):
                reuse.arm(enabled, ["job"], Path(tmp) / str(enabled), paired_entry=True)
        self.assertEqual(seen, [False, True])

    def test_entry_compiler_input_commits_to_goal_and_tactic(self):
        with TemporaryDirectory() as tmp:
            goal, manifest = Path(tmp, "entry.v"), Path(tmp, "manifest.json")
            goal.write_text("Definition entry := True.\n")
            fingerprint = reuse.study.sha(goal)
            reuse.study.save(manifest, {
                "files": {"goal": str(goal)}, "immutable_sha256": {"goal": fingerprint},
            })
            proof = {
                "certificate": "KERNEL_CHECKED", "proof_roots": ["entry"],
                "manifest_sha256": reuse.study.sha(manifest), "goal_sha256": fingerprint,
                "proof_program": "exact I.", "proof_program_sha256": reuse.sha256(b"exact I.").hexdigest(),
            }
            receipt = {"original_manifest": str(manifest), "proof": proof}
            raw = goal.read_bytes() + f"exact I.\nRequire {reuse._RUNTIME_PRELUDE}.\n".encode()
            self.assertEqual(reuse.entry_script(receipt), reuse.sha256(raw).hexdigest())
            proof["proof_program"] = "auto."
            with self.assertRaisesRegex(ValueError, "unbound entry"):
                reuse.entry_script(receipt)

    def test_cost_preserves_actual_counts_and_requires_matching_owner(self):
        script, post = "a" * 64, "b" * 64
        rows = []
        for i, flag in enumerate((False, True, True, False)):
            owner = "inline" if i == 1 else "modular"
            receipts = []
            for arm in ("inline", "modular"):
                share = {"owner": owner, "shared": arm != owner, "request_sha256": "c" * 64}
                receipts.append({"task": "task", "input": "one", "arm": arm, "script": script,
                                 "sharing": share if flag else None})
            rows.append({
                "enabled": flag, "pid": i, "entries": receipts, "coqc": {"goal": 3 - flag},
                "wall_seconds": 5, "cpu_seconds": 6,
                "goal_compile_multiset": {script + "/0": 2 - flag, post + "/0": 1},
            })
        summary = reuse.entry_cost(rows)
        self.assertFalse(summary["identical_scripts"])
        self.assertFalse(summary["identical_compiler_outcomes"])
        off, on = (summary["times"][key] for key in ("disabled", "enabled"))
        self.assertEqual(off["goal_compiles"], [3, 3])
        self.assertEqual(on["goal_compiles"], [2, 2])
        self.assertEqual(on["entry_compiles"], [1, 1])
        self.assertEqual(on["shared_entries"], [1, 1])
        wrong = deepcopy(rows)
        wrong[1]["entries"][1]["sharing"]["request_sha256"] = "d" * 64
        with self.assertRaisesRegex(ValueError, "matching entry owner"):
            reuse.entry_cost(wrong)
        rows[1]["goal_compile_multiset"] = {script + "/0": 2}
        with self.assertRaisesRegex(ValueError, "unexplained change"):
            reuse.entry_cost(rows)


if __name__ == "__main__":
    unittest.main()
