"""Declaration environments and finite recursive predicates in contract queries."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from spectest.contract_bounds import NeedsLength
from spectest.contract_terms import Terms
from spectest.core import bundled_qcip_root
from spectest.heap_encoding import Unsupported

HEADER = """
From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope Z_scope.
Local Open Scope sac.
"""

CHAIN = (
    HEADER
    + """
Fixpoint chain (x: addr) (xs: list Z): Assertion :=
  match xs with
    | nil => “ x = NULL ” && emp
    | v :: tail => “ x <> NULL ” &&
        EX y: addr,
          &(x # "node" ->ₛ "value") # Int |-> v **
          &(x # "node" ->ₛ "link") # Ptr |-> y **
          chain y tail
  end.
Lemma auxiliary : True. Proof. exact I. Qed.
"""
)


def layout():
    return {
        "schema": "sac-target-layout/v1",
        "architecture_bits": 32,
        "pointer_size": 4,
        "aggregates": [
            {
                "id": 1,
                "kind": "struct",
                "name": "node",
                "defined": True,
                "size": 8,
                "alignment": 4,
                "fields": [
                    {
                        "id": 2,
                        "name": "value",
                        "offset": 0,
                        "size": 4,
                        "alignment": 4,
                        "type": {"kind": "basic", "name": "int"},
                        "computational": True,
                    },
                    {
                        "id": 3,
                        "name": "link",
                        "offset": 4,
                        "size": 4,
                        "alignment": 4,
                        "type": {
                            "kind": "pointer",
                            "target": {"kind": "struct", "id": 1},
                        },
                        "computational": True,
                    },
                ],
            }
        ],
        "aliases": [],
    }


def item(spatial):
    return {"text": "PROP[]\nLOCAL[]\nSEP[" + spatial + "]\n"}


class ContractLibraryTests(unittest.TestCase):
    def setUp(self):
        td = TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.config = SimpleNamespace(
            qcip_root=bundled_qcip_root(), include_dirs=[self.root]
        )
        self.unit = self.root / "Shapes.v"
        self.unit.write_text(CHAIN)
        self.report = {}

    def terms(self, wrapper=""):
        if wrapper:
            (self.root / "Client.v").write_text(wrapper)
        return Terms(
            layout(),
            ["Client" if wrapper else "Shapes"],
            self.root / "query.c",
            self.config,
            self.report,
        )

    def test_exported_recursive_predicate_uses_selected_layout(self):
        terms = self.terms("Require Export Shapes.")
        text = terms.lower(item("chain(p, xs)"), {"p": 4096}, {"xs": ["7", "11"]})
        self.assertEqual(text.count("store("), 4)
        self.assertIn("+ 4", text)
        self.assertIn("4096", text)
        self.assertLess(text.index("7"), text.index("11"))
        info = self.report["address_interpretation"]
        self.assertFalse(info["legacy_equivalence_checked"])
        self.assertEqual(len(info["generated_layout_sha256"]), 64)
        self.assertEqual(
            self.report["definition_context"]["Shapes"]["opaque_proofs"], ["auxiliary"]
        )

    def test_private_import_only_visible_inside_definition(self):
        terms = self.terms(
            "Require Import Shapes."
            + HEADER
            + """
            Definition shell (p: Z) (xs: list Z) : Assertion := chain p xs."""
        )
        text = terms.lower(item("shell(p, xs)"), {}, {"xs": ["7"]})
        self.assertEqual(text.count("store("), 2)
        with self.assertRaisesRegex(Unsupported, "unbound_definition_at_declaration"):
            terms.lower(item("chain(p, xs)"), {}, {"xs": ["7"]})

    def test_local_sequences_are_distinct_and_retries_stable(self):
        terms = self.terms(
            "Require Import Shapes."
            + HEADER
            + """
            Definition shell (p: Z) : Assertion := EX xs: list Z, chain p xs."""
        )
        query = item("shell(p); shell(q)")
        for n in (1, 2):
            with self.assertRaises(NeedsLength) as demand:
                terms.lower(query, {}, {})
            key = demand.exception.key
            self.assertNotIn(key, terms.lengths)
            terms.lengths[key] = n
        text = terms.lower(query, {}, {})
        self.assertEqual(text.count("store("), 6)
        self.assertEqual(text, terms.lower(query, {}, {}))

    def test_exact_equality_precedes_bounded_search(self):
        terms = self.terms(
            "Require Import Shapes."
            + HEADER
            + """
            Definition shell (p: Z) (xs: list Z) : Assertion :=
              EX ys: list Z, “ ys = rev xs ” && chain p ys."""
        )
        text = terms.lower(item("shell(p, xs)"), {}, {"xs": ["7", "11"]})
        self.assertEqual(text.count("store("), 4)
        stores = text.split("SEP[")[1]
        self.assertLess(stores.index("11"), stores.index("7"))

    def test_proof_effects_and_uses_are_not_erased(self):
        for source in (
            CHAIN.replace("exact I.", "Local Open Scope list. exact I."),
            CHAIN.replace("Qed.", "Defined."),
            CHAIN + "Definition use := auxiliary.",
        ):
            with self.subTest(source=source), self.assertRaises(Unsupported):
                self.unit.write_text(source)
                self.terms().lower(item("chain(p, xs)"), {}, {"xs": []})

    def test_rejects_cyclic_imports(self):
        self.unit.write_text("Require Import Client.")
        terms = self.terms("Require Export Shapes.")
        with self.assertRaisesRegex(Unsupported, "cyclic_definition_import"):
            terms.lower(item("chain(p, xs)"), {}, {"xs": []})

    def test_local_list_equality_or_length_determines_predicate_shape(self):
        terms = self.terms()
        for fact in ("ys == xs", "Zlength{Z}(ys) == 2", "2 == Zlength{Z}(ys)"):
            query = {
                "text": f"EX ys \nPROP[{fact}]\nLOCAL[]\nSEP[chain(p, ys)]\n",
                "exists": [{"symbol": "ys", "type": "list(Z )"}],
            }
            with self.subTest(fact=fact):
                result = terms.lower(query, {}, {"xs": ["7", "11"]})
                self.assertEqual(result.count("store("), 4)
                self.assertIn("==", result)
                self.assertNotIn("ys", result)
        query["text"] = "EX ys \nPROP[]\nLOCAL[]\nSEP[chain(p, ys)]\n"
        with self.assertRaises(NeedsLength) as demand:
            terms.lower(query, {}, {})
        terms.lengths[demand.exception.key] = 1
        self.assertEqual(terms.lower(query, {}, {}).count("store("), 2)

    def test_concatenation_solves_one_unknown_even_under_reverse(self):
        terms = self.terms(
            "Require Import Shapes."
            + HEADER
            + """
            Definition shell (p: Z) (xs: list Z) : Assertion :=
              EX front back: list Z, “ xs = front ++ rev back ” && chain p back."""
        )
        query = item("shell(p, xs)")
        with self.assertRaises(NeedsLength) as demand:
            terms.lower(query, {}, {"xs": ["7", "11", "13"]})
        terms.lengths[demand.exception.key] = 1
        # The other length is implied; it cannot consume another guess.
        text = terms.lower(query, {}, {"xs": ["7", "11", "13"]})
        self.assertEqual(
            text.count("store("), 2 if demand.exception.key.endswith(":back") else 4
        )
        self.assertIn("13", text)

    def test_missing_fields_and_shadowing_are_not_reinterpreted(self):
        terms = self.terms()
        terms.layout["aggregates"][0]["name"] = "other"
        with self.assertRaisesRegex(Unsupported, "definition_layout"):
            terms.lower(item("chain(p, xs)"), {}, {"xs": ["7"]})
        (self.root / "VCPrelude.v").write_text("Definition rev := 3.")
        with self.assertRaisesRegex(Unsupported, "shadowed_prelude"):
            self.terms().lower(item("chain(p, xs)"), {}, {"xs": ["7"]})

    def test_address_alias_from_an_import_cannot_be_captured(self):
        (self.root / "Override.v").write_text("Definition NULL : Z := 42.")
        self.unit.write_text("Require Import Override.\n" + CHAIN)
        with self.assertRaisesRegex(Unsupported, "shadowed_address_alias"):
            self.terms().lower(item("chain(p, xs)"), {}, {"xs": []})

    def test_reverse_is_resolved_at_its_definition_site(self):
        self.unit.write_text(CHAIN + "Definition rev (xs: list Z) : list Z := xs.")
        terms = self.terms(
            "Require Import Shapes."
            + HEADER
            + """
            Definition shell (p: Z) (xs: list Z) : Assertion := chain p (rev xs)."""
        )
        text = terms.lower(item("shell(p, xs)"), {}, {"xs": ["7", "11"]})
        self.assertLess(text.index("7"), text.index("11"))
        self.assertIn("rev", self.report["expanded"])
        with self.assertRaises(Unsupported):
            terms.lower(item("shell(p, rev{Z}(xs))"), {}, {"xs": ["7", "11"]})

    def test_reverse_of_local_sequence_after_length_specialization(self):
        query = {
            "text": "EX ys \nPROP[Zlength{Z}(ys) == 2]\nLOCAL[]\nSEP[chain(p, rev{Z}(ys))]\n",
            "exists": [{"symbol": "ys", "type": "list(Z )"}],
        }
        text = self.terms().lower(query, {}, {})
        stores = text.split("SEP[")[1]
        self.assertLess(
            stores.index("tespec_auto_local_2"), stores.index("tespec_auto_local_1")
        )
