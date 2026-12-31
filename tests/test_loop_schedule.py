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
from spectest.loop_schedule import _plan, _retry_job, _validate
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
