"""Logical candidates cannot change an observed C entry or select its result."""

import subprocess
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from spectest.auto_bound_entry import _admit
from spectest.concrete_memory import Memory, _list_header
from spectest.concrete_search import _fixed_alternatives
from spectest.core import BindCase
from spectest.record_values import projections


class FixedViews(unittest.TestCase):
    def setUp(self):
        self.cells = [
            {"address": 16, "type": "int", "value": 7, "lvalue": "state.first"},
            {"address": 20, "type": "int", "value": None, "lvalue": "state.last"},
            {"address": 24, "type": "void*", "value": 0},
        ]
        self.mem = Memory.from_binding(32, self.cells)
        self.call = BindCase("id", {"arg": 16}, {"x": 7, "pinned": 9}, {"T": "Z"}, None, self.cells)

    def test_derived_domain_is_limited_to_observed_cells_and_unpinned_names(self):
        gen = ["arg", "x", "T"]
        alt, = _fixed_alternatives(self.call, gen, self.mem, "R(x,arg,pinned)")
        self.assertEqual(alt, (replace(self.call, values={"x": 0, "pinned": 9}), gen, self.mem))
        self.assertEqual(self.mem.snapshot(), self.cells)
        self.assertEqual(self.call.values["x"], 7)
        for names, body in [(gen, "R(xx)"), (gen + ["pinned"], "R(x,pinned)"), ([], "R(x)")]:
            self.assertFalse(list(_fixed_alternatives(self.call, names, self.mem, body)))
        self.assertFalse(list(_fixed_alternatives(self.call, gen, Memory(32), "R(x)")))
        self.mem.bind("x", [16], 7)
        self.assertFalse(list(_fixed_alternatives(self.call, gen, self.mem, "R(x)")))

    def test_qualified_read_requires_initialized_cell_and_no_shadow(self):
        self.assertEqual(projections(None, {}, {}, self.mem), {"state.first": (16, 7)})
        self.assertEqual(projections(None, {"state": None}, {}, self.mem), {})

    def test_two_endpoint_views_preserve_the_entire_snapshot(self):
        ptr = {"kind": "pointer", "target": {"kind": "struct", "id": 8}}
        link = {"offset": 4, "type": ptr}
        desc = {"fields": [{"offset": 0, "type": ptr}, link]}
        node = {"defined": True, "kind": "struct", "id": 8, "fields": [
            {"offset": 0, "type": {"kind": "basic", "name": "int"}}, link,
        ]}
        cells = [
            {"address": a, "type": t, "value": v}
            for a, t, v in [(32, "void*", 64), (36, "void*", 72), (64, "int", 2),
                            (68, "void*", 72), (72, "int", 3), (76, "void*", 0)]
        ]
        memory = Memory.from_binding(32, cells)
        self.assertTrue(_list_header(memory, 32, desc, {8: node}, "s", {"s": "list Z"},
                                     {"s": 2}, {"s"}, None))
        call = replace(self.call, arguments={"arg": 32}, values=memory.bindings, memory=cells)
        alt, = _fixed_alternatives(call, ["s"], memory, "R(s)")
        self.assertEqual(call.values, {"s": [2, 3]})
        self.assertEqual(alt[0].values, {"s": [2]})
        self.assertEqual(alt[2].sources, {"s": [64, 68]})
        self.assertEqual(alt[2].snapshot(), memory.snapshot())
        self.assertFalse(list(_fixed_alternatives(call, [], memory, "R(s)")))

    def test_commit_first_native_entry_even_on_failed_postcondition(self):
        old = {"status": "UNKNOWN", "generated_inputs": ["x"], "arguments": self.call.arguments,
               "type_bindings": self.call.types, "target_layout": {}, "spec": None}
        initial = (self.call, ["x"], self.mem)
        candidates = list(_fixed_alternatives(self.call, ["x"], self.mem, "R(x)"))
        for changed in (False, True):
            observed = self.mem.snapshot()
            if changed:
                observed[0]["value"] += 1
            native = {**old, "precondition_result": "SAT", "status": "FAIL",
                      "instance": {"entry_branch": 1, "initial_memory": observed}}
            execute = Mock(return_value=native)
            with patch("spectest.auto_bound_entry._eligible", return_value=True), patch(
                "spectest.auto_bound_entry._check", side_effect=subprocess.CalledProcessError(1, "coqc")
            ):
                result = _admit(old, (execute, Path("."), initial, candidates * 2), 1000)
            self.assertEqual(result["status"], "UNKNOWN" if changed else "FAIL")
            self.assertEqual(result["entry_match"]["status"], "UNKNOWN" if changed else "MATCHED")
            execute.assert_called_once()
