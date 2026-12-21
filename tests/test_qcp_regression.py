"""Frozen QCP regression, independent of the CN comparison."""

import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from tools import qcp_regression


class ExtraRegressionTests(unittest.TestCase):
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
