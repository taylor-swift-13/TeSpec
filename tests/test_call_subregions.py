"""Check the observed byte offsets and preservation of the rest of a region."""

import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from spectest.c_driver import capture
from spectest.core import run_job

ROOT = Path(__file__).resolve().parents[1]
HEADERS = """#include "verification_stdlib.h"
#include "verification_list.h"
#include "int_array_def.h"
"""
PREFIX = (
    HEADERS
    + """int *acquire(int n)
/*@ Require n > 0 && n < INT_MAX && emp
    Ensure __return != 0 && IntArray::undef_full(__return, n) */;
"""
)
SOURCE = (
    PREFIX
    + """void put(int *p)
/*@ Require IntArray::undef_full(p, 1)
    Ensure IntArray::full(p, 1, cons(77,nil)) */;
int *example(int v)
/*@ Require v == 9 && emp
    Ensure __return != 0 &&
           IntArray::full(__return,4,cons(77,cons(9,cons(77,cons(9,nil))))) */
{
    int *p = acquire(4);
    put(p);
    put(p + OFFSET);
    p[1] = v;
    p[3] = v;
    return p;
}
"""
)


MULTI = (
    PREFIX
    + """void put(int *p)
/*@ Require IntArray::undef_full(p, 2)
    Ensure IntArray::full(p, 2, cons(77,cons(6,nil))) */;
int *example(int v)
/*@ Require v == 9 && emp
    Ensure __return != 0 &&
           IntArray::full(__return,4,cons(9,cons(9,cons(77,cons(6,nil))))) */
{
    int *p = acquire(4);
    p[0] = v;
    put(p + OFFSET);
    p[1] = v;
    return p;
}
"""
)

PAINT = """void paint(int *dst)
/*@ Require IntArray::undef_full(dst,2)
    Ensure IntArray::full(dst,2,cons(77,cons(6,nil))) */;
"""

TWO_ROOTS = """void example(int *p, int *q)
/*@ Require IntArray::undef_full(p,COUNT) * IntArray::undef_full(q,4)
    Ensure IntArray::full(p,4,cons(1,cons(2,cons(77,cons(6,nil))))) *
           IntArray::full(q,4,cons(3,cons(4,cons(5,cons(9,nil))))) */
{
    p[0] = 1;
    q[0] = 3;
    paint(p + 2);
    p[1] = 2;
    q[1] = 4;
    q[2] = 5;
    q[3] = 9;
}
"""

TYPED = """void example(int *p)
/*@ Require IntArray::undef_full(p,4)
    Ensure IntArray::full(p,4,cons(1,cons(2,cons(77,cons(6,nil))))) */
{
    p[0] = 1;
    paint(CAST(p + 2));
    p[1] = 2;
}
"""


@unittest.skipUnless(os.getenv("TESPEC_COQ_INTEGRATION"), "requires QCP runtime")
class SubregionTests(unittest.TestCase):
    def execute(self, program, driver, expected, *, scope="owned"):
        with TemporaryDirectory() as work:
            root = Path(work)
            main = root / "main.c"
            main.write_text(driver)
            source = root / "target.c"
            source.write_text(program)
            binding = capture(source, "example", main)
            config = {
                "execution": "both",
                "memory_scope": scope,
                "include_dirs": ["QCP_examples/QCP_demos_human"],
                "qcip_root": str(ROOT / "runtime/qcip"),
            }
            if binary := os.getenv("TESPEC_TEST_EXECUTOR"):
                config["binary"] = binary
            job = root / "job.json"
            job.write_text(
                json.dumps(
                    {
                        "source": source.name,
                        "function": "example",
                        "binds": [binding],
                        "qcp": config,
                    }
                )
            )
            report = run_job(job, root / "run")
            [row] = report["results"]
            self.assertEqual(row["status"], expected, row["reason"])

            def arm(name):
                path = Path(report["branches"][name]["report"])
                [case] = json.loads(path.read_bytes())["results"]
                return case

            return binding, arm("inline"), arm("modular")

    def check_calls(self, program, tests, expected_values):
        main = "int *example(int); int main(void){ example(9); return 0; }"
        for offset, expected in tests:
            with self.subTest(offset=offset):
                _, case, _ = self.execute(
                    program.replace("OFFSET", str(offset)), main, expected
                )
                memory = (case.get("instance") or {}).get("final_memory")
                if expected == "PASS":
                    cells = {cell["address"]: cell["value"] for cell in memory}
                    base = case["instance"]["return_value"]
                    self.assertEqual(
                        cells, {base + 4 * i: v for i, v in enumerate(expected_values)}
                    )
                elif offset != 0:
                    self.assertIsNone(memory)
                else:
                    self.assertTrue(any(cell["value"] is None for cell in memory))

    def check_paint(self, program, main, expected, *, owned=4):
        binding, left, right = self.execute(
            HEADERS + program, main, expected, scope="caller"
        )
        p = binding["args"]["p"]
        cells = {p + 4 * i: v for i, v in enumerate([1, 2, 77, 6])}
        if "q" in binding["args"]:
            q = binding["args"]["q"]
            self.assertNotEqual(p, q)
            cells.update({q + 4 * i: v for i, v in enumerate([3, 4, 5, 9])})
        frame = {p + 4 * i for i in range(owned, 4)}
        for case in (left, right):
            self.assertEqual(case["precondition_result"], "SAT")
            self.assertEqual(case["status"], expected)
            initial = case["instance"]["initial_memory"]
            self.assertEqual({c["address"] for c in initial}, cells.keys() - frame)
            caller = case["memory_search"].get("caller_frame", [])
            self.assertEqual({c["address"] for c in caller}, frame)
            if expected != "PASS":
                self.assertEqual(
                    case["executor_error"]["fault_code"], "unresolved_call_permission"
                )
                self.assertEqual(
                    [e["function"] for e in case["abstraction_events"]], ["paint"]
                )
                self.assertFalse(case["resource_transfers"])
                self.assertFalse(case["instance"].get("external_calls"))
                self.assertIsNone(case["instance"]["final_memory"])
        if expected == "PASS":
            [event] = right["resource_transfers"]
            self.assertEqual(event["function"], "paint")
            self.assertTrue(event["cell_view"])
            [call] = left["instance"]["external_calls"]
            self.assertEqual(
                (call["consumed"], call["returned"], call["created"]), (2, 2, 0)
            )
            final = left["instance"]["final_memory"]
            self.assertEqual({c["address"]: c["value"] for c in final}, cells)

    def test_distinct_roots_at_equal_offsets(self):
        # p[3] can remain with the caller. The callee cannot borrow q[3].
        main = "void example(int*, int*); int main(void){ int p[4]; int q[4]; example(p,q); return 0; }"
        for count, expected in [(4, "PASS"), (3, "UNKNOWN")]:
            with self.subTest(count=count):
                program = PAINT + TWO_ROOTS.replace("COUNT", str(count))
                self.check_paint(program, main, expected, owned=count)

    def test_equal_width_different_store_types(self):
        main = "void example(int*); int main(void){ int p[4]; example(p); return 0; }"
        self.check_paint(PAINT + TYPED.replace("CAST", ""), main, "PASS")
        unsigned = PAINT.replace("int *dst", "unsigned int *dst").replace(
            "IntArray", "UIntArray"
        )
        self.check_paint(
            unsigned + TYPED.replace("CAST", "(unsigned int *)"), main, "UNKNOWN"
        )

    def test_two_disjoint_writes_and_controls(self):
        # A repeated write leaves a hole. A one-past pointer has no writable cell.
        self.check_calls(
            SOURCE, [(2, "PASS"), (0, "UNKNOWN"), (4, "UNKNOWN")], [77, 9, 77, 9]
        )

    def test_scaled_multi_cell_permission(self):
        # At offset 3 only the first of two required cells is available.
        self.check_calls(MULTI, [(2, "PASS"), (3, "UNKNOWN")], [9, 9, 77, 6])
