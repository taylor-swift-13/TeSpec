"""Membership is a property of the obligation, independent of its verdict."""

import hashlib
import tempfile
import unittest
from pathlib import Path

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
