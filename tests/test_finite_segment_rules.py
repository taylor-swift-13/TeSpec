import unittest

from spectest.rocq_predicates import parse_predicate
from spectest.finite_segment_rules import finite_segment_search, snoc_inversions
from spectest.auto_heap_witnesses import _counterexample_instance, check_cell_witnesses
import z3


class FiniteSegmentTests(unittest.TestCase):
    source = """
Fixpoint Span (start limit : Z) (contents : list Z) : Assertion :=
 match contents with
 | nil => “ start = limit ” && emp
 | item :: remainder => “ start <> limit ” && EX successor:Z,
   &(start # "record" ->ₛ "key") # Int |-> item **
   &(start # "record" ->ₛ "following") # Ptr |-> successor **
   Span successor limit remainder
 end.
"""

    def rules(self, source):
        return finite_segment_search(parse_predicate(source, "Span"), "Example", "Span",
                                     first_id=20000, projection_id=10000)

    def test_constructor_controls_heap_search(self):
        search, projections, proof = self.rules(self.source)
        self.assertIn("right : store(field_addr(start, record, following)", "\n".join(search))
        self.assertIn("right_add(contents == cons{Z}(item, remainder))", "\n".join(search))
        self.assertIn("left_add(start != tespec_other)", "\n".join(projections))
        self.assertIn("Lemma Span_equal_endpoints", proof)
        self.assertIn("Lemma Span_folded_apart", proof)

    def test_overlapping_base_cannot_select_empty_model(self):
        self.assertEqual(self.rules(self.source.replace("start <> limit", "start <> 0")), ([], [], ""))

    def test_snoc_does_not_sample_payload(self):
        rules = snoc_inversions([0, 2], 12000)
        self.assertEqual(len(rules), 12)
        self.assertTrue(any("left_add(prefix == cons{Z}(item0,nil{Z}()))" in r for r in rules))
        self.assertTrue(any("left_add(0 != 0)" in r for r in rules))

    def test_alias_candidate_checks_full_goal(self):
        def cell(address, value):
            return {"kind": "cell", "address": address, "value": value, "type": "i32"}
        pre = {"exists": [], "pure": ["a == b"], "spatial": [cell("a", "7")]}
        post = {"exists": ["v"], "pure": ["v == 7"], "spatial": [cell("b", "v")]}
        ir = {"mode": "exact", "layout": {"architecture_bits": 32, "byte_order": "big",
                                          "memory_rules": "naive_C_Rules"}, "pre": [pre], "post": [post]}
        self.assertEqual(check_cell_witnesses(ir, 2000)["status"], "VALID")
        self.assertIsNone(check_cell_witnesses(ir | {"post": [post | {"pure": ["v == 8"]}]}, 2000))


    def test_optional_alias_is_not_a_substitution(self):
        a, b = z3.Ints("a b")
        query = _counterexample_instance(z3.Or(a == b, a == 1), a == b)
        solver = z3.Solver()
        solver.add(query)
        self.assertEqual(solver.check(), z3.sat)
