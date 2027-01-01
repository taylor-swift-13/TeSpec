"""A local implication changes a modular proof state and preserves its frame."""

import json
import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

CELL = "data_at((int*)4096,7)"
FRAME = "data_at((int*)8192,9)"
VIEW = "view(4096,7)"
SUM = "*(int*)4096 + *(int*)8192"


class WhichImpliesTransferTests(unittest.TestCase):
    def run_branches(self, premise, conclusion, *, mode="modular", hide=False, folded=False):
        # hide is declaration-only. Reading its result requires opening the view.
        source = f"""/*@ Extern Coq (view : Z -> Z -> Assertion) */
void hide(void) /*@ Require {CELL} Ensure {VIEW} */;
int target(void)
  /*@ Require {CELL} * {FRAME}
      Ensure __return == {9 if folded else 16} && {VIEW if folded else CELL} * {FRAME} */
{{
    {"hide();" if hide else ""}
    /*@ {premise} which implies {conclusion} */
    return {"*(int*)8192" if folded else SUM};
}}
"""
        binary = Path(
            os.getenv("TESPEC_TEST_EXECUTOR")
            or os.getenv("SAC_SYMEXEC")
            or Path(__file__).resolve().parents[1] / "bin/tespec-symexec"
        ).resolve()
        with TemporaryDirectory() as tmp:
            command = [
                str(binary),
                "--arch=32",
                "--input-file=input.c",
                "--full-auto",
                "--Json-output",
                "--emit-residual-vc",
                "--no-strategy-gen",
                "--coq-output-dir",
                "vc",
                "--no-logic-path",
                "--disable-solver-info",
                "--no-exec-info",
                "--function",
                "target",
                "--concrete-bindings",
                "--execution-strategy",
                mode,
                "--call-vc",
                "--assertion-vc",
                "--invariant-vc",
                "--entry-cells",
                "4096:I32:7,8192:I32:9",
                "--concrete-instance" if mode == "inline" else "--concrete-entry",
            ]
            Path(tmp, "input.c").write_text(source)
            reply = subprocess.run(
                command, check=False, cwd=tmp, capture_output=True, timeout=12
            )
            data = json.loads(reply.stdout)
            self.assertEqual(
                reply.returncode, 0, data.get("errormessage") or reply.stderr
            )
            case = data["spec_test"]
            self.assertEqual(case["precondition_result"], "SAT")
            self.assertTrue(case["completed"])
            vcs = case["vc_results"]
            (implication,) = (v for v in vcs if v["kind"] == "which_implies")
            returns = [v for v in vcs if v["kind"] == "return"]
            self.assertTrue(implication["proof_roots"])
            return case, implication, returns

    def execute(self, premise, conclusion, **kwargs):
        case, wi, (ret,) = self.run_branches(premise, conclusion, **kwargs)
        return case, wi, ret

    def test_every_disjunct_keeps_the_frame_and_its_own_obligation(self):
        post = CELL + " || data_at((int*)4096,8)"
        case, wi, returns = self.run_branches(CELL, post)
        # The implication holds via its first alternative. Its weaker
        # conclusion no longer entails the return goal on both branches.
        self.assertEqual(wi["status"], "VALID")
        self.assertEqual(case["overall"], "FAIL")
        self.assertCountEqual([r["status"] for r in returns], ["VALID", "INVALID"])
        for r in returns:
            self.assertIn("store(8192, 9,", r["path"])
            self.assertTrue(r["proof_roots"])
        self.assertTrue(set(returns[0]["proof_roots"]).isdisjoint(returns[1]["proof_roots"]))
        actual, _, ret = self.execute(CELL, post, mode="inline")
        self.assertEqual(actual["overall"], "PASS")
        self.assertIn("store(4096, 7,", ret["path"])

    def test_coalescing_equal_alternatives_retains_both_roots(self):
        case, _, ret = self.execute(CELL, CELL + " || " + CELL)
        self.assertEqual(case["overall"], "PASS")
        self.assertEqual(len(set(ret["proof_roots"])), 2)

    def test_modular_opens_the_view_without_consuming_the_frame(self):
        for post in (CELL, "exists w, w == 7 && data_at((int*)4096,w)"):
            with self.subTest(post=post):
                case, wi, ret = self.execute(VIEW, post, hide=True)
                # The view is opaque. Continuing cannot discharge its implication.
                self.assertEqual(
                    (case["overall"], wi["status"]), ("UNKNOWN", "UNKNOWN")
                )
                self.assertNotIn("8192", wi["path"])
                self.assertEqual(ret["status"], "VALID")
                self.assertIn("store(8192, 9,", ret["path"])
                self.assertNotIn("view (4096", ret["path"])

    def test_concrete_witness_and_frame_allow_a_complete_return(self):
        case, wi, ret = self.execute(CELL, "exists w, w == 7 && data_at((int*)4096,w)")
        self.assertEqual(case["overall"], "PASS")
        self.assertEqual((wi["status"], ret["status"]), ("VALID", "VALID"))
        self.assertIn("store(8192, 9,", ret["path"])

    def test_unmatched_view_cannot_install_its_conclusion(self):
        case, wi, ret = self.execute(VIEW, "data_at((int*)4096,8)")
        (applicability,) = (v for v in case["vc_results"] if v["kind"] == "entailment")
        self.assertEqual(applicability["status"], "UNKNOWN")
        self.assertEqual((case["overall"], wi["status"]), ("UNKNOWN", "UNKNOWN"))
        self.assertEqual(ret["status"], "VALID")
        self.assertIn("store(4096, 7,", ret["path"])

    def test_modular_replaces_only_the_selected_cell(self):
        case, wi, ret = self.execute(CELL, VIEW, folded=True)
        self.assertEqual((case["overall"], wi["status"]), ("UNKNOWN", "UNKNOWN"))
        self.assertIn("view (4096, 7)", ret["path"])
        self.assertNotIn("store(4096,", ret["path"])
        self.assertIn("store(8192, 9,", ret["path"])
        self.assertEqual(ret["status"], "VALID")

    def test_inapplicable_premise_and_false_conclusion_fail_separately(self):
        wrong = "data_at((int*)4096,8)"
        for pre, expected in ((wrong, "entailment"), (CELL, "which_implies")):
            with self.subTest(pre=pre):
                case, wi, _ = self.execute(pre, wrong)
                self.assertEqual(case["overall"], "FAIL")
                invalid = {
                    v["kind"] for v in case["vc_results"] if v["status"] == "INVALID"
                }
                self.assertIn(expected, invalid)
                self.assertEqual(wi["status"], "VALID" if pre == wrong else "INVALID")

    def test_inline_observation_cannot_hide_or_change_the_actual_cell(self):
        for post, expected in ((VIEW, "UNKNOWN"), ("data_at((int*)4096,8)", "FAIL")):
            with self.subTest(post=post):
                case, _, ret = self.execute(CELL, post, mode="inline")
                self.assertEqual(case["overall"], expected)
                self.assertEqual(ret["status"], "VALID")
                instance = case["instance"]
                self.assertEqual(int(instance["return_value"]), 16)
                self.assertEqual(
                    {
                        int(c["address"]): int(c["value"])
                        for c in instance["final_memory"]
                    },
                    {4096: 7, 8192: 9},
                )
