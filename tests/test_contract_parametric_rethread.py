"""The hidden interpretation of a payload is preserved through separation."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from spectest.contract_parametric_rethread import rethread
from spectest.contract_terms import Terms
from spectest.core import bundled_qcip_root
from tests.test_contract_library import HEADER, layout

SOURCE = (
    HEADER
    + """
Fixpoint route {V : Type} (items : list V) (owns : addr -> V -> Assertion)
   (base : addr) : Assertion :=
 match items with
 | nil => “ base = NULL ” && emp
 | val :: more => “ base <> NULL ” && EX succ obj: addr,
    owns obj val ** &(base # "node" ->ₛ "link") # Ptr |-> succ **
    route more owns succ ** &(base # "node" ->ₛ "value") # Ptr |-> obj
 end.
"""
)


def assertion(seq, ptr):
    return {
        "text": f"PROP[]\nLOCAL[]\nSEP[route {{E}}({seq}, rel, {ptr})]",
        "exists": [],
    }


def contract():
    ptr = {"kind": "pointer", "target": {"kind": "struct", "id": 1}}
    return {
        "heap_mode": "exact",
        "type_parameters": ["E"],
        "args": [{"symbol": "root", "layout": ptr, "type": "Z"}],
        "with": [
            {"symbol": "rel", "type": "(Z -> (E -> Assertion))"},
            {"symbol": "xs", "type": "list(E)"},
        ],
        "result": "out",
        "return_type": "struct node *",
        "return_layout": ptr,
        "return_binder": {"symbol": "out", "type": "Z"},
        "require": [assertion("xs", "root")],
        "ensure": [assertion("rev{E}(xs)", "out")],
    }


class ParametricReversalTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = SimpleNamespace(
            include_dirs=[self.root], qcip_root=bundled_qcip_root()
        )
        self.layout = layout() | {"memory_rules": "naive_C_Rules", "byte_order": "big"}
        self.fields = self.layout["aggregates"][0]["fields"]
        self.fields[0]["type"] = {
            "kind": "pointer",
            "target": {"kind": "basic", "name": "void"},
        }

    def attempt(self, source=SOURCE, c=None, state=None):
        (self.root / "Routes.v").write_text(source)
        rules = Terms(
            self.layout, ["Routes"], self.root / "input.c", self.config, state or {}
        )
        proof = rethread(contract() if c is None else c, rules)
        self.assertEqual(json.loads(json.dumps(proof)), proof)
        return proof

    def test_opaque_frame_and_reordered_formals(self):
        result = self.attempt()
        proof = result[0]["alternatives"][0]["recursive"]
        self.assertEqual(proof["rule"], "parametric_rethread")
        self.assertEqual(proof["offsets"], [0, 4])
        self.assertEqual(proof["link_offset"], 4)
        self.assertIn("Routes", result[0]["definitions"])
        # The payload may instead be an opaque assertion at the node itself.
        self.fields[0]["offset"], self.fields[1]["offset"] = 4, 0
        direct = (
            SOURCE.replace("succ obj:", "succ:")
            .replace("owns obj val", "owns base val")
            .replace(' ** &(base # "node" ->ₛ "value") # Ptr |-> obj', "")
        )
        proof = self.attempt(direct)[0]["alternatives"][0]["recursive"]
        self.assertEqual(proof["offsets"], [0])
        self.assertEqual(proof["link_offset"], 0)

    def test_changed_or_ambiguous_route(self):
        for was, now in [
            ("base <> NULL", "base = NULL"),
            ("base = NULL", "base = 2"),
            ("&& emp", "&& TT"),
            ("owns obj val", "owns succ val"),
            ("owns obj val", "owns obj obj"),
            ("owns obj val **", "owns obj val &&"),
            ("route more owns succ", "route more owns base"),
            ("route more owns succ", "route items owns succ"),
            ("# Ptr |-> succ", "# Int |-> succ"),
            ("# Ptr |-> obj", "# Ptr |-> succ"),
            ('"link"', '"value"'),
            ("EX succ obj", "EX succ base"),
        ]:
            with self.subTest(was=was, now=now):
                self.assertIsNone(self.attempt(SOURCE.replace(was, now)))

    def test_typed_output_and_unshadowed_reverse(self):
        for term in ("rev{Z}(xs)", "rev{E}(rel)", "rev{E}(xs) + 1", "xs"):
            self.assertIsNone(
                self.attempt(c=contract() | {"ensure": [assertion(term, "out")]})
            )
        self.assertIsNone(self.attempt(c=contract() | {"result": "root"}))
        self.assertIsNone(self.attempt(c=contract() | {"heap_mode": "frame"}))
        self.assertIsNone(
            self.attempt(SOURCE + "Definition rev {A: Type} (xs: list A) := xs.")
        )
        self.assertIsNone(self.attempt(state={"definitions": {"Routes": "different"}}))

    def test_layout_must_witness_root_bounds_and_typed_loads(self):
        self.fields[0]["type"] = {"kind": "basic", "name": "int"}
        self.assertIsNone(self.attempt())
        self.fields[0]["type"] = {
            "kind": "pointer",
            "target": {"kind": "basic", "name": "void"},
        }
        self.fields[0]["offset"] = 8
        self.layout["aggregates"][0]["size"] = 12
        self.assertIsNone(self.attempt())
        self.fields[0]["offset"] = 0
        self.fields[1]["type"]["target"] = {"kind": "basic", "name": "void"}
        self.assertIsNone(self.attempt())
