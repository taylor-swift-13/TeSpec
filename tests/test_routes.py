import argparse
import copy
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from spectest.errors import JobError
from spectest.routes import (
    compare,
    fingerprint,
    native_cases,
    proof_costs,
    read_itp_config,
    routes_cli,
    run_residual_itp,
)


class IndependentRoutesTests(unittest.TestCase):
    def test_cli_default_and_job_or_native_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "itp.json"
            config.write_text('{"check_timeout": 42}')
            common = ["--output-dir", str(root / "out")]
            with (
                patch(
                    "spectest.routes.compare",
                    return_value={
                        "eligible_executions": 0,
                        "conflicts": [],
                        "routes": {},
                    },
                ) as worker,
                patch("sys.stdout", new_callable=io.StringIO),
            ):
                self.assertEqual(routes_cli(["job.json", *common]), 0)
                (args,) = worker.call_args.args
                self.assertEqual(
                    (args.route, args.job, args.native_report),
                    ("auto", Path("job.json"), None),
                )
                self.assertEqual(
                    routes_cli(
                        [
                            "--native-report",
                            "report.json",
                            "--route",
                            "both",
                            "--itp-config",
                            str(config),
                            "--itp-replay-only",
                            *common,
                        ]
                    ),
                    0,
                )
                (args,) = worker.call_args.args
                self.assertEqual(
                    (args.route, args.job, args.native_report),
                    ("both", None, Path("report.json")),
                )
                self.assertTrue(args.itp_replay_only)
                self.assertEqual(
                    args.itp_config,
                    {"switch": "qcp-8.20", "agent_timeout": 900, "check_timeout": 42},
                )
            for invalid in (
                [],
                ["job.json", "--native-report", "report.json"],
                ["job.json", "--parallel"],
            ):
                with (
                    self.subTest(invalid=invalid),
                    self.assertRaises(SystemExit),
                    patch("sys.stderr", new_callable=io.StringIO),
                ):
                    routes_cli([*invalid, *common])

    def test_invalid_itp_settings_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            for fields in (
                [],
                {"switch": ""},
                {"agent_timeout": True},
                {"check_timeout": -1},
                {"typo": 1},
            ):
                with self.subTest(fields=fields), self.assertRaises(JobError):
                    path.write_text(json.dumps(fields))
                    read_itp_config(path)

    def test_refined_reports_cannot_feed_the_other_route(self):
        raw = {
            "schema": "qcp-spectest-report/v1",
            "results": [{"id": "x", "status": "UNKNOWN"}],
        }
        for field in ("auto_route", "spatial_smt", "automatic_status"):
            case = copy.deepcopy(raw)
            case["results"][0][field] = {}
            with self.assertRaises(JobError):
                native_cases(case)
        for fields in (
            {"proof_completion": {}},
            {"vc_policy": {"spatial_smt": {"enabled": True}}},
        ):
            with self.assertRaises(JobError):
                native_cases(raw | fields)

    def test_both_workers_receive_only_original_and_share_no_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stdout = root / "raw.json"
            stdout.write_text("{}")
            manifest = root / "vc.json"
            manifest.write_text("{}")
            cases = [
                {
                    "id": "pending",
                    "status": "UNKNOWN",
                    "stdout": str(stdout),
                    "vc": {"manifest": str(manifest), "files": {}},
                },
                {"id": "known", "status": "FAIL"},
            ]
            path = root / "native.json"
            path.write_text(
                json.dumps({"schema": "qcp-spectest-report/v1", "results": cases})
            )
            source = path.read_bytes()
            args = argparse.Namespace(
                output_dir=root / "comparison",
                native_report=path,
                route="both",
                itp_replay_only=True,
                proof_cache=None,
                itp_config={
                    "switch": "qcp-8.20",
                    "agent_timeout": 12,
                    "check_timeout": 30,
                },
                smt_timeout_ms=10,
                rocq_timeout_ms=2301,
            )

            def worker(command, meter):
                route = meter.name
                self.assertIn(str(path), command)
                self.assertEqual(path.read_bytes(), source)
                sub = args.output_dir / route
                results = copy.deepcopy(cases)
                if route == "auto":
                    self.assertEqual(command[-2:], ["10", "2301"])
                    results[0]["status"] = "PASS"
                    branch = {"results": results}
                else:
                    self.assertEqual(
                        command[command.index("--only-case") + 1], "pending"
                    )
                    sub = sub / "proof"
                    branch = {
                        "results": results,
                        "proof_completion": {
                            "agent": {
                                "tokens": 0,
                                "agent_invocations": 0,
                                "wall_seconds": 0,
                                "attempts": [],
                            }
                        },
                    }
                sub.mkdir(parents=True)
                (sub / "report.json").write_text(json.dumps(branch))
                return {
                    "exit_code": 0,
                    "wall_seconds": 0.1,
                    "max_process_rss_kib": 9000,
                }

            with (
                patch("spectest.routes.route_case_ids", return_value={"pending"}),
                patch("spectest.routes.measure", side_effect=worker),
            ):
                result = compare(args)
            self.assertEqual(result["rocq_timeout_ms"], 2301)
            self.assertEqual(result["paired_outcomes"], {"PASS/UNKNOWN": 1})
            self.assertEqual(result["cases"][1]["auto_status"], "NOT_RUN")
            self.assertEqual(result["cases"][1]["itp_status"], "NOT_RUN")
            self.assertEqual(result["native_executions"], 2)

    def test_itp_fallback_only_receives_unresolved_original_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / "native"
            artifact = root / "raw.json"
            artifact.write_text("{}")
            cases = [
                {
                    "id": k,
                    "status": "UNKNOWN",
                    "stdout": str(artifact),
                    "vc": {"manifest": str(artifact), "files": {}},
                }
                for k in ("ok", "bad", "pending", "broken")
            ]
            raw.write_text(
                json.dumps({"schema": "qcp-spectest-report/v1", "results": cases})
            )
            common = [
                "--native-report",
                str(raw),
                "--itp-fallback",
                "--itp-replay-only",
            ]
            selected = {r["id"] for r in cases}
            auto = {
                "ok": "PASS",
                "bad": "FAIL",
                "pending": "UNKNOWN",
                "broken": "ERROR",
            }

            def worker(route, args, native, output, subset, cases, digest):
                self.assertEqual(native, raw)
                self.assertEqual(subset, selected if route == "auto" else {"pending"})
                result = auto if route == "auto" else {"pending": "PASS"}
                return route, {"status": "COMPLETED"}, result

            with (
                patch("spectest.routes.route_case_ids", return_value=selected),
                patch("spectest.routes.run_backend", side_effect=worker) as run,
                patch("sys.stdout", new_callable=io.StringIO),
            ):
                self.assertEqual(
                    routes_cli([*common, "--output-dir", str(root / "a")]), 0
                )
                result = json.loads((root / "a/routes.json").read_text())
                self.assertEqual(
                    [r["final_status"] for r in result["cases"]],
                    ["PASS", "FAIL", "PASS", "ERROR"],
                )
                self.assertEqual(run.call_count, 2)
                auto["pending"] = "PASS"
                self.assertEqual(
                    routes_cli([*common, "--output-dir", str(root / "b")]), 0
                )
                self.assertEqual(run.call_count, 3)

    def test_checker_costs_include_failed_attempts_and_count_kernel_separately(self):
        agent = {
            "attempts": [
                {
                    "check": {
                        "stages": [
                            {
                                "stage": label,
                                "wall_seconds": wall,
                                "resources": {"max_process_rss_kib": rss},
                            }
                            for label, wall, rss in seq
                        ]
                    }
                }
                for seq in [
                    [("compile_Candidate.v", 2, 10)],
                    [("compile_Candidate.v", 3, 11), ("kernel_replay", 4, 12)],
                ]
            ]
        }
        costs = proof_costs(agent)
        self.assertEqual(
            costs["coq"], {"wall_seconds": 5, "max_process_rss_kib": 11, "steps": 2}
        )
        self.assertEqual(costs["kernel"]["wall_seconds"], 4)


class ResidualITPTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.output = root / "fallback"
        self.source = root / "auto.json"
        self.goal = root / "goal.v"
        self.goal.write_text(
            "Definition entry : Prop := True.\nDefinition result : Prop := True.\n"
            "Module Type VC_Correct.\nAxiom proof_of_entry : entry.\n"
            "Axiom proof_of_result : result.\nEnd VC_Correct.\n"
        )
        runtime = root / "SeparationLogic"
        runtime.mkdir()
        (runtime / "_CoqProject").write_text("")
        source = root / "f.c"
        source.write_text("void f(void) {}")
        manifest = root / "manifest.json"
        vc = dict(
            schema="qcp-spectest-vc-manifest/v1", function="f", case_id="pending",
            files={"goal": str(self.goal)}, immutable_sha256={"goal": fingerprint(self.goal)},
            source=str(source), qcip_root=str(root), coq_dependencies=[], status="residual",
            residual_goals=["proof_of_result"],
        )
        manifest.write_text(json.dumps(vc))
        raw = root / "stdout.json"
        raw.write_text("{}")
        self.pending = dict(
            id="pending", status="UNKNOWN", reason="residual_vc_requires_proof",
            scope="execution", execution_completed=True, instance={"complete": True},
            generated_source_sha256=fingerprint(source),
            execution_semantics="inline-preserve/v1", stdout=str(raw),
            phases=dict(precondition="SAT", execution="PASS", safety="PASS",
                        postcondition="UNKNOWN", annotations="NOT_RUN"),
            preconditions=[dict(goal="entry", status="SAT")],
            vc=dict(vc, manifest=str(manifest)), residual_vcs=vc["residual_goals"],
            auto_route=dict(decision_goals=vc["residual_goals"], results=[]),
        )
        self.report = dict(
            schema="qcp-spectest-auto-route/v1", function="f", report=str(self.source),
            source=str(source), provenance=dict.fromkeys(
                ("source_sha256", "binary_sha256", "included_source_sha256"), fingerprint(source)
            ),
            results=[self.pending, dict(self.pending, id="done", status="PASS"),
                     dict(self.pending, id="blocked", instance={"complete": False})],
            summary={}, vc_policy={"binding": "concrete-entry"},
        )
        self.source.write_text(json.dumps(self.report))

    def test_replay_only_preserves_missing_proof_and_auto_record(self):
        original = self.source.read_bytes()
        stats, verdicts = run_residual_itp(
            self.report, self.output, proof_cache=self.output.parent / "empty"
        )
        self.assertEqual(stats["status"], "COMPLETED", stats)
        self.assertEqual(stats["candidate_policy"], "replay_only")
        self.assertEqual(stats["model_calls"], 0)
        self.assertEqual(stats["missing_candidates"], ["pending"])
        self.assertEqual(verdicts, {"pending": "UNKNOWN"})
        self.assertEqual(self.source.read_bytes(), original)
        snapshot = self.output / "itp/proof/automatic.json"
        self.assertEqual(json.loads(snapshot.read_bytes()), self.report)

    def test_no_residual_means_no_worker(self):
        self.pending["auto_route"]["decision_goals"] = []
        with patch("spectest.routes.measure") as worker:
            self.assertEqual(run_residual_itp(self.report, self.output),
                             ({"status": "NOT_RUN"}, {}))
            worker.assert_not_called()

    @unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION") == "1",
                         "set TESPEC_COQ_INTEGRATION=1 for real kernel checks")
    def test_cached_proof_checked_against_the_original_goals(self):
        from spectest.proof_reuse import proof_key
        from spectest.run_certificates import prepare_run_certificates

        folder = self.output.parent / "prepare"
        request = prepare_run_certificates(self.source, folder, decision_only=True)
        bundle = json.loads(Path(request["editable"][0]).with_name("manifest.json").read_bytes())
        key = proof_key(bundle, self.report, self.pending)
        (folder / (key + ".v")).write_text(
            "Require Import Goal. Module Proofs.\n"
            "Lemma proof_of_entry : Goal.entry. Proof. exact I. Qed.\n"
            "Lemma proof_of_result : Goal.result. Proof. exact I. Qed.\nEnd Proofs.\n"
        )
        stats, verdicts = run_residual_itp(self.report, self.output, proof_cache=folder)
        self.assertEqual(verdicts, {"pending": "PASS"}, stats)
        self.assertEqual(stats["model_calls"], 0)
        self.assertEqual(stats["checker_stages"]["kernel"]["steps"], 1)
        self.assertEqual(self.pending["status"], "UNKNOWN")

    def test_reject_worker_errors_and_unchecked_verdicts(self):
        for failure in ("failed", "unchecked", "changed"):
            with self.subTest(failure=failure):
                def worker(command, meter):
                    self.assertIn("--replay-only", command)
                    self.assertEqual(command[-2:], ["--only-case", "pending"])
                    self.assertIn(str(self.source.resolve()), command)
                    if failure == "failed":
                        return {"exit_code": 2}
                    branch = copy.deepcopy(self.report)
                    branch["proof_completion"] = dict(
                        agent=dict(tokens=0, agent_invocations=0, wall_seconds=0, attempts=[])
                    )
                    if failure == "unchecked":
                        branch["results"][0]["status"] = "PASS"
                    else:
                        self.goal.write_text("changed")
                    folder = self.output / failure / "itp/proof"
                    folder.mkdir(parents=True)
                    (folder / "report.json").write_text(json.dumps(branch))
                    return {"exit_code": 1}

                with patch("spectest.routes.measure", side_effect=worker):
                    stats, verdicts = run_residual_itp(self.report, self.output / failure)
                self.assertEqual(stats["status"], "BACKEND_ERROR", stats)
                self.assertEqual(verdicts, {"pending": "ERROR"})
