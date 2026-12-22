"""Modular boundaries keep symbolic states and cannot enter the sampler."""
from __future__ import annotations

import os
from pathlib import Path
import unittest

from tests import test_execution_strategies as support

ROOT = Path(__file__).resolve().parents[1]
HEAD = '#include "verification_stdlib.h"\n#include "int_array_def.h"\n'


def source(post: str, pre: str | None = None) -> str:
    contents = "IntArray::full(p,2,cons(9,cons(13,nil)))"
    return HEAD + """void preserve(int *p)
/*@ With (xs : list Z) Require IntArray::full(p,2,xs)
    Ensure """ + post + """ */;
int sample(int *p)
/*@ Require p == 4096 && """ + (pre or contents) + """
    Ensure __return == 13 && """ + contents + """ */
{ preserve(p); return p[1]; }
"""


@unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "select a native candidate")
class ModularBoundaryInstanceTests(unittest.TestCase):
    def run_instance(self, text, mode="all-boundaries"):
        return support.NativeExecutionStrategyTests().run_source(
            text, "modular", mode,
            include_dirs=[str(ROOT / "runtime/qcip/QCP_examples/QCP_demos_human")],
        )

    def test_matching_ownership_cannot_hide_a_false_call_requirement(self):
        text = """int external(int x) /*@ Require x > 7 Ensure __return == 0 */;
int sample(int x) /*@ Require x == 3 Ensure __return == 0 */
{ return external(x); }
"""
        case, _ = support.NativeExecutionStrategyTests().run_source(
            text, "modular", "all-boundaries", arguments={"x": 3}
        )
        self.assertEqual(case["status"], "FAIL")
        obligations = [v for v in case["vc_results"] if v["kind"] == "partial_solve"]
        self.assertEqual(len(obligations), 1)
        self.assertEqual(obligations[0]["status"], "INVALID")
        self.assertEqual(obligations[0]["proof_roots"], ["sample_partial_solve_wit_1_pure"])

    def test_alias_cannot_supply_two_cells_or_change_the_surviving_value(self):
        template = """int sample(int *p, int *q)
/*@ Require p == 4096 && p == q && *p == 7 Ensure __return == 7 && *p == 7 */
{
  /*@ Assert (data_at(p,int,7) * data_at(q,int,7)) || data_at(p,int,VALUE) */
  return *p;
}
"""
        for value, status in ((7, "PASS"), (8, "FAIL")):
            with self.subTest(value=value):
                case, _ = support.NativeExecutionStrategyTests().run_source(
                    template.replace("VALUE", str(value)), "modular", "all-boundaries",
                    arguments={"p": 4096, "q": 4096},
                )
                self.assertEqual(case["status"], status)
                self.assertEqual(case["vc_results"][0]["kind"], "entailment")

    def test_directed_loop_uses_checked_branch_coverage(self):
        text = """int sample(int x) /*@ Require x == 1 Ensure __return == 1 */
{
  /*@ Destruct $ all with a: x == 0; b: CONDITION */
  /*@ Inv a: x == 0; b: x == 1 */
  while (x == 1) { return 1; }
  return 1;
}
"""
        for guard, status in (("x != 0", "PASS"), ("x == 2", "FAIL")):
            with self.subTest(guard=guard):
                case, _ = support.NativeExecutionStrategyTests().run_source(
                    text.replace("CONDITION", guard), "modular", "all-boundaries",
                    arguments={"x": 1},
                )
                self.assertEqual(case["status"], status)
                self.assertTrue(any(v["kind"] == "safety" for v in case["vc_results"]))

    def test_back_edge_proves_the_selected_case_and_its_exit(self):
        template = """int sample(int x) /*@ Require x == 2 Ensure __return >= 8 */ {
    int y = 4;
    /*@ Inv
        before: x <= 4 && y == 4;
        after: x > 4 && x == y
        with all ==> before
    */
    while (x < 8) {
        if (x < 4) {
            x++;
        } else {
            x++;
            y++;
            /*@ before ==> DEST */
        }
    }
    return y;
}"""
        for destination, expected, status in (
            ("after", ">= 8", "PASS"),
            ("before", ">= 8", "FAIL"),
            ("after", "== 8", "FAIL"),  # The exit invariant does not imply equality.
        ):
            with self.subTest(destination=destination, expected=expected):
                source = template.replace("DEST", destination).replace(">= 8", expected)
                case, _ = support.NativeExecutionStrategyTests().run_source(
                    source, "modular", "all-boundaries", arguments={"x": 2}
                )
                self.assertEqual(case["status"], status)

    def test_explicit_array_contents_preserved_without_sampling(self):
        for mode in ("entry-exit", "all-boundaries"):
            with self.subTest(mode=mode):
                case, _ = self.run_instance(source("IntArray::full(p,2,xs)"), mode)
                self.assertEqual(case["status"], "PASS", case)
                self.assertTrue(case["execution_completed"])
                self.assertEqual(case["sampling_events"], [])
                self.assertNotIn("modular_instantiation", case)

    def test_default_symbolic_mode_keeps_explicit_array_result(self):
        case, _ = self.run_instance(source("IntArray::full(p,2,xs)"))
        self.assertEqual(case["status"], "PASS", case)
        self.assertEqual(case["sampling_events"], [])

    def test_shape_only_post_keeps_original_state_and_unproved_obligations(self):
        case, _ = self.run_instance(source("IntArray::full_shape(p,2)"))
        self.assertNotEqual(case["status"], "PASS", case)
        self.assertEqual(case["sampling_events"], [])
        self.assertTrue(case["vc_results"], case)

    def test_overlapping_array_and_cell_is_invalid_entry(self):
        case, _ = self.run_instance(source("IntArray::full(p,2,xs)",
            "IntArray::full(p,2,cons(9,cons(13,nil))) * data_at(p,int,9)"))
        self.assertNotEqual(case["status"], "PASS", case)
        self.assertEqual(case["precondition_result"], "UNSAT", case)

    def test_incorrect_array_length_is_invalid_entry(self):
        case, _ = self.run_instance(source("IntArray::full(p,2,xs)",
            "IntArray::full(p,2,cons(9,nil))"))
        self.assertNotEqual(case["status"], "PASS", case)
        self.assertEqual(case["precondition_result"], "UNSAT", case)


if __name__ == "__main__":
    unittest.main()
