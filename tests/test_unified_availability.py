"""Cross-check both comparison cohorts without a native executor or raw run."""

import csv
import importlib.util
import io
import json
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tests.test_next_study import unchanged, version_pair
from tools.benchmark import continuation_study, next_study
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


class ResourcesAvailability(unittest.TestCase):
    series = "resources"
    parent = "unified"

    @classmethod
    def setUpClass(cls):
        cls.archived = read(EVIDENCE / f"{cls.parent}-paired-availability.json")
        cls.previous = ROOT / "benchmark/comparison" / cls.parent
        key = sha(EVIDENCE / f"{cls.parent}.json")
        panel, prior, _ = next_study.published(key)
        delta = dict(unchanged(prior), baseline_sha256=key)
        cls.binary = cls.archived["binary_sha256"]
        if cls.parent == next_study.INDICES.stem:
            delta["versions"] = version_pair()
            cls.binary = delta["versions"][1]["binary_sha256"]
        # Change one verdict away from the retry cohort. This distinguishes
        # a fresh FormalEval profile from accidentally reporting the old one.
        with (EVIDENCE / f"{cls.parent}-resumed-c-main.csv").open(newline="") as src:
            point = next(next_study.pair.key(r) for r in csv.DictReader(src)
                         if r["suite"] == "fe" and r["same_c"] == "True" and r["first_paired"] == "PASS")
        original = next(r["repeat"] for r in panel["inputs"] if next_study.pair.key(r) == point)
        result = dict(original, inline="FAIL", inline_reason="counterexample",
                      paired="FAIL", reason="inline_counterexample")
        delta["changes"] = [dict(zip(next_study.pair.panel.KEY, point), result=result)]
        fixed, retried = [], []
        delta["summary"] = next_study.summarize(delta, table=fixed)
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp) / f"{cls.series}.json"
            first.write_text(json.dumps(delta))
            resumed = dict(read(EVIDENCE / f"{cls.parent}-resumed.json"), first_sha256=sha(first))
            resumed["summary"] = continuation_study.summarize(
                resumed, continuation_study.baseline(first), retried)
            cls.files = {first.name: first.read_bytes(), f"{cls.series}-resumed.json": json.dumps(resumed).encode()}
        for name, rows in ((cls.series, fixed), (cls.series + "-resumed", retried)):
            stream = io.StringIO()
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
            cls.files[name + "-c-main.csv"] = stream.getvalue().encode()

    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.archive = self.root / "paper/evidence"
        self.archive.mkdir(parents=True)
        for name, data in self.files.items():
            (self.archive / name).write_bytes(data)
        # Use a historical run with different QCP verdicts as a synthetic
        # second replay, substituting its executor stamp only in the fixture.
        self.legacy = self.root / "benchmark/comparison" / self.series
        self.legacy.mkdir(parents=True)
        example = ROOT / "benchmark/comparison/trails"
        (self.legacy / "legacy.csv").write_bytes((example / "legacy.csv").read_bytes())
        meta = read(example / "legacy.json")
        meta["costs"]["latest"]["binary_sha256"] = self.binary
        (self.legacy / "legacy.json").write_text(json.dumps(meta))

    def test_new_primary_and_retry_with_fresh_cn_replay(self):
        args = [str(SCRIPT), "--series", self.series, "--data", str(self.root)]
        for action in ("--write", "--check"):
            with patch("sys.argv", args + [action]), redirect_stdout(io.StringIO()):
                study.main()
        result = read(self.archive / f"{self.series}-paired-availability.json")
        self.assertEqual(result["binary_sha256"], self.binary)
        sample = read(EVIDENCE / "trails-paired-availability.json")
        for field in ("legacy_cn", "legacy_adapted"):
            self.assertEqual(result["contrasts"][field], sample["contrasts"][field])
            self.assertNotEqual(result["contrasts"][field], self.archived["contrasts"][field])
        for name in self.files:
            self.assertEqual(result["source_sha256"][name], sha(self.archive / name))
        for name in ("legacy.csv", "legacy.json"):
            self.assertEqual(result["source_sha256"][name], sha(self.legacy / name))
            self.assertEqual(result["source_sha256"][self.parent + "/" + name],
                             self.archived["source_sha256"][name])
        self.assertEqual(result["transitions"][f"formaleval_{self.parent}_to_first"]["PASS/FAIL"], 1)
        previous, _ = study.legacy_panel(self.previous, {})
        current, _ = study.legacy_panel(self.legacy, {})
        expected = Counter(previous[k]["latest_paired"] + "/" + current[k]["latest_paired"] for k in previous)
        self.assertEqual(result["transitions"][f"legacy_{self.parent}_to_first"], expected)
        pair = read(self.archive / f"{self.series}-resumed.json")["summary"]["matching_c"]["paired"]
        self.assertEqual(result["contrasts"]["formaleval_cn"]["matching_c"]["tespec"], pair["primary"])
        self.assertEqual(result["formaleval_after_schedule"]["cn"]["matching_c"]["tespec"], pair["repeat"])
        self.assertNotEqual(result["contrasts"]["formaleval_cn"], self.archived["contrasts"]["formaleval_cn"])

    def test_identical_verdicts_are_allowed_but_archived_replay_is_not(self):
        prior = self.previous
        (self.legacy / "legacy.csv").write_bytes((prior / "legacy.csv").read_bytes())
        meta = read(prior / "legacy.json")
        meta["costs"]["latest"]["binary_sha256"] = self.binary
        (self.legacy / "legacy.json").write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError, "fresh CN replay"):
            study.compare(ROOT, self.root, self.series)
        meta["costs"]["latest"]["elapsed_seconds"] += 1
        (self.legacy / "legacy.json").write_text(json.dumps(meta))
        result = study.compare(ROOT, self.root, self.series)
        self.assertEqual(result["contrasts"]["legacy_cn"], self.archived["contrasts"]["legacy_cn"])
        times = result["legacy_replay_seconds"]
        self.assertEqual(times[self.parent]["elapsed_seconds"] + 1, times[self.series]["elapsed_seconds"])

    def test_changed_fixed_table_and_wrong_predecessor(self):
        (self.archive / f"{self.series}-c-main.csv").write_text("modified\n")
        with self.assertRaisesRegex(ValueError, "fixed call table"):
            study.compare(ROOT, self.root, self.series)
        first = self.archive / f"{self.series}.json"
        skipped = read(EVIDENCE / f"{self.parent}.json")["baseline_sha256"]
        first.write_text(json.dumps(dict(read(first), baseline_sha256=skipped)))
        with self.assertRaisesRegex(ValueError, f"{self.series} fixed run"):
            study.compare(ROOT, self.root, self.series)

    def test_stale_legacy_receipt(self):
        original = Path.read_bytes

        def damaged(path):
            if path == EVIDENCE / f"{self.parent}-paired-availability.json":
                receipt = json.loads(original(path))
                receipt["source_sha256"]["legacy.csv"] = "0" * 64
                return json.dumps(receipt).encode()
            return original(path)

        expected = f"archived {self.parent} replay"
        with patch.object(Path, "read_bytes", damaged), self.assertRaisesRegex(ValueError, expected):
            study.compare(ROOT, self.root, self.series)


class FoldsAvailability(ResourcesAvailability):
    series = "folds"
    parent = "resources"

    def test_older_cn_run_cannot_be_reused_either(self):
        for name in ("legacy.csv", "legacy.json"):
            (self.legacy / name).write_bytes((ROOT / "benchmark/comparison/unified" / name).read_bytes())
        with self.assertRaisesRegex(ValueError, "fresh CN replay"):
            study.compare(ROOT, self.root, self.series)


class IndicesAvailability(FoldsAvailability):
    series = "indices"
    parent = "folds"


class FibersAvailability(ResourcesAvailability):
    series = "fibers"
    parent = "indices"

    def test_cn_replays_must_match_their_own_executor(self):
        self.assertNotEqual(self.binary, self.archived["binary_sha256"])
        with self.assertRaisesRegex(ValueError, "archived indices replay"):
            study.previous_legacy(ROOT, self.parent, {}, {}, {}, self.binary)
        path = self.legacy / "legacy.json"
        meta = read(path)
        meta["costs"]["latest"]["binary_sha256"] = self.archived["binary_sha256"]
        path.write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError, "CN replay settings"):
            study.compare(ROOT, self.root, self.series)
