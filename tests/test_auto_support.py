"""A native spatial lemma is a separate obligation, never a validity oracle."""

import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import z3

from spectest.auto_route import run_auto
from spectest.auto_support import assess
from spectest.core import bundled_qcip_root
from tests.test_auto_backend import PRE, annotation_artifacts, sample


class SupportTests(unittest.TestCase):
    def case(self, *, wrapped=False, invalid=False):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        case, raw = sample(PRE)
        name = "read_partial_solve_wit_3_branch"
        pure = name + "_pure"
        aux = name + "_aux"
        vc = case["vc_results"][0]
        if wrapped:
            vc.update(kind="partial_solve", proof_roots=[pure])
        target = vc["proof_roots"][0]
        case.update(instance={"complete": True}, residual_vcs=["proof_of_" + target])
        annotation_artifacts(case, raw, root)
        case["stdout"] = str(root / "native.json")
        Path(case["stdout"]).write_text(json.dumps(raw))
        manifest = case["vc"]
        manifest.update(
            runtime_dependencies=[],
            generated_coq_dependencies=[],
            qcip_root=str(bundled_qcip_root()),
        )
        post = "8" if invalid else "7"
        body = f"4096 # Int |-> 7 |-- 4096 # Int |-> {post}"
        decls = (
            f"Definition {aux} := {body}.\nDefinition {name} := {pure} -> {aux}."
            if wrapped
            else f"Definition {name} := {body}."
        )
        self.write(
            case,
            "goal",
            f"""From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
Definition {target} := 4096 # Int |-> 7 |-- 4096 # Int |-> 7.
{decls}
Module Type VC_Correct.
Axiom proof_of_{target} : {target}.
Axiom proof_of_{name} : {name}.
End VC_Correct.
""",
        )
        self.write(
            case, "proof_auto", f"Lemma proof_of_{name} : {name}.\nProof. Abort."
        )
        return case

    def write(self, case, key, text):
        m = case["vc"]
        p = Path(m["files"][key])
        p.write_text(text)
        m["immutable_sha256"][key] = hashlib.sha256(p.read_bytes()).hexdigest()
        Path(m["manifest"]).write_text(json.dumps(m))

    def test_native_and_wrapped_spatial_targets_are_checked_separately(self):
        for wrapped in (False, True):
            case = self.case(wrapped=wrapped)
            with patch(
                "spectest.auto_support.finite_roots", return_value=[z3.BoolVal(True)]
            ) as project:
                result = assess(case)
            (spatial,) = result["mapping"]["spatial"]
            self.assertEqual(spatial["root"], "read_partial_solve_wit_3_branch")
            self.assertEqual(
                spatial["target"], spatial["root"] + ("_aux" if wrapped else "")
            )
            self.assertEqual(project.call_args.kwargs["groups"], [[spatial["target"]]])
            self.assertEqual(result["decisions"], ["unsat", "sat"])
            self.assertEqual(result["status"], "SUPPORTED")
            self.assertEqual(case["status"], "UNKNOWN")

    def test_tampering_missing_proof_or_disconnected_auxiliary_fails_closed(self):
        for error in ("hash", "wrong_aux", "no_owner", "no_declaration"):
            case = self.case(wrapped=True)
            m = case["vc"]
            if error == "hash":
                Path(m["files"]["proof_auto"]).write_text("")
            elif error == "wrong_aux":
                self.write(
                    case,
                    "goal",
                    Path(m["files"]["goal"]).read_text().replace("_pure ->", "_aux ->"),
                )
            elif error == "no_owner":
                case["vc_results"][0]["proof_roots"] = []
            else:
                self.write(case, "proof_auto", "")
            with patch("spectest.auto_support.finite_roots") as project:
                result = assess(case)
            self.assertEqual(result["status"], "INCOMPLETE")
            self.assertEqual(result["reason"], "unmapped_interface")
            self.assertFalse(result["replay"])
            project.assert_not_called()

    def test_projection_limits_and_unhandled_terms_retain_the_root(self):
        case = self.case()
        for exc, expected in (
            (
                subprocess.TimeoutExpired("coqc", 2, output=b"ROOT_0\n"),
                "RESOURCE_LIMIT",
            ),
            (
                subprocess.CalledProcessError(
                    1,
                    "coqc",
                    output=b"ROOT_0\n",
                    stderr=b"Error: unsupported proposition (forall n, Q n)",
                ),
                "UNSUPPORTED",
            ),
        ):
            with patch("spectest.auto_support.finite_roots", side_effect=exc):
                result = assess(case)
            self.assertEqual(result["status"], expected)
            self.assertEqual(result["root"], "read_partial_solve_wit_3_branch")
            self.assertFalse(result["replay"])

    def test_projection_budget_reports_actual_source_size_and_root_count(self):
        case = self.case()
        source = Path(case["vc"]["files"]["goal"]).read_text() + " " * 131072
        self.write(case, "goal", source)
        result = assess(case)
        self.assertEqual(result["status"], "RESOURCE_LIMIT")
        self.assertEqual(result["reason"], "projection_budget")
        self.assertEqual(result["detail"], f"goal_bytes={len(source)}/131072 roots=1/64")
        self.assertFalse(result["replay"])

    def test_remaining_quantifier_stops_entire_batch_before_smt(self):
        case = self.case()
        x = z3.Int("unknown_address")
        with (
            patch(
                "spectest.auto_support.finite_roots",
                return_value=[z3.Exists([x], x > 0)],
            ),
            patch("spectest.auto_support.z3.Solver") as solver,
        ):
            result = assess(case)
        self.assertEqual(result["status"], "UNSUPPORTED")
        self.assertEqual(result["reason"], "residual_quantifier")
        self.assertEqual(result["root"], "read_partial_solve_wit_3_branch")
        self.assertFalse(result["replay"])
        self.assertIsNone(result["fragment"])
        solver.assert_not_called()

    def test_timeout_does_not_erase_structural_admission_or_the_other_query(self):
        case = self.case()
        with (
            patch(
                "spectest.auto_support.finite_roots", return_value=[z3.BoolVal(False)]
            ),
            patch("spectest.auto_support.z3.Solver") as solver,
        ):
            solver.return_value.check.side_effect = [z3.unsat, z3.unknown]
            solver.return_value.reason_unknown.return_value = "timeout"
            result = assess(case)
        self.assertEqual(result["status"], "RESOURCE_LIMIT")
        self.assertEqual(result["fragment"], "finite_linear")
        self.assertEqual(result["decisions"], ["unsat", "unknown"])
        self.assertEqual(result["unresolved"], [{"query": 1, "reason": "timeout"}])

    def test_auto_reports_admission_even_when_no_residual_is_scheduled(self):
        case = self.case()
        report = {
            "schema": "qcp-spectest-report/v1",
            "function": "read",
            "results": [case],
        }
        with (
            tempfile.TemporaryDirectory() as d,
            patch(
                "spectest.auto_support.finite_roots", return_value=[z3.BoolVal(False)]
            ),
        ):
            result = run_auto(report, Path(d) / "auto", only_case_ids=set())
            self.assertEqual(result["summary"]["support"], {"SUPPORTED": 1})
            item = json.loads(Path(result["report"]).read_bytes())["results"][0]
            self.assertEqual(item["support"]["replay"], {"unsat": 2})
            self.assertNotIn("support", case)

    @unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION"), "requires Rocq")
    def test_original_target_with_changed_cell_has_a_countermodel(self):
        for wrapped in (False, True):
            for invalid in (False, True):
                result = assess(self.case(wrapped=wrapped, invalid=invalid))
                self.assertEqual(result["status"], "SUPPORTED", result)
                self.assertEqual(
                    result["decisions"], ["unsat", "sat" if invalid else "unsat"]
                )
