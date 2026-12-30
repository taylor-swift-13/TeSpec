"""Composition of modular call witnesses, byte intervals and pure obligations."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from spectest import core

EXTENDED = """/*@ With xs k
    Require k == Zlength(xs) && %s IntArray::full(p, k+1, app(xs,cons(23,nil)))
    Ensure IntArray::full(p, k+1, app(xs,cons(23,nil))) */"""

RESERVE = """int *reserve(int n)
    /*@ Require n > 0
        Ensure __return != 0 && IntArray::undef_full(__return,n) */;
void borrow(int *p, int n)
    /*@ With xs
        Require Zlength(xs) == n && IntArray::seg(p,0,n,xs)
        Ensure IntArray::seg(p,0,n,xs) */;
"""


class CallCompositionTests(unittest.TestCase):
    def execute(self, body):
        source = f"""#include "verification_stdlib.h"
#include "verification_list.h"
#include "int_array_def.h"
{body}
"""
        binary = os.environ.get("TESPEC_TEST_EXECUTOR") or os.environ.get("SAC_SYMEXEC")
        config = {
            "execution": "modular",
            "include_dirs": ["QCP_examples/QCP_demos_LLM"],
        }
        if binary:
            config["binary"] = str(Path(binary).resolve())
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            path = work / "input.c"
            path.write_text(source)
            qcp = core._parse_qcp_config({"qcp": config}, work, work)
            command = core._qcp_command(qcp, path, "probe", None, work / "vc")
            proc = subprocess.run(
                [*command, "--concrete-entry"],
                cwd=work,
                check=False,
                capture_output=True,
                text=True,
                timeout=qcp.timeout_seconds,
                env={**os.environ, "ASAN_OPTIONS": "detect_leaks=0"},
            )
        self.assertIn(proc.returncode, (0, 1), proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["spec_test"]["precondition_result"], "SAT", report)
        return report

    def extended(self, first=11, second=23, pure=""):
        heap = (
            f"data_at(4096,int,{first}) * data_at(4104,int,7)"
            f" * data_at(4100,int,{second})"
        )
        return self.execute(f"""
void lend(int *p)
{EXTENDED % pure};
int probe(int *p)
/*@ Require p == 4096 && {heap}
    Ensure __return == 30 && {heap} */
{{ lend(p); return p[1] + p[2]; }}
""")

    def test_payload_solves_length_and_preserves_frame(self):
        state = self.extended()["spec_test"]
        self.assertEqual(state["overall"], "PASS", state)
        (transfer,) = state["resource_transfers"]
        self.assertTrue(transfer["cell_view"])
        self.assertEqual(transfer["inferred"], 2)
        self.assertEqual(transfer["observed"], 2)
        self.assertEqual(transfer["required"], 1)
        self.assertGreaterEqual(transfer["frame"], 1)
        self.assertEqual(transfer["opened"], transfer["surviving"])

    def test_original_pure_side_condition_is_still_a_vc(self):
        state = self.extended(pure="k > 5 &&")["spec_test"]
        self.assertEqual(state["phases"]["postcondition"], "PASS")
        self.assertEqual(state["overall"], "FAIL", state)
        self.assertIn(
            ("partial_solve", "INVALID"),
            [(q["kind"], q["status"]) for q in state["vc_results"]],
        )

    def test_missing_or_ambiguous_derived_suffix_stays_unresolved(self):
        for first, second in ((11, 22), (23, 23)):
            with self.subTest(first=first, second=second):
                report = self.extended(first, second)
                self.assertFalse(report["spec_test"]["completed"], report)
                self.assertEqual(report["spec_test"]["resource_transfers"], [])
                self.assertEqual(
                    report["errormessage"]["fault_code"], "unresolved_call_permission"
                )

    def test_fresh_allocation_keeps_its_identity_through_scaled_offsets(self):
        result = self.execute(
            RESERVE
            + """
int probe(void)
/*@ Require emp Ensure exists p, __return == 23 &&
    data_at(p,int,11) * data_at(p+4,int,23) */
{
    int *p = reserve(2);
    p[0] = 11;
    p[1] = 23;
    borrow(p, 2);
    return p[1];
}"""
        )
        state = result["spec_test"]
        self.assertTrue(state["completed"], result)
        start, transfer = state["resource_transfers"]
        self.assertEqual(start["function"], "reserve")
        self.assertTrue(transfer["cell_view"])
        self.assertEqual(transfer["observed"], 2)
        self.assertEqual(transfer["function"], "borrow")

    def test_disjoint_allocations_cannot_fill_each_others_holes(self):
        result = self.execute(
            RESERVE
            + """
int probe(void)
/*@ Require emp Ensure emp */
{
    int *p = reserve(2);
    int *q = reserve(2);
    p[0] = 11;
    q[1] = 23;
    borrow(p, 2);
    return 0;
}"""
        )
        state = result["spec_test"]
        self.assertFalse(state["completed"], result)
        self.assertEqual(
            result["errormessage"]["fault_code"], "unresolved_call_permission"
        )
        self.assertEqual(
            [x["function"] for x in state["resource_transfers"]], ["reserve", "reserve"]
        )
