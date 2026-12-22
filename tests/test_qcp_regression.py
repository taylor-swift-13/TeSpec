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
        for name in ("paired", "current", "boundary"):
            with self.subTest(snapshot=name):
                self.check_pairs(name)

    def check_pairs(self, name):
        manifest, roster = qcp_regression.load_suite()
        folder = qcp_regression.SUITE
        summary = json.loads((folder / f"{name}.json").read_bytes())
        path = folder / f"{name}.csv"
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
        retries = {
            mode: {
                str(r["id"]): r
                for r in summary.get(mode + "_single_worker_replays", [])
            }
            for mode in ("inline", "modular")
        }
        diagnostics = {
            str(x["id"]): x for x in summary.get("native_timeout_diagnostics", ())
        }
        outcomes = {"inline": Counter(), "modular": Counter()}
        for old, pair in zip(roster, rows, strict=True):
            for key in ("id", "source", "function", "spec"):
                self.assertEqual(old[key], pair[key])
            self.assertEqual(old["status"], pair["baseline"])
            self.assertEqual(old["complete"], pair["baseline_complete"])
            left, right = pair["inline_entry_sha256"], pair["modular_entry_sha256"]
            self.assertEqual(
                pair["entry"],
                {
                    (True, True): "same",
                    (False, False): "neither",
                    (True, False): "inline_only",
                    (False, True): "modular_only",
                }[bool(left), bool(right)],
            )
            entries = []
            for mode in ("inline", "modular"):
                retry = retries[mode].pop(old["id"], None)
                if retry:
                    self.assertEqual(pair[mode], "UNKNOWN")
                    self.assertEqual(pair[mode + "_entry_sha256"], "")
                    if not retry["entry_sha256"]:
                        self.assertEqual((name, mode), ("boundary", "modular"))
                        self.assertEqual(
                            (retry["status"], retry["reason"]),
                            ("UNKNOWN", "qcp_timeout"),
                        )
                        self.assertIn(old["id"], diagnostics)
                entries.append(
                    retry["entry_sha256"] if retry else pair[mode + "_entry_sha256"]
                )
                outcomes[mode][retry["status"] if retry else pair[mode]] += 1
            if old["id"] in diagnostics:
                check = diagnostics.pop(old["id"])
                self.assertIs(check["diagnostic_only"], True)
                self.assertEqual(check["stage"], "native")
                self.assertEqual(check["status"], "UNKNOWN")
                self.assertTrue(check["entry_sha256"])
                self.assertEqual(entries, [check["entry_sha256"], ""])
            else:
                self.assertEqual(*entries)
            if (
                old["trace_sha256"]
                and old["trace_sha256"] != pair["inline_trace_sha256"]
            ):
                replay = replays.pop(old["id"])
                self.assertEqual(replay["trace_sha256"], old["trace_sha256"])
                self.assertEqual(replay["status"], old["status"])
        self.assertFalse(diagnostics)
        self.assertFalse(replays)
        for mode, unmatched in retries.items():
            self.assertFalse(unmatched)
            if name in ("current", "boundary"):
                self.assertEqual(
                    outcomes[mode], summary[mode + "_after_single_worker_retry"]
                )

    def test_modular_review_matches_both_snapshots_and_old_strict_runs(self):
        folder = qcp_regression.SUITE
        data = json.loads((folder / "current.json").read_bytes())
        for key, file in (
            ("review_sha256", "modular-review.csv"),
            ("previous_snapshot_sha256", "paired.json"),
        ):
            self.assertEqual(data[key], qcp_regression.sha(folder / file))
        for mode in ("inline", "modular"):
            for flag in ("call_vc", "assertion_vc"):
                self.assertIs(data[mode][flag], mode == "modular")

        def table(name):
            with (folder / name).open(encoding="utf-8", newline="") as stream:
                return list(csv.DictReader(stream))

        review = table("modular-review.csv")
        replays = {str(r["id"]): r for r in data["old_both_vcs_replays"]}
        same = Counter()
        for old, new, row in zip(
            table("paired.csv"), table("current.csv"), review, strict=True
        ):
            for key in ("id", "source", "function", "spec", "inline", "modular"):
                self.assertEqual(row[key], new[key])
            for mode in ("inline", "modular"):
                self.assertEqual(row["previous_" + mode], old[mode])
            self.assertEqual(row["previous_reason"], old["modular_reason"])
            self.assertEqual(row["reason"], new["modular_reason"])
            if (
                row["old_both_entry_sha256"]
                and row["old_both_entry_sha256"] == new["modular_entry_sha256"]
            ):
                same[row["old_both_vcs"] + "->" + row["modular"]] += 1
            if row["old_both_vcs"] == "PASS" and row["modular"] != "PASS":
                replay = replays.pop(row["id"])
                self.assertNotEqual(
                    row["old_both_entry_sha256"], new["modular_entry_sha256"]
                )
                self.assertEqual(replay["entry_sha256"], row["old_both_entry_sha256"])
                self.assertEqual(replay["status"], "PASS")
        self.assertFalse(replays)
        self.assertEqual(data["same_entry_both_vcs"], same)
        self.assertEqual(
            data["extra_inline_both"],
            Counter(r["extra_inline_both"] for r in review if r["extra_inline_both"]),
        )
        self.assertEqual(
            data["previous_modular_both_vcs"]["statuses"],
            Counter(r["old_both_vcs"] for r in review),
        )
        self.assertEqual(
            data["boundary_check"],
            Counter(r["callee_audit"] for r in review if r["callee_audit"]),
        )
        unknown = [r for r in review if r["previous_modular"] == "UNKNOWN"]
        self.assertEqual(len(unknown), 209)
        self.assertEqual(
            data["old_modular_unknown"], Counter(r["modular"] for r in unknown)
        )
        passed = [r for r in unknown if r["previous_inline"] == "PASS"]
        self.assertEqual(len(passed), 149)
        self.assertEqual(
            data["old_inline_pass_modular_unknown"],
            Counter(r["modular"] for r in passed),
        )

    def test_boundary_review_tracks_original_cohorts_and_checked_entries(self):
        folder = qcp_regression.SUITE

        def table(name):
            with (folder / f"{name}.csv").open(encoding="utf-8", newline="") as src:
                return list(csv.DictReader(src))

        data = json.loads((folder / "boundary.json").read_bytes())
        self.assertEqual(
            data["review_sha256"], qcp_regression.sha(folder / "boundary-review.csv")
        )
        self.assertEqual(
            data["previous_snapshot_sha256"],
            qcp_regression.sha(folder / "current.json"),
        )
        review = table("boundary-review")
        groups = {
            "residual_vc_requires_proof": "residual_vc",
            "modular_boundary_frame_unknown": "boundary_frame",
        }
        for snapshot, prefix in (("current", "previous_"), ("boundary", "")):
            summary = json.loads((folder / f"{snapshot}.json").read_bytes())
            for mode in ("inline", "modular"):
                run = summary[mode]
                self.assertIs(run["call_vc"], mode == "modular")
                self.assertIs(run["assertion_vc"], mode == "modular")
                retries = {
                    str(x["id"]): x for x in summary[mode + "_single_worker_replays"]
                }
                for pair, row in zip(table(snapshot), review, strict=True):
                    for key in ("id", "source", "function", "spec"):
                        self.assertEqual(row[key], pair[key])
                    retry = retries.get(pair["id"])
                    self.assertEqual(
                        row[prefix + mode], retry["status"] if retry else pair[mode]
                    )
                    self.assertEqual(
                        row[
                            "previous_entry_sha256"
                            if prefix
                            else mode + "_entry_sha256"
                        ],
                        retry["entry_sha256"]
                        if retry
                        else pair[mode + "_entry_sha256"],
                    )
                    if mode == "modular":
                        self.assertEqual(
                            row[prefix + "reason"],
                            retry["reason"] if retry else pair["modular_reason"],
                        )
                    if prefix:
                        self.assertEqual(
                            row["target_group"], groups.get(pair["modular_reason"], "")
                        )
                    else:
                        self.assertEqual(int(row[mode + "_retry"]), int(bool(retry)))
                        if row[mode + "_entry_sha256"]:
                            self.assertEqual(
                                row[mode + "_entry_sha256"],
                                row["previous_entry_sha256"],
                            )

        self.assertEqual(
            data["after_retry"]["same_entry"],
            sum(
                bool(r["inline_entry_sha256"])
                and r["inline_entry_sha256"] == r["modular_entry_sha256"]
                for r in review
            ),
        )
        for mode in ("inline", "modular"):
            self.assertEqual(
                data[mode + "_changes"],
                Counter(r["previous_" + mode] + "->" + r[mode] for r in review),
            )
        for group, size in (("residual_vc", 69), ("boundary_frame", 28)):
            members = [r for r in review if r["target_group"] == group]
            self.assertEqual(len(members), size)
            cohort = data["primary_cohorts"][group]
            self.assertEqual(cohort["statuses"], Counter(r["modular"] for r in members))
            self.assertEqual(
                cohort["unresolved"],
                Counter(r["reason"] for r in members if r["modular"] == "UNKNOWN"),
            )
            self.assertEqual(
                cohort["previous_inline_pass"],
                Counter(
                    r["modular"] for r in members if r["previous_inline"] == "PASS"
                ),
            )
            self.assertEqual(
                cohort["new_pass_ids"],
                [int(r["id"]) for r in members if r["modular"] == "PASS"],
            )
        for row in review:
            if row["previous_modular"] == "UNKNOWN" and row["modular"] == "PASS":
                self.assertEqual(row["previous_inline"], "PASS")
                self.assertTrue(row["modular_entry_sha256"])
                self.assertEqual(row["parent_coverage"], "1")
                self.assertFalse(row["open_vcs"])
                self.assertTrue(row["valid_decisions"])
        self.assertEqual(
            data["after_retry"]["comparison"],
            Counter(r["inline"] + "/" + r["modular"] for r in review),
        )
        unknown = [r for r in review if r["modular"] == "UNKNOWN"]
        self.assertEqual(data["modular_unknown"], Counter(r["reason"] for r in unknown))
        self.assertEqual(
            data["inline_pass_modular_unknown"],
            Counter(r["reason"] for r in unknown if r["inline"] == "PASS"),
        )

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
            self.assertTrue(
                all(
                    j["binds"] == [{"id": "auto"}] and "auto_bind" not in j
                    for _, j in tasks
                )
            )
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
            for field, value in (
                ("binary_sha256", "b" * 64),
                ("references_sha256", "c" * 64),
                ("min_timeout_seconds", 30),
            ):
                with self.subTest(field=field):
                    qcp_regression.write(
                        paths[1] / "summary.json", {**summary, field: value}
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
