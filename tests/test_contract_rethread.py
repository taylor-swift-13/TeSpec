"""Structural exit synthesis uses definitions and resource multiplicities."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from spectest.contract_branch import checked_branch
from spectest.contract_rethread import transport
from spectest.contract_terms import Terms
from spectest.core import bundled_qcip_root
from tests.test_contract_library import CHAIN, layout

PTR = {"kind": "pointer", "target": {"kind": "struct", "id": 1}}


class RethreadTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = SimpleNamespace(
            qcip_root=bundled_qcip_root(), include_dirs=[self.root]
        )

    def attempt(
        self,
        before,
        after,
        *,
        library=CHAIN,
        result=PTR,
        condition="",
        facts="",
        locals=(),
        sequences=(),
    ):
        (self.root / "Layer.v").write_text(library)
        rules = Terms(layout(), ["Layer"], self.root / "test.c", self.config, {})

        def branch(text, facts="", names=()):
            bind = "EX " + " ".join(names) + " " if names else ""
            return {
                "text": f"{bind}\nPROP[{facts}]\nLOCAL[]\nSEP[{text}]\n",
                "exists": [
                    {"symbol": n, "type": "list(Z )" if n in sequences else "Z"}
                    for n in names
                ],
            }

        pre = branch(before, facts)
        post = branch(after, condition, (*locals, *sequences))
        contract = {
            "args": [{"symbol": x, "layout": PTR, "type": "Z"} for x in ("p", "q")],
            "with": [{"symbol": x, "type": "list(Z )"} for x in ("s", "t")]
            + [{"symbol": "v", "type": "Z"}],
            "result": "r",
            "return_type": "int32" if result != PTR else "ptr",
            "return_layout": result,
            "ensure": [post],
        }
        answer = transport(contract, rules, checked_branch(pre), checked_branch(post))
        self.assertEqual(answer, json.loads(json.dumps(answer)))
        return answer

    def test_composition_on_renamed_definition(self):
        renamed = CHAIN.replace("chain", "resource").replace("xs", "values")
        report = self.attempt(
            "resource(p,s); resource(q,t)",
            "resource(r, app{Z}(rev{Z}(t),s))",
            library=renamed,
        )
        self.assertEqual(report["available"], {"s": 1, "t": 1})
        self.assertEqual(report["plan"]["outputs"], [0])

    def test_empty_constructor_reuses_frame(self):
        lib = (
            CHAIN
            + "\nDefinition shape (a: addr): Assertion := EX marks: list Z, chain a marks.\n"
        )
        result = self.attempt("shape(p)", "shape(p); shape(r)", library=lib)
        self.assertEqual(result, {"empty": "shape", "return": 0})
        self.assertIsNone(
            self.attempt(
                "shape(p)",
                "shape(p); shape(r)",
                library=lib.replace("x = NULL", "x <> NULL"),
            )
        )

    def test_multiplicity_and_reserved_frame(self):
        for before, after in [
            ("chain(p,s)", "chain(r,app{Z}(s,s))"),
            ("chain(p,s)", "chain(r,cons{Z}(v,s))"),
            ("chain(p,s)", "chain(r,t)"),
            ("chain(p,s)", "chain(p,s); chain(r,s)"),
            (
                "store(p,q,PTR); chain(p,s)",
                "store(p,r,PTR); has_permission(p,PTR); chain(r,s)",
            ),
        ]:
            with self.subTest(after=after):
                self.assertIsNone(self.attempt(before, after))

    def test_unsupported_step_changes_never_succeed(self):
        for old, new in [
            ("x <> NULL", "v <> NULL"),
            ("x = NULL", "x <> NULL"),
            ("chain y tail", "chain x tail"),
            ("|-> v", "|-> (v + 1)"),
            ("# Ptr |-> y", "# Int |-> y"),
            ("chain y tail", "chain y tail ** chain y tail"),
        ]:
            with self.subTest(new=new):
                self.assertIsNone(
                    self.attempt(
                        "chain(p,s)",
                        "chain(r,rev{Z}(s))",
                        library=CHAIN.replace(old, new),
                    )
                )

    def test_return_bound_and_independent_pointer_store(self):
        def attempt(name):
            return self.attempt(
                "store(p,q,PTR); chain(q,cons{Z}(v,s))",
                "store(p,z,PTR); chain(z,s)",
                locals=("z",),
                condition="r == v",
                result={"kind": "basic", "name": name},
            )

        self.assertEqual(attempt("int")["return"], "v")
        for narrow in ("char", "unsigned_int"):
            self.assertIsNone(attempt(narrow))

    def test_context_requires_anchor_even_at_zero_length(self):
        lib = (
            CHAIN
            + """
Definition box (addr0: addr) (xs: list Z): Assertion :=
  EX a: addr, addr0 # Ptr |-> a ** chain a xs.
"""
        )

        def attempt(before, definition=lib):
            return self.attempt(
                before,
                "box(q,nil{Z})",
                library=definition,
                condition="r == v",
                result={"kind": "basic", "name": "int"},
            )

        self.assertTrue(attempt("box(q,cons{Z}(v,s))"))
        self.assertIsNone(attempt("box(p,cons{Z}(v,s))"))
        self.assertIsNone(
            attempt("box(q,cons{Z}(v,s))", lib.replace("addr0 # Ptr", "a # Ptr"))
        )

    def test_inductive_demand_requires_complete_independent_packet(self):
        lib = (
            CHAIN
            + """
Fixpoint weave (extra: Z) (ys: list Z): list Z :=
  match ys with
  | nil => [extra]
  | u :: us => if extra >? u then u :: weave extra us else extra :: ys
  end.
"""
        )
        before = "store(&(q->value), v, signed int); chain(p,s); has_permission(&(q->link), PTR)"

        def attempt(pre=before, body=lib, facts="q != 0"):
            return self.attempt(
                pre,
                "chain(r,dest)",
                library=body,
                condition="dest == weave(v, s)",
                facts=facts,
                sequences=("dest",),
            )

        self.assertEqual(attempt()["supplement"], {"q": "v"})
        self.assertIsNone(attempt(facts=""))
        for old, new in [
            ("extra :: ys", "extra :: extra :: ys"),
            ("weave extra us", "weave extra ys"),
            ("weave extra us", "weave u us"),
            ("[extra]", "[extra; extra]"),
            ("extra >? u", "unknown extra"),
        ]:
            with self.subTest(new=new):
                self.assertIsNone(attempt(body=lib.replace(old, new)))
        for old, new in [
            ("q->link", "p->link"),
            ("q->link", "q->value"),
            ("PTR", "signed int"),
            ("v, signed int", "p, signed int"),
        ]:
            with self.subTest(new=new):
                self.assertIsNone(attempt(pre=before.replace(old, new)))

    def test_partition_guard_cannot_compare_suspended_sequences(self):
        library = (
            CHAIN
            + """
Definition box (addr0: addr) (xs: list Z): Assertion :=
  EX (a b: addr) (left right: list Z),
    “ xs = left ++ right ” && “ addr0 <> 0 ” &&
    addr0 # Ptr |-> a ** chain a left ** chain b right.
"""
        )

        def empty(guard):
            return self.attempt(
                "box(q,cons{Z}(v,s))",
                "box(q,nil{Z})",
                library=library.replace("addr0 <> 0", guard),
                condition="r == v",
                result={"kind": "basic", "name": "int"},
            )

        self.assertTrue(empty("addr0 <> 0"))
        for guard in ("left <> right", "xs <> left", "left ++ right <> right"):
            with self.subTest(guard=guard):
                self.assertIsNone(empty(guard))
