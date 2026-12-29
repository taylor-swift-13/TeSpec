"""Check the separation of unmodified reports from compile-failure retries."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import formaleval_repair as retry
from tools.benchmark.formaleval_runtime import CONTRADICTION, evidence
from tools.benchmark.fulminate_replay import _hash, _write_json, commands, finalize

INPUT = "#define __CN_INSTRUMENT\nenum CN_GHOST_ENUM { T U };\n"
TOOLS = {
    "cn": "cn",
    "runtime": "runtime",
    "clang": "cc",
    "cn_commit": "sha",
    "receipt_sha256": "hash",
}


def stub(work, name, argv, timeout):
    log = work / (name + ".log")
    log.write_text(name)
    return {
        "stage": name,
        "argv": argv,
        "returncode": int(name == "link"),
        "timed_out": False,
        "log": log.name,
        "log_sha256": _hash(log),
        "seconds": 1,
    }


def original(folder):
    (folder / "out").mkdir(parents=True)
    (folder / "case.c").write_text("int f(void);")
    (folder / retry.UNIT).write_text(INPUT)
    stages = [stub(folder, name, argv, 0) for name, argv in commands(TOOLS)[:2]]
    stages[1]["returncode"] = 1
    r = {
        "function": "f",
        "status": "UNKNOWN",
        "reason": "compile_failed",
        "stage": "compile",
        "cn_commit": "sha",
        "receipt_sha256": "hash",
        "harness_sha256": _hash(folder / "case.c"),
        "stages": stages,
        "unit_sha256": _hash(folder / retry.UNIT),
        "instrumented": False,
        "direct_call": False,
        "check_modes": {},
    }
    _write_json(folder / "report.json", r)
    return r


class RetryTests(unittest.TestCase):
    def test_reuse_unit_and_preserve_link_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base, out = root / "base", root / "retry"
            for kind in ("original", "negative"):
                original(base / "example" / "point" / kind)
            with patch.object(retry, "_stage", side_effect=stub) as invoke:
                rows = retry.batch(base, out, TOOLS, 1)
                self.assertEqual(invoke.call_count, 4)
            self.assertTrue(all(r["reason"] == "link_failed" for r in rows.values()))
            self.assertEqual(rows, retry.batch(base, out, TOOLS, 1, verify=True))
            p = next(iter(rows))
            self.assertEqual((base / p / retry.UNIT).read_text(), INPUT)
            (out / p / "edits.json").write_text("[]")
            with self.assertRaises(ValueError):
                retry.batch(base, out, TOOLS, 1, verify=True)

    def test_changed_command_rejected_before_replay(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            report = original(folder)
            report["stages"][1]["argv"].append("-DOTHER")
            (folder / "report.json").write_text(json.dumps(report))
            with self.assertRaises(ValueError):
                retry.checked(folder, TOOLS)

    def test_checked_failure_site(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            raw = original(folder)
            (folder / retry.UNIT).write_text(
                "int f(void) {\ncn_postcondition_leak_check();\n"
                + CONTRADICTION
                + "\n}\n"
            )
            entry = stub(folder, "execute", ["./out/case.exec.out"], 0)
            entry["returncode"] = 2
            raw.update(
                instrumented=True,
                direct_call=True,
                stages=[entry],
                binary_sha256="binary",
            )
            log = folder / "execute.log"
            for line, at_false in ((2, False), (3, True)):
                log.write_text(
                    f"****** Failed at ******\nfunction f, file out/case.exec.c, line {line}\n"
                )
                report = finalize(folder, raw.copy())
                row = evidence(folder, report, "int f(void);", "f", True)
                self.assertTrue(row["target"])
                self.assertEqual(row["false"], at_false)
                self.assertEqual(row["leak_check"], not at_false)
                report["failed_at"]["line"] += 1
                with self.assertRaises(ValueError):
                    evidence(folder, report, "int f(void);", "f", True)

    def test_retry_does_not_offer_linker_helpers(self):
        with self.assertRaises(ValueError):
            retry.retry(
                None,
                None,
                {"support": "support.a"},
                {"reason": "compile_failed", "stage": "compile"},
            )

    def test_non_compile_failure_rejected(self):
        with self.assertRaises(ValueError):
            retry.retry(None, None, TOOLS, {"reason": "link_failed"})

    def test_bad_edit_script_cannot_change_generated_unit(self):
        with (
            patch.object(retry, "repair", return_value=("different", [])),
            self.assertRaises(ValueError),
        ):
            retry.transform(INPUT, "target")


if __name__ == "__main__":
    unittest.main()
