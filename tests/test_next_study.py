"""Portable deltas keep the original CN anchor and authenticate the prior run."""
import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import credit_study as credit, next_study as study, paired_repeat as pair
from tools.benchmark.effect_study import read, sha


def unchanged(prior):
    """Synthetic repeat of every prior observation, with a fresh timing record."""
    open_rows = [deepcopy(r) for r in prior["previous_open"] if r["result"] == "UNKNOWN"]
    for row in open_rows:
        row["before_local"] = row["after_local"]
    for row in prior["current_only"]:
        open_rows.append(dict(row, result="UNKNOWN", after_identity=row["before_identity"],
                              after_local=row["before_local"], certificate="NOT_CHECKED", proof_sha256=""))
    return dict(prior, schema=study.SCHEMA, baseline_sha256=sha(study.BASELINE),
                run=dict(prior["run"], manifest_sha256="d" * 64),
                changes=[], previous_open=open_rows, current_only=[])


class NextStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel, cls.prior, cls.older = study.published()
        cls.current = unchanged(cls.prior)

    def test_previous_table_unchanged_and_cn_join_anchored(self):
        ref = read(credit.REFERENCE)
        self.assertEqual(credit.summarize(self.prior), self.prior["summary"])
        self.assertEqual([r["primary"] for r in self.panel["inputs"]],
                         [r["primary"] for r in ref["inputs"]])
        result = study.summarize(self.current)
        old = self.prior["summary"]["versus_previous"]
        for group in ("all", "external", "fe", "qcp"):
            compare = result["versus_previous"][group]
            self.assertEqual(compare["primary"], old[group]["repeat"])
            self.assertEqual(compare["repeat"], compare["primary"])
        self.assertEqual(result["matching_c"]["repeat"], self.prior["summary"]["matching_c"]["repeat"])
        self.assertEqual(result["current_submission"], self.prior["summary"]["current_submission"])

    def test_frozen_previous_abi_binary_and_verdict(self):
        first = self.panel["inputs"][0]
        ref = dict(self.panel, inputs=[first])
        row = dict(first, primary=first["repeat"])
        now = dict(ref, primary=ref["repeat"], inputs=[row])
        self.assertEqual(credit.changed_observations(ref, now, "repeat"), [])
        for k in ("inline_layout_sha256", "entry_sha256", "main_sha256", "source_sha256", "primary"):
            with self.subTest(k=k), self.assertRaises(ValueError):
                credit.changed_observations(ref, dict(now, inputs=[dict(row, **{k: "changed"})]), "repeat")
        with self.assertRaises(ValueError):
            credit.changed_observations(ref, dict(now, fixed=dict(ref["fixed"], binary_sha256="x")), "repeat")

    def test_updated_executor_baseline_and_original_cn_anchor(self):
        from tools.benchmark import continuation_study

        key = sha(study.SNAPSHOT)
        panel, prior, _ = study.published(key)
        data = dict(unchanged(prior), baseline_sha256=key)
        data["summary"] = study.summarize(data)
        self.assertEqual(data["summary"]["versus_previous"]["all"]["primary"],
                         prior["summary"]["versus_previous"]["all"]["repeat"])
        with patch.object(continuation_study, "read", return_value=data):
            resumed = continuation_study.baseline(Path("repeat.json"))
        self.assertEqual(resumed["fixed"], panel["fixed"])
        self.assertEqual(resumed["inputs"], panel["inputs"])
        self.assertNotEqual(resumed["fixed"]["binary_sha256"], self.panel["fixed"]["binary_sha256"])
        for bad in (None, "0" * 64, sha(study.BASELINE)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                study.summarize(dict(data, baseline_sha256=bad))

    def test_reject_duplicate_extra_or_unmodified_observations(self):
        row = self.panel["inputs"][0]
        item = dict(zip(pair.panel.KEY, pair.key(row)), result=row["repeat"])
        for invalid in ([item], [item, item], [dict(item, input="absent")]):
            with self.assertRaises(ValueError):
                credit.apply_changes([row], invalid)

    def test_vc_predecessor_includes_reopened_obligations(self):
        data = deepcopy(self.current)
        study.check_inventory(self.prior, data)
        data["previous_open"].pop()
        with self.assertRaisesRegex(ValueError, "missing or extra"):
            study.check_inventory(self.prior, data)
        for k in ("before_identity", "roots", "kind", "original_goal_sha256", "before_local"):
            changed = deepcopy(self.current)
            changed["previous_open"][0][k] = "different"
            with self.subTest(k=k), self.assertRaisesRegex(ValueError, "different historical"):
                study.check_inventory(self.prior, changed)

    def test_changed_goal_in_both_directions_requires_reciprocal_identity(self):
        data = deepcopy(self.current)
        f = data["previous_open"][0]
        f.update(after_identity="f" * 64, result="CHANGED")
        back = dict(f, before_identity=f["after_identity"], after_identity=f["before_identity"])
        data["current_only"] = [back]
        study.check_inventory(self.prior, data)
        back["after_identity"] = "another"
        with self.assertRaisesRegex(ValueError, "reverse"):
            study.check_inventory(self.prior, data)

    def test_global_counts_cannot_hide_a_reassigned_query(self):
        data = deepcopy(self.current)
        pending = next(r for r in data["pending"] if r["queries"])
        count = sum(pending["queries"].values())
        pending["queries"] = {"foreign": count}
        with self.assertRaisesRegex(ValueError, "per-arm"):
            study.check_inventory(self.prior, data)

    def test_same_raw_directory_is_rejected_before_extraction(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(credit, "extract") as extract:
            with self.assertRaisesRegex(ValueError, "independent archives"):
                study.build(Path(folder), Path(folder))
            extract.assert_not_called()

    def test_reject_any_historical_archive_or_host_path(self):
        for h in (self.older, self.panel["primary"]["manifest_sha256"], self.panel["repeat"]["manifest_sha256"]):
            same = dict(self.current, run=dict(self.current["run"], manifest_sha256=h))
            with self.assertRaisesRegex(ValueError, "archive reused"):
                study.summarize(same)
        with self.assertRaisesRegex(ValueError, "nonportable"):
            study.summarize(dict(self.current, extra=str(Path.cwd())))

    def test_public_audit_and_raw_verify_recompute_the_same_table(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            report = Path(tmp) / "test.json"
            table = Path(tmp) / "test.csv"
            args = ["next_study", str(report), "--table", str(table)]
            paths = ["--previous", "before", "--current", "after"]
            data = deepcopy(self.current)
            with patch.object(study, "build", return_value=data), patch("sys.argv", args + paths):
                study.main()
            with patch.object(study, "build", return_value=data), patch("sys.argv", args + paths + ["--verify"]):
                study.main()
            with patch("sys.argv", args + ["--audit"]):
                study.main()
                with table.open(newline="") as f:
                    rows = list(csv.DictReader(f))
                self.assertEqual(len(rows), len(self.panel["inputs"]))
                self.assertTrue(all(r["previous"] == r["paired"] for r in rows))
                table.write_text("changed\n")
                with self.assertRaisesRegex(ValueError, "changed call table"):
                    study.main()
