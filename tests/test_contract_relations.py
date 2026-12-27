"""Metamorphic checks for arbitrary constructor arities and coupled relations."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import z3

from spectest.contract_constructors import _Reducer
from spectest.contract_inductive import parse_signature
from spectest.contract_query import _entry_cells, decide
from spectest.contract_quotient import Quotient
from spectest.contract_relations import analyze
from spectest.contract_terms import Terms
from spectest.core import BindCase, bundled_qcip_root
from spectest.heap_encoding import Unsupported
from tests.test_contract_constructors import HEADER, LAYOUT, item, spec

COUPLED = (
    HEADER
    + """
Inductive red : Type := zeroR : red | nextR : Z -> blue -> red
with blue : Type := zeroB : blue | nextB : Z -> red -> blue.
Fixpoint first (p : Z) (s : red) : Assertion :=
  match s with
  | zeroR => emp
  | nextR x u => p # Int |-> x ** second (p + 4) u
  end
with second (p : Z) (s : blue) : Assertion :=
  match s with
  | zeroB => emp
  | nextB x v => p # Int |-> x ** first (p + 4) v
  end.
"""
)

BRANCH = (
    HEADER
    + """
Inductive code : Type := stop | join (l r:code) (n:Z).
Fixpoint layout (base:Z) (s:code) : Assertion :=
match s with
| stop => base # Int |-> 0
| join l r n => base # Int |-> n ** layout (base + 4) l ** layout (base + 20) r
end.
"""
)


class RelationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = SimpleNamespace(
            qcip_root=bundled_qcip_root(), include_dirs=[self.root]
        )
        self.context = (["Inter"], self.root / "example.c", self.config)

    def read(self, text):
        (self.root / "Inter.v").write_text(text)
        red = _Reducer(*self.context, LAYOUT, {})
        return red, analyze(red, {})

    def test_scope_and_alias_checks(self):
        with self.assertRaisesRegex(Unsupported, "unverified_integer_scope"):
            self.read(BRANCH.replace("Local Open Scope Z_scope.", ""))
        with self.assertRaisesRegex(Unsupported, "unverified_module_open"):
            self.read(HEADER + "Module M. Definition v := Z. End M. Import M.")
        red, _ = self.read(HEADER + "Definition cont : Type := Z -> Prop.")
        self.assertIn("cont", red.context.function_sorts)

    def test_interval_closure_keeps_whole_guard(self):
        from spectest.contract_products import Products

        domain = "forall i j, 0 <= i -> i < j -> j < 4 -> "
        self.assertIs(Products().eval(domain + "i < j", {}), True)
        self.assertIs(Products().eval(domain + "j < 3", {}), False)
        with self.assertRaisesRegex(Unsupported, "unbounded_product_index"):
            Products().eval("forall i j, 0 <= i -> i < j -> j < 3", {})

    def test_mutual_folds_compute_one_closed_family(self):
        for text in (
            COUPLED,
            COUPLED.replace("nextR", "more").replace("blue", "violet"),
        ):
            red, rels = self.read(text)
            self.assertEqual(set(rels), {"first", "second"})
            for rel in rels.values():
                self.assertEqual(rel.affine, (0, 4))
                self.assertTrue(rel.rigid)
            value = {"ctor": "zeroR", "args": []}
            for i in range(10):
                name = "second" if i % 2 else "first"
                [branch] = red.apply(name, ["32", value], True, 0)
                self.assertEqual(len(branch.cells), i)
                other = "first" if i % 2 else "second"
                ctor = list(rels[other].branches)[1]
                value = {"ctor": ctor, "args": [7, value]}

    def test_forgetting_a_key_propagates_backwards_without_losing_size(self):
        weak = COUPLED.replace(
            "p # Int |-> x ** first", "EX w: Z, p # Int |-> w ** first"
        )
        _, rels = self.read(weak)
        self.assertEqual(len(rels), 2)
        for r in rels.values():
            self.assertFalse(r.rigid)
            self.assertEqual(r.affine, (0, 4))
        unknown = weak.replace("p # Int |-> w", "opaque p w")
        self.assertEqual(self.read(unknown)[1], {})

    def test_affine_sums_and_duplicate_children(self):
        _, rels = self.read(BRANCH)
        self.assertEqual(rels["layout"].affine, (4, 8))
        self.assertEqual(rels["layout"].lower, 4)
        # Duplicating one field cannot justify counting every field once.
        _, rels = self.read(BRANCH.replace("(base + 20) r", "(base + 20) l"))
        self.assertIsNone(rels["layout"].affine)
        self.assertTrue(rels["layout"].rigid)

    def test_shared_shape_and_different_resource_coefficients(self):
        other = (
            BRANCH[BRANCH.index("Fixpoint layout") :]
            .replace("layout", "compact")
            .replace("# Int", "# Char")
        )
        _, rels = self.read(BRANCH + other)
        quotient = Quotient({}, {})
        facts = []

        def project(name, term):
            return rels[name].project(quotient, name, [z3.IntVal(20), term], facts)[1]

        x, y = z3.Ints("x y")
        full = project("layout", x)
        small = project("compact", x)
        independent = project("compact", y)
        solver = z3.Solver()
        solver.add(*facts, full == 20)
        self.assertEqual(solver.check(small != 5), z3.unsat)
        self.assertEqual(solver.check(independent == 1), z3.sat)
        self.assertEqual(solver.check(independent == 1, x == y), z3.unsat)

    def test_lower_cost_of_all_children_survives_affine_failure(self):
        # A second terminal with a different width rules out a shared intercept.
        lib = BRANCH.replace("stop |", "stop | short |").replace(
            "| join l", "| short => base # Char |-> 0 | join l"
        )
        _, rels = self.read(lib)
        rel = rels["layout"]
        self.assertIsNone(rel.affine)
        self.assertEqual(rel.lower, 1)
        self.assertEqual(rel.branches["join"][0].child_lower, 2)
        q = Quotient({}, {})
        facts = []
        term = z3.Int("shape")
        _, size, _, _ = rel.project(q, "layout", [z3.IntVal(8), term], facts)
        solver = z3.Solver()
        solver.add(*facts, q.apply(("rank", "code"), term) > 0)
        self.assertEqual(solver.check(size <= 5), z3.unsat)
        self.assertEqual(solver.check(size == 6), z3.sat)

    def test_constructor_alternatives_with_different_width(self):
        _, rels = self.read(
            COUPLED.replace("p # Int |-> x ** first", "p # Char |-> x ** first")
        )
        self.assertIsNone(rels["first"].affine)
        self.assertIsNone(rels["second"].affine)
        self.assertTrue(rels["first"].rigid)

    def test_unbounded_dependency_is_used_at_the_query_boundary(self):
        (self.root / "Inter.v").write_text(COUPLED)
        contract = spec("red", item("first(p,s)"), item("first(p,s)"))
        case = BindCase("open", {}, {}, {}, None, None)
        record = {"expect": "reject", "vary": "memory"}
        rules = Terms(LAYOUT, *self.context, record)
        decide(contract, LAYOUT, case, {}, record, self.root, 1000, rules)
        self.assertFalse(record["constructor_cover"]["complete"])
        self.assertEqual(record["entry"], "SAT")
        self.assertEqual(record["relation"], "REJECTED")
        self.assertEqual(record["bounds"]["relation"]["decision"], "upper_unsat")

    def test_function_fields_and_dependent_indices_are_outside_the_fragment(self):
        for bad in [
            "Inductive opt : Type := wrap : (Z -> Z) -> opt",
            "Inductive opt : Z -> Type := wrap : opt 0",
            "Inductive opt : Type := wrap (x : Z) (v : x)",
        ]:
            with self.assertRaises(Unsupported):
                parse_signature(bad)

    def test_global_field_check_uses_declaration_identity(self):
        owner = {"name": "a", "symbol": "a_root", "layout": {"kind": "struct", "id": 5}}
        field = {
            "name": "y",
            "offset": 4,
            "computational": True,
            "type": {"kind": "basic", "name": "int"},
        }
        layout = {"aggregates": [{"id": 5, "fields": [field]}]}
        cells = [{"address": 104, "lvalue": "a.y", "type": "int", "value": 1}]
        terms = []
        bound = _entry_cells(cells, {"globals": [owner]}, layout, terms)
        self.assertNotIn("lvalue", bound[0])
        solver = z3.Solver()
        solver.add(*terms, z3.Int("var::a_root") != 100)
        self.assertEqual(solver.check(), z3.unsat)
        with self.assertRaises(Unsupported):
            _entry_cells(cells, {"globals": []}, layout, [])
