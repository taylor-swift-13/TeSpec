"""C-main replay keeps reconstructed inputs separate from prior outcomes."""

import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.benchmark import depth_study
from tools.benchmark import main_study as study


class MainStudyTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "target.c"
        self.source.write_text("int f(int x) { return x; }")
        self.options = {
            "source": str(self.source),
            "function": "f",
            "qcp": {
                "include_dirs": [],
                "loop_unroll_limit": 4,
                "call_depth_limit": 2,
                "timeout_seconds": 3,
                "execution": "inline",
                "assertion_vc": True,
            },
        }
        self.index = self.root / "index.json"
        self.out = self.root / "results"

    def test_retry_requires_an_open_depth_failure_on_the_same_executor(self):
        hit = {"paired": "UNKNOWN", "inline_reason": "loop_unroll_limit", "modular_reason": "ok"}
        points = {
            ("fe", "task", "limited"): ({"entry": "C"}, hit),
            ("fe", "task", "refuted"): ({"entry": "C"}, dict(hit, paired="FAIL")),
            ("fe", "task", "proof"): ({"entry": "C"}, dict(hit, inline_reason="proof")),
            ("qcp", "job", "missing"): ({"entry": "callback"}, hit),
        }
        run = {"binary_sha256": study.sha(self.source)}
        with patch.object(depth_study, "collect", return_value=(run, points)):
            actual = depth_study.retry_cohort(self.out, self.source)
            self.assertEqual(actual, {("fe/task", "limited"): {"entry": "C"}})
            self.source.write_text("changed")
            with self.assertRaisesRegex(ValueError, "changed retry binary"):
                depth_study.retry_cohort(self.out, self.source)

    def example(self, name, *, qcp=False, refusal=None):
        folder = self.root / name
        folder.mkdir()
        path = folder / "job.json"
        main = folder / "main.c"
        main.write_text("int main(void){ f(8); return 0; }")
        row = {"job": str(path), "source_sha256": study.sha(self.source)}
        old = {
            "id": name,
            "args": {"x": 91},
            "memory": [{"address": 55}],
            "values": {"n": 2},
            "types": {"K": "Z"},
            "outcome": {"return": 777},
            "expected": 778,
            "externals": {"helper": "return 1;"},
        }
        if qcp:
            study.save(path, dict(self.options, binds=[old]))
            row.update(
                id=7, job_sha256=study.sha(path), source=str(self.source), function="f"
            )
        else:
            study.save(path, dict(self.options, main=str(main), **old))
            row.update(task="task", id=name)
        if refusal:
            row["refused"] = refusal
        else:
            row.update(main=str(main), main_sha256=study.sha(main))
        return row

    def plan(self, rows, *, qcp=False, **options):
        study.save(self.index, rows)
        return study.tasks(
            self.index if qcp else None,
            None if qcp else self.index,
            "new-executor",
            "new-runtime",
            **options,
        )

    @staticmethod
    def execute(path, folder):
        job = json.loads(path.read_bytes())
        return {"results": [{"id": b["id"]} for b in job["binds"]]}

    def test_formaleval_grouping_order_and_call_only(self):
        rows = [self.example("L9"), self.example("L2")]
        (group,) = self.plan(rows)
        entries = [
            {"args": {"x": x}, "memory": [], "outcome": {"return": 900}}
            for x in (8, 13)
        ]
        with (
            patch.object(study, "capture", side_effect=entries),
            patch.object(study, "run_job", self.execute),
        ):
            result = study.trial(group, out=self.out)
        job = json.loads(Path(result["paired"]["job"]).read_bytes())
        self.assertEqual([b["id"] for b in job["binds"]], ["L9", "L2"])
        self.assertEqual([b["args"]["x"] for b in job["binds"]], [8, 13])
        for row, b in zip(result["inputs"], job["binds"], strict=True):
            self.assertEqual(b["memory"], [])
            self.assertEqual(b["values"], {"n": 2})
            self.assertNotIn("outcome", b)
            self.assertNotIn("expected", b)
            self.assertEqual(study.sha(Path(row["driver"])), row["main_sha256"])
        self.assertEqual(job["qcp"]["binary"], "new-executor")
        self.assertEqual(job["qcp"]["qcip_root"], "new-runtime")
        self.assertEqual(job["qcp"]["execution"], "both")
        self.assertNotIn("assertion_vc", job["qcp"])

    def test_no_hints_preserves_externals_but_never_archived_arguments(self):
        row = self.example("reference", qcp=True)
        (group,) = self.plan([row], qcp=True, without_hints=True)
        with (
            patch.object(
                study, "capture", return_value={"args": {"x": 5}, "memory": []}
            ),
            patch.object(study, "run_job", self.execute),
        ):
            result = study.trial(group, out=self.out)
        (binding,) = json.loads(Path(result["paired"]["job"]).read_bytes())["binds"]
        self.assertEqual(
            binding,
            {
                "id": "reference",
                "externals": {"helper": "return 1;"},
                "args": {"x": 5},
                "memory": [],
            },
        )

    def test_callback_fallback_is_opt_in_and_separate(self):
        row = self.example("reference", qcp=True, refusal="callback symbol absent")
        (group,) = self.plan([row], qcp=True)
        with patch.object(study, "run_job") as run:
            refusal = study.trial(group, out=self.root / "ordinary")
            run.assert_not_called()
        self.assertEqual(refusal["inputs"][0]["reason"], row["refused"])
        (group,) = self.plan([row], qcp=True, callback_fallback=True)
        with patch.object(study, "run_job", self.execute):
            result = study.trial(group, out=self.out)
        self.assertNotIn("paired", result)
        fallback = Path(result["fallback"]["job"])
        self.assertTrue(fallback.is_relative_to(self.out / "fallback"))
        (binding,) = json.loads(fallback.read_bytes())["binds"]
        self.assertEqual(binding["args"], {"x": 91})
        self.assertNotIn("outcome", binding)

    def test_capture_errors_never_fall_back_to_the_archive(self):
        row = self.example("reference", qcp=True)
        (group,) = self.plan([row], qcp=True, callback_fallback=True)
        with (
            patch.object(study, "capture", side_effect=ValueError("no target call")),
            patch.object(study, "run_job") as run,
        ):
            result = study.trial(group, out=self.out)
            run.assert_not_called()
        self.assertEqual(result["inputs"][0]["capture"], "error")

    def test_summary_preserves_denominators_and_distinguishes_incomplete_runs(self):
        report = self.root / "paired.json"
        case = {
            "id": "a",
            "inline": {"status": "UNKNOWN"},
            "modular": {"status": "PASS"},
            "status": "UNKNOWN",
            "instance": {"complete": False},
            "same_entry": True,
            "reason": "inline_symbolic_external_call",
        }
        study.save(report, {"results": [case]})
        result = {
            "task": "fe/example",
            "inputs": [
                {"id": "a", "capture": "ok"},
                {"id": "b", "capture": "error", "reason": "no target"},
            ],
            "paired": {"report": str(report)},
        }
        counts = study.summarize(self.root, [result])
        self.assertEqual(counts, {"fe": {"UNKNOWN": 1, "NOT_RUN": 1}})
        with (self.root / "results.csv").open() as table:
            first, second = csv.DictReader(table)
        self.assertEqual(first["modular"], "PASS")
        self.assertEqual(first["complete"], "False")
        self.assertEqual(second["reason"], "no target")
        self.assertEqual(second["paired"], "NOT_RUN")

    def test_identity_and_integrity_checks(self):
        row = self.example("L2")
        with self.assertRaisesRegex(ValueError, "duplicate input"):
            self.plan([row, row])
        with self.assertRaisesRegex(ValueError, "wrong FormalEval sidecar"):
            self.plan([dict(row, id="L3")])
        Path(row["main"]).write_text("stale")
        with self.assertRaisesRegex(ValueError, "stale C driver"):
            self.plan([row])
