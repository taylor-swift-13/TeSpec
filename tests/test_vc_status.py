"""Path-sensitive validity and test verdicts, exercised through the executor."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from spectest.verdict import _executor_result

BINARY = os.environ.get("SAC_SYMEXEC")


@unittest.skipUnless(BINARY, "set SAC_SYMEXEC to exercise the executor")
class VCStatusTests(unittest.TestCase):
    def run_case(self, require, ensure, body, declarations=""):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "case.c"
            source.write_text(
                declarations + f"\nint sample(int x) /*@ Require {require} "
                f"Ensure {ensure} */ {{ {body} }}"
            )
            run = subprocess.run(
                [
                    BINARY,
                    f"--input-file={source}",
                    "--spec-test-no-expand",
                    "--function=sample",
                    "--Json-output",
                    "--full-auto",
                    "--emit-residual-vc",
                    "--no-strategy-gen",
                    f"--coq-output-dir={root / 'vc'}",
                ],
                capture_output=True,
                text=True, check=False,
                timeout=20,
            )
            payload = json.loads(run.stdout)
            self.assertFalse(payload.get("errormessage"), payload)
            vcs = payload["spec_test"]["vc_results"]
            result = _executor_result(
                run.stdout,
                run.returncode,
                {
                    "status": "generated",
                    "residual_goals": [
                        str(i) for i, v in enumerate(vcs) if v["status"] != "VALID"
                    ],
                },
            )
            return result

    def test_invalid_branch_fails(self):
        r = self.run_case(
            "0<=x && x<=10", "__return>0", "if(x>5) return x+1; else return x-1;"
        )
        self.assertEqual(r["status"], "FAIL", r)
        self.assertFalse(r["satisfied"])
        self.assertEqual(r["precondition_result"], "SAT")
        self.assertEqual(r["test_result"], "FAIL")
        self.assertTrue(any(v["status"] == "INVALID" for v in r["vc_results"]))

    def test_invalid_obligation_wins_over_unresolved_obligation(self):
        r = self.run_case(
            "x==0",
            "mystery(__return)",
            "/*@ Assert x==99 */ return x;",
            "/*@ Extern Coq (mystery : Z -> Prop) */",
        )
        self.assertEqual(r["test_result"], "FAIL", r)
        self.assertTrue(any(v["status"] == "INVALID" for v in r["vc_results"]))
        self.assertTrue(any(v["status"] == "UNKNOWN" for v in r["vc_results"]))

    def test_unreachable_bad_branch_is_not_invalid(self):
        r = self.run_case("x==0", "__return==0", "if(x>5) return 99; else return 0;")
        self.assertEqual(r["status"], "PASS", r)
        self.assertTrue(all(v["status"] == "VALID" for v in r["vc_results"]))

    def test_partial_violation_is_invalid_not_only_total_contradiction(self):
        r = self.run_case("0<=x && x<=10", "__return>5", "return x;")
        self.assertEqual(r["status"], "FAIL", r)

    def test_opaque_goal_stays_unknown(self):
        r = self.run_case(
            "x==0",
            "mystery(__return)",
            "return x;",
            "/*@ Extern Coq (mystery : Z -> Prop) */",
        )
        self.assertEqual(r["status"], "UNKNOWN", r)
        self.assertFalse(any(v["status"] == "INVALID" for v in r["vc_results"]))

    def test_wrong_internal_assertion_keeps_actual_return(self):
        r = self.run_case("x==0", "__return==1", "/*@ Assert x==99 */ x++; return x;")
        self.assertEqual(r["status"], "FAIL", r)
        self.assertEqual(r["phases"]["postcondition"], "PASS")

    def test_valid_disjunction_is_not_refuted_one_alternative_at_a_time(self):
        r = self.run_case("0<=x && x<=1", "__return==0 || __return==1", "return x;")
        self.assertNotEqual(r["status"], "FAIL", r)

    def test_existential_choice_failure_is_not_invalid(self):
        r = self.run_case("x==0", "exists y, y>0 && __return==x", "return x;")
        self.assertNotEqual(r["status"], "FAIL", r)

    def test_unsat_entry_skips_execution(self):
        r = self.run_case("x>0 && x<0", "__return==99", "return 0;")
        self.assertEqual(r["phases"]["precondition"], "UNSAT", r)
        self.assertEqual(r["phases"]["execution"], "NOT_RUN")
        self.assertFalse(r["vc_results"])
        self.assertEqual(r["precondition_result"], "UNSAT")
        self.assertEqual(r["test_result"], "FAIL")

    def test_finite_array_wrong_posts_are_refuted(self):
        root = Path(__file__).resolve().parents[1]
        cases = root / "tests/fixtures/qcp"
        for name in ("cn_array_swap", "qcp_array_sum", "qcp_array_sum_zero"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                source = cases / name / "wrong_post.qcp.c"
                binds = cases / name / "binds.json"
                report_dir = Path(directory) / "report"
                command = [
                    sys.executable, "-m", "spectest", "run", str(source),
                    "--function", json.loads((cases / name / "case.json").read_text())["function"],
                    "--binds", str(binds), "--output-dir", str(report_dir),
                    "--compact", "--timeout", "30", "--qcp-binary", BINARY,
                    "-I", str(root / "runtime/qcip/QCP_examples/QCP_demos_human"),
                ]
                run = subprocess.run(command, cwd=root, text=True, check=False, capture_output=True,
                                     timeout=120, env={**os.environ, "SAC_SYMEXEC": BINARY})
                self.assertEqual(run.returncode, 1, run.stderr[-2000:])
                report = json.loads((report_dir / "report.json").read_text())
                self.assertEqual([r["status"] for r in report["results"]], ["FAIL"] * 4)
                for mode in ("inline", "modular"):
                    branch = json.loads(Path(report["branches"][mode]["report"]).read_text())
                    for pair, result in zip(report["results"], branch["results"], strict=True):
                        self.assertEqual(pair["id"], result["id"])
                        self.assertEqual(pair[mode]["auto_status"], "FAIL")
                        self.assertEqual(result["test_result"], "FAIL")
                        self.assertEqual(result["precondition_result"], "SAT")
                        self.assertTrue(any(
                            v["kind"] == "return" and v["status"] == "INVALID"
                            for v in result["vc_results"]
                        ))

    def test_tree_strategy_allows_field_reads(self):
        root = Path(__file__).resolve().parents[1]
        case = root / "tests/fixtures/qcp/control_tree_size"
        with tempfile.TemporaryDirectory() as directory:
            run = subprocess.run(
                [sys.executable, "-m", "spectest", "run", str(case / "subject.qcp.c"),
                 "--function", "sample", "--binds", str(case / "binds.json"),
                 "--output-dir", str(Path(directory) / "report"),
                 "--compact", "--timeout", "30", "--qcp-binary", BINARY,
                 "-I", str(root / "runtime/qcip/QCP_examples/QCP_demos_human"),
                 "-I", str(root / "runtime/qcip/QCP_examples")],
                cwd=root, text=True, check=False, capture_output=True, timeout=120,
                env={**os.environ, "SAC_SYMEXEC": BINARY},
            )
            self.assertEqual(run.returncode, 1, run.stderr[-2000:])
            report = json.loads((Path(directory) / "report/report.json").read_text())
            self.assertEqual(len(report["results"]), 4)
            # This fixture supplies tree strategies but no TreeMeasure.v.
            # A symbolic read succeeds while the concrete entry remains unproved.
            from tests.native_symbolic import symbolic_case

            for result, bind in zip(report["results"], json.loads((case / "binds.json").read_text()), strict=True):
                self.assertEqual(result["status"], "UNKNOWN")
                self.assertEqual(result["reason"], "inline_concrete_entry_unavailable")
                self.assertEqual(result["inline"]["reason"], "concrete_entry_unavailable")
                self.assertFalse(result["instance"]["complete"])
                raw = symbolic_case(case / "subject.qcp.c", Path(directory) / bind["id"], {
                    "function": "sample", "binds": [bind],
                    "qcp": {"binary": BINARY, "include_dirs": [
                        "QCP_examples/QCP_demos_human", "QCP_examples",
                    ]},
                })
                self.assertTrue(raw["execution_completed"])
                self.assertEqual(raw["test_result"], "UNKNOWN")
                self.assertIsNone(raw["executor_error"])
