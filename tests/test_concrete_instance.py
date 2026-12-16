"""Full executor regressions for Require -> one execution -> Ensure."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from spectest.core import JobError, bundled_qcp_binary, run_job
from spectest.preflight import export_program_preflight

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path(os.environ.get("TESPEC_TEST_EXECUTOR", bundled_qcp_binary()))
PICK = """int pick(int x)
/*@ Require (x == 0 && emp) || (x == 1 && emp)
    Ensure __return == x && emp */
{ return x; }
"""
BUMP = """int bump(int *p)
/*@ inc With (v: Z)
    Require 7 <= v && v <= 9 && data_at(p, int, v)
    Ensure __return == v + 1 && data_at(p@pre, int, v + 1) */
/*@ heap With (v: Z)
    Require 7 <= v && v <= 9 && data_at(p, int, v)
    Ensure __return == v + 1 && data_at(p@pre, int, v) */
/*@ result With (v: Z)
    Require 7 <= v && v <= 9 && data_at(p, int, v)
    Ensure __return == v && data_at(p@pre, int, v + 1) */
{ *p = *p + 1; return *p; }
"""


@unittest.skipUnless(importlib.util.find_spec("z3"), "requires z3-solver")
class ConcreteInstanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.source = self.base / "program.c"
        self.job = self.base / "job.json"
        self.out = self.base / "out"

    def execute(self, program, function, *, config=None, **extra):
        self.source.write_text(program)
        job = {
            "source": str(self.source),
            "function": function,
            "auto_bind": True,
            "qcp": {"binary": str(BINARY), **(config or {})},
        }
        self.job.write_text(json.dumps({**job, **extra}))
        return run_job(self.job, self.out)["results"]

    def test_one_entry_and_no_disjunct_can_escape_input(self):
        cases = [{"args": {"x": n}} for n in (0, 1, 2)]
        a, b, c = self.execute(PICK, "pick", binds=cases)
        self.assertEqual(
            [a["status"], b["status"], c["status"]], ["PASS", "PASS", "INVALID"]
        )
        self.assertEqual(
            [a["instance"]["return_value"], b["instance"]["return_value"]], [0, 1]
        )
        self.assertEqual(c["instance"]["entry_branch"], 0)
        self.assertEqual(c["instance"]["return_count"], 0)
        self.assertFalse(c["execution_completed"])

    def test_actual_post_state_is_independent_of_selected_ensure(self):
        cases = [
            {"spec": label, "values": {"v": 7}} for label in ["inc", "heap", "result"]
        ]
        good, heap, result = self.execute(BUMP, "bump", binds=cases)
        self.assertEqual(
            [a["status"] for a in (good, heap, result)], ["PASS", "FAIL", "FAIL"]
        )
        for row in (good, heap, result):
            self.assertEqual(row["generated_inputs"], ["p"])
            self.assertEqual(row["instance"], good["instance"])
            self.assertEqual(row["phases"]["postcondition"], row["status"])
        inst = good["instance"]
        self.assertTrue(inst["complete"])
        self.assertEqual(inst["return_value"], 8)
        self.assertEqual(inst["initial_memory"][0]["value"], 7)
        self.assertEqual(inst["final_memory"][0]["value"], 8)
        self.assertEqual(inst["initial_memory"][0]["address"], good["arguments"]["p"])

    def test_replay_and_preflight_keep_the_same_specialization(self):
        [a] = self.execute(BUMP, "bump", spec="inc", binds=[{"args": {"p": 8192}}])
        self.assertEqual(a["status"], "PASS")
        self.assertIn(a["bindings"]["v"], range(7, 10))
        self.assertEqual(a["arguments"]["p"], 8192)
        pre = export_program_preflight(self.job, self.base / "pre")
        self.assertEqual(pre["input"]["sha256"], a["generated_source_sha256"])
        report = json.loads((self.out / "report.json").read_text())
        self.assertEqual(report["summary"]["concrete_executions"], 1)
        binds = json.loads(Path(report["resolved_binds"]).read_text())
        [b] = self.execute(BUMP, "bump", binds=binds)
        self.assertEqual(b["instance"], a["instance"])
        self.assertEqual(b["generated_inputs"], [])

    def test_one_local_existential_is_used_by_the_body(self):
        [row] = self.execute(
            """int read_one(int *p)
        /*@ Require exists (v: Z), v == 37 && data_at(p, int, v)
            Ensure __return == 37 && data_at(p@pre, int, 37) */
        {return *p;}""",
            "read_one",
        )
        self.assertEqual(row["status"], "PASS")
        self.assertEqual(row["instance"]["initial_memory"][0]["value"], 37)
        self.assertEqual(row["instance"]["return_count"], 1)
        self.assertEqual(row["instance"]["return_value"], 37)

    def test_infeasible_generated_input_is_not_an_ensure_failure(self):
        [row] = self.execute(
            "int f(int x) /*@ Require x > 2 && x < 1 Ensure emp */ {return x;}", "f"
        )
        self.assertEqual(row["status"], "UNKNOWN")
        self.assertEqual(row["phases"]["execution"], "NOT_RUN")

    def test_existential_uses_strict_bounds_relative_to_input(self):
        [row] = self.execute(
            """int read_one(int *p, int x)
        /*@ Require exists (v: Z), x < v && v < x + 2 && data_at(p, int, v)
            Ensure __return == x + 1 && data_at(p@pre, int, x + 1) */
        {return *p;}""",
            "read_one",
            binds=[{"args": {"x": 319}}],
        )
        self.assertEqual(row["status"], "PASS")
        self.assertEqual(row["instance"]["return_value"], 320)

    def test_disjoint_cells_cannot_alias(self):
        program = """int f(int *p,int *q)
        /*@ Require data_at(p,int,3) * data_at(q,int,4)
            Ensure __return == 3 && data_at(p,int,3) * data_at(q,int,4) */
        { return *p; }"""
        disjoint, alias = self.execute(
            program, "f", binds=[{}, {"args": {"p": 4096, "q": 4096}}]
        )
        self.assertEqual(disjoint["status"], "PASS")
        self.assertEqual(alias["status"], "INVALID")
        self.assertEqual(alias["instance"]["return_count"], 0)

    def test_c_parameter_named_from_and_float_bits(self):
        [row] = self.execute(
            """float f(float from)
        /*@ Require emp Ensure __return == from */ {return from;}""",
            "f",
        )
        self.assertEqual(row["status"], "PASS")
        self.assertEqual(row["instance"]["return_value"], "fp32:0x3f800000")

    def test_external_contract_and_modular_execution_cannot_count_as_tests(self):
        [row] = self.execute(
            """int get(void) /*@ Require emp Ensure __return == 1 */;
            int f(void) /*@ Require emp Ensure __return == 1 */ { return get(); }""",
            "f",
        )
        self.assertEqual(row["status"], "UNKNOWN")
        self.assertFalse(row["instance"]["complete"])
        with self.assertRaisesRegex(JobError, "inline"):
            self.execute(PICK, "pick", config={"execution": "modular"})

    def test_array_initialization_and_in_place_update(self):
        program = ROOT / "cases/cav_more/source/array_reverse_in_place.c"
        [row] = self.execute(
            program.read_text(),
            "array_reverse_in_place",
            config={"include_dirs": ["QCP_examples/QCP_demos_human"]},
        )
        self.assertEqual(row["status"], "PASS")

        def data(key):
            return [
                c["value"]
                for c in sorted(row["instance"][key], key=lambda c: c["address"])
            ]

        self.assertEqual(data("initial_memory"), [1, 2, 3])
        self.assertEqual(data("final_memory"), [3, 2, 1])
        self.assertIsNone(row["instance"]["return_value"])

    def test_early_loop_return_has_no_second_condition_state(self):
        [row] = self.execute(
            """int f(int n)
        /*@ Require n == 3 Ensure __return == 1 */
        { for(int i=0;i<n;++i) { if(i==1) return i; if(i>2) return 4; }
          return 0; }""",
            "f",
        )
        self.assertEqual(row["status"], "PASS")
        self.assertEqual(row["instance"]["return_value"], 1)

    def test_cli_without_binds_selects_named_contract(self):
        self.source.write_text(BUMP)
        p = subprocess.run(
            [
                sys.executable,
                "-m",
                "spectest",
                "run",
                str(self.source),
                "--function",
                "bump",
                "--spec",
                "inc",
                "--qcp-binary",
                str(BINARY),
                "--output-dir",
                str(self.out),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        row = json.loads((self.out / "report.json").read_text())["results"][0]
        self.assertTrue(row["instance"]["complete"])
        self.assertEqual(row["spec"], "inc")
