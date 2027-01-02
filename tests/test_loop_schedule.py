"""A retry can only replace an entire pair at a confirmed common entry."""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from spectest.cli import _run_source
from spectest.errors import JobError
from spectest.loop_schedule import _plan, _retry_job, _validate, fits
from spectest.routes import read


class LoopSchedule(unittest.TestCase):
    def setUp(self):
        self.arm = {
            "status": "UNKNOWN",
            "reason": "loop_unroll_limit",
            "duration_seconds": 0.1,
            "arguments": {"p": 4},
            "bindings": {"z": 8},
            "type_bindings": {},
            "spec": "s",
            "instance": {"entry_branch": 1, "initial_memory": []},
        }
        self.pair = {
            "provenance": {"job_sha256": "first", "source_sha256": "program"},
            "results": [
                {
                    "id": "i",
                    "same_entry": True,
                    "status": "UNKNOWN",
                    "inline": self.arm,
                    "modular": self.arm,
                }
            ],
        }
        self.before = {"i": {"inline": self.arm, "modular": self.arm}}

    def test_only_confirmed_entries_and_affordable_auto_arms(self):
        with patch("spectest.loop_schedule._arms", return_value=self.before) as arms:
            self.pair["results"][0]["same_entry"] = None
            self.assertEqual(_plan(self.pair, 30), ({}, {}))
            arms.assert_not_called()
            self.pair["results"][0]["same_entry"] = True
            self.assertFalse(_plan(self.pair, 1)[1]["i"]["selected"])
            self.assertTrue(_plan(self.pair, 30)[1]["i"]["selected"])
            self.before["i"]["modular"] = dict(
                self.arm, reason="residual_vc_requires_proof"
            )
            self.assertFalse(_plan(self.pair, 30)[1]["i"]["selected"])

    def test_charge_before_extrapolation_and_preserve_historical_evidence(self):
        old = dict(self.arm, duration_seconds=0.25)
        arms = {"inline": old, "modular": old}
        self.assertTrue(fits(arms, 32, 8))
        charged = {mode: dict(row, native_elapsed_seconds=0.5) for mode, row in arms.items()}
        self.assertFalse(fits(charged, 32, 8))
        self.assertTrue(fits(charged, 32, 8.5))
        # A passing arm will also be re-executed and can exhaust the budget.
        charged["modular"].update(status="PASS", native_elapsed_seconds=8.5)
        self.assertFalse(fits(charged, 32, 8.5))
        with self.assertRaises(ValueError):
            fits(dict(charged, inline=old), 32, 8.5)
        for cost in (0.125, -1, True, float("inf"), float("nan")):
            charged["modular"]["native_elapsed_seconds"] = cost
            with self.subTest(cost=cost), self.assertRaises(ValueError):
                fits(charged, 32, 8.5)

    def test_one_retry_job_charges_largest_selected_arm(self):
        job = {
            "qcp": {"loop_unroll_limit": 64, "timeout_seconds": 10},
            "drivers": [{"id": name} for name in "ijk"],
            "binds": [{"id": name} for name in "ijk"],
        }
        cases = {
            name: {"inline": dict(self.arm, native_elapsed_seconds=cost),
                   "modular": dict(self.arm, native_elapsed_seconds=cost + 0.25)}
            for name, cost in zip("ijk", [0.5, 1.0, 25.0])
        }
        retry = _retry_job(job, Path("trial/job.json"), {"i", "j"}, cases)
        self.assertEqual(retry["qcp"]["timeout_seconds"], 8.75)
        self.assertEqual(retry["qcp"].keys(), job["qcp"].keys())
        self.assertEqual(job["qcp"], {"loop_unroll_limit": 64, "timeout_seconds": 10})
        with self.assertRaisesRegex(JobError, "no native budget"):
            _retry_job(job, Path("trial/job.json"), {"i", "k"}, cases)

    def test_selection_fits_the_shared_timeout_not_just_each_individual_balance(self):
        self.pair["results"].append(dict(self.pair["results"][0], id="j"))
        cases = {
            name: {mode: dict(self.arm, duration_seconds=elapsed, native_elapsed_seconds=cost)
                   for mode in ("inline", "modular")}
            for name, elapsed, cost in (("i", 0.25, 0.5), ("j", 0.1, 3.0))
        }
        with patch("spectest.loop_schedule._arms", return_value=cases):
            _, plan = _plan(self.pair, 10)
        self.assertFalse(plan["i"]["selected"])  # 8 fits 9.5 individually, but not 7.
        self.assertTrue(plan["j"]["selected"])
        for row in plan.values():
            self.assertEqual(row["selected"], fits(row["arms"], 32, 10))

    def test_cli_cohort_ties_each_retry_to_the_captured_execution(self):
        from tools.benchmark.cli_depth import HASHES, audit

        ref = {
            "task": "suite/item", "input": "a", "timeout_seconds": 30,
            "call_depth_limit": 64, "original_limit": 64, **dict.fromkeys(HASHES, "digest"),
        }
        before = {"inputs": [ref]}
        row = dict(
            ref, arms=self.before["i"], selected=True, first="UNKNOWN", paired="PASS",
            first_entry="entry", final_entry="entry", complete=True, same_entry=True,
            inline="PASS", modular="PASS",
        )
        self.assertEqual(audit([row], before)["selected"], 1)
        with self.assertRaises(ValueError):
            audit([], before)
        for k, bad in (("main_sha256", "other"), ("selected", False),
                       ("final_entry", "changed"), ("same_entry", False),
                       ("modular", "UNKNOWN"), ("complete", False)):
            with self.subTest(field=k), self.assertRaises(ValueError):
                audit([row | {k: bad}], before)

    def test_retry_keeps_caller_frame_and_inferred_binding(self):
        job = {
            "binds": [
                {
                    "id": "i",
                    "args": {"p": 4},
                    "memory": [
                        {"address": 4, "type": "int", "value": 8},
                        {"address": 8, "type": "int", "value": 12},
                    ],
                },
                {"id": "unused"},
            ],
            "drivers": [{"id": "i"}, {"id": "unused"}],
            "qcp": {"loop_unroll_limit": 64, "memory_scope": "caller"},
        }
        retry = _retry_job(job, Path("trial/job.json"), {"i"}, self.before)
        self.assertEqual(
            retry["binds"], [dict(job["binds"][0], values={"z": 8}, types={}, spec="s")]
        )
        self.assertEqual(retry["drivers"], [{"id": "i"}])
        self.assertNotIn("values", job["binds"][0])
        self.assertEqual(job["qcp"]["loop_unroll_limit"], 64)
        self.assertEqual(retry["qcp"], dict(job["qcp"], loop_unroll_limit=2048))

    def test_rejects_changed_entry_or_program(self):
        second = dict(self.pair, results=[{"id": "i", "status": "PASS"}])
        for delta in (
            {"bindings": {"z": 9}},
            {"arguments": {"p": 8}},
            {"instance": {}},
            {"instance": {"entry_branch": 2, "initial_memory": []}},
            {"memory_search": {"caller_frame": [1]}},
        ):
            changed = {"i": dict(self.before["i"], modular=dict(self.arm, **delta))}
            with (
                self.subTest(delta=delta),
                patch("spectest.loop_schedule._arms", return_value=changed),
                self.assertRaises(JobError),
            ):
                _validate(self.pair, second, {"i"}, self.before)
        with self.assertRaises(JobError):
            _validate(self.pair, dict(second, provenance={}), {"i"}, self.before)


@unittest.skipUnless(
    (shutil.which("zig") or importlib.util.find_spec("ziglang"))
    and importlib.util.find_spec("wasmtime"),
    "requires the C driver extra",
)
class LoopScheduleCLI(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "count.c"
        self.source.write_text("""
            int count(int x)
            /*@ With k Require x == k && 0 <= k && k <= 1000 Ensure __return == k */
            {
                int i = 0;
                while (i < x) { i = i + 1; }
                return i;
            }
        """)

    def invoke(self, inputs, *options):
        out = self.root / "output"
        args = [str(self.source), "--function", "count", "--output-dir", str(out)]
        if os.environ.get("TESPEC_TEST_EXECUTOR"):
            args += ["--qcp-binary", os.environ["TESPEC_TEST_EXECUTOR"]]
        for x in inputs:
            path = self.root / f"main{x}.c"
            path.write_text(f"int main(void){{ count({x}); return 0; }}")
            args += ["--main", str(path)]
        with contextlib.redirect_stdout(io.StringIO()) as stream:
            code = _run_source([*args, *options])
        report = json.loads(stream.getvalue())
        self.assertEqual(report, read(out / "report.json"))
        return code, report

    def test_explicit_limit_stays_hard(self):
        code, report = self.invoke([72], "--loop-unroll-limit", "64")
        self.assertEqual(code, 1)
        self.assertEqual(report["results"][0]["reason"], "inline_loop_unroll_limit")
        self.assertNotIn("loop_schedule", report)

    def test_retry_charge_survives_another_probe_only_in_the_same_arm_and_input(self):
        from spectest import core
        from spectest.paired_entry import Admissions, loop_retry

        path = self.root / "job.json"
        binary = os.environ.get("TESPEC_TEST_EXECUTOR", str(core.bundled_qcp_binary()))
        path.write_text(json.dumps({
            "source": str(self.source), "function": "count",
            "qcp": {"execution": "inline", "binary": binary, "timeout_seconds": 10},
            "binds": [{"id": name, "args": {"x": 1}, "values": {"k": 1},
                       "memory": []} for name in ("spent", "fresh")],
        }))
        with loop_retry():
            pair = Admissions()
        self.assertFalse(Admissions().share_native_timeout)
        pair.native_charges["inline"] = {"spent": 10, "fresh": 2}
        pair.native_charges["modular"] = {"fresh": 10}
        with pair.arm("inline"), patch.object(core, "_run_measured", wraps=core._run_measured) as run:
            spent, fresh = core.run_job(path, self.root / "native", backend="native")["results"]
        self.assertEqual((spent["status"], spent["reason"]), ("UNKNOWN", "qcp_timeout"))
        self.assertEqual(fresh["status"], "PASS")
        run.assert_called_once()
        self.assertLessEqual(run.call_args.kwargs["timeout"], 8)
        self.assertGreaterEqual(fresh["native_elapsed_seconds"], 2)

    def test_implicit_bound_preserves_first_report_and_execution_order(self):
        code, report = self.invoke([72, 1])
        self.assertEqual(code, 0)
        self.assertEqual(report["summary"]["paired_outcomes"], {"PASS/PASS": 2})
        self.assertEqual([c["stage"] for c in report["results"]], ["retry", "first"])
        self.assertEqual(
            [c["outcome"]["return"] for c in read(report["executions"])], [72, 1]
        )
        plan = report["loop_schedule"]
        first = read(plan["first"]["report"])
        later = read(plan["retry"]["report"])
        self.assertEqual(first["summary"]["UNKNOWN"], 1)
        self.assertEqual(first["summary"]["PASS"], 1)
        self.assertEqual(later["summary"]["PASS"], 1)
        self.assertEqual(read(later["job"])["binds"][0]["values"], {"k": 72})
        self.assertEqual(read(first["job"])["qcp"]["loop_unroll_limit"], 64)
        measurements = plan["plan"]["main_1"]["arms"]
        charge = max(a["native_elapsed_seconds"] for a in measurements.values())
        self.assertGreater(charge, 0)
        self.assertEqual(plan["retry_timeout_seconds"], plan["timeout_seconds"] - charge)
        actual = read(later["job"])["qcp"]
        self.assertEqual(actual["timeout_seconds"], plan["retry_timeout_seconds"])
        self.assertEqual(actual.keys(), read(first["job"])["qcp"].keys())
        for mode, branch in later["branches"].items():
            row, = read(branch["report"])["results"]
            self.assertGreaterEqual(row["native_elapsed_seconds"], row["duration_seconds"])
            self.assertLessEqual(row["native_elapsed_seconds"], actual["timeout_seconds"])
        self.assertGreater(
            report["summary"]["duration_seconds"],
            first["summary"]["duration_seconds"] + later["summary"]["duration_seconds"],
        )

    def test_failure_beyond_first_bound_is_visible(self):
        self.source.write_text(
            self.source.read_text().replace("__return == k", "__return != k")
        )
        code, report = self.invoke([72])
        self.assertEqual(code, 1)
        self.assertEqual(report["loop_schedule"]["first"]["summary"]["UNKNOWN"], 1)
        self.assertEqual(report["summary"]["FAIL"], 1)

    def test_multiple_depths_keep_complete_pairs_and_call_order(self):
        from spectest import loop_schedule

        # Only control the first timing sample. Capture, retry, validation
        # and composition run on actual C entries and native reports.
        original = loop_schedule._measurements

        def timing(first):
            cases, measurements = original(first)
            self.assertEqual(set(measurements), {"main_1", "main_3", "main_4"})
            for name, samples in measurements.items():
                duration, charge = {"main_1": (0.5, 1), "main_3": (0.25, 1),
                                    "main_4": (4, 5)}[name]
                for arm in (*samples.values(), *cases[name].values()):
                    arm.update(duration_seconds=duration, native_elapsed_seconds=charge)
            return cases, measurements

        with patch.object(loop_schedule, "_measurements", side_effect=timing):
            code, report = self.invoke([72, 1, 73, 74], "--timeout", "10")
        self.assertEqual(code, 1)
        self.assertEqual(report["schema"], "qcp-spectest-scheduled-pair/v2")
        schedule = report["loop_schedule"]
        self.assertEqual([(j["factor"], j["inputs"]) for j in schedule["jobs"]],
                         [(32, ["main_3"]), (16, ["main_1"])])
        self.assertEqual([r.get("retry_job") for r in report["results"]], [2, None, 1, None])
        self.assertEqual([r["status"] for r in report["results"]], ["PASS"] * 3 + ["UNKNOWN"])
        self.assertEqual([e["outcome"]["return"] for e in read(report["executions"])], [72, 1, 73])
        for job in schedule["jobs"]:
            retry = read(job["retry"]["report"])
            self.assertEqual([r["id"] for r in retry["results"]], job["inputs"])
            settings = read(retry["job"])["qcp"]
            self.assertEqual(settings["timeout_seconds"], 9)
            self.assertEqual(settings["loop_unroll_limit"], job["factor"] * 64)
