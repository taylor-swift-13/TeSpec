"""Membership is a property of the obligation, independent of its verdict."""

import hashlib
import tempfile
import unittest
from pathlib import Path

import z3

from spectest.heap_encoding import Unsupported, encode
from tools.qcp_fragment import audit, check_linear

LAYOUT = {
    "architecture_bits": 32,
    "byte_order": "big",
    "memory_rules": "naive_C_Rules",
}


class FragmentTests(unittest.TestCase):
    def test_eliminate_memory_values_before_checking_linearity(self):
        def query(address, value, pure):
            left = {"kind": "cell", "type": "i32", "address": 64, "value": "x"}
            right = dict(left, address=address, value=value)
            return encode(
                {
                    "mode": "exact",
                    "layout": LAYOUT,
                    "pre": [{"spatial": [left]}],
                    "post": [{"spatial": [right], "exists": ["v"], "pure": [pure]}],
                }
            ).query

        check_linear(query(64, "v", "v == x * 2"))
        with self.assertRaisesRegex(Unsupported, "nonlinear_product"):
            check_linear(query(64, "v", "v == x * x"))
        with self.assertRaisesRegex(Unsupported, "residual_quantifier"):
            check_linear(query("v", "x", "v > 0"))
        with self.assertRaisesRegex(Unsupported, "symbolic_divisor"):
            check_linear(query(64, "v", "v == __fsm_qcp_rem(x, y)"))

    def test_reads_and_equalities_share_one_dependency_graph(self):
        def cell(address, value, kind="i32"):
            return {"kind": "cell", "address": address, "value": value, "type": kind}

        left = [cell(64, 96, "ptr"), cell(100, -7), cell(104, -7)]
        right = [cell("p + 8", "x"), cell("q", "x"), cell(64, "p", "ptr")]

        def check(before, after, facts):
            ir = {
                "mode": "exact",
                "layout": LAYOUT,
                "pre": [{"spatial": before}],
                "post": [{"spatial": after, "exists": ["x", "q", "p"], "pure": facts}],
            }
            query = encode(ir).query
            check_linear(query)
            solver = z3.Solver()
            solver.add(query)
            return solver.check()

        facts = ["q == p + 4 && x == -7"]
        self.assertEqual(check(left, right, facts), z3.unsat)
        self.assertEqual(check(left[:-1] + [cell(104, -6)], right, facts), z3.sat)
        self.assertEqual(check(left, right, ["q == p + 4", "x == 2"]), z3.sat)
        self.assertEqual(check(left, right, ["q == p + 4"]), z3.unsat)
        with self.assertRaisesRegex(Unsupported, "residual_quantifier"):
            check(left, right, ["q == p + 4 || q == p + 8"])
        with self.assertRaisesRegex(Unsupported, "residual_quantifier"):
            check(left, [cell("p", "x"), cell("x", "p")], ["q == p"])

    def test_finite_list_indices_use_pinned_natural_positions(self):
        from spectest.finite_qcp_terms import prelude_terms, pure_terms
        from spectest.heap_encoding import Expressions

        xs = "cons{Z}(a,cons{Z}(b,nil{Z}))"
        with self.assertRaises(Unsupported):
            pure_terms(f"Znth{{Z}}(i,{xs},d) == a")
        token = prelude_terms.set(True)
        self.addCleanup(prelude_terms.reset, token)
        for pos, read, values in [
            (-2, "a", ["v", "b"]),
            (0, "a", ["v", "b"]),
            (1, "b", ["a", "v"]),
            (2, "d", ["a", "b"]),
        ]:
            expr = Expressions()
            solver = z3.Solver()
            replacement = f"cons{{Z}}({values[1]},cons{{Z}}({values[0]},nil{{Z}}))"
            for fact in (
                f"Znth{{Z}}(i,{xs},d) == {read}",
                f"rev{{Z}}(replace_Znth{{Z}}(i,v,{xs})) == {replacement}",
            ):
                (predicate,) = pure_terms(fact)
                solver.push()
                solver.add(expr.parse(f"i == {pos}"), z3.Not(expr.parse(predicate)))
                self.assertEqual(solver.check(), z3.unsat)
                solver.pop()
        self.assertEqual(pure_terms(f"{xs} != nil{{Z}}"), ["True"])
        with self.assertRaisesRegex(Unsupported, "nonconcrete_finite_bound"):
            pure_terms(
                f"Zlength{{Z}}(Znth{{list(Z)}}(i,cons{{list(Z)}}({xs},nil{{list(Z)}}),nil{{Z}})) == 2"
            )

    def test_counterexamples_to_disjuncts_have_independent_environments(self):
        from spectest.auto_finite_roots import _root

        arm = (
            "arm\nbinder tespecH\nguard\neq\nvar tespecH\nlit {}\n"
            "left\nemp\nright\nprop\neq\nvar tespecH\nlit {}\n"
        )
        for other, expected in [(1, z3.sat), (2, z3.unsat)]:
            query = _root(arm.format(1, 0) + arm.format(2, other), LAYOUT)
            check_linear(query)
            solver = z3.Solver()
            solver.add(query)
            self.assertEqual(solver.check(), expected)
        with self.assertRaises(Unsupported):
            _root(arm.format(1, 0) + "arm\nunknown\n", LAYOUT)

    def test_shared_safety_record_requires_every_conclusion(self):
        from tools.qcp_fragment import _direct

        record = {
            "kind": "safety",
            "proof_roots": ["f_safety_wit_1", "f_safety_wit_2"],
            "path": "PROP[]LOCAL[]SEP[]",
            "goal": "PROP[]LOCAL[]SEP[]",
        }
        case = {"vc": {}, "vc_results": [record]}
        source = "".join(
            f"Definition {name} := emp |-- TT.\n" for name in record["proof_roots"]
        )
        queries = []
        self.assertEqual(_direct(case, source, queries), "finite_linear")
        self.assertTrue(z3.is_false(queries[0]))
        bad = source.replace("TT", "emp", 1)
        self.assertEqual(_direct(case, bad, []), "unmapped_parent")
        record["goal"] = "PROP[x == 3]LOCAL[]SEP[]"
        self.assertEqual(_direct(case, source, []), "unmapped_parent")

    def test_decision_does_not_select_the_fragment(self):
        with tempfile.TemporaryDirectory() as folder:
            goal = Path(folder) / "goal.v"
            root = "read_return_wit_1"
            source = f"""Definition {root} := True.
Module Type VC_Correct.
Axiom proof_of_{root} : {root}.
End VC_Correct.
"""
            goal.write_text(source)
            metadata = {
                "function": "read",
                "files": {"goal": str(goal)},
                "immutable_sha256": {
                    "goal": hashlib.sha256(goal.read_bytes()).hexdigest()
                },
            }
            obligation = {
                "kind": "return",
                "proof_roots": [root],
                "path": "PROP[x == 2]LOCAL[]SEP[store(64, x, signed int)]",
                "goal": "PROP[]LOCAL[]SEP[store(64, 2, signed int)]",
            }
            case = {
                "execution_completed": True,
                "instance": {"complete": True},
                "target_layout": dict(
                    LAYOUT, field_address_semantics="base-plus-byte-offset/v1"
                ),
                "precondition_result": "SAT",
                "preconditions": [],
                "vc": metadata,
                "vc_results": [obligation],
            }
            self.assertEqual(audit(case), ("finite_linear", {"unsat": 1}))
            obligation["goal"] = obligation["goal"].replace("64, 2", "64, 3")
            for status in ("PASS", "UNKNOWN", "FAIL"):
                case["status"] = status
                self.assertEqual(audit(case), ("finite_linear", {"sat": 1}))
            self.assertEqual(audit(dict(case, execution_completed=False))[1], {})
            case["abstraction_events"] = [{"kind": "modular-loop-missing-invariant"}]
            self.assertEqual(audit(case), ("missing_invariant", {}))
            case["abstraction_events"] = []
            obligation["proof_roots"] = []
            self.assertEqual(audit(case), ("unmapped_interface", {}))
