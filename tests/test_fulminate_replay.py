"""Pinned replay, translation, target detection and diagnostic boundaries."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import fulminate_replay as replay

PRE = "/* EXECUTABLE CN PRECONDITION */"
POST = "/* EXECUTABLE CN POSTCONDITION */"
FAILED = "****** Failed at ******\nfunction probe, file out/case.exec.c, line 5\n"


class EvidenceTests(unittest.TestCase):
    def test_driver_check_cannot_substitute_for_target(self):
        text = f"""
        int probe(int x);
        int helper(int x) {{ {PRE} {POST} cn_assert(0, POST); }}
        int probe(int x) {{ if (x) {{ return x; }} return 0; }}
        int main(void) {{ {PRE} probe(1); {POST} cn_assert(1, POST); }}
        """
        info = replay.target_checks(text, "probe")
        self.assertFalse(info["instrumented"])
        self.assertTrue(info["direct_call"])
        self.assertEqual(info["check_modes"], {})
        self.assertFalse(replay.target_checks(text, "helper")["direct_call"])
        self.assertTrue(replay.target_checks(text, "main")["instrumented"])

    def test_modes_are_local_and_comments_and_strings_are_ignored(self):
        text = f"""
        int probe(int x) {{ {PRE} cn_assert(1, PRE); if (x) {{ /* }} */ return x; }}
        {POST} cn_assert(1, POST); cn_assert(0, POST); }}
        int main(void) {{ /* probe(11); */ puts("probe()"); }}
        """
        info = replay.target_checks(text, "probe")
        self.assertFalse(info["direct_call"])
        self.assertTrue(info["instrumented"])
        self.assertEqual(info["check_modes"], {"PRE": 1, "POST": 2})

    def test_failed_checks_are_not_compiler_errors_or_crashes(self):
        def classify(rc, name="execute", log=FAILED, timeout=False, **extra):
            entry = {"stage": name, "returncode": rc, "timed_out": timeout}
            report = {"stages": [entry], "direct_call": True, "instrumented": True}
            return replay._classify({**report, **extra}, log)

        self.assertEqual(classify(2), ("FAIL", "check_post"))
        self.assertEqual(classify(1, "compile"), ("UNKNOWN", "compile_failed"))
        self.assertEqual(classify(2, log="")[0], "RUNTIME_FAILURE")
        self.assertEqual(classify(-9, log="")[0], "RUNTIME_FAILURE")
        self.assertEqual(classify(0, direct_call=False)[0], "UNKNOWN")
        self.assertEqual(classify(0, instrumented=False)[0], "UNKNOWN")
        self.assertEqual(classify(-9, timeout=True)[0], "UNKNOWN")

    def test_stage_log_and_command_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            stage = replay._stage(work, "probe", ["/usr/bin/true"], 5)
            plan = [("probe", ["/usr/bin/true"])]
            replay._check_stages(work, [stage], plan)
            with self.assertRaises(ValueError):
                replay._check_stages(work, [stage], [("probe", ["/usr/bin/false"])])
            (work / "probe.log").write_text("unexpected")
            with self.assertRaises(ValueError):
                replay._check_stages(work, [stage], plan)

    def test_export_keeps_stage_diagnostics_and_rejects_local_paths(self):
        row = {
            "status": "UNKNOWN",
            "stage": "compile",
            "reason": "compile_failed",
            "stages": [{"stage": "compile", "returncode": 1, "log_sha256": "proof"}],
            "diagnostic": "out/case.exec.c:42: error: omitted identifier",
            "instrumented": True,
            "direct_call": True,
            "check_modes": {"POST": 2},
            "harness_sha256": "input",
            "unit_sha256": "generated",
            "binary_sha256": None,
        }
        columns = replay._columns(row)
        self.assertEqual(columns["compile_log_sha256"], "proof")
        self.assertEqual(columns["execute_log_sha256"], "")
        self.assertEqual(json.loads(columns["check_modes"]), {"POST": 2})
        row["diagnostic"] = "error: /Users/alice/workspace/driver.h missing"
        with self.assertRaises(ValueError):
            replay._columns(row)

    def test_version_pin_checked_before_running(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, {"OPAM_SWITCH_PREFIX": tmp}),
        ):
            file = Path(tmp) / "receipt.json"
            for rev, diff in (("old", ""), (replay.CN_COMMIT, "local edits")):
                file.write_text(
                    json.dumps(
                        {"sources": {"cn": {"commit": rev, "tracked_changes": diff}}}
                    )
                )
                with self.assertRaisesRegex(ValueError, "Unexpected cn"):
                    replay.toolchain(file)


class CompatibilityTests(unittest.TestCase):
    def test_harness_preserves_selected_call_and_original_contract(self):
        src = "int probe(int a) /*@ ensures return == a; @*/ {return a;}"
        src += "\nint main() { return probe(12); }"
        unit = replay.harness(src, "int x = probe(-9);")
        self.assertIn("/*@ ensures return == a; @*/", unit)
        self.assertIn("int x = probe(-9);", unit)
        self.assertNotIn("probe(12)", unit)

    def test_32_bit_operations_wrap_without_touching_c(self):
        src = """unsigned int step(unsigned int *cell)
        /*@ requires take old = Owned(cell);
            ensures take next = Owned(cell); next == old + 1u32;
                    return == (2u32 * old) + 1u32; @*/
        { unsigned int val = *cell; *cell += 1; return val + val + 1; }"""
        edited, log = replay.compatibility(src)
        self.assertTrue(log["annotations_changed"])
        self.assertIn("mod((old + 1), 4294967296)", edited)
        self.assertIn("mod((mod((2 * old), 4294967296) + 1), 4294967296)", edited)
        self.assertEqual(src.split("@*/")[-1], edited.split("@*/")[-1])

    def test_signed_bounds_and_widening(self):
        src = """int step(int x)
        /*@ requires -100i32 <= x; @*/ /*@ requires x < 100i32; @*/
        /*@ ensures (i64)return == (i64)x + 1i64; @*/
        { return x + 1; }"""
        edited, _ = replay.compatibility(src)
        self.assertIn("requires -100 <= x;", edited)
        self.assertEqual(edited.count("requires"), 1)
        self.assertIn("ensures return == x + 1;", edited)

    def test_dependency_order_and_recursion_use_identifiers(self):
        src = """
        /*@ predicate (i32) Out(pointer p) { take a = Inner(p); return a; } @*/
        /*@ predicate (i32) Inner(pointer q) { take z = Inner(q); return z; } @*/
        """
        edited, _ = replay.compatibility(src)
        self.assertIn("predicate [rec] (integer) Inner", edited)
        self.assertLess(edited.index("Inner"), edited.index("Out"))
        self.assertEqual(edited.count("[rec]"), 1)


@unittest.skipUnless(os.getenv("CN_LAB"), "requires the pinned opam environment")
class ExecutableTests(unittest.TestCase):
    def test_real_positive_and_negative_control(self):
        tools = replay.toolchain(Path(os.environ["CN_LAB"]) / "receipt.json")
        with tempfile.TemporaryDirectory() as tmp:
            for op, status in (("==", "PASS"), ("!=", "FAIL")):
                source = (
                    f"int probe(int x) /*@ ensures return {op} x; @*/ {{ return x; }}"
                )
                result = replay.run_one(
                    Path(tmp) / status,
                    replay.harness(source, "probe(9);"),
                    "probe",
                    tools,
                )
                self.assertTrue(result["instrumented"])
                self.assertEqual(result["status"], status)
                if status == "FAIL":
                    self.assertEqual(result["reason"], "check_post")
                    self.assertEqual(result["failed_at"]["function"], "probe")
