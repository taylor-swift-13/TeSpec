"""Product reduction uses declaration content and leaves unknown residuals."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from spectest.contract_products import (
    Product,
    Products,
    _load,
    _specialize,
    build_instances,
)
from spectest.core import BindCase, bundled_qcip_root
from spectest.heap_encoding import Unsupported

RELATION = r"""
Require Import Coq.ZArith.ZArith.
Require Import Coq.Lists.List.
Require Import AUXLib.ListLib.
Require Import Coq.Sorting.Permutation.
Local Open Scope Z_scope.
Definition slot : Type := (Z * Z)%type.
Definition put (k v : Z) : slot := (k, v).
Definition key (s : slot) : Z := fst s.
Definition val (s : slot) : Z := snd s.
Definition valid (rows : list slot) : Prop :=
  Forall (fun z => key z <= val z /\ val z < 99) rows.
Definition reorder : list slot -> list slot -> Prop := @Permutation slot.
Fixpoint wire (tape : list Z) (rows : list slot) : Prop :=
  match rows with
  | nil => tape = nil
  | r :: tail => exists suffix,
      tape = val r :: key r :: suffix /\ wire suffix tail
  end.
Definition outside (a b : list slot) : Prop :=
  forall i, 0 <= i < Zlength a -> i < 1 \/ 1 < i ->
            Znth i a (put 0 0) = Znth i b (put 0 0).
"""

ROWS = [
    "Record Entry : Type := Make { first : Z; second : Z }",
    'Definition span : Z := sizeof_front_end_type (FET_alias "Parcel")',
    'Definition write (b : addr) (r : Entry) : Assertion := (&((b) # "Parcel" ->ₛ "code") # Int |-> second r) ** (&((b) # "Parcel" ->ₛ "token") # Int |-> first r)',
    "Module Each <: ELEMENT_STORE",
    "Definition A := Entry",
    "Definition storeA (p : addr) (i : Z) (elem : Entry) : Assertion := write (p + i * span) elem",
    "Definition sizeA := span",
    "End Each",
    "Module Table := ArrayLib (Each)",
]


def layout():
    fields = [
        {
            "id": i + 2,
            "computational": True,
            "type": {"kind": "basic", "name": "int"},
            "size": 4,
            "offset": i * 4,
            "alignment": 4,
            "name": name,
        }
        for i, name in enumerate(["code", "token"])
    ]
    return {
        "architecture_bits": 32,
        "pointer_size": 4,
        "schema": "sac-target-layout/v1",
        "aliases": [],
        "aggregates": [
            {
                "name": "Parcel",
                "id": 1,
                "kind": "struct",
                "defined": True,
                "size": 8,
                "alignment": 4,
                "fields": fields,
            }
        ],
    }


def decl(name, ty):
    return {"name": name, "symbol": name, "type": ty}


def assertion(fact, spatial="", local=False):
    prefix = "EX dst\n" if local else ""
    return {
        "exists": [decl("dst", "list(slot)")] if local else [],
        "text": f"{prefix}PROP[{fact}]\nLOCAL[]\nSEP[{spatial}]\n",
    }


class ProductTests(unittest.TestCase):
    def test_definitional_equality_of_products(self):
        p = Products()
        p.declare(
            [
                "Local Open Scope Z_scope",
                "Definition first : Type := (Z * Z)%type",
                "Definition second : Type := (Z * Z)%type",
                "Definition a (x y : Z) : first := (x, y)",
                "Definition b (x y : Z) : second := (x, y)",
                "Definition neq (x y : Z) : Prop := a x y <> b x y",
                "Definition perm : list first -> list first -> Prop := @Permutation first",
            ]
        )
        self.assertFalse(p.apply("neq", [1, 2]))
        xs = [p.apply("a", [1, 2])]
        ys = [p.apply("b", [1, 2])]
        self.assertTrue(p.apply("perm", [xs, ys]))
        self.assertFalse(p.apply("perm", [xs, ys + ys]))
        self.assertNotEqual(
            p.identity(Product("A", (1,))), p.identity(Product("B", (1,)))
        )
        self.assertEqual(p.apply("rev", [[1, 2]]), [2, 1])

    def instance(
        self,
        library=RELATION,
        flat=None,
        post="reorder(src,dst); outside(src,dst); 0 <= ret; ret <= 1",
    ):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            (path / "TestLib.v").write_text(library)
            config = SimpleNamespace(include_dirs=[path], qcip_root=bundled_qcip_root())
            contract = {
                "args": [],
                "with": [decl("src", "list(slot)"), decl("stream", "list(Z)")],
                "type_parameters": [],
                "return_binder": decl("ret", "Z"),
                "result": "ret",
                "require": [assertion("valid(src); wire(stream,src)")],
                "ensure": [assertion(post, local=True)],
            }
            entries = [
                {"ctor": "put", "args": [-2, 6]},
                {"ctor": "put", "args": [1, 3]},
            ]
            case = BindCase(
                "demo",
                {},
                {"src": entries, "stream": flat if flat is not None else [6, -2, 3, 1]},
                {},
                None,
            )
            record = {}
            (instance,) = build_instances(
                contract, case, ["TestLib"], path / "test.c", config, layout(), record
            )
            return instance, record

    def test_two_exits_reuse_one_entry(self):
        (contract, case, decode), record = self.instance()
        self.assertFalse(record["constructor_cover"]["complete"])
        self.assertEqual({}, case.values)
        self.assertEqual(2, len(contract["ensure"]))
        self.assertIn("ret == 0", contract["ensure"][0]["text"])
        self.assertIn("ret == 1", contract["ensure"][1]["text"])
        witness = decode({"ensure_branch": 1})
        self.assertEqual(0, witness["ensure_branch"])
        self.assertEqual([-2, 6], witness["values"]["src"][0]["args"])

    def test_projection_order_is_significant(self):
        (contract, _, _), _ = self.instance(flat=[-2, 6, 1, 3])
        self.assertIn("0 == 1", contract["require"][0]["text"])

    def test_incomplete_exit_cannot_become_a_witness(self):
        (contract, _, _), record = self.instance(post="opaque(dst)")
        self.assertIn("0 == 1", contract["ensure"][0]["text"])
        self.assertTrue(record["constructor_cover"]["unresolved"])

    def test_prelude_shadowing_is_rejected(self):
        with self.assertRaisesRegex(Unsupported, "shadowed_product_symbol"):
            self.instance(RELATION + "Definition Znth := key.")

    def test_recheck_sources_and_prelude_when_reusing_syntax(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            path = folder / "TestLib.v"
            config = SimpleNamespace(include_dirs=(), qcip_root=bundled_qcip_root())

            def load(record):
                return _load(
                    {}, ["TestLib"], folder / "demo.c", config, layout(), record
                )

            path.write_text(RELATION)
            receipt = {}
            self.assertEqual(load(receipt).functions["key"][2], "fst s")
            # Neither the path, size nor mtime identifies a declaration.
            stat = path.stat()
            path.write_text(RELATION.replace("fst s", "snd s"))
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            with self.assertRaisesRegex(Unsupported, "changed_product_provider"):
                load(receipt)
            self.assertEqual(load({}).functions["key"][2], "snd s")
            shadow = folder / "dependencies/coq/AUXLib/ListLib.v"
            shadow.parent.mkdir(parents=True)
            shadow.write_text("Definition local := False.")
            with self.assertRaisesRegex(Unsupported, "shadowed_constructor_prelude"):
                load({})
            shadow.unlink()
            self.assertEqual(load({}).functions["key"][2], "snd s")

    def test_recurrence_cannot_depend_on_unbound_suffix(self):
        bad = RELATION.replace("val r ::", "Zlength suffix ::")
        with self.assertRaisesRegex(Unsupported, "dependent_product_fold"):
            self.instance(bad)

    def test_affine_store_uses_real_field_offsets(self):
        lib = Products()
        lib.declare(ROWS)
        lib.arrays["Table.seg"] = lib.store(ROWS, "Each", layout())
        result = _specialize(
            lib,
            assertion("", "Table.seg(p, 2, 3, xs)"),
            {"xs": [Product("Entry", (7, 42))]},
            None,
        )
        self.assertIn("(16)), 42", result["text"])
        self.assertIn("(20)), 7", result["text"])

    def test_repeated_fields_and_padding_are_not_full_rows(self):
        lib = Products()
        lib.declare([s.replace('"token"', '"code"') for s in ROWS])
        with self.assertRaisesRegex(Unsupported, "noncontiguous_product_layout"):
            lib.store(ROWS, "Each", layout())

    def test_non_affine_store_has_no_rigidity_key(self):
        lib = Products()
        lib.declare(ROWS)
        with self.assertRaisesRegex(Unsupported, "non_affine_product_store"):
            lib.store(
                [s.replace("i * span", "i * span + 1") for s in ROWS], "Each", layout()
            )

    def test_unparenthesized_binders_are_not_split_by_infix_precedence(self):
        lib = Products()
        for suffix in [
            "if Z_lt_dec x 0 then 5 else 3 + 1",
            "let a := x in a + 1",
            "match x with | _ => 1 end",
            "fun y => y + x",
        ]:
            with (
                self.subTest(suffix=suffix),
                self.assertRaisesRegex(Unsupported, "unparenthesized_product_binder"),
            ):
                lib.eval("x * " + suffix, {"x": 4})
        with self.assertRaisesRegex(Unsupported, "unparenthesized_product_binder"):
            lib.eval(
                r"0 = 1 /\ if Z_lt_dec x 0 then 1 = 1 else 0 = 1 \/ 1 = 1", {"x": 4}
            )
        self.assertEqual(
            16, lib.eval("x * (if Z_lt_dec x 0 then 5 else 3 + 1)", {"x": 4})
        )

    def test_numeric_scope_is_lexical(self):
        lib = Products()
        lib.declare(
            [
                "Definition truncated : Prop := 0 - 1 = 0",
                "Local Open Scope Z_scope",
                "Definition integral : Prop := 0 - 1 = 0",
                "Local Open Scope nat_scope",
                "Definition shadowed : Prop := 0 - 1 = 0",
            ]
        )
        for name in ("truncated", "shadowed"):
            with self.assertRaisesRegex(
                Unsupported, "unknown_product_arithmetic_scope"
            ):
                lib.apply(name, [])
        self.assertIs(lib.apply("integral", []), False)

    def test_private_definition_never_becomes_an_unqualified_choice(self):
        lib = Products()
        lib.declare(
            [
                "Local Open Scope Z_scope",
                "Definition mark : Z := 5",
                "Module Private",
                "Definition mark : Z := 100",
                "Module Inner",
                "Definition hidden : Z := 9",
                "End Inner",
                "End Private",
            ]
        )
        self.assertEqual(5, lib.apply("mark", []))
        with self.assertRaisesRegex(Unsupported, "unresolved_product_operator"):
            lib.apply("hidden", [])

    def test_local_stride_cannot_override_the_root(self):
        lib = Products()
        modified = ROWS[:4] + ["Definition span : Z := 9"] + ROWS[4:]
        lib.declare(modified)
        with self.assertRaisesRegex(Unsupported, "shadowed_element_store"):
            lib.store(modified, "Each", layout())

    def test_incomplete_existential_never_establishes_a_negative_premise(self):
        with self.assertRaisesRegex(Unsupported, "unresolved_product_existential"):
            Products().eval("(exists cells, Zlength cells = 1) -> 0 = 1", {})
