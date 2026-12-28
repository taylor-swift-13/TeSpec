import math
import tempfile
import unittest
from pathlib import Path

import z3

from spectest.contract_float import decide_float
from spectest.core import BindCase
from spectest.errors import JobError
from spectest.heap_encoding import Unsupported


def branch(prop):
    return {"text": f"PROP[{prop}]\nLOCAL[]\nSEP[]", "exists": []}


def contract(ensure, width=32, require=""):
    ty = f"fp{width}"
    arg = {"name": "x", "symbol": "x", "type": ty}
    layout = {"kind": "basic", "name": "float" if width == 32 else "double"}
    return {
        "type_parameters": [],
        "args": [dict(arg, layout=layout)],
        "with": [],
        "return_type": layout["name"],
        "return_layout": layout,
        "return_binder": {"name": "retval", "symbol": "retval", "type": ty},
        "result": "retval",
        "require": [branch(require)],
        "ensure": [branch(ensure)],
    }


class FloatContractTests(unittest.TestCase):
    def query(self, c, args=None, outcome=None, *, vary=None, expect="admit"):
        case = BindCase("test", args or {}, {}, {}, None)
        rec = {"expect": expect, "vary": vary}
        with tempfile.TemporaryDirectory() as temp:
            decide_float(
                c, {"architecture_bits": 32}, case, outcome or {}, rec, Path(temp), 2000
            )
            for name, key, success in [
                ("entry", "entry", "SAT"),
                ("relation", "relation", "ADMITTED"),
            ]:
                if key in rec:
                    solver = z3.Solver()
                    solver.from_file(str(Path(temp) / (name + ".smt2")))
                    self.assertEqual(
                        solver.check(), z3.sat if rec[key] == success else z3.unsat
                    )
        return rec

    def test_observable_values_round_trip(self):
        for width in (32, 64):
            for value in ("NaN", "inf", "-inf"):
                r = self.query(contract("", width), {"x": value}, {"return": value})
                self.assertEqual(r["witness"]["args"]["x"], value)
                self.assertEqual(r["witness"]["return_value"], value)

    def test_round_to_nearest_ties_even(self):
        for width, p in [(32, 24), (64, 53)]:
            c = contract(f"retval == fp{width}_add(x, fp{width}(1.0))", width)
            self.assertEqual(
                self.query(c, {"x": 2**p})["witness"]["return_value"], 2**p
            )
            self.assertEqual(
                self.query(c, {"x": 2**p}, {"return": 2**p + 2})["status"], "FAIL"
            )

    def test_logical_equality_compares_zeros_numerically(self):
        c = contract("retval == x")
        rec = self.query(c, {"x": 0.0}, {"return": -0.0})
        self.assertEqual(math.copysign(1, rec["witness"]["return_value"]), -1)

    def test_replay_bits_without_collapsing_nan_payloads(self):
        c = contract("retval == x")
        self.assertEqual(
            self.query(c, {"x": 1}, {"return": "fp32:0x3f800000"})["status"], "PASS"
        )
        with self.assertRaises(Unsupported):
            self.query(c, {"x": 1}, {"return": "fp32:0x7fc00001"})
        with self.assertRaises(JobError):
            self.query(c, {"x": 1}, {"return": "fp64:0x3ff0000000000000"})

    def test_unordered_and_infinite(self):
        c = contract("retval == fp32_div(x,x)")
        self.assertEqual(self.query(c, {"x": 0.0})["relation"], "REJECTED")
        c = contract("fp32_isInf(retval); retval == fp32_div(x,fp32(0.0))")
        self.assertEqual(self.query(c, {"x": 1.0})["witness"]["return_value"], "inf")

    def test_symbolic_precondition_and_disjunction(self):
        c = contract("x < fp64(0.0); retval == fp64(0.0)", 64, "x >= fp64(1.0)")
        c["ensure"].append(branch("retval == x"))
        self.assertEqual(self.query(c, {"x": 0.5})["status"], "INVALID_INPUT")
        rec = self.query(c, outcome={"return": 2.5})
        self.assertEqual(rec["witness"]["args"]["x"], 2.5)
        self.assertEqual(rec["witness"]["ensure_branch"], 1)

    def test_concrete_z_cast_and_shared_ghost(self):
        c = contract("retval == Z_to_fp32(x)")
        c["args"][0].update(type="Z", layout={"kind": "basic", "name": "int"})
        self.assertEqual(
            self.query(c, {"x": 16777217})["witness"]["return_value"], 16777216
        )
        symbolic = self.query(c, vary="return")
        self.assertEqual(symbolic["relation"], "ADMITTED")
        self.assertEqual(symbolic["witness"]["args"]["x"], 0)
        self.assertNotEqual(
            math.copysign(1, symbolic["witness"]["return_value"]),
            math.copysign(1, symbolic["alternative"]["return_value"]),
        )
        c = contract("retval == fp32_neg(y)", require="x == y")
        c["with"] = [{"name": "y", "symbol": "y", "type": "fp32"}]
        self.assertEqual(self.query(c, {"x": 2.5})["witness"]["values"]["y"], 2.5)
        self.assertEqual(
            self.query(c, {"x": 2.5}, {"return": 2.5})["relation"], "REJECTED"
        )

    def test_variation_distinguishes_zero_signs_but_not_nan_payloads(self):
        for width in (32, 64):
            c = contract(f"retval == fp{width}(0.0)", width)
            rec = self.query(c, vary="return")
            self.assertEqual(rec["relation"], "ADMITTED")
            values = [rec[k]["return_value"] for k in ("witness", "alternative")]
            self.assertEqual(values, [0, 0])
            self.assertEqual({math.copysign(1, x) for x in values}, {-1, 1})
            nan = contract(f"fp{width}_isNaN(retval)", width)
            self.assertEqual(self.query(nan, vary="return")["relation"], "REJECTED")

    def test_variation_shares_require_and_with(self):
        c = contract("retval == y", require="x == y; x >= fp32(1.0)")
        c["with"] = [{"name": "y", "symbol": "y", "type": "fp32"}]
        rec = self.query(c, vary="outcome", expect="reject")
        self.assertEqual(rec["status"], "PASS")
        self.assertNotIn("alternative", rec)
        self.assertEqual(
            self.query(c, {"x": 0}, vary="outcome")["status"], "INVALID_INPUT"
        )
        c["ensure"].append(branch("retval == fp32_neg(x)"))
        pair = self.query(c, vary="outcome")
        first, second = pair["witness"], pair["alternative"]
        self.assertEqual(first["args"], second["args"])
        self.assertEqual(first["values"], second["values"])
        self.assertNotEqual(first["ensure_branch"], second["ensure_branch"])
        self.assertEqual(first["return_value"], -second["return_value"])
        self.assertEqual(self.query(c, vary="memory")["relation"], "REJECTED")

    def test_variation_freshens_existentials_and_bounds_both_returns(self):
        c = contract("")
        c["ensure"] = [
            {
                "exists": [{"symbol": "y", "type": "fp32", "name": "y"}],
                "text": "EX y \nPROP[retval == y; y >= fp32(1.0); fp32_isFinite(y)] LOCAL[] SEP[]",
            }
        ]
        rec = self.query(c, vary="outcome")
        self.assertNotEqual(
            rec["witness"]["return_value"], rec["alternative"]["return_value"]
        )
        c["return_binder"]["type"] = "Z"
        c.update(
            return_type="uint8",
            return_layout={"kind": "basic", "name": "unsigned_char"},
        )
        c["ensure"] = [branch("retval >= 255")]
        self.assertEqual(self.query(c, vary="return")["relation"], "REJECTED")
        c.update(
            return_type="void", return_binder=None, result=None, ensure=[branch("")]
        )
        self.assertEqual(self.query(c, vary="outcome")["relation"], "REJECTED")

    def test_fails_closed(self):
        for text in (
            "retval == fp64_neg(x)",
            "retval == mystery(x)",
            "retval == unknown",
        ):
            with self.assertRaises(Unsupported):
                self.query(contract(text))
        with self.assertRaises(JobError):
            self.query(contract("retval == x"), {"x": True})
        c = contract("retval == x")
        c["ensure"][0]["text"] = "PROP[] LOCAL[] SEP[store(p,x,float)]"
        with self.assertRaises(Unsupported):
            self.query(c)
