"""Scope, proof visibility and parent coverage for a frozen VC."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from spectest.auto_definitions import Reduction, definitions_for, parse_library, unparen
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_route import _same_counterexample
from spectest.certificates import strip_comments
from spectest.errors import JobError
from spectest.heap_encoding import Unsupported


class ContextTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.deps = []

    def stage(self, name, source):
        path = self.base / (name + ".v")
        path.write_text(source)
        self.deps.append(
            {
                "module": name,
                "staged": str(path),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
        return path

    def goal(self, module):
        raw = (
            "From SimpleC.Verification Require Import VCPrelude.\n"
            "Import naive_C_Rules.\n"
            f"Require Import {module}.\nDefinition root := True.\n"
        ).encode()
        target = self.base / "original.v"
        target.write_bytes(raw)
        manifest = self.base / "manifest.json"
        vc = {
            "manifest": str(manifest),
            "coq_dependencies": self.deps,
            "runtime_dependencies": [],
            "files": {"goal": str(target)},
            "immutable_sha256": {"goal": hashlib.sha256(raw).hexdigest()},
            "target_layout": {},
        }
        manifest.write_text(json.dumps(vc))
        return {"vc": vc}, raw

    def test_reexports_propagate_definitions_and_qualified_hints_only(self):
        source = """Require Import Coq.ZArith.ZArith Lia.
Open Scope Z_scope.
Definition inner (v : Z) : Z := v.
Lemma preserve : forall x, inner x = x. Proof. intros. reflexivity. Qed.
"""
        public = self.stage("Pkg.Inner", source)
        self.stage(
            "Pkg.Hidden",
            source.replace("inner", "other").replace("preserve", "private"),
        )
        self.stage(
            "Bridge",
            """From Pkg Require Export Inner.
From Pkg Require Import Hidden.
Definition middle (n : Z) : Z := inner n.
""",
        )
        self.stage(
            "Client",
            """Require Export Bridge.
Definition outer (n : Z) : Z := middle n.
""",
        )
        case, raw = self.goal("Client")
        defs, layout, visible = definitions_for(case)
        self.assertEqual(visible, {"inner", "preserve", "middle", "outer"})
        red = Reduction(defs, layout, visible)
        self.assertEqual(unparen(red.apply("outer", ["12"], False, 0)), "12")
        with self.assertRaisesRegex(Unsupported, "unbound_definition"):
            red.apply("other", ["12"], False, 0)
        query = {"goal": "outer(12) other(12)"}
        program = imported_tactics(case["vc"], raw, query)
        self.assertIn("Pkg.Inner.preserve", program)
        self.assertNotIn("Pkg.Hidden.private", program)
        public.write_text(source.replace(":= v.", ":= 0."))
        for check in (
            lambda: definitions_for(case),
            lambda: imported_tactics(case["vc"], raw, query),
        ):
            with self.assertRaisesRegex(Unsupported, "hash_mismatch"):
                check()

    def test_shadowing_and_unknown_exports(self):
        for text, modules in (
            ("Require Import Lia.", {"Lia": ()}),
            ("Require Export Missing.", {}),
            ("Require Export Coq.ZArith.ZArith.", {}),
            ("Require Export GeneratedLayout.", {"GeneratedLayout": ()}),
        ):
            with self.assertRaises(Unsupported):
                parse_library(text, modules)

    def test_opaque_proof_sentences_cannot_change_scope(self):
        head = "Lemma closed : True. Proof. "
        tail = " Qed. Definition scalar (x : Z) := x."
        parsed = parse_library(head + "1: { exact I. } idtac." + tail, {})
        self.assertEqual(parsed["closed"].result, "opaque")
        for stmt in (
            "1: { Import Hidden.",
            "- Local Open Scope nat_scope.",
            "admit.",
            "exact I. Notation abc := 0.",
            "all: Require Import Hidden.",
        ):
            with self.subTest(stmt=stmt), self.assertRaises(Unsupported):
                parse_library(head + stmt + tail, {})

    def test_focused_proof_endings_preserve_the_next_declaration(self):
        # Braces are focus tokens without a full stop. Several proofs and
        # the next definition can occur on a single line.
        source = (
            "Lemma closed : True. Proof. { exact I. } Qed. "
            "Fact nested : True. Proof. { { exact I. } (* . *) } Defined. "
            "Definition scalar (x : Z) := x."
        )
        parsed = parse_library(source, {})
        self.assertEqual(set(parsed), {"closed", "nested", "scalar"})
        self.assertEqual(parsed["closed"].result, "opaque")
        self.assertEqual(parsed["nested"].result, "opaque")
        for ending in (
            "Admitted.", "Abort.", "1: Qed.", "exact I; Qed.",
            "Import Hidden. Qed.", "Qed. Import Hidden.", 'idtac "Qed.".',
        ):
            with self.subTest(ending=ending), self.assertRaises(Unsupported):
                parse_library("Lemma closed : True. Proof. { exact I. } " + ending, {})

    def test_inductive_export_stays_opaque_and_reserved(self):
        text = """Inductive reach : Z -> Prop :=
              | start : reach 0
              | next : forall x, reach x -> reach (x + 1)."""
        parsed = parse_library(text, {})
        for name in ("reach", "reach_ind", "start", "next"):
            self.assertEqual(parsed[name].result, "opaque")
        for bad in (
            text.replace("start", "store"),
            text.replace("next", "start"),
            text.replace("next :", "next :>"),
            text.replace("start", "emp"),
        ):
            with self.assertRaises(Unsupported):
                parse_library(bad, {})
        with self.assertRaises(Unsupported):
            parse_library(text + " Definition next := 22.", {})

    def test_duplicate_opaque_symbols_do_not_merge_reduction_rules(self):
        self.stage("A", "Definition predicate (x : Z) : Prop := True.")
        self.stage("B", "Definition predicate (x : Z) : Prop := False.")
        case, _ = self.goal("A B")
        red = Reduction(*definitions_for(case))
        with self.assertRaisesRegex(Unsupported, "opaque_definition"):
            red.apply("predicate", ["0"], False, 0)
        self.stage("C", "Definition predicate (x : Z) : Z := x.")
        case, _ = self.goal("A B C")
        with self.assertRaisesRegex(Unsupported, "ambiguous_definition_name"):
            definitions_for(case)

    def test_opaque_scope_is_not_interpreted_as_integer_arithmetic(self):
        parsed = parse_library("Open Scope nat_scope. Definition sub := 0 - 3.", {})
        self.assertEqual(parsed["sub"].result, "opaque")

    def test_false_branch_does_not_refute_spatial_disjunction(self):
        goal = "Definition test := emp |-- ( “ False ” && emp) || emp.\n"
        self.assertFalse(_same_counterexample(goal, "proof_of_test", False, 1000))

    def test_quotes_comments_and_newlines(self):
        text = 'A(* n(*x*)\ny*)B "(* ""kept"" *)"'
        self.assertEqual(strip_comments(text), 'A    \n B "(* ""kept"" *)"')
        for partial in ('"abc(* comment', '(**) "open', "(* unclosed (* nested *)"):
            with self.assertRaises(JobError):
                strip_comments(partial)
