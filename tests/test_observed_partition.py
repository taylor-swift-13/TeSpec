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
SNAPSHOT = """/*@ Extern Coq (Key :: *) */
/*@ Extern Coq (pack : Z -> Key) (opened : Key -> Prop) (rank : Key -> Z) */
int inspect(int *p)
  /*@ With (requested:Key) Require opened(requested) && data_at(p,int,7)
      Ensure __return == 7 && data_at(p,int,7) */
{ return *p; }
int target(void)
  /*@ With (saved:Key)
      Require saved == pack(9) && data_at(4096,int,7) * data_at(4100,int,21)
      Ensure __return == 28 && data_at(4096,int,7) * data_at(4100,int,21) */
{ return inspect((int*)4096) + *(int*)4100; }
"""
# The inequality does not determine a unique key. The caller's saved
# value witnesses it by reflexivity, without any laws about rank.
RANKED_SNAPSHOT = SNAPSHOT.replace("opened(requested)", "rank(requested) <= rank(pack(9))")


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

    def test_typed_snapshot_closes_the_call_and_preserves_the_frame(self):
        for inline in (True, False):
            with self.subTest(inline=inline):
                case = self.execute(RANKED_SNAPSHOT, inline=inline)
                self.assertEqual(case["overall"], "PASS")
                self.assertFalse(case["instance"].get("binding_proposals"))
                post, = [v for v in case["vc_results"] if v["kind"] == "return"]
                self.assertTrue(post["proof_roots"])
                self.assertEqual(post["status"], "VALID")
                self.assertEqual(post["path"].count("store(4100, 21,"), 1)
                if inline:
                    instance = case["instance"]
                    self.assertEqual(instance["return_value"], "28")
                    self.assertCountEqual(instance["initial_memory"], instance["final_memory"])
                    boundary, = [v for v in case["vc_results"] if v["kind"] == "entailment"]
                    self.assertEqual(boundary["status"], "VALID")
                    self.assertTrue(boundary["proof_roots"])
                else:
                    transfer, = case["resource_transfers"]
                    self.assertEqual((transfer["inferred"], transfer["required"], transfer["frame"]),
                                     (1, 1, 1))

    def test_nested_call_uses_only_the_immediate_caller_snapshot(self):
        relay = """int relay(int *p)
  /*@ With (local_key:Key) Require local_key == pack(6) && data_at(p,int,7)
      Ensure __return == 7 && data_at(p,int,7) */
{ return inspect(p); }
"""
        source = RANKED_SNAPSHOT.replace("int target", relay + "int target").replace(
            "inspect((int*)4096)", "relay((int*)4096)"
        )
        case = self.execute(source.replace("rank(pack(9))", "rank(pack(6))"), inline=True)
        self.assertEqual(case["overall"], "PASS")
        self.assertCountEqual([e["function"] for e in case["abstraction_events"]
                               if e["kind"] == "contract-check"], ["relay", "inspect"])

        # Pulling pack(9) from target through relay would silently prove this.
        blocked = self.execute(source, inline=True)
        self.assertEqual(blocked["overall"], "UNKNOWN")
        guard, = [v for v in blocked["vc_results"] if v.get("binding_guard")]
        self.assertIn("rank(pack(6)) <= rank(pack(9))", guard["goal"])
        self.assertTrue(guard["proof_roots"])

    def test_typed_call_proposal_rechecks_the_whole_footprint(self):
        for inline in (True, False):
            for premise in ("opened(requested)", "requested != pack(9)"):
                with self.subTest(inline=inline, premise=premise):
                    source = SNAPSHOT.replace("opened(requested)", premise)
                    case = self.execute(source, inline=inline)
                    self.assertEqual(case["overall"], "UNKNOWN")
                    self.assertEqual(case["instance"]["binding_proposals"], 1)
                    guard, = [v for v in case["vc_results"] if v.get("binding_guard")]
                    self.assertEqual((guard["kind"], guard["status"]), ("partial_solve", "UNKNOWN"))
                    self.assertTrue(guard["proof_roots"])
                    self.assertIn(premise.replace("requested", "pack(9)"), guard["goal"])
                    for side in ("path", "goal"):
                        self.assertIn("store(4096, 7,", guard[side])
                        self.assertIn("store(4100, 21,", guard[side])
                    if inline:
                        self.assertEqual(case["instance"]["return_value"], "28")

    def test_ambiguous_snapshot_does_not_select_one_of_two_same_typed_inputs(self):
        source = SNAPSHOT.replace("(saved:Key)", "(saved:Key) (other:Key)").replace(
            "saved == pack(9)", "saved == pack(9) && other == pack(6)"
        )
        case = self.execute(source, inline=True)
        self.assertEqual(case["limit_reason"], "contract_binding_unknown")
        self.assertFalse(case["instance"].get("binding_proposals"))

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
