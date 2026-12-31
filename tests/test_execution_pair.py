"""A single transition gives two distinct QCP checks."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from spectest import core
from spectest.auto_job import prepare_job_layout
from spectest.execution_pair import _same_entry, _verdict

BINARY = Path(
    os.environ.get("TESPEC_TEST_EXECUTOR")
    or os.environ.get("SAC_SYMEXEC")
    or core.bundled_qcp_binary()
)


def cell(value):
    return {"address": 4096, "type": "int", "value": value}


def read(path):
    return json.loads(Path(path).read_bytes())


@unittest.skipUnless(BINARY.is_file(), "requires QCP")
class ExecutionPairTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def run_program(self, source, binds=None, **settings):
        (self.root / "caller.c").write_text(source + "\n")
        job = self.root / "job.json"
        request = {
            "source": "caller.c",
            "function": "caller",
            "qcp": dict(binary=str(BINARY.resolve()), **settings),
        }
        if binds is not None:
            request["binds"] = binds
        job.write_text(json.dumps(request))
        return core.run_job(job, self.root / "out")

    def test_implementation_can_fail_a_contract_the_caller_can_use(self):
        source = """int inspect(void) /*@ Require emp Ensure __return == 0 && emp */ { return 2; }
        int caller(void) /*@ Require emp Ensure __return == 1 && emp */
        { int r = inspect(); return 1; }"""
        with patch("spectest.auto_job.audit_boundaries") as audit:
            report = self.run_program(
                source,
                [{"args": {}, "memory": [], "outcome": {"return": 1, "memory": []}}],
            )
        audit.assert_not_called()
        self.assertEqual(report["summary"]["paired_outcomes"], {"FAIL/PASS": 1})
        self.assertEqual(report["summary"]["FAIL"], 1)
        for mode, event in (("inline", "contract-check"), ("modular", "contract-use")):
            branch = report["branches"][mode]
            self.assertTrue(branch["vc_policy"]["call_vc"])
            self.assertTrue(branch["vc_policy"]["invariant_vc"])
            self.assertEqual(branch["vc_policy"]["assertion_vc"], mode == "modular")
            self.assertEqual(branch["itp"]["status"], "NOT_RUN")
            events = read(branch["report"])["results"][0]["abstraction_events"]
            self.assertIn(event, {e["kind"] for e in events})

    def test_correct_execution_does_not_strengthen_weak_contract(self):
        source = """int inspect(void)
        /*@ Require emp Ensure 0 <= __return && __return <= 1 && emp */ { return 0; }
        int caller(void) /*@ Require emp Ensure __return == 0 && emp */ {return inspect();}"""
        bind = {"args": {}, "memory": [], "outcome": {"return": 0, "memory": []}}
        with patch(
            "spectest.execution_pair.prepare_job_layout", wraps=prepare_job_layout
        ) as prepare:
            report = self.run_program(source, [bind], execution="both")
        prepare.assert_called_once()
        self.assertEqual(report["results"][0]["replay"], "MATCHED")
        self.assertEqual(report["summary"]["paired_outcomes"], {"PASS/FAIL": 1})
        modular = read(report["branches"]["modular"]["report"])
        self.assertNotIn("outcome", read(modular["job"])["binds"][0])
        entry = modular["results"][0]["instance"]
        self.assertTrue(entry["entry_only"])
        self.assertIsNone(entry["return_value"])
        self.assertIsNone(entry["final_memory"])
        self.assertEqual(report["results"][0]["instance"]["return_value"], 0)

    def test_only_modular_checks_ordinary_assertions_and_both_check_invariants(self):
        for body, expected in (
            ("int i=3; /*@ Assert i == 4 && emp */ return i;", "PASS/FAIL"),
            (
                "int i=0; /*@ Inv 1<=i && i<=3 && emp */ while(i<3){i++;} return i;",
                "FAIL/FAIL",
            ),
        ):
            with self.subTest(body=body):
                report = self.run_program(
                    "int caller(void) /*@ Require emp Ensure __return == 3 && emp */ {"
                    + body
                    + "}"
                )
                self.assertEqual(report["summary"]["paired_outcomes"], {expected: 1})
                self.assertEqual(report["results"][0]["instance"]["return_value"], 3)

    def test_arithmetic_uses_path_equalities_and_current_lvalues(self):
        for body, value, expected in (
            ("int i=0; int s=0; while (i<x) { s=(s+3)%11; i++; } x--; return s+x;", 29, 38),
            ("return (x/3)*5 + x%3;", -7, -11),
        ):
            for answer in (expected, expected + 1):
                with self.subTest(body=body, answer=answer):
                    report = self.run_program(
                        "int caller(int x) /*@ Require emp Ensure __return == "
                        + str(answer) + " && emp */ {" + body + "}",
                        [{"args": {"x": value}, "memory": []}],
                    )
                    outcomes = "PASS/PASS" if answer == expected else "FAIL/FAIL"
                    self.assertEqual(report["summary"]["paired_outcomes"], {outcomes: 1})
                    self.assertEqual(report["results"][0]["instance"]["return_value"], expected)

    def test_modular_nonnull_guard_selects_the_readable_spatial_clause(self):
        # The entry can establish the slot from a concrete address. Opening
        # it for a read also needs the branch's explicit non-null guard.
        (self.root / "slot.h").write_text(
            "/*@ Extern Coq (slot : Z -> Z -> Assertion) */\n"
        )
        (self.root / "slot.strategies").write_text("""#include "slot.h"
id : 45
priority : core(2)
right : slot(?p, ?n) at 0
check : infer(p != NULL);
action : right_erase(0); right_add(store(p,I32,n));
id : 46
priority : core(5)
left : slot(?p : Z, ?n) at 0
       (p != NULL || NULL != p) at 1
right : store(p,I32,?v : Z) at 2
action : left_erase(0); left_add(store(p,I32,n));
""")
        source = """#include "slot.h"
/*@ include strategies "slot.strategies" */
int caller(int *p)
/*@ Require slot(p,7) Ensure __return == ANSWER && data_at(p,int,7) */
"""
        for body in ("if (p == 0) return 0; return *p;", "if (p != 0) return *p; return 0;"):
            for answer, expected, status in ((7, "PASS", "VALID"), (8, "FAIL", "INVALID")):
                with self.subTest(body=body, answer=answer):
                    report = self.run_program(
                        source.replace("ANSWER", str(answer)) + "{" + body + "}",
                        [{"args": {"p": 4096}, "memory": [cell(7)]}],
                        execution="modular",
                        include_dirs=[str(self.root)],
                    )
                    [case] = report["results"]
                    self.assertEqual(case["precondition_result"], "SAT")
                    self.assertTrue(case["instance"]["predicate_view"])
                    self.assertTrue(case["execution_completed"], case["reason"])
                    self.assertEqual(case["status"], expected)
                    [post] = [v for v in case["vc_results"] if v["kind"] == "return"]
                    self.assertEqual(post["status"], status)

    def test_compact_arithmetic_keeps_the_operator_safety_check(self):
        for expression, value in (("x+1", 2147483647), ("3/x", 0), ("3%x", 0)):
            with self.subTest(expression=expression):
                report = self.run_program(
                    "int caller(int x) /*@ Require emp Ensure emp */ { return "
                    + expression + "; }",
                    [{"args": {"x": value}, "memory": []}],
                )
                self.assertEqual(report["summary"]["paired_outcomes"], {"CRASH/CRASH": 1})
                for branch in report["branches"].values():
                    case = read(branch["report"])["results"][0]
                    self.assertEqual(case["phases"]["safety"], "FAIL")

    def test_inline_callee_checks_each_head_against_a_private_snapshot(self):
        source = """int count(int n)
        /*@ With k Require n == k && k == 2 && emp Ensure __return == k && emp */
        { int i=0;
          /*@ Assert i == 42 && emp */
          /*@ Inv n@pre == k && 0 <= i && i <= LIMIT && emp */
          while(i<n) { i++; }
          return i;
        }
        int caller(int x) /*@ Require x == 2 && emp Ensure __return == 2 && emp */
        { return count(x); }"""
        for limit, status in (("k", "PASS"), ("1", "FAIL")):
            with self.subTest(limit=limit):
                report = self.run_program(
                    source.replace("LIMIT", limit), [{"args": {"x": 2}, "memory": []}]
                )
                self.assertEqual(
                    report["summary"]["paired_outcomes"], {status + "/PASS": 1}
                )
                case = read(report["branches"]["inline"]["report"])["results"][0]
                self.assertEqual(case["instance"]["return_value"], 2)
                self.assertEqual(case["phases"]["postcondition"], "PASS")
                events = case["abstraction_events"]
                self.assertIn(
                    {"kind": "loop-invariant", "function": "count", "count": 3}, events
                )
                self.assertFalse(any(e["kind"] == "annotation-check" for e in events))

    def test_capture_and_replay_are_exact_for_heap_and_return(self):
        source = """int caller(int *p)
        /*@ With (v: Z) Require v < 2147483647 && data_at(p,int,v)
            Ensure __return == v && data_at(p@pre,int,v+1) */
        { int old = *p; *p = old + 1; return old; }"""
        capture = self.run_program(
            source, [{"id": "first", "args": {"p": 4096}, "values": {"v": 7}}]
        )
        self.assertEqual(capture["summary"]["PASS"], 1)
        rows = read(capture["executions"])
        self.assertEqual(rows[0]["memory"], [cell(7)])
        self.assertEqual(rows[0]["outcome"], {"return": 7, "memory": [cell(8)]})
        del rows[0]["values"]
        for label, value, after in (
            ("return", 9, 8),
            ("heap", 7, 7),
            ("missing", 7, None),
        ):
            rows.append(
                dict(
                    rows[0],
                    id=label,
                    outcome={
                        "return": value,
                        "memory": [] if after is None else [cell(after)],
                    },
                )
            )
        results = self.run_program(source, rows)
        self.assertEqual(results["summary"]["paired_outcomes"], {"PASS/PASS": 4})
        self.assertEqual(results["summary"]["concrete_executions"], 1)
        good, *bad = results["results"]
        self.assertEqual(good["status"], "PASS")
        self.assertTrue(good["same_entry"])
        self.assertEqual(good["bindings"], {"v": 7})
        for c in bad:
            self.assertEqual(
                (c["status"], c["reason"]), ("ERROR", "execution_mismatch")
            )

    def test_auto_unknown_goes_to_local_itp_only_with_proof_goals(self):
        report = self.run_program(
            """/*@ Extern Coq (arbitrary : Z -> Prop) */
        int caller(void) /*@ Require emp Ensure arbitrary(__return) && emp */ { return 0; }""",
            [
                {"args": {}, "memory": []},
                {
                    "id": "stale",
                    "args": {},
                    "memory": [],
                    "outcome": {"return": 99, "memory": []},
                },
            ],
        )
        self.assertEqual(report["summary"]["UNKNOWN"], 1)
        self.assertEqual(report["results"][1]["replay"], "MISMATCH")
        for mode in ("inline", "modular"):
            itp = report["branches"][mode]["itp"]
            self.assertEqual(itp["model_calls"], 0)
            self.assertEqual(itp["missing_candidates"], ["case_001"])
            self.assertEqual(report["results"][0][mode]["itp_status"], "UNKNOWN")
            self.assertEqual(report["results"][1][mode]["itp_status"], "NOT_RUN")
            self.assertTrue(read(itp["report"])["itp_vcs"])

    def test_invalid_trace_and_ambiguous_policy_are_rejected(self):
        src = "int caller(void) /*@ Require emp Ensure emp */ {return 0;}"
        for row in (
            {"args": {}, "outcome": {}},
            {"memory": [], "outcome": {"return": 0, "memory": []}},
            {"args": {}, "memory": [], "outcome": {"return": False, "memory": []}},
            {
                "args": {},
                "memory": [],
                "outcome": {"return": 0, "memory": [cell(7)] * 2},
            },
        ):
            with self.assertRaises(core.JobError):
                self.run_program(src, [row])
        with self.assertRaisesRegex(core.JobError, "boundary policies"):
            self.run_program(src, execution="both", assertion_vc=True)
        with self.assertRaisesRegex(core.JobError, "boundary policies"):
            self.run_program(src, execution="both", invariant_vc=False)

    def test_unrelated_entries_or_missing_traces_cannot_jointly_pass(self):
        first = {"instance": {"initial_memory": [cell(4)]}, "bindings": {"n": 4}}
        for changes in (
            {"bindings": {"n": 5}},
            {"instance": {"initial_memory": [cell(5)]}},
        ):
            self.assertFalse(_same_entry(first, dict(first, **changes)))
        ok = {"status": "PASS"}
        self.assertEqual(_verdict(ok, ok, False, {"complete": True}, None)[0], "ERROR")
        self.assertEqual(
            _verdict(ok, ok, True, {"complete": False}, None)[0], "UNKNOWN"
        )
