"""Packing must witness one whole input and exclude every exit branch."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from spectest.contract_capacity import refute
from spectest.contract_terms import Terms
from spectest.core import bundled_qcip_root
from tests.test_contract_constructors import HEADER, item, spec
from tests.test_contract_library import CHAIN, layout

COLUMNS = CHAIN.replace("chain", "columns")
STREAM = (
    HEADER
    + """
Inductive digits : Type := blank : digits | digit : Z -> digits -> digits.
Fixpoint load (x: addr) (xs: digits): Assertion :=
  match xs with
  | blank => “ x = NULL ” && emp
  | digit v tail => “ x <> NULL ” && EX y: addr,
    &(x # "node" ->ₛ "link") # Ptr |-> y **
    &(x # "node" ->ₛ "value") # Int |-> v **
    load y tail
  end.
Fixpoint extend (d: digits) : digits :=
  match d with
  | blank => digit 0 blank
  | digit a b => digit a (extend b)
  end.
"""
)


class CapacityTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.ctx = SimpleNamespace(
            qcip_root=bundled_qcip_root(), include_dirs=[self.root]
        )
        self.layout = layout() | {"byte_order": "big", "memory_rules": "naive_C_Rules"}

    def attempt(self, lib, contract):
        (self.root / "Family.v").write_text(lib)
        rules = Terms(self.layout, ["Family"], self.root / "input.c", self.ctx, {})
        ans = refute(contract, rules)
        self.assertEqual(ans, json.loads(json.dumps(ans)))
        return ans

    def growing(self):
        c = spec("list(Z )", item("columns(p,s)"), item("columns(p,cons{Z}(z,s))"))
        c["args"].append(
            {"symbol": "z", "type": "Z", "layout": {"kind": "basic", "name": "int"}}
        )
        return c

    def recursive(self):
        c = spec("digits", item("load(p,s)"), item("load(out,extend(s))"))
        c.update(
            result="out",
            return_type="ptr",
            return_layout={"kind": "pointer"},
            return_binder={"symbol": "out", "type": "Z"},
        )
        return c

    def test_packed_nonzero_interval(self):
        proof = self.attempt(COLUMNS, self.growing())["input"]
        self.assertEqual(proof["first"], 4)
        self.assertEqual(proof["args"]["p"], 4)
        self.assertEqual(proof["count"], (2**32 - 4) // 8)
        self.assertLessEqual(proof["initial_bytes"], proof["capacity_bytes"])
        self.assertGreater(proof["exit_bytes_at_least"], proof["capacity_bytes"])
        # With no guard at zero the extra word could admit one more block.
        self.assertIsNone(
            self.attempt(COLUMNS.replace("“ x <> NULL ” &&", ""), self.growing())
        )

    def test_aliasing_bounds_and_extra_disjuncts(self):
        for original, replacement in [
            ("columns y tail", "columns x tail"),
            ("x = NULL", "x <> NULL"),
            ('"link"', '"value"'),
            ("|-> v", "|-> (v + 1)"),
        ]:
            self.assertIsNone(
                self.attempt(COLUMNS.replace(original, replacement), self.growing())
            )
        c = self.growing()
        c["ensure"] += c["require"]
        self.assertIsNone(self.attempt(COLUMNS, c))
        c = self.growing()
        c["require"] = [item("columns(p,s)", "z > 0")]
        self.assertIsNone(self.attempt(COLUMNS, c))
        self.layout["architecture_bits"] = 64
        self.assertIsNone(self.attempt(COLUMNS, self.growing()))

    def test_small_input_does_not_justify_unbounded_induction(self):
        c = self.recursive()
        proof = self.attempt(STREAM, c)["input"]
        self.assertEqual(proof["values"]["s"]["active"], 1)
        self.assertEqual(proof["growth"], 1)
        for t in ("digit a b", "digit a blank", "extend b"):
            self.assertIsNone(self.attempt(STREAM.replace("digit a (extend b)", t), c))
        self.assertIsNone(self.attempt(STREAM.replace("digit 0 blank", "blank"), c))
        self.assertIsNone(self.attempt(STREAM.replace("load y tail", "load x tail"), c))

    def test_private_header_and_output_root(self):
        def local(v, seq):
            return {
                "text": f"EX {v}\nPROP[]\nLOCAL[]\nSEP[store(p,{v},PTR);columns({v},{seq})]\n",
                "exists": [{"type": "Z", "symbol": v}],
            }

        c = self.growing()
        c["require"] = [local("h", "s")]
        c["ensure"] = [local("k", "cons{Z}(z,s)")]
        proof = self.attempt(COLUMNS, c)["input"]
        self.assertEqual(proof["first"], 8)
        self.assertEqual(proof["initial_bytes"], 2**32 - 4)
        c["ensure"] = [local("k", "cons{Z}(z,s)") | {"exists": []}]
        self.assertIsNone(self.attempt(COLUMNS, c))
