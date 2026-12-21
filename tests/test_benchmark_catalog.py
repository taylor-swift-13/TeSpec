"""Cross-check the comparison roster, actual drivers and extra regression suite."""

import hashlib
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import catalog, export_pair, qcp_regression
from tools.benchmark.organize_tespec_routes import inputs


class PairedCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = catalog.check_catalog()
        cls.index, cls.pairs, cls.cases = cls.catalog

    def test_pair_scope_and_execution_identity(self):
        main = self.index["primary"]
        self.assertEqual(main["suite"], "cn-qcp")
        self.assertEqual(len(self.pairs), 289)
        self.assertEqual(len(self.cases), 1561)
        self.assertEqual(
            main["scopes"]["source_reviewed"], {"pairs": 259, "cases": 1505}
        )
        by_id = {p["pair_id"]: p for p in self.pairs}
        by_group = {p["group"]: None for p in self.pairs}
        self.assertEqual(len(by_group), 45)
        tasks = {g: inputs(g) for g in by_group}
        keys = set()
        for c in self.cases:
            pair = by_id[c["pair_id"]]
            self.assertEqual(c["group"], pair["group"])
            self.assertEqual(c["scope"], pair["scope"])
            jobs, relations, _ = tasks[c["group"]]
            for mode in ("inline", "modular"):
                key = pair["qcp_variant"], c["case_id"], mode
                (fn, source, _, expected), _, fault = jobs[key]
                self.assertEqual(fn, c["qcp_function"])
                self.assertEqual(expected, c["expected_tespec_" + mode])
                self.assertIn(pair["cn_variant"], relations[key])
                self.assertEqual(fault or "", c["expected_fault"])
                self.assertEqual(source["path"], c["qcp_fixture"] or pair["qcp_source"])
                keys.add((c["qcp_input_id"], mode))
        self.assertEqual(len(keys), 2 * main["distinct_qcp_inputs"])
        self.assertEqual(len(keys), sum(len(v[0]) for v in tasks.values()))
        self.assertEqual(sum(bool(x["qcp_fixture"]) for x in self.cases), 66)

    def test_export_links_one_plan_case_to_both_inputs(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(export_pair, "check_catalog", return_value=self.catalog),
        ):
            for fixture in [True, False]:
                row = next(c for c in self.cases if bool(c["qcp_fixture"]) == fixture)
                out = Path(d) / str(fixture)
                args = row["pair_id"], row["case_id"], out
                export_pair.export(*args, strategy="modular")
                meta = catalog.read(out / "pair.json")
                job = catalog.read(out / "job.json")
                self.assertEqual(meta["input"], row)
                self.assertEqual(
                    meta["plan_case"]["value"], json.loads(row["value_json"])
                )
                self.assertEqual(job["qcp"]["execution"], "modular")
                self.assertEqual(job["function"], row["qcp_function"])
                self.assertEqual(
                    Path(job["source"]),
                    catalog.ROOT / (row["qcp_fixture"] or meta["pair"]["qcp_source"]),
                )
                self.assertEqual(
                    job["binds"][0]["args"], meta["plan_case"]["binds"]["args"]
                )
                self.assertIn(
                    meta["plan_case"]["cn_body"], (out / "fulminate.cn.c").read_text()
                )
                with self.assertRaises(FileExistsError):
                    export_pair.export(*args)
            with self.assertRaises(ValueError):
                export_pair.export("qcp-401", "0", Path(d) / "unpaired")

    def test_call_annotations_cannot_substitute_for_a_contract(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "demo.c"
            text = "/*@ Require emp Ensure emp */"
            path.write_text(
                f"int f(void) {text} {{return 0;}}\nint g(void){{return f() /*@ where(default) */;}}"
            )
            h = hashlib.sha256(text.encode()).hexdigest()
            catalog.verify_contract(path, "f", h)
            path.write_text(
                "int f(void) {return 0;}\nint g(void){return f() " + text + ";}"
            )
            with self.assertRaisesRegex(ValueError, "Contract review mismatch"):
                catalog.verify_contract(path, "f", h)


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


class ArchiveTests(unittest.TestCase):
    def test_incomplete_legacy_snapshot_reports_all_gaps_without_rewriting(self):
        from tools.benchmark.audit_archive import archive_issues

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            programs = root / "benchmark/programs"
            results = root / "benchmark/results"
            programs.mkdir(parents=True)
            results.mkdir()
            (programs / "index.json").write_text(
                json.dumps(
                    {"groups": [{"program_group": "one"}, {"program_group": "two"}]}
                )
            )
            artifact = results / "record"
            artifact.write_text("changed")
            name = artifact.relative_to(root).as_posix()
            (results / "relocation-map.json").write_text(
                json.dumps(
                    {
                        "files": [
                            {"old": "gone"},
                            {"old": "original", "new": name, "sha256": "old"},
                        ]
                    }
                )
            )
            (results / "evidence.json").write_text(
                json.dumps(
                    {
                        "families": [{"family": "one"}],
                        "artifacts": [{"path": name, "sha256": "old"}],
                    }
                )
            )
            issues = archive_issues(root)
            self.assertEqual(issues["groups_absent_from_legacy_registry"], ["two"])
            self.assertEqual(issues["missing_destination"], ["gone"])
            self.assertEqual(issues["changed_or_missing_evidence"], [name])
            self.assertEqual(issues["changed_or_missing_relocations"], [name])
            self.assertEqual(artifact.read_text(), "changed")
