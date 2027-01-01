"""Check which-implies binding and inline observation of the current state."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from spectest.core import run_job

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path(os.environ.get("SAC_SYMEXEC", ROOT / "bin/tespec-symexec"))
INCLUDES = ROOT / "runtime/qcip/QCP_examples/QCP_demos_human"


@unittest.skipUnless(BINARY.is_file(), "requires the native executor")
class WhichImpliesObservationTests(unittest.TestCase):
    def run_source(self, source, args=None, strategy="inline", mode="all-boundaries"):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name)
        path = folder / "input.c"
        path.write_text('#include "verification_stdlib.h"\n' + source)
        job = folder / "job.json"
        job.write_text(json.dumps({
            "source": str(path), "function": "sample",
            "binds": [{"id": "entry", "args": args or {}, "values": {}}],
            "qcp": {
                "binary": str(BINARY), "execution_strategy": strategy,
                "call_vc": mode == "all-boundaries", "assertion_vc": mode == "all-boundaries", "include_dirs": [str(INCLUDES)],
            },
        }))
        report = run_job(job, folder / "run")
        return report["results"][0]

    def assert_pass(self, case):
        self.assertEqual(case["precondition_result"], "SAT", case)
        self.assertTrue(case["execution_completed"], case)
        self.assertEqual(case["status"], "PASS", case)

    def test_matching_pure_precondition_is_accepted(self):
        source = (
            "int sample(void) /*@ Require emp Ensure __return == 0 && emp */ { "
            "/*@ 1 == 1 && emp which implies 1 == 1 && emp */ return 0; }\n"
        )
        self.assert_pass(self.run_source(source))

    def test_impossible_precondition_does_not_pass_vacuously(self):
        source = (
            "int sample(void) /*@ Require emp Ensure __return == 0 && emp */ { "
            "/*@ 0 == 1 && emp which implies 0 == 1 && emp */ return 0; }\n"
        )
        case = self.run_source(source)
        self.assertEqual(case["precondition_result"], "SAT", case)
        self.assertTrue(case["execution_completed"], case)
        self.assertEqual(case["status"], "FAIL", case)

    def implication_body(self, case):
        # Auto can simplify a copy even when QCP emitted an unbound original.
        # Check the actual proof root in isolation from the entry existential.
        record, = (v for v in case["vc_results"] if v["kind"] == "which_implies")
        root, = record["proof_roots"]
        goal = Path(case["vc"]["files"]["goal"]).read_text()
        return goal.split(f"Definition {root} :=", 1)[1].split(".\n", 1)[0]

    def test_entry_with_is_instantiated_on_both_sides_of_implication(self):
        source = (
            "int sample(int n) /*@ With (k : Z) Require n == k && emp "
            "Ensure __return == k && emp */ { "
            "/*@ k > 0 && emp which implies k == 7 && emp */ return n; }\n"
        )
        for strategy in ("inline", "modular"):
            for n, invalid in ((7, []), (8, ["which_implies"]), (0, ["entailment"])):
                with self.subTest(strategy=strategy, n=n):
                    case = self.run_source(source, args={"n": n}, strategy=strategy)
                    self.assertEqual(case["precondition_result"], "SAT")
                    self.assertTrue(case["execution_completed"])
                    self.assertEqual(case["status"], "FAIL" if invalid else "PASS")
                    self.assertEqual(
                        [v["kind"] for v in case["vc_results"] if v["status"] == "INVALID"],
                        invalid,
                    )
                    body = self.implication_body(case)
                    self.assertIn(f"({n} > 0)", body)
                    self.assertIn(f"({n} = 7)", body)
                    self.assertNotRegex(body, r"\bk\b")

    def test_post_existential_shadows_entry_with(self):
        source = (
            "int sample(int n) /*@ With (k : Z) Require n == k && emp "
            "Ensure __return == k && emp */ { "
            "/*@ k > 0 && emp which implies exists k, k == 8 && emp */ return n; }\n"
        )
        for strategy in ("inline", "modular"):
            with self.subTest(strategy=strategy):
                case = self.run_source(source, args={"n": 7}, strategy=strategy)
                self.assert_pass(case)
                body = self.implication_body(case)
                self.assertIn("(7 > 0)", body)
                # The printer may freshen the existential's name.
                self.assertRegex(body, r"(?s)EX\s+\((\w+)\s*:\s*Z\).*\(\1\s*=\s*8\)")

    def test_helper_logical_value_is_instantiated_before_implication(self):
        source = (
            "int helper(int n) /*@ With k Require n == k && emp "
            "Ensure __return == k && emp */ { "
            "/*@ n == k && emp which implies n == 1 && emp */ return n; }\n"
            "int sample(void) /*@ Require emp Ensure __return == 1 && emp */ "
            "{ return helper(1); }\n"
        )
        self.assert_pass(self.run_source(source))

    def test_wrong_helper_postcondition_is_rejected(self):
        source = (
            "int helper(int n) /*@ With k Require n == k && emp "
            "Ensure __return == k && emp */ { "
            "/*@ n == k && emp which implies n == k + 1 && emp */ return n; }\n"
            "int sample(void) /*@ Require emp Ensure __return == 1 && emp */ "
            "{ return helper(1); }\n"
        )
        case = self.run_source(source)
        self.assertEqual(case["precondition_result"], "SAT", case)
        self.assertEqual(case["status"], "FAIL", case)

    def test_missing_heap_precondition_is_rejected(self):
        source = (
            "int sample(int *p) /*@ Require emp Ensure __return == 0 && emp */ { "
            "/*@ data_at(p,int,7) which implies data_at(p,int,7) */ return 0; }\n"
        )
        case = self.run_source(source, args={"p": 4096})
        self.assertEqual(case["precondition_result"], "SAT", case)
        self.assertTrue(case["execution_completed"], case)
        self.assertEqual(case["status"], "FAIL", case)

    def test_matching_heap_precondition_allows_external_frame(self):
        source = (
            "int sample(int *p, int *q) "
            "/*@ Require data_at(p,int,7) * data_at(q,int,9) "
            "Ensure __return == 16 && data_at(p,int,7) * data_at(q,int,9) */ { "
            "/*@ data_at(p,int,7) which implies data_at(p,int,7) */ "
            "return *p + *q; }\n"
        )
        self.assert_pass(self.run_source(source, args={"p": 4096, "q": 8192}))

    def test_weaker_annotation_does_not_replace_actual_heap_value(self):
        source = (
            "int sample(int *p) /*@ Require data_at(p,int,7) "
            "Ensure __return == 7 && data_at(p,int,7) */ { "
            "/*@ data_at(p,int,7) which implies exists v, data_at(p,int,v) */ "
            "return *p; }\n"
        )
        self.assert_pass(self.run_source(source, args={"p": 4096}))

    def test_entry_exit_mode_does_not_check_which_implies_annotation(self):
        source = (
            "int sample(void) /*@ Require emp Ensure __return == 0 && emp */ { "
            "/*@ 0 == 1 && emp which implies 0 == 1 && emp */ return 0; }\n"
        )
        self.assert_pass(self.run_source(source, mode="entry-exit"))

    def test_modular_mode_keeps_native_which_implies_behavior(self):
        source = (
            "int sample(int *p) /*@ Require data_at(p,int,7) "
            "Ensure __return == 7 && data_at(p,int,7) */ { "
            "/*@ data_at(p,int,7) which implies data_at(p,int,7) */ return *p; }\n"
        )
        case = self.run_source(source, args={"p": 4096}, strategy="modular")
        self.assert_pass(case)
        records = [v for v in case["vc_results"] if v["kind"] == "which_implies"]
        self.assertTrue(records)
        goal = Path(case["vc"]["files"]["goal"]).read_text()
        for vc in records:
            self.assertTrue(vc["proof_roots"])
            for name in vc["proof_roots"]:
                self.assertTrue(name.startswith("sample_which_implies_wit_"))
                self.assertIn("Definition " + name + " :=", goal)

    def test_opaque_precondition_preserves_execution_and_original_itp_goal(self):
        source = (
            "/*@ Extern Coq (mystery : Z -> Assertion) */\n"
            "int sample(int *p) /*@ Require emp Ensure __return == 0 && emp */ { "
            "/*@ mystery(p) which implies mystery(p) */ return 0; }\n"
        )
        case = self.run_source(source, args={"p": 4096})
        self.assertEqual(case["precondition_result"], "SAT", case)
        self.assertTrue(case["execution_completed"], case)
        self.assertEqual(case["status"], "UNKNOWN", case)
        self.assertTrue(case["auto_route"]["itp_required"], case)
        self.assertTrue(case["vc"]["residual_goals"], case)
        files = case["vc"]["files"]
        goal = Path(files["goal"]).read_text()
        self.assertIn("mystery", goal)
        self.assertIn("naive_C_Rules.truep", goal)
        self.assertTrue(Path(files["proof_manual"]).is_file(), case)
