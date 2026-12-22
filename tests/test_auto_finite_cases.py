"""Bounded integer cuts must cover a whole VC, never a successful sample."""
from copy import deepcopy
import unittest
import hashlib
import json
import tempfile
from pathlib import Path

import z3

from spectest.auto_finite_cases import prove_finite_cases, _symbol
from spectest.auto_route import _solve_auto_record


def assertion(pure, spatial, ex="", local=""):
    return ex + "\nPROP[\n" + pure + " ]\nLOCAL[\n" + local + " ]\nSEP[\n" + spatial + " ]\n"


def record(pure="0 <= k; k < 3", ex="", local=""):
    return {
        "layout": {"architecture_bits": 32, "byte_order": "big", "memory_rules": "naive_C_Rules",
                   "field_address_semantics": "base-plus-byte-offset/v1"},
        "vc": {"kind": "entailment", "path": assertion(pure, "CharArray.undef_full (4096, k)", ex, local),
               "goal": assertion("", "CharArray.undef_full (4096, k)", "", local)},
        "check_mode": "exact", "local_semantics": "same-program-environment/v1",
    }


class FiniteCaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        goal = root / "Goal.v"
        goal.write_text("Definition start := True.\n")
        vc = {"target_layout": record()["layout"], "runtime_dependencies": [],
              "coq_dependencies": [], "manifest": str(root / "manifest.json"),
              "files": {"goal": str(goal)},
              "immutable_sha256": {"goal": hashlib.sha256(goal.read_bytes()).hexdigest()}}
        Path(vc["manifest"]).write_text(json.dumps(vc))
        self.case = {"vc": vc}

    def test_all_feasible_values_and_coverage_are_retained(self):
        original = record("k == -2 || k == 0 || k == 5")
        before = deepcopy(original)
        calls = []
        def solve(child, remaining):
            self.assertGreater(remaining, 0)
            calls.append(child)
            return {"status": "VALID", "reason": "checked", "smt2": "(check-sat)"}
        result = prove_finite_cases(original, solve, 1000)
        self.assertIsNotNone(result)
        partition = result["finite_partition"]
        self.assertEqual(partition["values"], [-2, 0, 5])
        self.assertEqual(len(calls), 3)
        self.assertEqual(original, before)
        solver = z3.Solver()
        solver.from_string(partition["coverage_smt2"])
        self.assertEqual(solver.check(), z3.unsat)
        self.assertTrue(all("k" not in c["vc"]["path"] + c["vc"]["goal"] for c in calls))

    def test_missing_bound_and_budget_limit_never_sample(self):
        for query, limit, timeout in [(record("k >= 0"), 4, 1000),
                                      (record("0 <= k; k < 5"), 4, 1000),
                                      (record(), 64, 0)]:
            calls = []
            self.assertIsNone(prove_finite_cases(
                query, lambda *args: calls.append(args), timeout, max_cases=limit))
            self.assertFalse(calls)

    def test_cap_is_inclusive_only_with_coverage_proof(self):
        result = prove_finite_cases(record("0 <= k; k < 4"),
                                    lambda *args: {"status": "VALID"}, 1000, max_cases=4)
        self.assertEqual(result["finite_partition"]["values"], [0, 1, 2, 3])

    def test_no_lifting_of_partial_or_negative_children(self):
        for status in ("UNKNOWN", "INVALID"):
            calls = []
            def solve(child, remaining):
                calls.append(child)
                return {"status": "VALID" if len(calls) == 1 else status}
            self.assertIsNone(prove_finite_cases(record(), solve, 1000))
            self.assertEqual(len(calls), 2)

    def test_binders_locals_imports_and_quoted_names_are_ineligible(self):
        for query, excluded in [(record(ex="EX k"), ()),
                                (record(local="Temp counter k"), ()),
                                (record(), ("k",)),
                                (record(), ())]:
            if not excluded and not query["vc"]["path"].startswith("EX") and not query["vc"]["path"].count("Temp"):
                query["vc"]["goal"] = assertion("", '(&(4096 # "k" -> x)) # Int |->_')
            calls = []
            self.assertIsNone(prove_finite_cases(query, lambda *args: calls.append(args), 1000, excluded=excluded))
            self.assertFalse(calls)

    def test_program_slot_key_does_not_bind_the_integer_of_the_same_name(self):
        initial = record(local="Temp k slot_addr")
        visited = []

        def solve(child, remaining):
            for key in ("path", "goal"):
                self.assertIn("Temp k slot_addr", child["vc"][key])
                self.assertNotIn("4096, k", child["vc"][key])
            visited.append(child)
            return {"status": "VALID"}

        self.assertIsNotNone(prove_finite_cases(initial, solve, 1000))
        self.assertEqual(len(visited), 3)
        self.assertIn("4096, k", initial["vc"]["path"])

    def test_disjunction_and_unsupported_constraints_are_not_ignored(self):
        for query in (record("unrecognized(k)"), record()):
            if "unrecognized" not in query["vc"]["path"]:
                query["vc"]["path"] += " OR " + query["vc"]["path"]
            self.assertIsNone(prove_finite_cases(query, lambda *args: self.fail("unsupported"), 1000))

    def test_identifier_prefix_is_not_replaced(self):
        self.assertEqual(_symbol("k").sub("(1)", "k k_1 k' ak"), "(1) k_1 k' ak")

    def test_real_array_query_covers_all_lengths(self):
        original = record()
        result = _solve_auto_record(original, self.case, 2000, set())
        self.assertEqual(result["status"], "VALID", result)
        self.assertEqual(result["reason"], "exhaustive_bounded_integer_cases")
        self.assertEqual(result["finite_partition"]["values"], [0, 1, 2])

    def test_real_reverse_split_preserves_values_and_all_branches(self):
        for upper in (1, 3, 13):
            query = record()
            query["vc"]["path"] = assertion(
                f"0 <= k; k < {upper}",
                f"CharArray.seg (4096, ({upper} - (k + 1)), {upper}, cons{{Z_1}}(0, repeat_Z{{Z_1}}(0, k))); "
                f"CharArray.undef_seg (4096, 0, ({upper} - (k + 1)))")
            query["vc"]["goal"] = assertion(
                f"0 <= (k + 1); (k + 1) <= {upper}",
                f"CharArray.undef_seg (4096, 0, ({upper} - (k + 1))); "
                f"CharArray.seg (4096, ({upper} - (k + 1)), {upper}, repeat_Z{{Z_1}}(0, (k + 1)))")
            result = _solve_auto_record(query, self.case, 2000, set())
            self.assertEqual(result["status"], "VALID", result)
            self.assertEqual(result["finite_partition"]["values"], list(range(upper)))

    def test_real_incorrect_goal_is_not_promoted(self):
        query = record()
        query["vc"]["goal"] = assertion("", "CharArray.undef_full (4096, (k + 1))")
        result = _solve_auto_record(query, self.case, 2000, set())
        self.assertNotEqual(result["status"], "VALID", result)


if __name__ == "__main__":
    unittest.main()


class PreludeAndShapeTests(unittest.TestCase):
    def test_short_names_require_verified_prelude_and_no_shadowing(self):
        from spectest.auto_route import _verified_prelude
        from spectest.core import bundled_qcip_root
        from spectest.finite_qcp_terms import prelude_terms

        deps = {"qcip_root": str(bundled_qcip_root())}
        self.assertTrue(_verified_prelude(deps, set()))
        self.assertFalse(_verified_prelude(deps, {"sum"}))
        self.assertFalse(_verified_prelude(dict(deps, coq_dependencies=["Other"]), set()))
        self.assertFalse(_verified_prelude({}, set()))
        query = record()
        query["vc"]["path"] = assertion("", "")
        query["vc"]["goal"] = assertion(
            "sum(sublist{Z}(1,3,cons{Z}(5,cons{Z}(7,zeros(2))))) == 7; "
            "Zabs(-4) == 4; Zgcd(-9,6) == 3", ""
        )
        case = {"vc": deps}
        self.assertEqual(_solve_auto_record(query, case, 1000, set())["status"], "VALID")
        self.assertFalse(prelude_terms.get())
        for context in ({}, dict(deps, generated_coq_dependencies=["shadow"])):
            self.assertNotEqual(_solve_auto_record(query, {"vc": context}, 1000, set())["status"], "VALID")

    def test_shape_requires_initialized_typed_cells(self):
        from spectest.auto_vc import _solve_record
        query = record()
        query["vc"]["goal"] = assertion("", "IntArray.seg_shape(4096, 1, 3)")
        stores = "store(4100, 7, signed int); store(4104, 9, signed int)"
        query["vc"]["path"] = assertion("", stores)
        self.assertEqual(_solve_record(query, 1000)["status"], "VALID")
        for pre in ("IntArray.undef_full(4100, 2)", "IntArray.full_shape(4096, 2)"):
            query["vc"]["path"] = assertion("", pre)
            self.assertNotEqual(_solve_record(query, 1000)["status"], "VALID")
        query["vc"]["path"] = assertion("", "IntArray.full_shape(4100, 2)")
        query["vc"]["goal"] = assertion("", stores)
        self.assertNotEqual(_solve_record(query, 1000)["status"], "VALID")
