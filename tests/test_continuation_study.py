"""A second pair replaces the whole first pair, including adverse outcomes."""
import csv
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import continuation_study as study


class AutoOnlyTests(unittest.TestCase):
    def test_replay_without_an_answer(self):
        unknown = dict(auto_status="UNKNOWN", status="UNKNOWN", itp_status="UNKNOWN")
        self.assertTrue(study.auto_only(unknown))
        self.assertTrue(study.auto_only(dict(unknown, itp_status="NOT_RUN")))
        self.assertFalse(study.auto_only(dict(unknown, itp_status="PASS", status="PASS")))
        self.assertFalse(study.auto_only(dict(unknown, itp_status="FAIL")))
        self.assertFalse(study.auto_only(dict(unknown, auto_status="PASS")))


def example(refs):
    first, retry, results = {}, {}, {}
    for name, r in refs.items():
        loops, calls, timeout = map(int, r["limits"].split("/"))
        old = r["repeat"]
        first[name] = {}
        for m in study.pair.ARMS:
            first[name][m] = dict(
                entry=study.digest(name), context=study.digest(m), call_depth_limit=calls,
                timeout_seconds=timeout, loop_unroll_limit=loops, duration_seconds=0.1,
                native_elapsed_seconds=0.5, status=old[m], reason=old[m + "_reason"],
                report_sha256=study.digest(["before", m]), job_sha256=study.digest([m, 0]))
        retry[name] = {m: dict(a, loop_unroll_limit=loops * study.loops.FACTOR,
                               timeout_seconds=timeout - 0.5, status="PASS", reason="proved",
                               report_sha256=study.digest(["after", m]), job_sha256=study.digest([m, 1]))
                       for m, a in first[name].items()}
        results[name] = dict(old, complete=1, outcome_sha256=study.digest("exit"),
                             inline="PASS", modular="PASS", paired="PASS", reason="both_passed",
                             inline_reason="proved", modular_reason="proved")
    return dict(first=first, retry=retry, results=results, timer=dict(wall_s=10, cpu_s=12),
                first_sha256="1" * 64, retry_sha256="2" * 64)


class ContinuationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel, _, _ = study.next_study.published()
        cls.limited = study.groups(cls.panel["inputs"], limited=True)

    def setUp(self):
        self.batches = {k: example(v) for k, v in self.limited.items()}
        self.data = dict(schema=study.SCHEMA, factor=study.loops.FACTOR, batches=self.batches)

    def test_snapshot_uses_its_own_validated_panel(self):
        from tools import benchmark
        delta = {"schema": "tespec-snapshot-delta/v1"}
        with patch.object(benchmark, "snapshot_study", create=True) as snap, \
                patch.object(study, "read", return_value=delta):
            self.assertIs(study.baseline(Path("snapshot.json")), snap.panel_after.return_value)
            snap.panel_after.assert_called_once_with(delta)

    def test_every_driver_including_callbacks_and_no_best_of(self):
        name, b = next(iter(self.batches.items()))
        k = next(iter(b["retry"]))
        b["retry"][k]["modular"].update(status="FAIL", reason="counterexample")
        b["results"][k].update(modular="FAIL", paired="FAIL", reason="modular_counterexample",
                               modular_reason="counterexample")
        table = []
        result = study.summarize(self.data, self.panel, table)
        self.assertEqual(len(table), 765)
        self.assertEqual(sum(t["driver"] == "callback_main" for t in table), 4)
        self.assertEqual(sum(t["external"] for t in table), 169)
        self.assertEqual(sum(t["same_c"] for t in table), result["matching_c"]["calls"])
        self.assertEqual(result["first_vs_joint"]["fe"]["tasks"], 147)
        self.assertEqual(result["first_vs_joint"]["qcp"]["calls"], 398)
        self.assertEqual(result["retry_outcomes"]["FAIL"], 1)
        row, = (r for r in table if study.task(r) == name and r["input"] == k)
        self.assertEqual((row["first_paired"], row["retry_paired"], row["joint_paired"]),
                         ("UNKNOWN", "FAIL", "FAIL"))
        self.assertTrue(all(r["joint_paired"] == r["first_paired"] and not r["retry_paired"]
                            for r in table if not r["selected"]))
        fe = [r for r in table if r["suite"] == "fe"]
        self.assertEqual(result["fe_all_pass"]["joint"],
                         147 - len({r["task"] for r in fe if r["joint_paired"] != "PASS"}))

    def test_batch_debit_refilters_and_preserves_overrun(self):
        ref = next(iter(next(iter(self.limited.values())).values()))
        refs = {k: dict(ref, input=k, limits="16/16/10") for k in ("a", "b")}
        b = example(refs)
        b["first"]["a"]["inline"]["duration_seconds"] = 0.25
        b["first"]["b"]["inline"]["native_elapsed_seconds"] = 3.0
        with self.assertRaisesRegex(ValueError, "wrong retry batch"):
            study.audit_batch(b, refs)
        del b["retry"]["a"], b["results"]["a"]
        for arm in b["retry"]["b"].values():
            arm["timeout_seconds"] = 7
        b["retry"]["b"]["modular"]["native_elapsed_seconds"] = 7.3
        totals = study.audit_batch(b, refs)
        self.assertEqual(totals["overrun_arms"], 1)
        self.assertEqual(totals["modular_native_s"], 7.3)
        b["retry"]["b"]["inline"]["timeout_seconds"] = 10
        with self.assertRaises(ValueError):
            study.audit_batch(b, refs)

    def test_candidate_inventory_follows_current_attempt_only(self):
        panel = deepcopy(self.panel)
        eligible = next(iter(study.groups(panel["inputs"], limited=True).values()))
        row = next(iter(eligible.values()))
        row["repeat"]["same_entry"] = None
        with self.assertRaises(ValueError):
            study.summarize(self.data, panel, [])
        self.batches.popitem()
        with self.assertRaises(ValueError):
            study.summarize(self.data, self.panel, [])

    def test_reject_changed_entry_context_status_limit_and_groups(self):
        name, b = next((k, r) for k, r in self.batches.items() if len(r["first"]) > 1)
        key = next(iter(b["retry"]))
        for field, value in (("entry", "b" * 64), ("context", "f" * 64), ("status", "FAIL"),
                             ("call_depth_limit", 18), ("loop_unroll_limit", 0),
                             ("report_sha256", "0" * 64), ("native_elapsed_seconds", -1)):
            changed = deepcopy(b)
            changed["retry"][key]["inline"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                study.audit_batch(changed, self.limited[name])

    def test_only_add_original_driver_metadata_to_job(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            main = path / "inputs/c/main.c"
            main.parent.mkdir(parents=True)
            main.write_text("int main(void) {return 0;}\n")
            entry = dict(args={"x": 2}, memory=[])
            study.write(main.with_name("entry.json"), entry)
            bind = dict(entry, id="c")
            study.write(path / "job.json", dict(binds=[bind]))
            r = dict(id="c", capture="ok", driver=str(main), main_sha256=study.sha(main))
            study.write(path / "drivers.json", dict(task="fe/T", inputs=[r]))
            ref = dict(r, suite="fe", task="T", bind_sha256=study.digest(bind),
                       entry_sha256=study.sha(main.with_name("entry.json")))
            actual = study.archived_job(path, {"c": ref})
            self.assertEqual(actual, dict(binds=[bind],
                             drivers=[dict(id="c", path=str(main), sha256=study.sha(main))]))
            main.write_text("int main(void) {return 1;}\n")
            with self.assertRaises(ValueError):
                study.archived_job(path, {"c": ref})

    def test_verify_and_public_audit_no_execution(self):
        with tempfile.TemporaryDirectory() as d, redirect_stdout(io.StringIO()), \
                patch.object(study, "baseline", return_value=self.panel):
            path = Path(d)
            first, table = path / "first.json", path / "table.csv"
            first.write_text("{}")
            args = ["study", str(path / "result.json"), "--first", str(first), "--table", str(table)]
            raw = ["--current", "archive", "--retries", str(path / "retry")]
            with patch.object(study, "build", return_value=self.batches) as build, \
                    patch.object(study, "run_job") as execute:
                with patch("sys.argv", args + raw):
                    study.main()
                with patch("sys.argv", args + raw + ["--verify"]):
                    study.main()
                    self.assertTrue(build.call_args.kwargs["verify"])
                with patch("sys.argv", args + ["--audit"]):
                    study.main()
                    with table.open() as stream:
                        self.assertEqual(len(list(csv.DictReader(stream))), 765)
                    first.write_text("changed")
                    with self.assertRaisesRegex(ValueError, "mismatch"):
                        study.main()
                self.assertEqual(build.call_count, 2)
                execute.assert_not_called()
