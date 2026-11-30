"""Segment list expansion preserves quantifiers, all contents and original scope."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from spectest.auto_route import _solve_auto_record
from spectest.auto_segment_lists import materialize_segment_lists

LAYOUT = {"architecture_bits": 32, "byte_order": "big", "memory_rules": "naive_C_Rules",
          "field_address_semantics": "base-plus-byte-offset/v1"}


def assertion(spatial, *, pure="", ex="", local=""):
    return ex + "\nPROP[" + pure + "]LOCAL[" + local + "]SEP[" + spatial + "]\n"


def query(pre, post):
    return {"layout": LAYOUT, "check_mode": "exact", "local_semantics": "same-program-environment/v1",
            "vc": {"kind": "entailment", "path": pre, "goal": post}}


class SegmentListTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        goal = self.root / "Goal.v"
        goal.write_text("Definition start := True.\n")
        manifest = self.root / "manifest.json"
        self.vc = {"target_layout": LAYOUT, "runtime_dependencies": [], "coq_dependencies": [],
                   "manifest": str(manifest), "files": {"goal": str(goal)},
                   "immutable_sha256": {"goal": hashlib.sha256(goal.read_bytes()).hexdigest()},
                   "qcip_root": str(Path(__file__).resolve().parents[1] / "runtime/qcip")}
        manifest.write_text(json.dumps(self.vc))
        self.case = {"vc": self.vc}

    def solve(self, record):
        before = deepcopy(record)
        result = _solve_auto_record(record, self.case, 2000, set())
        self.assertEqual(record, before)
        return result

    def test_existential_segment_materializes_arbitrary_contents(self):
        r = query(assertion("store(4097,7,signed char); store(4098,-3,signed char)"),
                  assertion("CharArray.seg (4096,1,3,items)", ex="EX items"))
        result = self.solve(r)
        self.assertEqual(result["status"], "VALID", result)
        self.assertEqual(result["array_segment_list_shapes"][0]["length"], 2)

    def test_empty_segment_has_empty_list_not_a_fresh_scalar(self):
        r = query(assertion(""), assertion("CharArray.seg (4096,3,3,items)", ex="EX items"))
        self.assertEqual(self.solve(r)["status"], "VALID")

    def test_source_cons_tail_and_consequent_list_are_independent(self):
        r = query(assertion("CharArray.full (4096,3,cons{Z_1}(0,tail))"),
                  assertion("CharArray.seg (4096,0,3,items)", ex="EX items"))
        result = self.solve(r)
        self.assertEqual(result["status"], "VALID", result)
        self.assertTrue(any(s["list"] == "tail" and s["length"] == 2 for s in result["array_segment_list_shapes"]))

    def test_free_segment_values_are_not_fixed_to_zero(self):
        r = query(assertion("CharArray.seg (4096,0,2,items)"),
                  assertion("CharArray.seg (4096,0,2,repeat_Z{Z_1}(0,2))"))
        self.assertEqual(self.solve(r)["status"], "INVALID")

    def test_source_bound_list_cannot_become_an_unrelated_free_goal(self):
        r = query(assertion("CharArray.seg (4096,0,2,items)", ex="EX items"),
                  assertion("CharArray.seg (4096,0,2,items)"))
        copied, shapes = materialize_segment_lists(r, self.case)
        self.assertIs(copied, r)
        self.assertFalse(shapes)
        self.assertNotEqual(self.solve(r)["status"], "VALID")

    def test_shadowed_post_list_keeps_its_own_scope(self):
        r = query(assertion("CharArray.seg (4096,0,2,items)"),
                  assertion("CharArray.seg (4096,0,2,items)", ex="EX items"))
        self.assertEqual(self.solve(r)["status"], "VALID")

    def test_imported_list_constant_is_not_a_free_vector(self):
        source = self.root / "Library.v"
        source.write_text("From Coq Require Import ZArith List.\nDefinition items : list Z := cons 7 (cons 8 nil).\n")
        goal = Path(self.vc["files"]["goal"])
        goal.write_text("Require Import Library.\nDefinition start := True.\n")
        self.vc["immutable_sha256"]["goal"] = hashlib.sha256(goal.read_bytes()).hexdigest()
        self.vc["coq_dependencies"] = [{"module": "Library", "staged": str(source),
                                      "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}]
        Path(self.vc["manifest"]).write_text(json.dumps(self.vc))
        r = query(assertion("CharArray.seg (4096,0,2,items)"), assertion(""))
        copied, shapes = materialize_segment_lists(r, self.case)
        self.assertIs(copied, r)
        self.assertFalse(shapes)

    def test_budget_unknown_predicates_and_local_collisions_do_not_expand(self):
        for pre, post in [
            (assertion(""), assertion("CharArray.seg (4096,0,129,items)", ex="EX items")),
            (assertion("User.seg (4096,0,2,items)"), assertion("")),
            (assertion("CharArray.seg (4096,0,2,items)", local="Temp items slot"), assertion(""))]:
            r = query(pre, post)
            copied, shapes = materialize_segment_lists(r, self.case)
            self.assertIs(copied, r)
            self.assertFalse(shapes)

    def test_different_owned_ranges_remain_invalid(self):
        r = query(assertion("CharArray.seg (4096,0,2,items)"),
                  assertion("CharArray.seg (4096,0,1,after)", ex="EX after"))
        self.assertEqual(self.solve(r)["status"], "INVALID")

    def test_conflicting_list_length_is_not_dropped(self):
        r = query(assertion("store(4096,1,signed char);store(4097,2,signed char)"),
                  assertion("CharArray.seg (4096,0,2,items)", ex="EX items",
                            pure="Zlength{Z_1}(items) == 1"))
        self.assertNotEqual(self.solve(r)["status"], "VALID")

    def test_bounded_symbolic_index_checks_all_segment_lengths(self):
        r = query(assertion(
            "CharArray.seg (4096,(3-(j+1)),3,cons{Z_1}(0,tail));CharArray.undef_seg (4096,0,(3-(j+1)))",
            pure="0<=j;j<3"),
            assertion("CharArray.undef_seg (4096,0,(3-(j+1)));CharArray.seg (4096,(3-(j+1)),3,items)", ex="EX items"))
        result = self.solve(r)
        self.assertEqual(result["status"], "VALID", result)
        self.assertEqual(result["finite_partition"]["values"], [0, 1, 2])

    def test_known_source_shape_survives_another_symbolic_range(self):
        r = query(assertion("CharArray.full (4096,1,cons{Z_1}(0,tail))",
                            pure="0<=j;j<1"),
                  assertion("CharArray.undef_seg (4096,0,(1-(j+1)));CharArray.seg (4096,(1-(j+1)),1,items)",
                            ex="EX items"))
        result = self.solve(r)
        self.assertEqual(result["status"], "VALID", result)
        self.assertEqual(result["finite_partition"]["values"], [0])

    def test_missing_runtime_binding_cannot_enable_expansion(self):
        r = query(assertion(""), assertion("CharArray.seg (4096,0,0,items)", ex="EX items"))
        case = {"vc": dict(self.vc, qcip_root=str(self.root / "missing"))}
        copied, shapes = materialize_segment_lists(r, case)
        self.assertIs(copied, r)
        self.assertFalse(shapes)


if __name__ == "__main__":
    unittest.main()
