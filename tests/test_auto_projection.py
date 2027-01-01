"""Fail closed at the environment, quotation and concrete-heap boundaries."""

import hashlib
import tempfile
import unittest
from pathlib import Path

from spectest import qcp_import
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_projection import _arguments, _decode, _instance
from spectest.concrete_memory import Memory
from spectest.errors import JobError
from spectest.heap_encoding import Unsupported
from spectest.layout_job import _definition_closure


class ClosureTests(unittest.TestCase):
    def test_only_reachable_definitions_and_imports(self):
        modules = {
            "One": """Definition leaf := 4.
                      Definition ignored := 0.
                      Lemma fact : True. Proof. exact I. Qed.""",
            "Two": """Require Import One.
                      (* irrelevant. (* ignored. *) *)
                      Definition visible := leaf + leaf.
                      Definition unrelated := ignored.""",
        }
        sliced = _definition_closure(modules, "visible(x)", selected="visible(x)")
        self.assertIn("Definition leaf", sliced["One"])
        self.assertIn("Require Import One", sliced["Two"])
        self.assertIn("Definition visible", sliced["Two"])
        self.assertNotIn("Lemma", sliced["One"])
        self.assertNotIn("Definition ignored", sliced["One"])
        self.assertNotIn("unrelated", sliced["Two"])
        with self.assertRaises(JobError):
            _definition_closure(modules, "visible(x)", selected="another(x)")

    def test_no_ambiguous_or_unrecognized_declaration(self):
        for tail in (
            "Definition r := 5.",
            "Axiom bad : False.",
            "Lemma hole : True. Admitted.",
            "Lemma hole : True. Proof. exact I.",
            'Notation "r" := 0.',
            "Section LocalBindings.",
            "(* incomplete",
        ):
            with self.subTest(tail=tail), self.assertRaises(JobError):
                _definition_closure({"M": "Definition r := 3. " + tail}, "r")

    def test_index_only_suggests_lemmas_from_direct_frozen_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            proof = Path(tmp) / "Library.v"
            proof.write_text(r"""Definition step (i : Z) := i > 0.
                                Definition needle (i : Z) := step i /\ i = 9.
                                Lemma relevant : needle 9. Proof. cbv. lia. Qed.
                                Lemma next' : forall i, step i -> step (i + 1). Proof. lia. Qed.
                                Lemma unrelated : True. Proof. exact I. Qed.""")
            dep = {
                "source": str(proof),
                "sha256": hashlib.sha256(proof.read_bytes()).hexdigest(),
            }
            manifest = {
                "coq_dependencies": [
                    dict(dep, module="Library"),
                    dict(dep, module="Hidden"),
                ],
                "runtime_dependencies": [],
            }
            raw = (
                b"From SimpleC.Verification Require Import VCPrelude.\n"
                b"Import naive_C_Rules.\nRequire Import Library.\n"
            )
            code = imported_tactics(manifest, raw, {"goal": "needle(9)"})
            self.assertIn("eapply Library.relevant", code)
            self.assertIn("eapply Library.next'", code)
            self.assertNotIn("Hidden.", code)
            self.assertNotIn("unrelated", code)
            # Passing the model as a value must retain its definition closure.
            # An ordinary variable named like a lemma binder adds no facts.
            for term in ("lift(needle, 9)", "wrap{Z}(1, lift(x, needle))"):
                code = imported_tactics(manifest, raw, {"goal": term})
                self.assertIn("eapply Library.relevant", code)
                self.assertIn("eapply Library.next'", code)
                self.assertNotIn("Hidden.", code)
            code = imported_tactics(manifest, raw, {"goal": "lift(i, x)"})
            self.assertNotIn("eapply Library.next'", code)
            proof.write_text("Lemma replacement : True.")
            with self.assertRaises(ValueError):
                imported_tactics(manifest, raw, {"goal": "needle(9)"})


class ProjectionTests(unittest.TestCase):
    def test_scoped_witnesses_and_distinct_occurrences(self):
        tokens = [
            "ex tespecE",
            "andp",
            "prop",
            "neq",
            "var tespecA0",
            "lit 0",
            "ptr",
            "add",
            "var tespecA0",
            "lit 4",
            "var tespecE",
        ]
        serial = iter(range(2))
        a, b = [_decode(tokens, {"tespecA0": "head"}, serial) for _ in range(2)]
        self.assertNotEqual(a.exists, b.exists)
        self.assertEqual(a.pure, ["head != 0"])
        self.assertEqual(a.cells, [f"store((head + 4), {a.exists[0]}, PTR)"])

    def test_reject_bad_sort_scope_frame_and_truncated_output(self):
        for tokens in (
            ["prop", "lit 1"],
            ["ptr", "var ghost", "lit 0"],
            ["int", "lit 0"],
            ["emp", "emp"],
            ["andp", "emp", "emp"],
            ["sep", "ex tespecE", "emp", "int", "var tespecE", "lit 9"],
            ["sep", "prop", "eq", "lit 0", "lit 0", "emp"],
        ):
            with self.subTest(tokens=tokens), self.assertRaises(Unsupported):
                _decode(tokens, {}, iter(range(3)))

    def test_constructor_application_and_retained_guards(self):
        exp, names = _arguments("shape(p, Fork(Leaf, 7, Leaf))", {"Fork", "Leaf"})
        self.assertEqual(names, {"tespecA0": "p"})
        self.assertIn("(Fork Leaf 7 Leaf)", exp)
        with self.assertRaises(Unsupported):
            _arguments("shape(p, unknown(1))", set())
        (part,) = qcp_import.assertion_parts(
            "EX x v \nPROP[Fork(Leaf, 7, Leaf) == Fork(x, v, x); v < 0]\n"
            "LOCAL[]\nSEP[shape(p, x)]\n"
        )
        pure, cells, rest, env = _instance(part, {"Fork", "Leaf"})
        self.assertEqual(env, {"x": "Leaf", "v": "7"})
        self.assertEqual((pure, cells, rest), (["7 < 0"], ["shape(p, Leaf)"], set()))

    def test_inconsistent_assignment_cannot_erase_constraint(self):
        (part,) = qcp_import.assertion_parts(
            "EX x \nPROP[Pair(One, Two) == Pair(x, x)]\nLOCAL[]\nSEP[shape(p, x)]\n"
        )
        facts, _, _, env = _instance(part, {"Pair", "One", "Two"})
        self.assertEqual(facts, ["Pair(One, Two) == Pair(x, x)"])
        self.assertFalse(env)


class FixedMemoryTests(unittest.TestCase):
    def test_exact_cells_including_uninitialized_bytes(self):
        cells = [
            {"address": 4096, "type": "void*", "value": 4100},
            {"address": 4100, "type": "int", "value": None},
        ]
        mem = Memory.from_binding(32, cells)
        self.assertEqual(mem.snapshot(), cells)
        self.assertFalse(mem.matches(cells[:1]))
        self.assertTrue(
            mem.matches([dict(cells[1], type="signed int"), dict(cells[0], type="PTR")])
        )

    def test_reject_invalid_heap_before_replay(self):
        x = {"address": 4096, "type": "int", "value": 1}
        for cells in (
            [x, x],
            [x, dict(x, address=4098, type="short")],
            [dict(x, value=True)],
            [dict(x, address=0)],
            [dict(x, type="float", value=2**24 + 1)],
            [dict(x, type="int*")],
            [dict(x, value=2**31)],
            [dict(x, unverified=True)],
        ):
            with self.subTest(cells=cells), self.assertRaises(JobError):
                Memory.from_binding(32, cells)


if __name__ == "__main__":
    unittest.main()
