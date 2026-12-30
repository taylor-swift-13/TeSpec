"""Concrete field witnesses are proposed per branch, with QCP retaining authority."""

import unittest

from spectest.auto_bound_entry import _witness_attempt
from tests.test_execution_readback import cell, read

LINK = {"kind": "pointer", "target": {"kind": "struct", "id": 7}}
INT = {"kind": "basic", "name": "int"}


def record(name, identity, **fields):
    return {
        "name": name,
        "id": identity,
        "size": 4 * len(fields),
        "kind": "struct",
        "defined": True,
        "fields": [
            {"name": f, "offset": i * 4, "type": t}
            for i, (f, t) in enumerate(fields.items())
        ],
    }


LAYOUT = {
    "aggregates": [
        record("letter", 7, path=LINK, payload=INT),
        record("box", 13, key=INT, begin=LINK, limit=LINK),
    ]
}
SOURCE = """
/*@ Extern Coq (Reading : Z -> Z -> list Z -> Assertion) */
void f(struct box *b)
/*@ With (xs : list Z)
    Require (data_at(field_addr(b,box,begin),struct letter*,0) && xs == (nil : list Z))
         || (exists s t n (part:list Z),
            xs == app(part,cons(n,nil)) && Reading(s,t,part) *
            data_at(field_addr(t,letter,payload),int,n) *
            data_at(field_addr(b,box,begin),struct letter*,s) *
            data_at(field_addr(b,box,limit),struct letter*,t))
    Ensure emp */
{}
"""


def link(addr, val):
    return cell(addr, val, "void*")


class HeapEquations(unittest.TestCase):
    def test_scope_and_equations_follow_witnesses_in_reverse_order(self):
        memory = [
            link(12, 72),
            link(16, 32),
            link(72, 100),
            cell(76, -5),
            link(100, 32),
            cell(104, 8),
            cell(36, -4),
        ]
        b, g, h = read(SOURCE, {"b": 8}, memory, layout=LAYOUT)
        self.assertEqual(b.values, {"xs": [-5, 8, -4]})
        self.assertEqual(g, ["xs"])
        self.assertEqual(h.local_witnesses, (72, 32, -4, [-5, 8]))
        self.assertEqual(h.sources, {"xs": [12, 16, 36, 72, 76, 100, 104]})
        self.assertTrue(h.matches(memory))
        b, _, h = read(SOURCE, {"b": 8}, [link(12, 0)], layout=LAYOUT)
        self.assertEqual(b.values, {"xs": []})
        self.assertEqual(h.sources, {"xs": [12]})
        self.assertEqual(h.local_witnesses, ())

    def test_no_candidate_for_cycles_or_missing_contents(self):
        for bad in (link(72, 72), link(72, None), cell(72, 32)):
            memory = [link(12, 72), link(16, 32), bad, cell(76, 42), cell(36, -3)]
            _, _, h = read(SOURCE, {"b": 8}, memory, layout=LAYOUT)
            self.assertNotIn("xs", h.bindings)
        _, _, h = read(SOURCE, {"b": 8}, [], layout=LAYOUT)
        self.assertNotIn("xs", h.bindings)

    def test_entry_hints_accept_only_bounded_typed_values(self):
        for item in ("text", True, 2**64, -(2**63) - 1, [None], [1] * 129, [[0]]):
            self.assertEqual(_witness_attempt((3, item)), "")
        self.assertEqual(_witness_attempt((0,) * 33), "")
        self.assertIn("exists (4)%Z", _witness_attempt((4, [-2, 5])))

    def test_explicit_value_never_replaced_or_leaked_across_scopes(self):
        b, _, h = read(
            SOURCE, {"b": 8}, [link(12, 0)], layout=LAYOUT, values={"xs": [5]}
        )
        self.assertEqual(b.values, {"xs": [5]})
        self.assertFalse(h.bindings)
        nested = SOURCE.replace(
            "data_at(field_addr(b,box,begin),struct letter*,0)",
            "exists (xs:list Z), data_at(field_addr(b,box,begin),struct letter*,0)",
        )
        _, _, h = read(nested, {"b": 8}, [link(12, 0)], layout=LAYOUT)
        self.assertNotIn("xs", h.bindings)

    def test_abstract_pointer_alias_binds_head_and_tail(self):
        src = """
/*@ Extern Coq (Contents : Z -> list Z -> Assertion) */
void f(struct box *b)
/*@ With p z (xs:list Z) Require b->begin == p && Contents(p,cons(z,xs)) Ensure emp */
{}"""
        memory = [
            cell(8, 1000),
            link(12, 60),
            link(60, 32),
            cell(64, -2),
            link(32, 0),
            cell(36, 8),
        ]
        b, _, h = read(src, {"b": 8}, memory, layout=LAYOUT)
        self.assertEqual(b.values, {"p": 60, "z": -2, "xs": [8]})
        self.assertTrue(h.matches(memory))

    def test_known_incoming_edge_orients_a_path(self):
        src = """
/*@ Extern Coq (Read : Z -> Z -> list Z -> Assertion) */
void f(struct point *p)
/*@ With next (xs:list Z)
    Require data_at(&p->r,struct point*,next) * Read(next,p,xs)
    Ensure emp */
{}"""
        layout = {"aggregates": [record("point", 7, l=LINK, r=LINK, v=INT)]}
        memory = [
            link(12, 24),
            link(24, 8),
            link(28, 48),
            cell(32, 10),
            link(48, 0),
            link(52, 24),
            cell(56, 11),
        ]
        b, _, h = read(src, {"p": 8}, memory, layout=layout)
        self.assertEqual(b.values, {"next": 24, "xs": [10, 11]})
        self.assertTrue(h.matches(memory))
        memory[5] = link(52, 16)
        _, _, h = read(src, {"p": 8}, memory, layout=layout)
        self.assertNotIn("xs", h.bindings)
