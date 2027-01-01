"""The proposed input and output columns each owe a separate QCP entailment."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SOURCE = """/*@ Extern (nil : {A} -> list A) (cons : {A} -> A -> list A -> list A) */
/*@ Extern Coq (view : Z -> list (list Z) -> Assertion) (related : Z -> Z -> list (list Z) -> Prop) */
/*@ Import Coq Require Import RelationFixture */
void shift(int *p, int *q)
  /*@ With (rows : list (list Z)) (x : Z)
      Require x == 5 && view(q,rows) * data_at(p,x)
      Ensure exists y ys, related(x,y,ys) && view(q,rows) * data_at(p,y) */;
int target(void)
  /*@ Require data_at((int*)4096,5) * data_at((int*)8192,7)
      Ensure __return == 6 && data_at((int*)4096,6) * data_at((int*)8192,7) */
{ shift((int*)4096,(int*)8192); return *(int*)4096; }
"""
MIXED = """#include "verification_stdlib.h"
#include "verification_list.h"
#include "int_array_def.h"
/*@ Extern Coq (view : Z -> list (list Z) -> Assertion) */
/*@ Import Coq Require Import RelationFixture */
int *reserve(int n) /*@ Require n > 0 && emp
     Ensure __return != 0 && IntArray::undef_full(__return,n) */;
void visit(int *q, int *a)
  /*@ With (rows : list (list Z)) (x : Z)
      Require x == 5 && view(q,rows) * data_at(a,x) * IntArray::undef_seg(a,1,3)
      Ensure view(q,rows) * data_at(a,9) * IntArray::undef_seg(a,1,3) */;
int target(void)
  /*@ Require data_at((int*)4096,5) * data_at((int*)8192,7)
      Ensure exists b, __return == 9 && data_at(b,int,9) * IntArray::undef_seg(b,1,3) * data_at((int*)4096,5) * data_at((int*)8192,7) */
{ int *a=reserve(3); a[0]=5; visit((int*)8192,a); return a[0]; }
"""
INPUT = "I:rows=[[7],[]];I:x=5"
OUTPUT = "O:y=6;O:ys=[[],[-3]]"


class EffectColumns(unittest.TestCase):
    def execute(self, values, mode="inline", *, rejected=False, source=SOURCE, includes=()):
        binary = Path(
            os.getenv("TESPEC_TEST_EXECUTOR")
            or Path(__file__).resolve().parents[1] / "bin/tespec-symexec"
        ).resolve()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            src = folder / "input.c"
            src.write_text(source)
            cmd = [
                str(binary),
                "--arch=32",
                "--input-file=" + str(src),
                "--full-auto",
                "--Json-output",
                "--emit-residual-vc",
                "--no-strategy-gen",
                "--gen-and-backup",
                "--coq-output-dir",
                str(folder / "vc"),
                "--no-logic-path",
                "--disable-solver-info",
                "--no-exec-info",
                "--function",
                "target",
                "--concrete-bindings",
                "--execution-strategy",
                mode,
                "--call-vc",
                "--invariant-vc",
                "--entry-cells",
                "4096:I32:5,8192:I32:7",
            ]
            cmd += (
                ["--concrete-instance"]
                if mode == "inline"
                else ["--concrete-entry", "--assertion-vc"]
            )
            cmd += ["-I" + str(folder) for folder in includes]
            if values:
                cmd += ["--effect-values", values]
            reply = subprocess.run(
                cmd, check=False, capture_output=True, cwd=binary.parents[1], timeout=12
            )
            self.assertEqual(reply.returncode, int(rejected), reply.stderr)
            data = json.loads(reply.stdout)
            s = data["spec_test"]
            self.assertEqual(s["precondition_result"], "SAT")
            self.assertEqual(s["overall"], "UNKNOWN")
            if rejected:
                self.assertFalse(s["completed"])
                self.assertEqual(
                    data["errormessage"]["fault_code"], "unresolved_call_permission"
                )
                self.assertFalse(s["instance"].get("external_calls"))
                return
            self.assertTrue(s["completed"])
            self.assertEqual(s["instance"]["binding_proposals"], 1)
            return s, (folder / "vc/input_goal.v").read_text()

    def root(self, source, guard):
        self.assertEqual((guard["kind"], guard["status"]), ("partial_solve", "UNKNOWN"))
        [name] = guard["proof_roots"]
        return source.split("Definition " + name + " :=", 1)[1].split("\n\n", 1)[0]

    def test_separate_guards_and_conditional_counterexample(self):
        for value in (6, 9):
            with self.subTest(value=value):
                output = OUTPUT.replace("y=6", f"y={value}")
                s, coq = self.execute(INPUT + ";" + output)
                instance = s["instance"]
                [call] = instance["external_calls"]
                self.assertEqual(call["validation"], "require+post")
                self.assertEqual(
                    (call["consumed"], call["returned"], call["created"]), (2, 2, 0)
                )
                self.assertEqual(int(instance["return_value"]), value)
                self.assertEqual(
                    {
                        int(c["address"]): int(c["value"])
                        for c in instance["final_memory"]
                    },
                    {4096: value, 8192: 7},
                )
                vcs = s["vc_results"]
                pre = vcs[call["guard_vc"]]
                post = vcs[call["post_guard_vc"]]
                self.assertTrue(pre["binding_guard"])
                self.assertFalse(post.get("binding_guard"))
                left, right = self.root(coq, pre).split("|--", 1)
                self.assertIn("((4096) # Int  |-> 5)", left)
                self.assertIn("((8192) # Int  |-> 7)", left)
                self.assertIn("(view 8192", right)
                self.assertIn("((4096) # Int  |-> 5)", right)
                post_root = self.root(coq, post)
                self.assertIn("TT && emp", post_root)
                self.assertIn(f"(related 5 {value} ", post_root)
                self.assertIn("(-3)", post_root)
                [ret] = [v for v in vcs if v["kind"] == "return"]
                self.assertEqual(ret["status"], "VALID" if value == 6 else "INVALID")

    def test_mixed_demand_after_a_partial_write_preserves_the_untouched_interval(self):
        runtime = Path(os.getenv("TESPEC_TEST_RUNTIME") or
                       Path(__file__).resolve().parents[1] / "runtime/qcip")
        s, coq = self.execute(INPUT, source=MIXED,
                              includes=[runtime / "QCP_examples/QCP_demos_LLM"])
        reserve, visit = s["instance"]["external_calls"]
        self.assertEqual(reserve["created"], 3)
        self.assertEqual(visit["validation"], "require+post")
        self.assertEqual(int(s["instance"]["return_value"]), 9)
        guard = s["vc_results"][visit["guard_vc"]]
        self.assertTrue(guard["binding_guard"])
        caller, demand = self.root(coq, guard).split("|--", 1)
        self.assertIn("IntArray.undef_seg", caller)
        self.assertIn("IntArray.undef_seg", demand)
        self.assertIn("(view 8192", demand)

    def test_modular_output_stays_quantified(self):
        s, coq = self.execute(INPUT, "modular")
        self.assertEqual(coq, self.execute(INPUT + ";" + OUTPUT, "modular")[1])
        [guard] = [v for v in s["vc_results"] if v.get("binding_guard")]
        self.assertIn("(view 8192", self.root(coq, guard))
        self.assertIn("(related 5 y ys ", coq)
        self.assertFalse(s["instance"].get("external_calls"))

    def test_missing_or_ill_typed_columns_do_not_authorize_calls(self):
        for bad in ("", OUTPUT, INPUT.replace("[[7],[]]", "[7]") + ";" + OUTPUT):
            with self.subTest(values=bad):
                self.execute(bad, rejected=True)
        for bad in (INPUT, INPUT + ";" + OUTPUT.replace("[[],[-3]]", "[-3]")):
            with self.subTest(values=bad):
                s, _ = self.execute(bad)
                self.assertEqual(s["limit_reason"], "symbolic_external_call")
                self.assertFalse(s["instance"].get("external_calls"))
                self.assertIsNone(s["instance"]["return_value"])


if __name__ == "__main__":
    unittest.main()
