"""Cross-check the comparison roster, actual drivers and recorded results."""

import hashlib
import json
import re
import tempfile
import unittest
from functools import cache
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import catalog, catalog_results, export_pair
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

    def test_all_pages_show_real_sources_and_do_not_depend_on_regression(self):
        self.assertNotIn("regression", self.index)
        self.assertFalse((catalog.BENCH / "regression").exists())
        pages = {catalog.BENCH / "README.md"}
        origins = set()
        for pair in self.pairs:
            for lang in ("cn", "qcp"):
                source = catalog.path_at_root(pair[lang + "_origin"])
                self.assertEqual(catalog.sha256(source), pair[lang + "_origin_sha256"])
            if pair["cn_origin_kind"] == "original_cn":
                origins.add(pair["cn_origin"])
            page = catalog.BENCH / "programs" / pair["group"] / "README.md"
            self.assertIn(pair["pair_id"], page.read_text())
            pages.add(page)
        self.assertEqual(len(origins), 76)
        self.assertEqual(len(pages), 46)
        for page in pages:
            for link in set(re.findall(r"\]\(([^)]+)\)", page.read_text())):
                if not link.startswith("https://"):
                    self.assertTrue((page.parent / link).exists(), (page, link))

    def test_results_resolve_to_individual_receipts_including_shared_inputs(self):
        @cache
        def load(name):
            return catalog.read(catalog.path_at_root(name))

        def resolve(ref):
            name, pointer = ref.split("#")
            obj = load(name)
            for part in pointer.lstrip("/").split("/"):
                obj = obj[int(part)] if isinstance(obj, list) else obj[part]
            return obj

        by_id = {p["pair_id"]: p for p in self.pairs}
        reused, executions = set(), set()
        for case in self.cases:
            pair = by_id[case["pair_id"]]
            ref = case["fulminate_evidence"]
            record = resolve(ref)
            self.assertEqual(catalog_results.cn_key(record)[0], pair["cn_variant"])
            if case["fulminate_relinked"]:
                reused.add(ref)
                self.assertEqual(record["initial"], json.loads(case["value_json"]))
            else:
                self.assertEqual(catalog_results.cn_key(record)[1], case["case_id"])
            self.assertTrue(case["actual_fulminate"])
            for strategy in ("inline", "modular"):
                ref = case["tespec_" + strategy + "_evidence"]
                executions.add(ref)
                observed = resolve(ref)
                self.assertEqual(
                    catalog_results.qcp_key(observed),
                    (pair["qcp_variant"], case["case_id"], strategy),
                )
                self.assertEqual(
                    case["actual_tespec_" + strategy], observed["effective_status"]
                )
        self.assertEqual(len(executions), 3056)
        self.assertEqual(len(reused), 6)
        self.assertEqual(sum(x["fulminate_relinked"] for x in self.cases), 36)
        actual = self.index["primary"]["auto"]
        self.assertEqual(actual["executions"], len(executions))
        flags = {}
        for row in self.cases:
            for mode in ("inline", "modular"):
                key = row["qcp_input_id"], mode
                hit = row["actual_tespec_" + mode] == row["expected_tespec_" + mode]
                if row["actual_tespec_" + mode] == "CRASH":
                    hit = hit and row["fault_" + mode] == row["expected_fault"]
                self.assertEqual(row["match_" + mode], hit)
                self.assertEqual(flags.setdefault(key, hit), hit)
        self.assertEqual(sum(flags.values()), actual["matches"])
        self.assertEqual(actual["archive"]["matches"], 2968)
        self.assertEqual(actual["archive"]["mismatches"], {"ERROR": 60, "UNKNOWN": 27, "PASS": 1})

    def test_ambiguous_or_mismatched_receipts_are_rejected(self):
        item = {"variant": "cn", "case": "id", "initial": 0, "actual": "PASS"}
        with self.assertRaisesRegex(ValueError, "Evidence mismatch"):
            catalog_results.records("f", "/runs", [item, item], catalog_results.cn_key)
        cn = catalog_results.records("f", "/runs", [item], catalog_results.cn_key)
        pair = {"cn_variant": "cn", "qcp_variant": "qcp"}
        with self.assertRaisesRegex(ValueError, "Evidence mismatch"):
            catalog_results.bind_results(pair, {"id": "id", "value": 1}, {}, {}, cn, {})
        with self.assertRaisesRegex(ValueError, "Evidence mismatch"):
            catalog_results.receipt(
                {"path": "benchmark/protocol.json", "sha256": "wrong"}
            )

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
