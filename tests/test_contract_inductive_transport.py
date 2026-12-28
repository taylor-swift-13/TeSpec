"""Structural certificates must cover every constructor and every write."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from spectest.contract_inductive_transport import derive
from spectest.contract_terms import Terms
from spectest.core import bundled_qcip_root
from tests.test_contract_capacity import STREAM
from tests.test_contract_constructors import item, spec
from tests.test_contract_library import layout

PREFIX = STREAM.split("Fixpoint extend")[0]
EDIT = (
    PREFIX
    + """
Fixpoint alter (d: digits) : digits :=
  match d with
  | blank => blank
  | digit u rest => digit u (alter rest)
  end.
"""
)


def group(root, seq, facts=""):
    b = item(f"store(p,{root},PTR); load({root},{seq})", facts)
    b["text"] = f"EX {root}\n" + b["text"]
    b["exists"] = [{"symbol": root, "type": "Z"}]
    return b


class TransportTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.config = SimpleNamespace(
            qcip_root=bundled_qcip_root(), include_dirs=[self.root]
        )
        self.layout = layout() | {"byte_order": "big", "memory_rules": "naive_C_Rules"}
        self.c = spec("digits", group("r", "s"), group("u", "alter(s)"))

    def check(self, src=EDIT, c=None):
        (self.root / "Values.v").write_text(src)
        r = Terms(self.layout, ["Values"], self.root / "spec.c", self.config, {})
        a = derive(c or self.c, r)
        self.assertEqual(a, json.loads(json.dumps(a)))
        return a

    def test_closed_transformation(self):
        result = self.check()
        self.assertTrue(result["uniform"])
        self.assertEqual(result["folds"]["alter"]["cases"], 2)
        self.assertEqual(result["width"], 8)
        self.assertTrue(self.check(EDIT.replace("digit u (alter rest)", "rest")))

    def test_no_witness_from_a_finite_prefix(self):
        for src, target in [
            ("blank => blank", "blank => digit 1 blank"),
            ("digit u (alter rest)", "digit u (digit u rest)"),
            ("digit u (alter rest)", "digit 2147483648 rest"),
            ("alter rest", "alter d"),
            ("alter rest", "missing rest"),
            ("x <> NULL", "x = NULL"),
            ("|-> v", "|-> 0"),
            ("load y tail", "load x tail"),
            ("| blank => blank", ""),
        ]:
            with self.subTest(target=target):
                self.assertIsNone(self.check(EDIT.replace(src, target)))

    def test_extra_postcondition_cannot_be_dropped(self):
        for b in [
            group("q", "alter(s)", "0 == 1"),
            group("q", "alter(s)", "q != 0"),
            group("q", "alter(q)"),
            group("s", "alter(s)"),
        ]:
            self.assertIsNone(self.check(c=dict(self.c, ensure=[b])))

    def test_no_double_spending_through_helpers(self):
        helper = EDIT.replace("alter", "inner")
        for rhs, good in [
            ("inner tail", True),
            ("digit u (digit u (inner tail))", False),
        ]:
            src = (
                helper
                + f"""
Fixpoint alter (d: digits) : digits :=
  match d with | blank => blank | digit u tail => {rhs} end.
"""
            )
            self.assertEqual(bool(self.check(src)), good)


FRAMES = (
    PREFIX
    + """
Inductive crumb : Type := keep : Z -> crumb.
Definition stack : Type := list crumb.
Fixpoint context (hole base: addr) (frames: stack): Assertion :=
  match frames with
  | nil => “ hole = base ” && emp
  | keep w :: rest => EX owner: addr,
      “ owner <> NULL ” &&
      &(owner # "node" ->ₛ "value") # Int |-> w **
      &(owner # "node" ->ₛ "link") # Ptr |-> hole **
      context owner base rest
  end.
Fixpoint paste (d: digits) : digits -> digits :=
  match d with
  | blank => fun a => a
  | digit u r => fun a => digit u (paste r a)
  end.
Fixpoint plug (frames: stack) (d: digits) :=
  match frames with
  | nil => d
  | keep v :: rest => plug rest (digit v d)
  end.
"""
)


def existential(slots, atoms, facts):
    b = item(atoms, facts)
    b["text"] = "EX " + " ".join(slots) + "\n" + b["text"]
    b["exists"] = [{"type": t, "symbol": n} for n, t in slots.items()]
    return b


def pointer_contract(pre, post):
    c = spec("digits", pre, post)
    c.update(
        result="r",
        return_type="ptr",
        return_layout={"kind": "pointer"},
        return_binder={"symbol": "r", "type": "Z"},
    )
    return c


class FocusTests(unittest.TestCase):
    setUp = TransportTests.setUp
    check = TransportTests.check

    def test_universal_replacement(self):
        atom = "store(&(r->value),n,signed int); store(&(r->link),z,PTR); context(r,p,frames)"
        guard = "r != 0; z == 0; forall (x : digits), paste(s, x) == plug(frames, digit(n, x))"

        def trial(src=FRAMES, spatial=atom, facts=guard, pre="p != 0"):
            c = pointer_contract(
                item("load(p,s)", pre),
                existential({"n": "Z", "z": "Z", "frames": "stack"}, spatial, facts),
            )
            return self.check(src, c)

        proof = trial()
        self.assertEqual(proof["focus"]["axis"], 1)
        self.assertFalse(proof["focus"]["incoming_slot"])
        self.assertIsNone(trial(facts=guard + "; n == 0"))
        self.assertIsNone(trial(facts=guard.replace("digit(n, x)", "digit(n, s)")))
        self.assertIsNone(trial(facts=guard.replace("forall (x : digits)", "forall x")))
        self.assertIsNone(trial(spatial=atom.replace("context(r,p", "context(p,r")))
        self.assertIsNone(trial(pre=""))
        for old, new in [
            ("paste r a", "paste r d"),
            ("digit v d", "digit 1 d"),
            ("|-> hole", "|-> base"),
            ("context owner", "context hole"),
            ("hole = base", "hole <> base"),
            ("owner <> NULL", "owner = NULL"),
        ]:
            self.assertIsNone(trial(FRAMES.replace(old, new)))

    def test_incoming_link_moves_to_focus(self):
        src = (
            FRAMES.split("Fixpoint paste")[0]
            .replace("EX owner:", "EX owner above:")
            .replace(
                "“ owner <> NULL ” &&",
                '“ owner <> NULL ” && “ &(owner # "node" ->ₛ "link") = hole ” &&',
            )
            .replace(
                '&(owner # "node" ->ₛ "link") # Ptr |-> hole **',
                "above # Ptr |-> owner **",
            )
            .replace("context owner base rest", "context above base rest")
        )
        src += """
Module Parts.
Record answer : Type := { path : stack; last : Z; }.
End Parts.
Notation "x '.(path)'" := (Parts.path x) (at level 1).
Notation "x '.(last)'" := (Parts.last x) (at level 1).
Fixpoint cut (seed: Z) (d: digits) : Parts.answer :=
  match d with
  | blank => {| Parts.path := nil; Parts.last := seed; |}
  | digit w rest => let acc := cut w rest in
                    {| Parts.path := (acc.(path) ++ (keep seed :: nil)); Parts.last := acc.(last); |}
  end.
"""
        pre = existential(
            {"a": "Z", "b": "Z"},
            "store(p,a,PTR); store(&(a->link),b,PTR); store(&(a->value),u,signed int); load(b,s)",
            "a != 0",
        )
        post = existential(
            {"e": "Z", "z": "Z", "n": "Z", "history": "stack"},
            "store(r,e,PTR); store(&(e->link),z,PTR); store(&(e->value),n,signed int); context(r,p,history)",
            "e != 0; z == 0; last(cut(u, s)) == n; path(cut(u, s)) == history",
        )
        c = pointer_contract(pre, post)
        c["with"].append({"symbol": "u", "type": "Z"})
        self.assertTrue(self.check(src, c)["focus"]["incoming_slot"])
        for k, v in [
            ("keep seed", "keep w"),
            ("acc.(last)", "w"),
            ("= hole", "= base"),
            ("|-> owner", "|-> hole"),
            ("Parts.path x", "Parts.last x"),
        ]:
            self.assertIsNone(self.check(src.replace(k, v), c))
