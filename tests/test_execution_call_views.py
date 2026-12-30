"""Native modular calls between exact typed cells and finite array contracts."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from spectest import core

LEND = """/*@ With xs
    Require n == Zlength(xs) && IntArray::seg(p, 0, n, xs)
    Ensure IntArray::seg(p, 0, n, xs) */"""
CELLS = "data_at(4096,int,11) * data_at(4100,int,3)"


class CallViewTests(unittest.TestCase):
    def execute(self, heap, count, contract=LEND, *, read="0", result=0):
        # Feed the exact entry directly to the executor. A preceding memory
        # search could otherwise repair the missing or mistyped test cells.
        source = f"""#include "verification_stdlib.h"
#include "verification_list.h"
#include "int_array_def.h"
void lend(int *p, int n)
{contract};
int probe(int *p)
/*@ Require p == 4096 && {heap}
    Ensure __return == {result} && {heap} */
{{ lend(p, {count}); return {read}; }}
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

    def test_folds_by_address_then_restores_contents_and_frame(self):
        heap = "data_at(4100,int,3) * data_at(4104,int,8) * data_at(4096,int,11)"
        state = self.execute(heap, 2, read="p[1] + p[2]", result=11)["spec_test"]
        self.assertEqual(state["overall"], "PASS", state)
        self.assertIn(
            {"kind": "contract-use", "function": "lend", "count": 1},
            state["abstraction_events"],
        )

    def test_empty_interval_needs_no_storage(self):
        state = self.execute("emp", 0)["spec_test"]
        self.assertEqual(state["overall"], "PASS", state)

    def test_no_partial_or_duplicate_grants(self):
        overlap = """/*@ With xs
            Require IntArray::seg(p, 0, n, xs) * IntArray::seg(p, 0, n, xs)
            Ensure IntArray::seg(p, 0, n, xs) */"""
        short = """/*@ Require IntArray::seg(p, 0, n, cons(11,nil))
                        Ensure emp */"""
        for label, heap, count, contract in (
            ("negative length", "emp", -1, LEND),
            ("missing cell", "data_at(4096,int,11)", 2, LEND),
            ("wrong type", "data_at(4096,char,11)", 1, LEND),
            ("uninitialized", "undef_data_at(4096,int)", 1, LEND),
            ("overlap", CELLS, 2, overlap),
            ("wrong length", CELLS, 2, short),
        ):
            with self.subTest(label=label):
                report = self.execute(heap, count, contract)
                self.assertFalse(report["spec_test"]["completed"], report)
                self.assertEqual(report["spec_test"]["overall"], "UNKNOWN")
                self.assertEqual(
                    report["errormessage"]["fault_code"], "unresolved_call_permission"
                )

    def test_callee_requires_wrong_value_even_when_final_heap_is_correct(self):
        contract = """/*@ Require IntArray::seg(p, 0, n, cons(11,cons(9,nil)))
                           Ensure IntArray::seg(p, 0, n, cons(11,cons(3,nil))) */"""
        state = self.execute(CELLS, 2, contract)["spec_test"]
        self.assertEqual(state["phases"]["postcondition"], "PASS", state)
        self.assertEqual(state["overall"], "FAIL", state)
        self.assertIn(
            ("partial_solve", "INVALID"),
            [(q["kind"], q["status"]) for q in state["vc_results"]],
        )
