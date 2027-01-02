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

    def test_only_documented_unanswered_replay_can_supply_an_unknown_receipt(self):
        arm = dict(auto_status="UNKNOWN", status="UNKNOWN", itp_status="UNKNOWN")
        itp = dict(candidate_policy="replay_only", model_calls=0, decided_executions=0,
                   missing_candidates=["x"])
        self.assertTrue(study.cli._empty_replay(arm, itp, "x"))
        self.assertFalse(study.cli._empty_replay(dict(arm, status="PASS"), itp, "x"))
        for field, value in (("model_calls", 1), ("candidate_policy", "generate"),
                             ("decided_executions", 1), ("missing_candidates", ["y"])):
            with self.subTest(field=field):
                self.assertFalse(study.cli._empty_replay(arm, dict(itp, **{field: value}), "x"))


class AdaptivePlanTests(unittest.TestCase):
    @staticmethod
    def arms(duration, charge):
        return {m: dict(status="UNKNOWN", reason="loop_unroll_limit",
                        duration_seconds=duration, native_elapsed_seconds=charge)
                for m in study.pair.ARMS}

    def test_greatest_affordable_factor_and_never_a_second_retry(self):
        first = {str(f): self.arms(32 / f, 16) for f in (32, 16, 8, 4, 2)}
        first["too slow"] = self.arms(16.1, 17)
        first["spent"] = self.arms(0, 48)
        first["overrun"] = self.arms(0, 49)
        first["other"] = self.arms(0.1, 0.1)
        first["other"]["modular"]["reason"] = "residual_vc_requires_proof"
        self.assertEqual(study.adaptive_plan(first, 48), [(f, [str(f)]) for f in (32, 16, 8, 4, 2)])

    def test_passing_arm_and_shared_reserve_can_change_affordability(self):
        first = {"a": self.arms(0.25, 0.5), "b": self.arms(0.1, 3),
                 "c": self.arms(0.2, 1), "d": self.arms(0.25, 1)}
        first["d"]["modular"].update(status="PASS", reason="proved", native_elapsed_seconds=4)
        # 'a' needs the smaller debit to keep 32, 'd' can afford only 16.
        jobs = [(32, ["b", "c"]), (32, ["a"]), (16, ["d"])]
        self.assertEqual(study.adaptive_plan(first, 10), jobs)
        self.assertEqual(study.adaptive_plan(dict(reversed(first.items())), 10), jobs)
        first["d"]["modular"]["native_elapsed_seconds"] = 10
        self.assertEqual(study.adaptive_plan(first, 10), jobs[:-1])
        del first["d"]["inline"]["native_elapsed_seconds"]
        with self.assertRaisesRegex(ValueError, "native charge"):
            study.adaptive_plan(first, 10)

    def test_exhausted_receipt_blocks_launch_even_with_a_stale_selection(self):
        with tempfile.TemporaryDirectory() as d, patch.object(study, "attempt") as run:
            work = Path(d)
            job = work / "job.json"
            study.write(job, dict(qcp=dict(execution="both", memory_scope="caller", binary=str(job),
                                           loop_unroll_limit=64, call_depth_limit=64, timeout_seconds=10)))
            arms = self.arms(0, 10)
            first = dict(id="x", same_entry=True, status="UNKNOWN", replay="CAPTURE",
                         **{m: dict(a, itp_status="NOT_RUN", auto_status="UNKNOWN") for m, a in arms.items()})
            study.write(work / "report.json", dict(results=[first],
                        branches={m: dict(report="first") for m in arms}))
            old = dict(paired="UNKNOWN", same_entry=True, inline="UNKNOWN", modular="UNKNOWN",
                       inline_reason="loop_unroll_limit", modular_reason="loop_unroll_limit")
            refs = {"x": dict(repeat=old, limits="64/64/10")}
            with patch.object(study.loops, "_plan", return_value=({}, {"x": dict(selected=True)})), \
                    patch.object(study, "receipts", return_value={"x": arms}):
                b = study.batch(work, work / "out", refs, dict(binary_sha256=study.sha(job)),
                                False, adaptive=True)
            self.assertEqual(b["jobs"], [])
            run.assert_not_called()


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

    def test_versioned_continuation_checks_the_release_before_launch(self):
        release = {"frontend_sha256": {"spectest/__init__.py": "0" * 64}}
        panel = dict(self.panel, release=release)
        with (patch.object(study.next_study, "release", return_value={}) as archived,
              patch.object(study, "check_archive") as check, patch.object(study, "run_job") as run):
            with self.assertRaisesRegex(ValueError, "first release"):
                study.build(Path("final"), Path("retries"), panel)
            archived.assert_called_once_with(Path("final"), live=True)
            with self.assertRaisesRegex(ValueError, "first release"):
                study.build(Path("final"), Path("retries"), panel, verify=True)
            archived.assert_called_with(Path("final"), live=False)
            check.assert_not_called()
            run.assert_not_called()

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

    def test_adaptive_audit_recomputes_each_factor_reserve_and_timer(self):
        ref = next(iter(next(iter(self.limited.values())).values()))
        refs = {k: dict(ref, input=k, limits="16/16/10") for k in ("a", "b", "c")}
        b = example(refs)
        timer = b.pop("timer")
        b["jobs"] = [
            dict(factor=32, inputs=["a"], timer=timer, retry_sha256=b.pop("retry_sha256")),
            dict(factor=16, inputs=["b", "c"], timer=dict(wall_s=8, cpu_s=10), retry_sha256="3" * 64)]
        b["first"]["c"]["modular"]["native_elapsed_seconds"] = 2
        for k in ("b", "c"):
            b["first"][k]["inline"]["duration_seconds"] = 0.5
            for m, arm in b["retry"][k].items():
                arm.update(timeout_seconds=8, loop_unroll_limit=256, report_sha256=study.digest([m, 2]),
                           job_sha256=study.digest([m, 3]))
        b["retry"]["c"]["modular"]["native_elapsed_seconds"] = 8.1
        totals = study.audit_batch(b, refs, adaptive=True)
        self.assertEqual((totals["wall_s"], totals["cpu_s"], totals["overrun_arms"]), (18, 22, 1))
        for change in (
            lambda x: x["jobs"][1].update(factor=8),
            lambda x: x["jobs"][1].update(inputs=["b"]),
            lambda x: x["jobs"][1].update(retry_sha256=x["jobs"][0]["retry_sha256"]),
            lambda x: x["retry"]["b"]["inline"].update(timeout_seconds=9.5),
            lambda x: x["retry"]["b"]["modular"].update(loop_unroll_limit=512),
            lambda x: x["first"]["a"]["inline"].update(native_elapsed_seconds=10),
        ):
            altered = deepcopy(b)
            change(altered)
            with self.assertRaises(ValueError):
                study.audit_batch(altered, refs, adaptive=True)

    def test_adaptive_requires_opt_in_and_replays_the_full_table(self):
        for b in self.batches.values():
            b["jobs"] = [dict(factor=32, inputs=sorted(b["first"]),
                              timer=b.pop("timer"), retry_sha256=b.pop("retry_sha256"))]
        with tempfile.TemporaryDirectory() as d, redirect_stdout(io.StringIO()), \
                patch.object(study, "baseline", return_value=self.panel), \
                patch.object(study, "build", return_value=self.batches) as build, \
                patch.object(study, "run_job") as execute:
            first, table, evidence = (Path(d) / n for n in ("first.json", "table.csv", "result.json"))
            first.write_text("{}")
            args = ["study", str(evidence), "--first", str(first), "--table", str(table)]
            raw = ["--current", "archive", "--retries", "retry"]
            for mode in (raw, raw + ["--verify"], ["--audit"]):
                with patch("sys.argv", [*args, "--adaptive", *mode]):
                    study.main()
            self.assertEqual(build.call_count, 2)
            self.assertTrue(all(c.kwargs["adaptive"] for c in build.call_args_list))
            self.assertEqual(study.read(evidence)["schema"], study.ADAPTIVE_SCHEMA)
            with table.open() as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 765)
            self.assertTrue(all(r["retry_factor"] == ("32" if r["selected"] == "True" else "")
                                for r in rows))
            with patch("sys.argv", args + ["--audit"]), self.assertRaises(ValueError):
                study.main()
            execute.assert_not_called()

    def test_readback_timeout_keeps_unknown_and_partial_charge_separate(self):
        ref = next(iter(next(iter(self.limited.values())).values()))
        refs = {"a": dict(ref, input="a", limits="16/16/10")}
        b = example(refs)
        b["jobs"] = [dict(factor=32, inputs=["a"], timer=b.pop("timer"),
                          retry_sha256=b.pop("retry_sha256"))]
        reason = "execution_timeout_after_entry_proof"
        b["retry"]["a"]["inline"].update(entry=None, context=None, status="UNKNOWN", reason=reason)
        result = b["results"]["a"]
        result.update(inline="UNKNOWN", inline_reason=reason, paired="UNKNOWN", same_entry=None,
                      reason="inline_" + reason, complete=0, outcome_sha256="")
        cost = study.audit_batch(b, refs, adaptive=True)
        self.assertEqual(cost["unconfirmed_timeout_arms"], 1)
        self.assertEqual(cost["incomplete_native_arms"], 1)
        self.assertEqual(cost["inline_partial_native_s"], 0.5)
        self.assertNotIn("inline_native_s", cost)
        self.assertEqual(cost["wall_s"], 10)
        for field, value in (("same_entry", True), ("complete", 1), ("paired", "PASS")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                altered = deepcopy(b)
                altered["results"]["a"][field] = value
                study.audit_batch(altered, refs, adaptive=True)
        b["retry"]["a"]["inline"]["reason"] = "residual_vc_requires_proof"
        result.update(inline_reason="residual_vc_requires_proof", reason="inline_residual_vc_requires_proof")
        with self.assertRaisesRegex(ValueError, "unconfirmed retry"):
            study.audit_batch(b, refs, adaptive=True)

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
