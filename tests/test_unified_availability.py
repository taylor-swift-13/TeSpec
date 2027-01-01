"""Cross-check both comparison cohorts without a native executor or raw run."""

import importlib.util
import io
import json
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tests.test_next_study import unchanged
from tools.benchmark import next_study
from tools.benchmark.effect_study import read, sha

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "paper/evidence"
SCRIPT = ROOT / "paper/scripts/paired-availability.py"
SPEC = importlib.util.spec_from_file_location("availability", SCRIPT)
study = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(study)


class UnifiedAvailability(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Replay the prior panel's observations through a fresh fixed-run
        # delta. Only this temporary fixture substitutes the binary digest.
        snapshot = read(next_study.SNAPSHOT)
        delta = dict(unchanged(snapshot), baseline_sha256=sha(next_study.SNAPSHOT))
        delta["summary"] = next_study.summarize(delta)
        cls.delta = delta
        cls.binary = snapshot["releases"][1]["binary_sha256"]
        _, cls.fe, cls.old, cls.control, _ = study.historical(ROOT, ROOT, "trails", {})
        cls.original = read(EVIDENCE / "trails-paired-availability.json")

    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        archive = self.root / "paper/evidence"
        archive.mkdir(parents=True)
        self.first = archive / "unified.json"
        self.first.write_text(json.dumps(self.delta))
        self.resumed = archive / "unified-resumed.json"
        resume = dict(read(EVIDENCE / "continuation.json"), first_sha256=sha(self.first))
        self.resumed.write_text(json.dumps(resume))
        self.table = archive / "unified-resumed-c-main.csv"
        self.table.write_bytes((EVIDENCE / "continuation-c-main.csv").read_bytes())
        self.legacy = self.root / "benchmark/comparison/unified"
        self.legacy.mkdir(parents=True)
        prior = ROOT / "benchmark/comparison/trails"
        (self.legacy / "legacy.csv").write_bytes((prior / "legacy.csv").read_bytes())
        costs = dict(self.control["costs"])
        costs["latest"] = dict(costs["latest"], binary_sha256=self.binary)
        self.meta = dict(self.control, costs=costs)
        (self.legacy / "legacy.json").write_text(json.dumps(self.meta))

    def compare(self):
        return study.compare(ROOT, self.root, "unified")

    def test_first_and_retry_are_different_endpoints(self):
        args = [str(SCRIPT), "--series", "unified", "--data", str(self.root)]
        for action in ("--write", "--check"):
            with patch("sys.argv", args + [action]), redirect_stdout(io.StringIO()):
                study.main()
        result = read(self.first.with_name("unified-paired-availability.json"))
        self.assertEqual(result["binary_sha256"], self.binary)
        primary = result["contrasts"]["formaleval_cn"]["matching_c"]
        after = result["formaleval_after_schedule"]["cn"]["matching_c"]
        expected = read(self.resumed)["summary"]["matching_c"]["paired"]
        self.assertEqual(primary["tespec"], expected["primary"])
        self.assertEqual(after["tespec"], expected["repeat"])
        self.assertNotEqual(primary["tespec"], after["tespec"])
        self.assertEqual(result["matching_c_whole_cluster_exact_mcnemar"],
                         study.tests(result["contrasts"]))
        for arm in ("legacy_cn", "legacy_adapted"):
            self.assertEqual(result["contrasts"][arm], self.original["contrasts"][arm])
        legacy = result["contrasts"]["legacy_adapted"]["matching_c"]
        self.assertGreater(legacy["tespec"]["CRASH"], 0)
        self.assertEqual(legacy["no_verdict"]["tespec"],
                         sum(n for k, n in legacy["tespec"].items() if k not in study.DECIDED))

    def test_frozen_trails_report_still_reproduces(self):
        self.assertEqual(study.compare(ROOT, ROOT, "trails"), self.original)

    def test_wrong_delta_or_predecessor(self):
        self.first.write_text(json.dumps(dict(self.delta, baseline_sha256="1" * 64)))
        with self.assertRaisesRegex(ValueError, "unified fixed run"):
            self.compare()
        self.first.write_text(json.dumps(self.delta))
        self.resumed.write_text(json.dumps(dict(read(self.resumed), first_sha256="1" * 64)))
        with self.assertRaisesRegex(ValueError, "continuation predecessor"):
            self.compare()

    def test_changed_table_even_outside_matching_subset(self):
        rows = self.table.read_text().splitlines(keepends=True)
        self.table.write_text("".join(rows[:-1] + [rows[-2]]))
        with self.assertRaisesRegex(ValueError, "continuation table"):
            self.compare()

    def test_changed_branch_and_companion_summary(self):
        continued = read(self.resumed)
        continued["summary"]["retried"] += 1
        self.resumed.write_text(json.dumps(continued))
        with self.assertRaisesRegex(ValueError, "continuation totals"):
            self.compare()
        continued["summary"]["retried"] -= 1
        batch = next(b for b in continued["batches"].values() if b["results"])
        next(iter(batch["results"].values()))["modular"] = "FAIL"
        self.resumed.write_text(json.dumps(continued))
        with self.assertRaises(ValueError):
            self.compare()

    def audit(self, rows, meta=None):
        study.audit_legacy(self.old, self.control, rows, meta or self.meta, self.binary)

    def test_frozen_cn_outcomes_captures_and_auto_pair(self):
        k = next(k for k, r in self.old.items() if r["latest_paired"] == "PASS")
        for field in ("qcp_input_id", "main_sha256", "entry_sha256", "body_sha256", "same_code",
                      "cn", "cn_reason", "adapted", "adapted_reason", "latest_inline",
                      "latest_paired_reason", "latest_complete", "latest_pending_effect_vcs"):
            row = dict(self.old[k], **{field: "different"})
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.audit({**self.old, k: row})
        with self.assertRaisesRegex(ValueError, "CN population"):
            self.audit({key: row for key, row in self.old.items() if key != k})

    def test_duplicated_invocation_must_carry_one_observation(self):
        ids = Counter(r["qcp_input_id"] for r in self.old.values())
        k = next(k for k, r in self.old.items() if ids[r["qcp_input_id"]] > 1
                 and r["latest_paired"] == "PASS")
        changed = dict(self.old[k], latest_inline_reason="different")
        with self.assertRaisesRegex(ValueError, "duplicate CN observation"):
            self.audit({**self.old, k: changed})

    def test_safety_cannot_be_promoted_or_reassigned(self):
        crash = next(k for k, r in self.old.items() if r["latest_paired"] == "CRASH")
        other = next(k for k, r in self.old.items() if r["latest_paired"] == "FAIL")
        changed = {**self.old, crash: dict(self.old[crash], latest_paired="FAIL")}
        with self.assertRaisesRegex(ValueError, "safety changes"):
            self.audit(changed)
        changed[other] = dict(self.old[other], latest_paired="CRASH")
        with self.assertRaisesRegex(ValueError, "safety changes"):
            self.audit(changed)

    def test_mixed_executor_and_stale_aggregates(self):
        with self.assertRaisesRegex(ValueError, "CN replay settings"):
            self.audit(self.old, self.control)
        for field in ("trials", "coverage", "strata", "original_safety"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.audit(self.old, dict(self.meta, **{field: {}}))
