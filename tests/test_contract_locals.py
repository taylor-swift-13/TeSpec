"""Check local lower witnesses on new transparent declarations."""

import unittest

from spectest import auto_definitions as defs
from spectest.contract_folds import Folds
from spectest.contract_inductive import Environment
from spectest.contract_locals import simplify
from spectest.heap_encoding import Unsupported


def reducer(*commands):
    e = Environment()
    for cmd in (
        "Inductive token : Type := | Ended | Next : Z -> token -> token",
        "Definition stream : Type := list token",
        "Definition trail (p q: Z) (s: stream): Assertion := match s with | nil => “ p = q ” && emp | _ :: _ => emp end",
        "Definition attach (n: Z) (x: token) : token := Next n x",
        "Definition unpack (s: token) : Z := match s with | Ended => 0 | Next n _ => n end",
        *commands,
    ):
        e.declare(cmd, [])
        e.commands.append(cmd)
    e.exported.update(e.names)
    red = defs.Reduction(e.definitions, {}, set(e.definitions))
    red.context = e
    red.types = e.types
    red.folds = Folds(e.pure, e.signatures)
    return red


def clause(fact, spatial=""):
    return {
        "exists": [
            {"symbol": x, "type": t}
            for x, t in (("tail", "token"), ("xs", "stream"), ("n", "Z"))
        ],
        "text": f"EX tail xs n \nPROP[{fact}]\nLOCAL[]\nSEP[{spatial}]\n",
    }


class LocalsTest(unittest.TestCase):
    def test_local_can_reuse_input_child(self):
        inner = {"ctor": "Next", "args": [5, {"ctor": "Ended", "args": []}]}
        red = reducer()
        _, values = simplify(
            clause("unpack(tail) == n"),
            {"root": {"ctor": "Next", "args": [8, inner]}},
            red,
            {},
        )
        self.assertEqual(values["tail"], inner)

    def test_rigid_parameter_and_nil_guard(self):
        item = clause(
            "forall (a : token), attach(3, a) == Next(n, a)", "trail(p, q, xs)"
        )
        reduced, values = simplify(item, {}, reducer(), {})
        self.assertEqual(values, {"tail": {"ctor": "Ended", "args": []}, "xs": []})
        self.assertIn("(3) == (n)", reduced["text"])
        self.assertIn("(p) == (q)", reduced["text"])
        self.assertEqual([d["symbol"] for d in reduced["exists"]], ["n"])

    def test_rigid_parameter_cannot_be_sampled(self):
        for fact in (
            "forall (a : token), unpack(a) == 0",
            "forall (a : token), a == tail",
        ):
            with self.subTest(fact=fact), self.assertRaises(Unsupported):
                simplify(clause(fact), {}, reducer(), {})

    def test_typed_projection_needs_an_exported_notation(self):
        red = reducer(
            "Definition gather (x: Z): Box.data := {| Box.code := x; Box.more := nil; |}"
        )
        red.context.commands[:0] = [
            "Module Box",
            "Record data : Type := { code : Z; more : stream; }",
            "End Box",
        ]
        item = clause("code(gather(5)) == n; more(gather(5)) == xs")
        with self.assertRaises(Unsupported):
            simplify(item, {}, red, {})
        for field in ("code", "more"):
            red.context.commands.append(
                f"Notation \"x '.({field})'\" := (Box.{field} x) (at level 1)"
            )
        reduced, _ = simplify(item, {}, red, {})
        self.assertIn("(5) == (n)", reduced["text"])
        self.assertNotIn("gather", reduced["text"])

    def test_no_shadowing_or_unresolved_list(self):
        for bindings, spatial in (({"tail": 0}, ""), ({}, "unknown(xs)")):
            with self.subTest(spatial=spatial), self.assertRaises(Unsupported):
                simplify(clause("n == 1", spatial), bindings, reducer(), {})
