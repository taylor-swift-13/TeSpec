"""Constructor search must roll back both the With witness and the frame."""

import json
import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

BINARY = Path(os.getenv("TESPEC_TEST_EXECUTOR") or os.getenv("SAC_SYMEXEC")
              or Path(__file__).resolve().parents[1] / "bin/tespec-symexec").resolve()
HEADER = "/*@ Extern Coq (span : Z -> Z -> Z -> Assertion) */\n"
PRELUDE = """#include "view.h"
/*@ include strategies "view.strategies" */
"""
# The first step reads q, but p + 8 overshoots the endpoint. The next
# step reads p and reaches the empty constructor with equal endpoints.
RULES = """#include "view.h"
id : 201
priority : core(1)
right : span(?p,p,?v) at 0
action : right_erase(0);
id : 202
priority : core(2)
right : span(?p,?q,?v) at 0
check : infer(p < q);
action : right_erase(0); right_add(store(q,I32,v)); right_add(span(p + 8,q,v));
id : 203
priority : core(3)
right : span(?p,?q,?v) at 0
check : infer(p < q);
action : right_erase(0); right_add(store(p,I32,v)); right_add(span(p + 4,q,v));
"""
CALL = """int observe(int *p, int *q)
  /*@ With (v:Z) Require span(p,q,v) Ensure __return == v && emp */;
int target(void)
  /*@ Require data_at(4096,int,7) * data_at(4100,int,21)
      Ensure __return == 28 && data_at(4100,int,21) */
{
    int x = observe((int*)4096,(int*)4100);
    return x + *(int*)4100;
}
"""
LOOP = """int target(void)
  /*@ Require data_at(4096,int,7) * data_at(4100,int,21)
      Ensure __return == 21 && data_at(4096,int,7) * data_at(4100,int,21) */
{
    int i = 0;
    /*@ Inv 0 <= i && i <= 2 && span(4096,4100,7) */
    while (i < 2) { ++i; }
    return *(int*)4100;
}
"""


class ObservedPartitionTests(unittest.TestCase):
    def execute(self, source=CALL, *, rules=RULES, value=7, inline=False, fault=None):
        with TemporaryDirectory() as tmp:
            Path(tmp, "input.c").write_text(PRELUDE + source)
            Path(tmp, "view.h").write_text(HEADER)
            Path(tmp, "view.strategies").write_text(rules)
            reply = subprocess.run([
                str(BINARY), "--arch=32", "--input-file=input.c", "--full-auto",
                "--Json-output", "--emit-residual-vc", "--no-strategy-gen",
                "--coq-output-dir", "vc", "--no-logic-path", "--disable-solver-info",
                "--no-exec-info", "--function", "target", "--concrete-bindings",
                "--execution-strategy", "inline" if inline else "modular",
                "--call-vc", "--invariant-vc",
                "--entry-cells", f"4096:I32:{value},4100:I32:21",
                *(["--concrete-instance"] if inline else ["--concrete-entry", "--assertion-vc"]),
            ], cwd=tmp, capture_output=True, timeout=12, check=False)
            data = json.loads(reply.stdout)
            self.assertEqual(reply.returncode, int(fault is not None),
                             data.get("errormessage") or reply.stderr)
            case = data["spec_test"]
            self.assertEqual(case["precondition_result"], "SAT")
            self.assertEqual(case["completed"], fault is None)
            if fault:
                self.assertEqual(data["errormessage"]["fault_code"], fault)
            return case

    def test_failed_constructor_releases_its_binding_and_cell(self):
        for value in (7, 12):
            with self.subTest(value=value):
                source = CALL.replace("int,7)", f"int,{value})").replace("== 28", f"== {value + 21}")
                case = self.execute(source, value=value)
                self.assertEqual(case["overall"], "PASS")
                [transfer] = case["resource_transfers"]
                self.assertEqual((transfer["inferred"], transfer["surviving"]), (1, 1))
                [post] = [v for v in case["vc_results"] if v["kind"] == "return"]
                self.assertEqual(post["status"], "VALID")
                self.assertTrue(post["proof_roots"])
                self.assertEqual(post["path"].count("store(4100, 21,"), 1)
                self.assertNotIn("store(4096,", post["path"])

    def test_typed_permission_unique_consumption_and_guards_are_mandatory(self):
        take = "right_add(store(p,I32,v));"
        for label, replacement in (
            ("wrong type", "right_add(store(p,U32,v));"),
            ("absent address", "right_add(store(p + 12,I32,v));"),
            ("same cell twice", take + " " + take),
            ("false after binding", take + " right_add(v != 7);"),
        ):
            with self.subTest(label=label):
                case = self.execute(rules=RULES.replace(take, replacement),
                                    fault="unresolved_call_permission")
                self.assertEqual(case["overall"], "UNKNOWN")
                self.assertFalse(case["resource_transfers"])

    def test_consumed_cell_is_inaccessible_after_call(self):
        case = self.execute(CALL.replace("x + *(int*)4100", "x + *(int*)4096"),
                            fault="missing_read_permission")
        self.assertEqual(case["overall"], "CRASH")
        [transfer] = case["resource_transfers"]
        self.assertEqual(transfer["surviving"], 1)

    def test_wrong_result_or_frame_refutes_ensure(self):
        for source in (
            CALL.replace("== 28", "== 29"),
            CALL.replace("28 && data_at(4100,int,21)", "28 && data_at(4100,int,22)"),
        ):
            with self.subTest(source=source):
                case = self.execute(source)
                self.assertEqual(case["overall"], "FAIL")
                [post] = [v for v in case["vc_results"] if v["kind"] == "return"]
                self.assertEqual(post["status"], "INVALID")
                self.assertTrue(post["proof_roots"])

    def test_partial_invariant_observes_the_frame_without_consuming_it(self):
        case = self.execute(LOOP, inline=True)
        self.assertEqual(case["overall"], "PASS")
        [cut] = [v for v in case["vc_results"] if v["kind"] == "entailment"]
        self.assertEqual(cut["status"], "VALID")
        # One identical observation at entry and after each of two iterations.
        self.assertEqual(len(set(cut["proof_roots"])), 3)
        self.assertIn("span (4096, 4100, 7)", cut["goal"])
        self.assertEqual(cut["goal"].count("store(4100, 21,"), 1)
        self.assertNotIn("store(4096,", cut["goal"])
        self.assertCountEqual(case["instance"]["initial_memory"], case["instance"]["final_memory"])

    def test_wrong_payload_and_incomplete_full_invariant_cannot_close(self):
        for source in (LOOP.replace("4100,7)", "4100,8)"), LOOP.replace("Inv ", "Inv Assert ")):
            with self.subTest(source=source):
                case = self.execute(source, inline=True)
                self.assertNotEqual(case["overall"], "PASS")
                [cut] = [v for v in case["vc_results"] if v["kind"] == "entailment"]
                self.assertNotEqual(cut["status"], "VALID")
                self.assertEqual(case["phases"]["postcondition"], "PASS")
