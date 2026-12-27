"""Check finite constructor covers using fresh declarations and model replay."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from spectest.contract_query import decide
from spectest.contract_terms import Terms
from spectest.core import BindCase, bundled_qcip_root
from spectest.finite_qcp_terms import prelude_terms
from spectest.heap_encoding import Unsupported

HEADER = """
From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope Z_scope.
Local Open Scope sac.
"""
CHOICE = (
    HEADER
    + """
Inductive source : Type :=
| earlier : Z -> Z -> source
| later : Z -> source.
Definition load (p: addr) (s: source) : Assertion :=
  match s with
  | earlier x y => store_int p x
  | later x => store_int p x
  end.
Definition view (p: addr) (s: source) : Assertion :=
  match s with
  | earlier x y => store_int p y
  | later x => store_int p x
  end.
"""
)
RECURSIVE = (
    HEADER
    + """
Inductive code : Type :=
| stop : code
| digit : Z -> code -> code.
Fixpoint chain (p: addr) (data : code) : Assertion :=
  match data with
  | stop => emp
  | digit v next => p # Int |-> v ** chain (p + 4) next
  end.
"""
)
LAYOUT = {"architecture_bits": 32, "memory_rules": "naive_C_Rules", "byte_order": "big"}


def item(spatial, pure=""):
    return {"text": f"PROP[{pure}]\nLOCAL[]\nSEP[{spatial}]\n", "exists": []}


def spec(ty, pre, post):
    return {
        "args": [
            {"name": "p", "symbol": "p", "type": "Z", "layout": {"kind": "pointer"}}
        ],
        "type_parameters": [],
        "result": None,
        "return_type": "void",
        "return_binder": None,
        "require": [pre],
        "ensure": [post],
        "with": [{"name": "s", "symbol": "s", "type": ty}],
    }


def cell(n):
    return {"address": 4096, "type": "int", "value": n}


class ConstructorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = SimpleNamespace(
            include_dirs=[self.root], qcip_root=bundled_qcip_root()
        )

    def check(self, lib, contract, *, given=None, memory=None, outcome=None):
        modules = []
        if lib:
            modules = ["Logic"]
            (self.root / "Logic.v").write_text(lib)
        case = BindCase(
            "example",
            {"p": 4096},
            {"s": given} if given is not None else {},
            {},
            None,
            memory,
        )
        record = {"expect": "admit"}
        if outcome is None:
            record["vary"] = "memory"
        context = modules, self.root / "source.c", self.config
        rules = Terms(LAYOUT, *context, record)
        token = prelude_terms.set(True)
        try:
            decide(
                contract, LAYOUT, case, outcome or {}, record, self.root, 1000, rules
            )
        finally:
            prelude_terms.reset(token)
        return record

    def test_independent_scalar_fields_and_shared_tag(self):
        contract = spec("source", item("load(p,s)"), item("view(p,s)"))
        pair = self.check(CHOICE, contract)
        # Choosing a different constructor or an unused field at exit would
        # allow a spurious pair for the same initial bytes.
        self.assertEqual(pair["relation"], "REJECTED")
        self.assertTrue(pair["constructor_cover"]["complete"])
        result = self.check(
            CHOICE, contract, memory=[cell(3)], outcome={"memory": [cell(-7)]}
        )
        self.assertEqual(
            result["witness"]["values"], {"s": {"ctor": "earlier", "args": [3, -7]}}
        )
        self.assertEqual(result["witness"]["require_branch"], 0)
        self.assertEqual(result["witness"]["ensure_branch"], 0)
        denied = self.check(
            CHOICE,
            contract,
            memory=[cell(3)],
            outcome={"memory": [cell(-7)]},
            given={"ctor": "later", "args": [3]},
        )
        self.assertEqual(denied["relation"], "REJECTED")

    def test_record_projects_to_scalar_fields(self):
        lib = (
            HEADER
            + """
Record window : Type := edge { lo : Z; hi : Z }.
Definition before (p: Z) (s: window) : Assertion := store_int p (lo s).
Definition after (p: Z) (s: window) : Assertion := store_int p (hi s).
"""
        )
        result = self.check(
            lib,
            spec("window", item("before(p,s)"), item("after(p,s)")),
            memory=[cell(8)],
            outcome={"memory": [cell(9)]},
        )
        self.assertEqual(
            result["witness"]["values"]["s"], {"ctor": "edge", "args": [8, 9]}
        )

    def test_recursive_cut_is_a_lower_bound(self):
        contract = spec("code", item("chain(p,s)"), item("chain(p,s)"))
        one = {"ctor": "digit", "args": [33, {"ctor": "stop", "args": []}]}
        result = self.check(RECURSIVE, contract, memory=[cell(33)], outcome={})
        self.assertFalse(result["constructor_cover"]["complete"])
        self.assertEqual(result["witness"]["values"]["s"], one)
        two = [cell(33), {**cell(5), "address": 4100}]
        self.assertEqual(
            self.check(RECURSIVE, contract, memory=two, outcome={})["relation"],
            "ADMITTED",
        )
        # An unvisited height cannot refute a three-cell entry.
        with self.assertRaisesRegex(Unsupported, "incomplete_constructor_cover"):
            self.check(
                RECURSIVE,
                contract,
                memory=[*two, {**cell(9), "address": 4104}],
                outcome={},
            )
        deep = {"ctor": "digit", "args": [5, one]}
        exact = self.check(RECURSIVE, contract, given=deep)
        self.assertTrue(exact["constructor_cover"]["complete"])
        self.assertEqual(exact["relation"], "REJECTED")

    def test_constructor_failure_preserves_the_gap(self):
        bad = CHOICE.replace("store_int p y", "missing_lemma p y")
        with self.assertRaisesRegex(Unsupported, "incomplete_constructor_cover"):
            self.check(bad, spec("source", item("load(p,s)"), item("view(p,s)")))

    def test_opaque_operators_and_collisions_are_rejected(self):
        contract = spec("source", item("load(p,s)"), item("view(p,s)"))
        for lib in [
            CHOICE + "\nAxiom unknown: False.",
            CHOICE.replace("earlier : Z", "store_int : Z"),
            CHOICE.replace("source : Type", "source (t:Type) : Type"),
        ]:
            with self.subTest(lib=lib), self.assertRaises(Unsupported):
                self.check(lib, contract)

    def test_guarded_quantifiers_never_lose_the_final_index(self):
        cell_grid = "IntArray2.full(p,2,2,s)"
        pure = "forall (i : Z), forall (j : Z), ((((0 <= i) && (i < 2)) && (0 <= j)) && (j < 2)) -> (((s[i])[j]) >= 0)"
        contract = spec("list(list(Z))", item(cell_grid, pure), item(cell_grid))
        result = self.check("", contract)
        self.assertEqual(result["relation"], "REJECTED")
        self.assertTrue(result["constructor_cover"]["complete"])
        invalid = self.check("", contract, given=[[1, 2], [3, -4]])
        self.assertEqual(invalid["entry"], "UNSAT")

    def test_irregular_nested_sequence_uses_dependent_width(self):
        pure = "forall (i : Z), forall (j : Z), ((((0 <= i) && (i < 2)) && (0 <= j)) && (j < Zlength{Z}((s[i])))) -> (((s[i])[j]) >= 0)"
        contract = spec("list(list(Z))", item("", pure), item(""))
        result = self.check("", contract, given=[[], [1, 2]], outcome={})
        self.assertEqual(result["witness"]["values"]["s"], [[], [1, 2]])
        invalid = self.check("", contract, given=[[], [1, -2]], outcome={})
        self.assertEqual(invalid["entry"], "UNSAT")

    def test_product_budget_does_not_close_omitted_tags(self):
        tags = [f"c{i}" for i in range(9)]
        lib = HEADER + "Inductive glyph : Type := " + " | ".join(tags) + "."
        lib += " Definition read (p: addr)(s: glyph): Assertion := match s with "
        lib += (
            " ".join(f"| {t} => store_int p {i}" for i, t in enumerate(tags)) + " end."
        )
        contract = spec("glyph", item("read(p,s)"), item("read(p,s)"))
        with self.assertRaisesRegex(Unsupported, "incomplete_constructor_cover"):
            self.check(lib, contract, memory=[cell(8)], outcome={})
        exact = self.check(
            lib,
            contract,
            given={"ctor": "c8", "args": []},
            memory=[cell(8)],
            outcome={},
        )
        self.assertEqual(exact["relation"], "ADMITTED")

    def test_injected_names_cannot_alias_shared_tags(self):
        contract = spec("source", item("load(p,s)"), item("view(p,s)"))
        contract["args"][0]["symbol"] = "tespec_ctor_tag"
        with self.assertRaises(Unsupported):
            self.check(CHOICE, contract)
