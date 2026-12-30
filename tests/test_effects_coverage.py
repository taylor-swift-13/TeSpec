"""The full comparison keeps all attempts and preserves observed verdicts."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.benchmark import effects_coverage as coverage


class CoverageTests(unittest.TestCase):
    def test_duplicate_pair_rows_and_capture_errors(self):
        a = {"qcp_input_id": "a", "main_sha256": "a", "entry_sha256": "entry"}
        b = {"qcp_input_id": "b", "main_sha256": "b", "entry_sha256": ""}
        rows = [dict(a), dict(a), b]
        points = [
            {
                "id": "entry_a",
                "main_sha256": "a",
                "entry_sha256": "entry",
                "capture": "ok",
            },
            {
                "id": "entry_b",
                "main_sha256": "b",
                "capture": "error",
                "reason": "capture",
            },
        ]
        manifest = {"trials": [{"inputs": points}]}
        totals = coverage.attach_captures(rows, manifest)
        self.assertEqual(totals, {"ok": 1, "error": 1})
        self.assertEqual([r["capture"] for r in rows], ["ok", "ok", "error"])
        with self.assertRaises(ValueError):
            coverage.attach_captures(rows[:2], manifest)
        with self.assertRaises(ValueError):
            coverage.attach_captures([dict(a, main_sha256="changed"), b], manifest)

    def test_agreement_uses_strict_verdicts(self):
        rows = [
            {"cn": "instrument_failed", "latest_paired": "PASS"},
            {"cn": "PASS", "latest_paired": "FAIL"},
            {"cn": "FAIL", "latest_paired": "CRASH"},
            {"cn": "FAIL", "latest_paired": "FAIL"},
            {"cn": "PASS", "latest_paired": "UNKNOWN"},
        ]
        summary = coverage.profile(rows, "cn")
        self.assertEqual(summary["verdicts"], 4)
        self.assertEqual(summary["both_decided"], 2)
        self.assertEqual(summary["disagreements"], 1)
        self.assertEqual(summary["cross"]["instrument_failed/PASS"], 1)

    def test_graph_diagnostic_cannot_turn_a_mismatch_into_a_pass(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "main.c").write_text(
                'TESPEC_CELL(4096 + 0, p, 1, "void*");\n'
                'TESPEC_CELL(8192 + 0, a, 1, "int");\n'
            )
            entry = {
                "args": {"p": 4096},
                "memory": [
                    {"address": 4096, "type": "void*", "value": 8192},
                    {"address": 8192, "type": "int", "value": 5},
                ],
            }
            (folder / "entry.json").write_text(json.dumps(entry))
            actual = [
                {"address": 4096, "type": "PTR", "value": 10000},
                {"address": 10000, "type": "signed int", "value": 5},
            ]
            record = {
                "status": "ERROR",
                "error": "observed entry differs from the fixed memory binding",
                "architecture_bits": 32,
                "instance": {"initial_memory": actual},
            }
            self.assertTrue(coverage.relocated(folder, record))
            self.assertEqual(record["status"], "ERROR")
            actual[1]["value"] = 6
            self.assertFalse(coverage.relocated(folder, record))
            actual[1]["value"] = 5
            actual[0]["address"] = 3000
            self.assertFalse(coverage.relocated(folder, record))


if __name__ == "__main__":
    unittest.main()
