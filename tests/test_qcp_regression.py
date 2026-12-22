"""Frozen QCP regression, independent of the CN comparison."""

import csv
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from tools import qcp_regression


class ExtraRegressionTests(unittest.TestCase):
    def test_published_pairs_match_frozen_sources_and_replay_evidence(self):
        manifest, roster = qcp_regression.load_suite()
        folder = qcp_regression.SUITE
        summary = json.loads((folder / "paired.json").read_bytes())
        path = folder / "paired.csv"
        self.assertEqual(summary["paired_csv_sha256"], qcp_regression.sha(path))
        self.assertEqual(
            summary["runtime_source_sha256"],
            manifest["baseline"]["runtime_source_sha256"],
        )
        with path.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(Counter(r["entry"] for r in rows), summary["entry"])
        for mode in ("inline", "modular"):
            run = summary[mode]
            self.assertEqual(run["selected"], len(rows))
            self.assertEqual(run["binary_sha256"], summary["build"]["binary_sha256"])
            self.assertEqual(
                run["manifest_sha256"], qcp_regression.sha(folder / "manifest.json")
            )
            self.assertEqual(run["statuses"], Counter(r[mode] for r in rows))
            self.assertEqual(
                run["entry"], sum(bool(r[mode + "_entry_sha256"]) for r in rows)
            )
        self.assertEqual(
            summary["inline"]["complete"], sum(int(r["inline_complete"]) for r in rows)
        )
        replays = {str(r["id"]): r for r in summary["baseline_replays"]}
        for old, pair in zip(roster, rows, strict=True):
            for key in ("id", "source", "function", "spec"):
                self.assertEqual(old[key], pair[key])
            self.assertEqual(old["status"], pair["baseline"])
            self.assertEqual(old["complete"], pair["baseline_complete"])
            self.assertEqual(pair["inline_entry_sha256"], pair["modular_entry_sha256"])
            self.assertEqual(
                pair["entry"], "same" if pair["inline_entry_sha256"] else "neither"
            )
            if (
                old["trace_sha256"]
                and old["trace_sha256"] != pair["inline_trace_sha256"]
            ):
                replay = replays.pop(old["id"])
                self.assertEqual(replay["trace_sha256"], old["trace_sha256"])
                self.assertEqual(replay["status"], old["status"])
        self.assertFalse(replays)

    def test_frozen_baseline_distinct_from_comparison(self):
        manifest, rows = qcp_regression.load_suite()
        self.assertEqual(
            Counter(x["status"] for x in rows), {"PASS": 310, "FAIL": 2, "UNKNOWN": 89}
        )
        self.assertEqual(sum(int(x["complete"]) for x in rows), 324)
        self.assertEqual(len(manifest["include_dirs"]), 122)
        included = [x for x in rows if x["source"].startswith("qcp/")]
        self.assertEqual(len(included), 174)
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            tasks = qcp_regression.prepare(manifest, included, folder, folder, folder)
            self.assertTrue(all(j["auto_bind"] and "binds" not in j for _, j in tasks))
            with self.assertRaisesRegex(ValueError, "Missing or changed"):
                qcp_regression.prepare(manifest, rows, folder, folder, folder)
            (folder / "manifest.json").write_text(json.dumps(manifest))
            (folder / "cases.csv").write_text("id,source\n")
            with self.assertRaisesRegex(ValueError, "modified roster"):
                qcp_regression.load_suite(folder)

    def test_modular_compares_entry_without_claiming_an_inline_baseline(self):
        cells = [{"address": 4, "value": 3}, {"address": 8, "value": 1}]
        result = {
            "status": "PASS",
            "precondition_result": "SAT",
            "instance": {
                "entry_only": True,
                "entry_confirmed": True,
                "entry_branch": 1,
                "initial_memory": cells,
                "complete": False,
            },
        }
        row = {"id": "8", "status": "FAIL", "trace_sha256": "a" * 64}
        observed = qcp_regression.compare(row, result, "modular")
        self.assertIsNone(observed["baseline"])
        self.assertFalse(observed["regression"])
        cells.reverse()
        self.assertEqual(observed["entry_sha256"], qcp_regression.entry_digest(result))
        cells[0]["value"] += 1
        self.assertNotEqual(
            observed["entry_sha256"], qcp_regression.entry_digest(result)
        )
        result["instance"]["entry_branch"] = 0
        self.assertTrue(qcp_regression.compare(row, result, "modular")["regression"])

    def test_pairing_checks_build_roster_and_both_entry_hashes(self):
        _, roster = qcp_regression.load_suite()
        targets = roster[:1]
        with tempfile.TemporaryDirectory() as temp:
            paths = [Path(temp) / label for label in ("inline", "modular")]
            for index, folder in enumerate(paths):
                folder.mkdir()
                summary = {
                    "execution": folder.name,
                    "binary_sha256": "a" * 64,
                    "selected": 1,
                    "manifest_sha256": qcp_regression.sha(
                        qcp_regression.SUITE / "manifest.json"
                    ),
                }
                case = {
                    "id": int(targets[0]["id"]),
                    "entry_sha256": str(index) * 64,
                    "status": "UNKNOWN",
                    "complete": False,
                    "reason": "unresolved",
                    "trace_sha256": "",
                    "changed_trace": False,
                    "modeled": False,
                }
                qcp_regression.write(folder / "summary.json", summary)
                qcp_regression.write(folder / "comparison.json", [case])
            (result,) = qcp_regression.pair_runs(*paths, targets)
            self.assertEqual(result["entry"], "different")
            qcp_regression.write(
                paths[1] / "summary.json", dict(summary, binary_sha256="b" * 64)
            )
            with self.assertRaisesRegex(ValueError, "Mismatched"):
                list(qcp_regression.pair_runs(*paths, targets))

    def test_trace_order_is_irrelevant_but_memory_and_failures_are_preserved(self):
        cells = [{"address": 4, "value": 0}, {"address": 8, "value": 1}]
        result = {
            "status": "FAIL",
            "instance": {"complete": True, "return_value": 0, "final_memory": cells},
        }
        row = {
            "id": "42",
            "status": "FAIL",
            "trace_sha256": qcp_regression.trace_digest(result),
        }
        cells.reverse()
        self.assertFalse(qcp_regression.compare(row, result)["regression"])
        self.assertTrue(
            qcp_regression.compare(row, dict(result, status="PASS"))["regression"]
        )
        cells[0]["value"] = 7
        self.assertTrue(qcp_regression.compare(row, result)["changed_trace"])
        self.assertTrue(
            qcp_regression.compare(row, {"status": "UNKNOWN"})["regression"]
        )
