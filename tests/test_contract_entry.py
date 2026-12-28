"""Domain certificates must replay on the same declaration and exact heap."""

import copy
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import z3

from spectest.contract_entry import establish, incompatible_stores
from spectest.contract_query import construct_exit
from spectest.contract_terms import Terms
from spectest.core import BindCase, bundled_qcip_root
from spectest.heap_encoding import Unsupported
from spectest.qcp_import import assertion_parts, symbolic_array_lists
from tests.test_contract_products import layout
from tests.test_contract_synthesis import INT, arm


class EntryTests(unittest.TestCase):
    def setUp(self):
        self.layout = layout() | {"memory_rules": "naive_C_Rules", "byte_order": "big"}
        self.rules = Terms(
            self.layout,
            [],
            Path("unread.c"),
            SimpleNamespace(qcip_root=bundled_qcip_root(), include_dirs=[]),
            {},
        )
        self.layout = {
            k: self.layout[k]
            for k in ("architecture_bits", "memory_rules", "byte_order")
        }
        self.case = BindCase("test", {}, {}, {}, None)
        self.data = {
            "args": [
                {
                    "name": "zone",
                    "symbol": "zone",
                    "type": "Z",
                    "layout": {"kind": "pointer", "target": INT},
                }
            ],
            "with": [{"name": "payload", "symbol": "payload", "type": "Z"}],
            "result": None,
            "return_type": "void",
            "return_binder": None,
            "return_layout": {"kind": "basic", "name": "void"},
            "type_parameters": [],
            "require": [arm("zone > 0", "has_permission(zone, signed int)")],
            "ensure": [arm("", "store(zone, payload, signed int)")],
        }

    def search(self, expected=None):
        return establish(self.data, self.case, self.rules, self.layout, 1000, expected)

    def test_contradiction_alias_and_replay(self):
        self.data["require"].insert(0, arm("0 == 1"))
        proof, query = self.search()
        self.assertEqual(proof["witness"]["require_branch"], 1)
        self.assertEqual(self.search(proof)[0], proof)
        solver = z3.Solver()
        solver.from_string(query)
        self.assertEqual(solver.check(), z3.sat)
        for key in ("values", "args", "initial_bytes"):
            bad = copy.deepcopy(proof)
            bad["witness"][key] = {}
            self.assertIsNone(self.search(bad))
        bad = copy.deepcopy(proof)
        bad["coordinates"] = {}
        self.assertIsNone(self.search(bad))
        self.data["require"] = [
            arm("", "has_permission(zone, signed int); store(zone, 7, signed int)")
        ]
        self.assertIsNone(self.search())

    def test_entry_uses_no_exit_and_never_covers_other_branches(self):
        self.data["require"].append(arm("zone == 12", "store(zone, 4, signed int)"))
        self.data["ensure"] = [self.data["require"][0]]
        proof, _ = self.search()
        self.assertIsNone(construct_exit(self.data, self.rules))
        self.data["ensure"] = [arm("undecided(payload)")]
        self.assertIsNotNone(self.search(proof))

    def test_ghost_stores_require_every_exit(self):
        proof, _ = self.search()

        def conflict():
            return incompatible_stores(
                self.data, self.case, self.rules, self.layout, proof
            )

        self.assertEqual(conflict()["second"], 1)
        self.data["ensure"].append(arm())
        self.assertIsNone(conflict())
        self.data["ensure"].pop()
        self.case = replace(self.case, values={"payload": 0})
        self.assertIsNone(conflict())

    def test_partial_bind_and_heap_must_agree(self):
        self.data["require"] = [arm("payload > 2", "store(zone, payload, signed int)")]
        self.case = replace(
            self.case,
            arguments={"zone": 100},
            memory=[{"address": 100, "type": "int", "value": 4}],
        )
        proof, _ = self.search()
        self.assertEqual(proof["witness"]["values"], {"payload": 4})
        self.case = replace(self.case, values={"payload": 3})
        self.assertIsNone(self.search())
        self.case = replace(self.case, values={}, memory=[])
        self.assertIsNone(self.search())

    def test_all_struct_fields_must_match_in_type_and_position(self):
        self.data["args"][0]["layout"] = {"kind": "struct", "id": 1}
        left = "store(&(zone->code), payload, signed int)"
        right = "store(&(zone->token), 3, signed int)"
        self.data["require"] = [arm("", left + "; " + right)]
        self.assertIsNotNone(self.search())
        for bad in (
            left,
            left + "; " + left,
            left + "; " + right.replace("signed", "unsigned"),
        ):
            self.data["require"] = [arm("", bad)]
            self.assertIsNone(self.search())

    def test_uninterpreted_type_is_not_a_free_integer(self):
        self.data["with"][0]["type"] = "abstract_sort"
        self.assertIsNone(self.search())

    def test_fresh_sequence_names_are_only_reused_after_lowering(self):
        text = arm("qcp_free_list_t_0 == 4", "IntArray.full(zone, 1, t)")["text"]
        parts = list(assertion_parts(text))
        assigned = {"t": ["qcp_free_list_t_0"]}
        with self.assertRaises(Unsupported):
            symbolic_array_lists(parts, text, materialized=assigned, original=text)
        self.assertEqual(
            symbolic_array_lists(
                parts,
                text,
                materialized=assigned,
                original=text.replace("qcp_free_list_t_0", "value"),
            ),
            assigned,
        )
