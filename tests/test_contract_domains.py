"""Check modular return domains and the VCs for discarded paths."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from spectest import core


CHOICE = """int choose(void)
/*@ Require emp Ensure 0 <= __return && __return <= 1 && emp */
{ return 1; }
int caller(void) /*@ Require emp Ensure __return == 7 && emp */
{
    int x = choose();
"""


def floating(width, literal, post):
    kind = "float" if width == 32 else "double"
    suffix = "f" if width == 32 else ""
    return f"""{kind} measure(void)
/*@ Require emp Ensure {post} */
{{ return {literal}{suffix}; }}
{kind} caller(void)
/*@ Require emp Ensure __return == fp{width}(0.0) && emp */
{{ return measure(); }}
"""


class ContractDomains(unittest.TestCase):
    def execute(self, source, mode="modular"):
        binary = (os.getenv("TESPEC_TEST_EXECUTOR") or os.getenv("SAC_SYMEXEC")
                  or core.bundled_qcp_binary())
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "input.c").write_text(source)
            job = root / "job.json"
            job.write_text(json.dumps({
                "source": "input.c", "function": "caller",
                "binds": [{"args": {}, "memory": []}],
                "qcp": {"binary": str(Path(binary).resolve()), "execution": mode},
            }))
            [case] = core.run_job(job, root / "out", backend="native")["results"]
            self.assertEqual(case.get("precondition_result"), "SAT", case.get("error"))
            self.assertTrue(case["execution_completed"], case["reason"])
            self.assertTrue(case["memory_search"]["exact_memory_match"])
            raw = json.loads(Path(case["stdout"]).read_bytes())["spec_test"]
            self.assertEqual(case["vc_results"], raw["vc_results"])
            return case, Path(case["vc"]["files"]["goal"]).read_text()

    def original(self, vc, goals):
        [name] = vc["proof_roots"]
        head = f"Definition {name} :="
        self.assertEqual(goals.count(head), 1)
        return goals.split(head)[1].split("\nDefinition ")[0].split("\nModule Type ")[0]

    def discarded(self, case, goals):
        rows = [v for v in case["vc_results"]
                if v["kind"] == "safety" and "prop_false" in v["goal"]]
        for row in rows:
            self.assertEqual(row["name"], "branch_annotation")
            self.assertIn("False", self.original(row, goals))
        return rows

    def test_every_discarded_path_gets_a_separate_obligation(self):
        source = CHOICE + """
    if (x) x = 2; else x = 5;
    /*@ Branch clear all */
    return x + 5;
}"""
        case, goals = self.execute(source)
        rows = self.discarded(case, goals)
        self.assertEqual([v["status"] for v in rows], ["INVALID", "INVALID"])
        self.assertNotEqual(rows[0]["proof_roots"], rows[1]["proof_roots"])
        self.assertNotEqual(rows[0]["path"], rows[1]["path"])
        self.assertEqual((case["status"], case["reason"]), ("FAIL", "invalid_path_vc"))

        case, goals = self.execute(source, "inline")
        self.assertEqual(case["status"], "PASS")
        self.assertEqual(case["instance"]["return_value"], 7)
        self.assertEqual(self.discarded(case, goals), [])

    def test_successful_return_does_not_excuse_a_reachable_clear(self):
        case, goals = self.execute(CHOICE + """
    if (x == 1) { /*@ Branch clear all */ }
    return 7;
}""")
        [row] = self.discarded(case, goals)
        self.assertEqual(row["status"], "INVALID")
        self.assertEqual(case["phases"]["postcondition"], "PASS")
        self.assertEqual(case["phases"]["annotations"], "FAIL")
        self.assertEqual((case["status"], case["reason"]), ("FAIL", "invalid_path_vc"))

    def test_destruct_checks_coverage_as_a_logical_obligation(self):
        for other, status in ((1, "VALID"), (2, "INVALID")):
            with self.subTest(other=other):
                case, goals = self.execute(CHOICE + f"""
    /*@ Destruct $ all with first: x == 0; second: x == {other} */
    return 7;
}}""")
                [coverage] = [v for v in case["vc_results"] if v["name"] == "branch_annotation"]
                self.assertEqual((coverage["kind"], coverage["status"]), ("safety", status))
                self.assertIn(r"\/", self.original(coverage, goals))
                if status == "VALID":
                    self.assertEqual(case["status"], "PASS")
                else:
                    self.assertEqual((case["status"], case["reason"]), ("FAIL", "invalid_path_vc"))
                    self.assertEqual(case["phases"]["annotations"], "FAIL")

    def test_false_safety_goal_for_overflow_still_reports_a_crash(self):
        case, goals = self.execute(CHOICE + """
    int high = 2147483647;
    if (x == 1) { /*@ Branch clear all */ }
    return high + 1;
}""")
        errors = [v for v in case["vc_results"] if v["kind"] == "safety" and v["status"] == "INVALID"]
        self.assertCountEqual([v["name"] for v in errors], ["branch_annotation", None])
        for vc in errors:
            self.assertIn("False", self.original(vc, goals))
        self.assertEqual((case["status"], case["reason"]), ("CRASH", "invalid_safety_vc"))

    def test_clear_proves_its_selected_path_unreachable(self):
        case, goals = self.execute(CHOICE + """
    /*@ Destruct $ all with live: x <= 1; absent: x > 1 */
    /*@ Branch clear all $ absent */
    return 7;
}""")
        [row] = self.discarded(case, goals)
        self.assertEqual(row["status"], "VALID")
        self.assertEqual(sum(v["kind"] == "return" for v in case["vc_results"]), 1)
        self.assertEqual(case["status"], "PASS")

    def test_zero_comparison_preserves_the_sort_and_both_bit_patterns(self):
        for width in (32, 64):
            for sign in ("", "-"):
                with self.subTest(width=width, sign=sign):
                    source = floating(width, sign + "0.0", f"__return == fp{width}(0.0) && emp")
                    case, goals = self.execute(source)
                    self.assertEqual(case["status"], "PASS", case["reason"])
                    [vc] = [v for v in case["vc_results"] if v["kind"] == "return"]
                    body = self.original(vc, goals)
                    self.assertIn(f": fp{width})", body)
                    self.assertIn(f"fp{width}_eq", body)
                    self.assertIsNone(case["instance"]["return_value"])
                    inline, _ = self.execute(source, "inline")
                    self.assertEqual(inline["status"], "PASS")
                    bits = (1 << (width - 1)) if sign else 0
                    self.assertEqual(inline["instance"]["return_value"],
                                     f"fp{width}:0x{bits:0{width // 4}x}")

    def test_unconstrained_result_cannot_be_filled_from_a_callee_body(self):
        for width in (32, 64):
            with self.subTest(width=width):
                case, goals = self.execute(floating(width, "0.0", "emp"))
                [vc] = [v for v in case["vc_results"] if v["kind"] == "return"]
                self.assertIn(f": fp{width})", self.original(vc, goals))
                self.assertIn(vc["status"], ("UNKNOWN", "INVALID"))
                self.assertIn(case["status"], ("UNKNOWN", "FAIL"))
