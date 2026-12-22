"""Only complete, typed row decompositions may discharge a modular cut."""
import unittest

from spectest import qcp_import
from spectest.auto_route import _solve_auto_record, _verified_prelude
from spectest.core import bundled_qcip_root
from spectest.finite_qcp_terms import prelude_terms, pure_terms
from spectest.heap_encoding import Unsupported
from tests.test_auto_finite_cases import assertion, record


def ints(*values):
    result = "nil{Z}"
    for value in reversed(values):
        result = f"cons{{Z}}({value}, {result})"
    return result


def rows(*vectors):
    result = "nil{list(Z )}"
    for row in reversed(vectors):
        result = f"cons{{list(Z )}}({ints(*row)}, {result})"
    return result


class FiniteMatrixTests(unittest.TestCase):
    def solve(self, left, right, *, bits=32, imports=()):
        query = record()
        query["layout"]["architecture_bits"] = bits
        query["vc"].update(path=left, goal=right)
        deps = {"qcip_root": str(bundled_qcip_root()), "coq_dependencies": list(imports)}
        return _solve_auto_record(query, {"vc": deps}, 2000, set())

    def test_nested_brackets_keep_every_resource_and_disjunct(self):
        grid = rows((3, 8), (7, 9))
        term = f"store(80, {grid}[r][c], signed int)"
        text = assertion(f"{grid}[r][c] == 9", term + "; store(84, 7, signed int)")
        first, second = qcp_import.assertion_parts(text + assertion("", ""))
        self.assertEqual(first["spatial"].strip(), term + "; store(84, 7, signed int)")
        self.assertEqual(second["spatial"].strip(), "")
        for malformed in (text + " junk", text + "]", text.replace("[c]", "[c")):
            with self.assertRaises(Unsupported):
                qcp_import.assertion_parts(malformed)

    def test_rectangular_row_stride_and_missing_row(self):
        grid = rows((3, 8), (7, 9))
        full = assertion("", f"ShortArray2.full(80, 2, 2, {grid})")
        hole = f"ShortArray2.missing_i(80, 1, 0, 2, 2, {grid})"
        row = f"ShortArray.full(84, 2, {ints(7, 9)})"
        split = assertion("", f"{hole}; {row}")
        self.assertEqual(self.solve(full, split)["status"], "VALID")
        self.assertEqual(self.solve(split, full)["status"], "VALID")
        for wrong in (row.replace("84", "86"), row.replace("9", "6"), row + "; " + row):
            self.assertNotEqual(self.solve(full, assertion("", f"{hole}; {wrong}"))["status"], "VALID")
        self.assertNotEqual(self.solve(full, split, imports=["another"])["status"], "VALID")
        self.assertFalse(prelude_terms.get())

    def test_indirect_ragged_rows_require_the_actual_pointer_slot(self):
        grid = rows((4, 7), (3,))
        full = assertion("", f"IntPtrArray2.full(80, 2, {grid})")
        tail = (f"IntPtrArray2.missing_i(80, 2, 1, p, {grid}); "
                f"store(84, p, PTR); IntArray.full(p, 1, {ints(3)})")
        opened = assertion("", tail, "EX p")
        self.assertEqual(self.solve(full, opened)["status"], "VALID")
        self.assertEqual(self.solve(opened, full)["status"], "VALID")
        self.assertNotEqual(self.solve(full, opened, bits=64)["status"], "VALID")
        for wrong in (tail.replace("84", "80"), tail.replace("p, PTR", "16, PTR"),
                      tail.replace("store(84, p, PTR); ", "")):
            self.assertNotEqual(self.solve(full, assertion("", wrong, "EX p"))["status"], "VALID")

    def test_each_subscript_needs_coverage_and_every_pair_must_hold(self):
        grid = rows((3, 8), (7, 9))
        pre = assertion("0 <= r; r < 2; 0 <= c; c < 2", "")
        post = assertion(f"{grid}[r][c] <= 9", "")
        result = self.solve(pre, post)
        self.assertEqual(result["status"], "VALID")
        partition = result["finite_partition"]
        self.assertEqual(partition["values"], [0, 1])
        for branch in partition["branches"]:
            self.assertEqual(branch["finite_partition"]["values"], [0, 1])
            self.assertEqual(branch["finite_partition"]["coverage_result"], "unsat")
        self.assertNotEqual(self.solve(pre, post.replace("<= 9", "< 9"))["status"], "VALID")

    def test_unverified_context_or_invalid_dimensions_stay_unresolved(self):
        grid = rows((3, 8), (7, 9))
        valid = assertion("", f"IntArray2.full(80, 2, 2, {grid})")
        self.assertTrue(_verified_prelude({"qcip_root": str(bundled_qcip_root())}, set(), matrix=True))
        for wrong in ("2, 1", "3, 2", "2, -1"):
            result = self.solve(valid, valid.replace("80, 2, 2", "80, " + wrong))
            self.assertNotEqual(result["status"], "VALID")

    def test_signed_quotient_and_functional_list_update(self):
        self.assertEqual(pure_terms("(-7 / 3) == -2"), ["True"])
        with self.assertRaises(Unsupported):
            pure_terms("7 / 0 == 0")
        term = f"replace_Znth{{Z}}(1, 8, {ints(1, 7, 9)})"
        pre = assertion("", f"IntArray.full(80, 3, {term})")
        post = assertion("", f"IntArray.full(80, 3, {ints(1, 8, 9)})")
        self.assertEqual(self.solve(pre, post)["status"], "VALID")
        self.assertNotEqual(self.solve(pre.replace("(1, 8,", "(3, 8,"), post)["status"], "VALID")
