"""Sequence guards, initialized suffix and memory pins remain joint obligations."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from spectest.contract_branch import checked_branch
from spectest.contract_entry import _apply, _model, _paths
from spectest.contract_sequence_entry import lower
from spectest.contract_terms import Terms
from spectest.core import BindCase, bundled_qcip_root
from spectest.heap_encoding import Unsupported

MODULES = [
    "SimpleC.StdLib.string_lib",
    "SimpleC.EE.LLM_bench.Algorithms.manacher.manacher_lib",
]
LAYOUT = {"architecture_bits": 32, "byte_order": "big", "memory_rules": "naive_C_Rules"}


def contract(extra=""):
    names = ("start", "length", "spare")
    char = {"kind": "basic", "name": "char"}
    ptr = {"kind": "pointer", "target": char}
    types = (ptr, {"kind": "basic", "name": "int"}, ptr)
    return {
        "args": [
            {"name": k, "symbol": k, "layout": layout, "type": "Z"}
            for k, layout in zip(names, types, strict=True)
        ],
        "type_parameters": [],
        "result": None,
        "return_binder": None,
        "return_type": "void",
        "return_layout": {"kind": "basic", "name": "void"},
        "with": [{"name": "input", "symbol": "xs", "type": "list(Z)"}],
        "require": [
            {
                "text": "PROP[valid_string(xs); AlnumString(xs); string_length(xs) == length; "
                f"1 <= length{extra}] LOCAL[] SEP[store_string(start, xs); CharArray.undef_full(spare, 1)]",
                "exists": [],
            }
        ],
        "ensure": [{"text": "PROP[] LOCAL[] SEP[]", "exists": []}],
    }


def pin(value=None, *, n=2, spare=64, last=0):
    args = {"start": 16, "length": n, "spare": spare}
    seq = {} if value is None else {"input": value}
    mem = (
        None
        if value is None
        else [
            {"address": 16 + i, "type": "char", "value": x}
            for i, x in enumerate([*value, last])
        ]
        + [{"address": spare, "type": "char", "value": None}]
    )
    return BindCase("fixed", args, seq, {}, None, memory=mem)


class SequenceEntryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cfg = SimpleNamespace(qcip_root=bundled_qcip_root(), include_dirs=[root])
        self.rules = Terms(LAYOUT, MODULES, root / "read.c", cfg, {})

    def path(self, case):
        steps = []
        c, sample = _apply(lower, contract(), self.rules, case, steps)
        try:
            _, _, paths = _paths(c, sample, self.rules, LAYOUT, 1000)
        except Unsupported:
            return False
        return any(_model(p, 1000, None) for p in paths)

    def test_unbound_and_fixed_guards(self):
        c, evidence = lower(contract(), self.rules, pin())
        values = evidence["values"]["input"]
        self.assertEqual(len(values), 2)
        self.assertTrue(all(0 < x < 128 and chr(x).isalnum() for x in values))
        part = checked_branch(c["require"][0])
        self.assertIn("2 == length", part.facts)
        self.assertIn("1 <= length", part.facts)
        self.assertEqual(part.atoms[1], "CharArray.undef_full(spare, 1)")
        self.assertTrue(self.path(pin([65, 55])))
        self.assertFalse(self.path(pin([65, 55], n=1)))
        self.assertFalse(self.path(pin([65, 55], last=1)))
        self.assertFalse(self.path(pin(spare=18)))

    def test_invalid_guards_and_open_occurrences(self):
        for data in [[0, 65], [78, 63], [128, 48], [True, 98]]:
            with self.assertRaises(Unsupported):
                lower(contract(), self.rules, pin(data))
        with self.assertRaises(Unsupported):
            lower(contract("; string_length(xs) > 1"), self.rules, pin())

    def test_pinned_source_required(self):
        root = MODULES[0]
        self.rules.context[-1]["definitions"] = {root: "0" * 64}
        with self.assertRaisesRegex(Unsupported, "entry_definition_changed"):
            lower(contract(), self.rules, pin())
