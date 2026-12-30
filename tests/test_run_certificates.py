"""Run reconciliation must not turn incomplete execution into proof success."""

import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from spectest.certificates import digest
from spectest.core import JobError
from spectest.run_certificates import prepare_run_certificates, check_run_certificates


class RunCertificateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        runtime = self.root / "runtime/SeparationLogic"
        runtime.mkdir(parents=True)
        (runtime / "_CoqProject").write_text("")
        goal = self.root / "goal.v"
        goal.write_text(
            "Definition entry : Prop := True.\nDefinition result : Prop := True.\n"
            "Module Type VC_Correct.\nAxiom proof_of_entry : entry.\n"
            "Axiom proof_of_result : result.\nEnd VC_Correct.\n"
        )
        self.vc = dict(
            schema="qcp-spectest-vc-manifest/v1",
            case_id="x",
            function="f",
            files={"goal": str(goal)},
            immutable_sha256={"goal": digest(goal)},
            qcip_root=str(runtime.parent),
            coq_dependencies=[],
            status="residual",
            residual_goals=[
                "proof_of_result",
                "proof_of_result_split_goal_1",
                "proof_of_result_split_goal_spatial",
            ],
        )
        manifest = self.root / "vc.json"
        manifest.write_text(json.dumps(self.vc))
        self.case = dict(
            id="x",
            status="UNKNOWN",
            overall="UNKNOWN",
            test_result="UNKNOWN",
            satisfied=None,
            reason="residual_vc_requires_proof",
            scope="execution",
            execution_completed=True,
            execution_semantics="inline-preserve/v1",
            executor_error=None,
            phases=dict(
                precondition="SAT",
                safety="PASS",
                postcondition="UNKNOWN",
                annotations="NOT_RUN",
                execution="PASS",
            ),
            preconditions=[dict(goal="entry", status="SAT")],
            residual_vcs=self.vc["residual_goals"],
            vc=dict(self.vc, manifest=str(manifest)),
        )

    def prepare(self, cases=None, refute=None, refute_vcs=None):
        automatic = self.root / "automatic.json"
        automatic.write_text(
            json.dumps(
                dict(
                    schema="qcp-spectest-report/v1",
                    function="f",
                    results=cases or [self.case],
                    summary={},
                    itp_vcs=[dict(case_id=case["id"], function="f",
                                  manifest=case.get("vc", {}).get("manifest"),
                                  goals=list(case.get("residual_vcs", [])))
                             for case in cases or [self.case]],
                )
            )
        )
        return prepare_run_certificates(
            automatic, self.root / "proof", refute_preconditions=refute, refute_vcs=refute_vcs
        )

    def check(self, request, status="PASS", refuted_goal=None):
        with patch(
            "spectest.run_certificates.check_certificate",
            return_value=dict(
                status="UNKNOWN" if status == "NEGATIVE_PROOF" else status,
                proof_status="VALID" if status == "NEGATIVE_PROOF" else "UNKNOWN",
                polarity="negative" if status == "NEGATIVE_PROOF" else "positive",
                duration_seconds=1,
                refuted_goal=refuted_goal,
            ),
        ) as checker:
            result = check_run_certificates(
                Path(request["manifest"]), request["manifest_sha256"]
            )
            return result, checker.call_count

    def _assert_original_manifest(self, case):
        manifest = dict(case["vc"])
        path = Path(manifest.pop("manifest"))
        self.assertTrue(path.is_file())
        self.assertEqual(json.loads(path.read_bytes()), manifest)

    def test_dll_entry_task_preserves_automatic_vcs_and_original_manifest(self):
        from spectest.core import run_job

        repo = Path(__file__).resolve().parents[1]
        variant = repo / "benchmark/programs/dll_add/variants/qcp_existing_ca69c364e8e3c06211ef"
        job = self.root / "dll.json"
        job.write_text(json.dumps({
            "source": str(variant / "qcp/dll_add_orig.qcp.c"), "function": "add",
            "binds": [{"id": "head_one_successor", "args": {"element": 7, "n": 4096},
                       "values": {"h": 10, "p": 0, "q": 12288, "ll": [], "lr": [20]}}],
            "qcp": {"binary": str(repo / "bin/tespec-symexec"), "execution_strategy": "modular",
                    "architecture_bits": 32, "call_vc": True, "assertion_vc": True,
                    "include_dirs": [str(repo / "runtime/qcip/QCP_examples/QCP_demos_human"),
                                     str(repo / "arxiv/benchmark-support/selection/qcp-migration/supplemental/dll_add_orig")]},
        }))
        auto = run_job(job, self.root / "run", backend="native")
        case = auto["results"][0]
        self.assertEqual(case["status"], "PASS", case["reason"])
        self.assertEqual(case["precondition_result"], "SAT")
        self.assertTrue(case["execution_completed"])
        # Modular execution observes the two nodes before continuing symbolically.
        instance = case["instance"]
        self.assertTrue(instance["entry_confirmed"])
        self.assertTrue(instance["entry_only"])
        self.assertFalse(instance["complete"])
        self.assertIsNone(instance["final_memory"])
        self.assertIsNone(instance["return_value"])
        self.assertCountEqual(
            [(c["address"], c["type"], c["value"]) for c in instance["initial_memory"]],
            [(4096, "signed int", 10), (4100, "PTR", 0), (4104, "PTR", 12288),
             (12288, "signed int", 20), (12292, "PTR", 4096), (12296, "PTR", 0)],
        )
        self.assertCountEqual(
            [(vc["kind"], vc["status"]) for vc in case["vc_results"]],
            [("safety", "VALID")] * 6 + [("return", "VALID")],
        )
        self.assertEqual(case["vc"]["status"], "auto_proved")
        self.assertEqual(case["vc"]["residual_goals"], [])
        self.assertEqual(auto["itp_vcs"], [])
        self._assert_original_manifest(case)

    def test_opaque_entry_preserves_residual_vc_without_scheduling_itp(self):
        from spectest.core import run_job

        repo = Path(__file__).resolve().parents[1]
        source = self.root / "opaque.c"
        source.write_text(
            "/*@ Extern Coq (opaque : Z -> Assertion) */\n"
            "int read_cell(int *p) /*@ Require opaque(p) Ensure opaque(p) */ "
            "{ return *p; }\n"
        )
        job = self.root / "opaque.json"
        job.write_text(json.dumps({
            "source": str(source), "function": "read_cell",
            "binds": [{"id": "blocked", "args": {"p": 4096}}],
            "qcp": {"binary": str(repo / "bin/tespec-symexec"), "execution": "modular"},
        }))
        auto = run_job(job, self.root / "run", backend="native")
        case = auto["results"][0]
        # A proof of satisfiability cannot substitute for observing the
        # initial heap and running the previously blocked continuation.
        self.assertEqual(case["status"], "UNKNOWN")
        self.assertEqual(case["reason"], "concrete_entry_unavailable", case)
        self.assertFalse(case["instance"].get("entry_confirmed"))
        self.assertFalse(case["execution_completed"])
        self.assertEqual(auto["itp_vcs"], [])
        self.assertIn("proof_of_read_cell_precondition_wit_1", case["vc"]["residual_goals"])
        self._assert_original_manifest(case)

    def test_partial_decision_requires_matching_auto_receipt(self):
        from spectest.core import run_job
        from spectest.run_certificates import _decision_binding

        repo = Path(__file__).resolve().parents[1]
        source = self.root / "cells.c"
        source.write_text(
            '#include "verification_stdlib.h"\n#include "int_array_def.h"\n'
            'int f(int *p) /*@ With xs Require IntArray::full(p,2,xs) '
            'Ensure IntArray::full_shape(p,2) */ { int i=0; '
            '/*@ Inv 0 <= i && i <= 2 && p == p@pre && IntArray::full(p,2,xs) */ '
            'while(i<2) {i++;} return 0; }\n'
        )
        job = self.root / "cells.json"
        job.write_text(json.dumps({
            "source": str(source), "function": "f",
            "binds": [{"id": "cells", "args": {"p": 4096}, "values": {"xs": [7, 9]}}],
            "qcp": {"binary": str(repo / "bin/tespec-symexec"), "execution": "modular",
                    "include_dirs": [str(repo / "runtime/qcip/QCP_examples/QCP_demos_human")]},
        }))
        case = run_job(job, self.root / "run")["results"][0]
        self.assertIsNotNone(_decision_binding(case))
        changed = next(row for row in case["vc_results"] if row.get("original_status") == "UNKNOWN")
        self.assertEqual(changed["status"], "VALID")
        path = Path(changed["auto_decision"]["artifact"])
        receipt = json.loads(path.read_bytes())
        missing = copy.deepcopy(case)
        missing["vc_results"][changed["auto_decision"]["vc_index"]].pop("auto_decision")
        self.assertIsNone(_decision_binding(missing))
        wrong_hash = copy.deepcopy(case)
        wrong_hash["auto_route"]["executor_sha256"] = "0" * 64
        self.assertIsNone(_decision_binding(wrong_hash))
        for error in ("old_goal", "other_layout", "other_index", "opposite_result", "missing"):
            with self.subTest(error=error):
                edited = copy.deepcopy(receipt)
                if error == "old_goal":
                    edited["input"]["vc"]["goal"] = "different original obligation"
                elif error == "other_layout":
                    edited["input"]["layout"]["architecture_bits"] = 64
                elif error == "other_index":
                    edited["vc_index"] += 1
                elif error == "opposite_result":
                    edited["solver_result"] = "sat"
                path.write_text(json.dumps(edited))
                if error == "missing":
                    path.unlink()
                self.assertIsNone(_decision_binding(case))

    def test_kernel_receipt_covers_only_its_checked_original_roots(self):
        from spectest.auto_vc import _refine_records
        from spectest.run_certificates import _checked_refinements

        native = [
            dict(kind="return", status="UNKNOWN", proof_roots=[name])
            for name in ("result", "open")
        ]
        stdout = b"raw"
        manifest = Path(self.case["vc"]["manifest"])
        program = "Lemma checked_0 : result. Proof. exact I. Qed."
        checked = dict(
            status="VALID", supported=True, reason="original_decide_kernel_checked",
            certificate="KERNEL_CHECKED", decision_backend="auto-decide",
            proof_roots=["result"], goal_sha256=self.vc["immutable_sha256"]["goal"],
            manifest_sha256=digest(manifest), compiler={"sha256": "7" * 64},
            proof_program=program, proof_program_sha256=hashlib.sha256(program.encode()).hexdigest(),
            assumptions=[],
        )

        def accepted(**changes):
            # Regenerate both receipt and summary hashes so that the semantic
            # checks, rather than a stale outer digest, must reject a mismatch.
            decisions = iter([dict(checked, **changes), dict(status="UNKNOWN", reason="open")])
            summary = self.root / "summary.json"
            info = dict(summary=str(summary), results=[], executor_sha256=hashlib.sha256(stdout).hexdigest())
            records = _refine_records(
                native, {}, self.root, 100, lambda *_: next(decisions), info
            )
            summary.write_text(json.dumps(info))
            case = dict(self.case, auto_route=info, target_layout={})
            return _checked_refinements(case, stdout, native, records)

        self.assertTrue(accepted())
        self.assertTrue(accepted(batch_roots=["result", "open"]))
        for changes in (
            dict(proof_roots=["open"], batch_roots=["result", "open"]),
            dict(batch_roots=["open"]),
            dict(batch_roots=["result", "foreign"]),
            dict(goal_sha256="0" * 64),
            dict(manifest_sha256="0" * 64),
            dict(proof_program="other proof"),
            dict(reason="original_refutation_kernel_checked"),
            dict(decision_backend="other"),
            dict(assumptions=["Foreign.trust_me"]),
            dict(checked_layout_sizes=[dict(identity="forged", alias="ghost", bytes=1)]),
            dict(solver_result="unsat"),
        ):
            with self.subTest(changes=changes):
                self.assertFalse(accepted(**changes))

    def test_decision_full_fallback_preserves_unmapped_unknown_diagnostic(self):
        self.case["vc_results"] = [{"kind": "return", "status": "UNKNOWN"}]
        self.prepare()
        request = prepare_run_certificates(self.root / "automatic.json",
                                           self.root / "decision", decision_only=True)
        updated = self.check(request)[0]["results"][0]
        self.assertEqual(updated["status"], "PASS")
        self.assertEqual(updated["vc_results"], self.case["vc_results"])
        self.assertEqual(updated["evidence"]["certificate"], "CHECKED_COMPLETE_VC_GROUP")

    def test_complete_original_group_resolves_split_goals_and_preserves_skipped_annotations(
        self,
    ):
        request = self.prepare()
        result, calls = self.check(request)
        self.assertEqual(calls, 1)
        self.assertEqual(result["results"][0]["status"], "PASS")
        self.assertEqual(result["results"][0]["phases"]["annotations"], "NOT_RUN")
        self.assertEqual(result["summary"]["PASS"], 1)
        self.assertEqual(result["itp_vcs"], [])

    def test_unrecognized_split_goal_does_not_gain_parent_coverage(self):
        self.case["residual_vcs"].append("proof_of_result_split_goal_arbitrary")
        Path(self.case["vc"]["manifest"]).write_text(json.dumps(self.vc))
        with self.assertRaisesRegex(
            JobError, "cover initial satisfiability and residual VCs"
        ):
            self.prepare()

    def test_spatial_split_requires_existing_original_parent(self):
        self.case["residual_vcs"].append("proof_of_missing_split_goal_spatial")
        Path(self.case["vc"]["manifest"]).write_text(json.dumps(self.vc))
        with self.assertRaisesRegex(
            JobError, "cover initial satisfiability and residual VCs"
        ):
            self.prepare()

    def test_original_goal_with_split_suffix_keeps_exact_coverage(self):
        from spectest.run_certificates import _residual_covered

        self.assertTrue(
            _residual_covered(
                "proof_of_named_split_goal_spatial",
                {"proof_of_named_split_goal_spatial"},
            )
        )
        self.assertFalse(_residual_covered("proof_of_named_split_goal_spatial", set()))

    def test_incomplete_execution_never_enters_proof_completion(self):
        self.case["execution_completed"] = False
        request = self.prepare()
        result, calls = self.check(request)
        self.assertFalse(request["proof_required"])
        self.assertEqual(calls, 0)
        self.assertEqual(result["results"][0]["status"], "UNKNOWN")

    def test_missing_initial_satisfiability_cannot_certify_run(self):
        self.case["preconditions"] = []
        with self.assertRaisesRegex(JobError, "initial satisfiability"):
            self.prepare()

    @unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION") == "1",
                         "set TESPEC_COQ_INTEGRATION=1 for real kernel checks")
    def test_kernel_checked_refutation_preserves_unknown_without_reachability(self):
        goal = Path(self.vc["files"]["goal"])
        goal.write_text(
            "Definition entry : Prop := True.\nDefinition result : Prop := False.\n"
            "Definition unresolved : Prop := True.\nModule Type VC_Correct.\n"
            "Axiom proof_of_entry : entry.\nAxiom proof_of_result : result.\n"
            "Axiom proof_of_unresolved : unresolved.\nEnd VC_Correct.\n"
        )
        self.vc["immutable_sha256"]["goal"] = digest(goal)
        self.vc["residual_goals"].append("proof_of_unresolved")
        Path(self.case["vc"]["manifest"]).write_text(json.dumps(self.vc))
        request = self.prepare(refute_vcs={"x": "proof_of_result"})
        Path(request["editable"][0]).write_text(
            "Require Import Goal. Module Proofs.\n"
            "Lemma proof_of_result : ~ Goal.result.\n"
            "Proof. intro H. exact H. Qed. End Proofs.\n"
        )
        frozen = Path(request["manifest"]).parent / "automatic.json"
        original_manifest = Path(self.case["vc"]["manifest"])
        frozen_before, manifest_before = frozen.read_bytes(), original_manifest.read_bytes()
        result = check_run_certificates(Path(request["manifest"]), request["manifest_sha256"])
        case = result["results"][0]
        self.assertEqual(case["test_result"], "UNKNOWN", result)
        self.assertEqual(case["residual_vcs"], ["proof_of_unresolved"])
        self.assertEqual(result["itp_vcs"], [dict(
            case_id="x", function="f", manifest=str(original_manifest),
            goals=["proof_of_unresolved"],
        )])
        self.assertEqual(frozen.read_bytes(), frozen_before)
        self.assertEqual(original_manifest.read_bytes(), manifest_before)
        audit = result["proof_completion"]["certificates"][0]["certificate"]
        self.assertEqual(audit["vc_status"], "INVALID", audit)
        self.assertEqual(audit["stages"][-1]["stage"], "kernel_replay", audit)

    @unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION") == "1",
                         "set TESPEC_COQ_INTEGRATION=1 for real kernel checks")
    def test_entry_unsat_does_not_require_proofs_of_other_obligations(self):
        goal = Path(self.vc["files"]["goal"])
        goal.write_text(goal.read_text().replace(":= True", ":= False"))
        self.vc["immutable_sha256"]["goal"] = digest(goal)
        Path(self.case["vc"]["manifest"]).write_text(json.dumps(self.vc))
        self.unresolved_entry()
        request = self.prepare(refute={"x"})
        Path(request["editable"][0]).write_text(
            "Require Import Goal. Module Proofs. "
            "Lemma proof_of_entry : ~ Goal.entry. "
            "Proof. intro H. exact H. Qed. End Proofs."
        )
        result = check_run_certificates(Path(request["manifest"]), request["manifest_sha256"])
        case = result["results"][0]
        self.assertEqual(case["precondition_result"], "UNSAT", result)
        self.assertEqual(case["test_result"], "FAIL", result)
        self.assertEqual(case["phases"]["postcondition"], "UNKNOWN", result)

    @unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION") == "1",
                         "set TESPEC_COQ_INTEGRATION=1 for real kernel checks")
    def test_agent_judgement_routes_to_checked_negative_proof(self):
        goal = Path(self.vc["files"]["goal"])
        goal.write_text(goal.read_text().replace("result : Prop := True", "result : Prop := False"))
        self.vc["immutable_sha256"]["goal"] = digest(goal)
        Path(self.case["vc"]["manifest"]).write_text(json.dumps(self.vc))
        automatic = self.root / "automatic.json"
        automatic.write_text(json.dumps({
            "schema": "qcp-spectest-report/v1", "function": "f",
            "results": [self.case], "summary": {}, "itp_vcs": [{"case_id": "x"}],
        }))
        agent = self.root / "proof-agent.py"
        agent.write_text(
            "import json,re,sys\nfrom pathlib import Path\n"
            "prompt=sys.stdin.read()\n"
            "if 'Optional routing plan:' in prompt:\n"
            " path=re.search(r'Optional routing plan: (.+?) with JSON',prompt).group(1)\n"
            " Path(path).write_text(json.dumps({'refute_vcs':{'x':'proof_of_result'}}))\n"
            "else:\n"
            " paths=json.loads(re.search(r'Candidates: (\\[.*\\])',prompt).group(1))\n"
            " Path(paths[0]).write_text('Require Import Goal. Module Proofs. '"
            "'Lemma proof_of_result : ~ Goal.result. Proof. intro H. exact H. Qed. End Proofs.')\n"
        )
        script = Path(__file__).resolve().parents[1] / "skills/qcp-spec-test/scripts/proof-controller.py"
        completed = subprocess.run([
            sys.executable, str(script), str(automatic), "--output", str(self.root / "controller"),
            "--agent-command", sys.executable, str(agent),
        ], capture_output=True, text=True, timeout=90)
        self.assertEqual(completed.returncode, 1, completed.stderr)
        self.assertTrue(completed.stdout.strip(), completed.stderr)
        final = json.loads(Path(json.loads(completed.stdout)["report"]).read_text())
        self.assertEqual(final["results"][0]["test_result"], "UNKNOWN", final)
        self.assertEqual(len(final["proof_completion"]["agent"]["attempts"]), 2)
        certificate = final["proof_completion"]["certificates"][0]["certificate"]
        self.assertEqual(certificate["vc_status"], "INVALID", certificate)
        self.assertEqual(certificate["stages"][-1]["stage"], "kernel_replay", certificate)

    def test_selected_refutation_requires_reachability_before_execution_fail(self):
        request = self.prepare(refute_vcs={"x": "proof_of_result"})
        candidate = Path(request["editable"][0]).read_text()
        self.assertIn("proof_of_result : ~ Goal.result.", candidate)
        self.assertNotIn("proof_of_entry :", candidate)
        result, calls = self.check(request, "NEGATIVE_PROOF", "proof_of_result")
        case = result["results"][0]
        self.assertEqual(calls, 1)
        self.assertEqual(case["test_result"], "UNKNOWN")
        self.assertIsNone(case["satisfied"])
        self.assertEqual(result["summary"]["FAIL"], 0)
        self.assertEqual(case["evidence"]["execution_counterexample"], "NOT_ESTABLISHED")
        self.assertTrue(any(v["status"] == "INVALID" for v in case["vc_results"]))

    def test_partial_refutation_updates_only_its_case_pending_goals(self):
        self.case["residual_vcs"].append("proof_of_pending")
        Path(self.case["vc"]["manifest"]).write_text(json.dumps(self.vc))
        other = copy.deepcopy(self.case)
        other.update(id="y", status="ERROR", reason="qcp_execution_error")
        other["residual_vcs"] = ["proof_of_other"]
        request = self.prepare([self.case, other], refute_vcs={"x": "proof_of_result"})
        result, _ = self.check(request, "NEGATIVE_PROOF", "proof_of_result")
        self.assertEqual([v["goals"] for v in result["itp_vcs"]],
                         [["proof_of_pending"], ["proof_of_other"]])
        self.assertEqual([c["status"] for c in result["results"]], ["UNKNOWN", "ERROR"])
        self.assertTrue(all(v["manifest"] == self.case["vc"]["manifest"]
                            for v in result["itp_vcs"]))

    def test_failed_refutation_keeps_all_pending_goals(self):
        before = list(self.case["residual_vcs"])
        result, _ = self.check(self.prepare(refute_vcs={"x": "proof_of_result"}), "UNKNOWN")
        self.assertEqual(result["results"][0]["residual_vcs"], before)
        self.assertEqual(result["itp_vcs"][0]["goals"], before)

    def test_refuted_path_with_unknown_entry_cannot_be_execution_failure(self):
        self.unresolved_entry()
        result, _ = self.check(
            self.prepare(refute_vcs={"x": "proof_of_result"}),
            "NEGATIVE_PROOF", "proof_of_result",
        )
        case = result["results"][0]
        self.assertEqual(case["status"], "UNKNOWN")
        self.assertEqual(case["phases"]["precondition"], "UNKNOWN")
        self.assertEqual(case["evidence"]["vc_judgement"], "VC_REFUTED")
        self.assertEqual(result["summary"]["FAIL"], 0)

    def test_unchecked_negative_judgement_remains_unknown(self):
        request = self.prepare(refute_vcs={"x": "proof_of_result"})
        result, _ = self.check(request, "UNKNOWN")
        self.assertEqual(result["results"][0]["status"], "UNKNOWN")

    def test_refuted_vc_is_not_a_reachable_execution_failure(self):
        result, _ = self.check(self.prepare(), "NEGATIVE_PROOF")
        self.assertEqual(result["results"][0]["status"], "UNKNOWN")
        self.assertEqual(result["summary"]["FAIL"], 0)

    def unresolved_entry(self):
        self.case["phases"]["precondition"] = "UNKNOWN"
        self.case["preconditions"][0]["status"] = "UNKNOWN"

    def test_precondition_refutation_checks_negative_statement_and_fails_case(self):
        self.unresolved_entry()
        request = self.prepare(refute={"x"})
        candidate = Path(request["editable"][0]).read_text()
        self.assertIn("proof_of_entry : ~ Goal.entry.", candidate)
        self.assertNotIn("proof_of_result :", candidate)
        result, calls = self.check(request, "NEGATIVE_PROOF", "proof_of_entry")
        self.assertEqual(calls, 1)
        case = result["results"][0]
        self.assertEqual(case["status"], "FAIL")
        self.assertEqual(case["phases"]["precondition"], "UNSAT")
        self.assertEqual(case["preconditions"][0]["proof"], "kernel")
        self.assertEqual(case["evidence"]["initial_domain"], "EMPTY")
        self.assertFalse(case["satisfied"])
        self.assertEqual(case["phases"]["postcondition"], "UNKNOWN")
        self.assertEqual(result["summary"]["INVALID"], 0)
        self.assertEqual(result["summary"]["PASS"], 0)
        self.assertEqual(result["summary"]["FAIL"], 1)
        self.assertEqual(result["itp_vcs"], [])

    def test_explicit_refutation_without_manifest_is_not_silently_skipped(self):
        self.case["phases"]["precondition"] = "UNKNOWN"
        self.case["preconditions"][0]["status"] = "UNKNOWN"
        del self.case["vc"]["manifest"]
        with self.assertRaisesRegex(JobError, "original VC manifest"):
            self.prepare(refute={"x"})
        self.assertFalse((self.root / "proof").exists())

    def test_refutation_cannot_target_already_satisfied_precondition(self):
        with self.assertRaisesRegex(JobError, "unresolved positive Require"):
            self.prepare(refute={"x"})

    def test_refutation_cannot_target_arbitrary_unknown_case(self):
        with self.assertRaisesRegex(JobError, "unknown case"):
            self.prepare(refute={"missing"})

    def test_refutation_of_one_of_multiple_entries_is_not_a_whole_case_unsat(self):
        self.unresolved_entry()
        self.case["preconditions"].append(dict(goal="entry2", status="UNKNOWN"))
        with self.assertRaisesRegex(JobError, "one unresolved"):
            self.prepare(refute={"x"})

    def test_already_negated_entry_vc_cannot_be_double_negated(self):
        self.unresolved_entry()
        self.case["command"] = ["symexec", "--precondition-proof-negation"]
        with self.assertRaisesRegex(JobError, "positive Require"):
            self.prepare(refute={"x"})

    def test_wrong_goal_refutation_is_not_initial_unsat(self):
        self.unresolved_entry()
        result, _ = self.check(
            self.prepare(refute={"x"}), "NEGATIVE_PROOF", "proof_of_result"
        )
        self.assertEqual(result["results"][0]["status"], "UNKNOWN")
        self.assertEqual(result["summary"]["INVALID"], 0)

    def test_positive_certificate_cannot_complete_a_negative_request(self):
        self.unresolved_entry()
        result, _ = self.check(self.prepare(refute={"x"}), "PASS")
        self.assertEqual(result["results"][0]["status"], "UNKNOWN")

    def test_failed_refutation_remains_unknown(self):
        self.unresolved_entry()
        result, _ = self.check(self.prepare(refute={"x"}), "UNKNOWN")
        self.assertEqual(result["results"][0]["status"], "UNKNOWN")

    def test_declaration_unsat_does_not_claim_execution_or_program_violation(self):
        self.unresolved_entry()
        self.case.update(scope="specification-only", execution_completed=False)
        for phase in ("execution", "safety", "postcondition", "annotations"):
            self.case["phases"][phase] = "NOT_RUN"
        result, _ = self.check(
            self.prepare(refute={"x"}), "NEGATIVE_PROOF", "proof_of_entry"
        )
        case = result["results"][0]
        self.assertEqual(case["status"], "FAIL")
        self.assertFalse(case["execution_completed"])
        self.assertTrue(
            all(
                case["phases"][p] == "NOT_RUN"
                for p in ("execution", "safety", "postcondition", "annotations")
            )
        )

    def test_tampered_frozen_report_rejected_before_proof_check(self):
        request = self.prepare()
        (self.root / "proof/automatic.json").write_text("{}")
        with self.assertRaisesRegex(JobError, "frozen automatic report"):
            self.check(request)

    def test_other_cases_keep_their_automatic_verdicts(self):
        other = copy.deepcopy(self.case)
        other.update(id="y", status="ERROR", reason="qcp_execution_error")
        crashed = {**other, "id": "z", "status": "CRASH", "reason": "missing_read_permission"}
        result, calls = self.check(self.prepare([self.case, other, crashed]))
        self.assertEqual(calls, 1)
        self.assertEqual([r["status"] for r in result["results"]], ["PASS", "ERROR", "CRASH"])
        self.assertEqual(result["summary"]["CRASH"], 1)

    def test_unknown_without_residual_vc_stays_unknown(self):
        self.case["residual_vcs"] = []
        result, calls = self.check(self.prepare())
        self.assertEqual(calls, 0)
        self.assertEqual(result["results"][0]["status"], "UNKNOWN")

    def test_declaration_proof_does_not_claim_execution(self):
        self.case.update(scope="specification-only", execution_completed=False)
        self.case["phases"] = dict(
            precondition="UNKNOWN",
            safety="NOT_RUN",
            postcondition="NOT_RUN",
            annotations="NOT_RUN",
            execution="NOT_RUN",
        )
        result, calls = self.check(self.prepare())
        self.assertEqual(calls, 1)
        case = result["results"][0]
        self.assertEqual(case["status"], "PASS")
        self.assertEqual(case["scope"], "specification-only")
        self.assertFalse(case["execution_completed"])
        self.assertEqual(case["phases"]["execution"], "NOT_RUN")

    def test_changed_vc_manifest_cannot_attach_to_automatic_report(self):
        changed = dict(self.vc, function="different")
        (self.root / "vc.json").write_text(json.dumps(changed))
        with self.assertRaisesRegex(JobError, "does not match automatic"):
            self.prepare()


if __name__ == "__main__":
    unittest.main()
