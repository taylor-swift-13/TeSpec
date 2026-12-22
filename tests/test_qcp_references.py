"""Published QCP runs and native C checks use disjoint evidence."""

import csv
import json
import unittest
from collections import Counter, defaultdict

from spectest.concrete_memory import Memory
from spectest.core import _job_bind_cases
from tools import qcp_reference
from tools import qcp_regression as suite


class ActiveSuiteTests(unittest.TestCase):
    def test_every_active_target_has_exactly_one_reference(self):
        _, rows, refs = suite.active_suite()
        _, frozen = suite.load_suite()
        self.assertEqual(len(rows), 398)
        self.assertEqual({r["id"] for r in frozen} - refs.keys(), {"359", "360", "361"})
        files = set()
        for row in rows:
            ref = refs[row["id"]]
            with self.subTest(key=row["id"]):
                if "bind" in ref:
                    self.assertLessEqual(ref.keys(), {"bind", "loop_unroll_limit"})
                    (case,) = _job_bind_cases(
                        {"spec": row["spec"] or None, "binds": [ref["bind"]]}
                    )
                    self.assertEqual(case.spec, row["spec"] or None)
                    self.assertNotIn('"symbolic"', json.dumps(ref["bind"]))
                    if case.memory is not None:
                        Memory.from_binding(32, case.memory)
                else:
                    self.assertEqual(set(ref), {"c"})
                    file = qcp_reference.fixture(ref["c"])
                    files.add(file)
                    self.assertIn("TARGET(", file.read_text())
                    self.assertIn("assert(", file.read_text())
        self.assertEqual(files, set((suite.ACTIVE / "c").glob("*.c")))

    def test_outcomes_hashes_and_paired_entries(self):
        _, targets, refs = suite.active_suite()
        folder = suite.ACTIVE
        summary = json.loads((folder / "results.json").read_bytes())
        self.assertEqual(summary["results_sha256"], suite.sha(folder / "results.csv"))
        self.assertEqual(
            summary["references_sha256"], suite.sha(folder / "references.json")
        )
        self.assertEqual(
            summary["manifest_sha256"], suite.sha(suite.SUITE / "manifest.json")
        )
        self.assertEqual(
            summary["previous_review_sha256"],
            suite.sha(suite.SUITE / "boundary-review.csv"),
        )
        self.assertEqual(
            summary["c_sha256"],
            {p.name: suite.sha(p) for p in (folder / "c").glob("*.c")},
        )
        with (folder / "results.csv").open(newline="") as f:
            rows = list(csv.DictReader(f))
        with (suite.SUITE / "boundary-review.csv").open(newline="") as f:
            previous = {row["id"]: row for row in csv.DictReader(f)}
        groups = defaultdict(Counter)
        for row, target in zip(rows, targets, strict=True):
            for key in ("id", "source", "function", "spec"):
                self.assertEqual(row[key], target[key])
            for mode in ("inline", "modular"):
                self.assertEqual(row["previous_" + mode], previous[row["id"]][mode])
                if previous[row["id"]][mode + "_entry_sha256"]:
                    self.assertEqual(
                        row[mode + "_entry_sha256"],
                        previous[row["id"]][mode + "_entry_sha256"],
                    )
            if row["definition_group"]:
                self.assertEqual(row["definition_group"], previous[row["id"]]["detail"])
                groups[row["definition_group"]][row["modular"]] += 1
            if "bind" in refs[row["id"]]:
                self.assertEqual(row["reference_check"], "EXECUTED")
                self.assertEqual(len(row["reference_trace_sha256"]), 64)
                self.assertEqual(len(row["reference_entry_sha256"]), 64)
                self.assertIn(row["reference_qcp_status"], ("PASS", "FAIL", "UNKNOWN"))
                if row["inline_complete"] == "1":
                    self.assertEqual(
                        row["reference_trace_sha256"], row["inline_trace_sha256"]
                    )
                    self.assertEqual(row["reference_qcp_status"], row["inline"])
            else:
                self.assertEqual(row["reference_check"], "CHECKED")
                self.assertFalse(
                    row["reference_qcp_status"] or row["reference_trace_sha256"]
                )
        self.assertEqual(groups, summary["definition_group"])
        self.assertEqual(sum(sum(v.values()) for v in groups.values()), 40)
        for mode in ("inline", "modular"):
            for phase, field in (
                ("previous", "previous_" + mode),
                ("primary", mode + "_primary"),
                ("after_retry", mode),
            ):
                self.assertEqual(
                    summary[mode][phase]["statuses"],
                    Counter(row[field] for row in rows),
                )
            self.assertEqual(
                summary[mode]["retry_ids"],
                sorted(int(r["id"]) for r in rows if r[mode + "_retry"] == "1"),
            )
        self.assertEqual(
            summary["reference"]["after_retry"],
            Counter(r["reference_check"] for r in rows),
        )
        self.assertEqual(
            summary["reference"]["qcp_statuses"],
            Counter(
                r["reference_qcp_status"] for r in rows if r["reference_qcp_status"]
            ),
        )

    def test_reference_check_detects_changes_and_rejects_traversal(self):
        _, rows, refs = suite.active_suite()
        key = next(r["id"] for r in rows if "bind" in refs[r["id"]])
        self.assertEqual(
            qcp_reference.differences(
                [{"id": int(key), "check": "EXECUTED", "trace_sha256": "unrelated"}]
            ),
            [int(key)],
        )
        with self.assertRaises(ValueError):
            qcp_reference.fixture("../other.c")


if __name__ == "__main__":
    unittest.main()
