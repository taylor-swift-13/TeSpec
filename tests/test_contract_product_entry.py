"""Ground entry proofs must check every guard, binding and field layout."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from spectest.contract_branch import checked_branch
from spectest.contract_product_entry import Ground, _entry, lower, outcome
from spectest.contract_products import Product
from spectest.contract_terms import Terms
from spectest.core import BindCase, bundled_qcip_root
from spectest.heap_encoding import Unsupported
from tests.test_contract_products import RELATION, ROWS, assertion, decl, layout

DIFFERENT = r"""
Definition apart (xs : list slot) : Prop :=
 exists i j, 0 <= i < Zlength xs /\ 0 <= j < Zlength xs /\
   i <> j /\ ~ (key (Znth i xs (put 0 0)) = key (Znth j xs (put 0 0))).
"""
SELECTOR = r"""
Definition prefer (s t : slot) (z : Z) : Prop :=
 let k := key s - key t in
 (k < 0 /\ z = -5) \/ (k = 0 /\ z = 0) \/ (k > 0 /\ z = 7).
"""


class ProductEntryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.cfg = SimpleNamespace(
            qcip_root=bundled_qcip_root(), include_dirs=[self.dir]
        )
        self.entry = {
            "args": [dict(decl("n", "Z"), layout={"kind": "basic", "name": "int"})],
            "with": [decl("xs", "list(slot)")],
            "type_parameters": [],
            "result": None,
            "return_binder": None,
            "require": [
                assertion("2 <= n; Zlength{slot}(xs) == n; valid(xs); apart(xs)")
            ],
            "ensure": [assertion("")],
        }

    def context(self, extra):
        (self.dir / "Fields.v").write_text(RELATION + extra)
        return Terms(layout(), ["Fields"], self.dir / "f.c", self.cfg, {})

    def test_joint_existential_coordinates_and_pinned_binding(self):
        case, proof = lower(self.entry, self.context(DIFFERENT))
        self.assertEqual(checked_branch(case["require"][0]).facts, ("n == 2",))
        self.assertEqual(proof["args"], {"n": 2})
        self.assertEqual(len(proof["values"]["xs"]), 2)
        # Distinct positions alone cannot witness different keys.
        row = {"ctor": "put", "args": [5, 8]}
        binding = BindCase("fixed", {"n": 2}, {"xs": [row, row]}, {}, None)
        with self.assertRaises(Unsupported):
            lower(self.entry, self.context(DIFFERENT), binding)

    def test_implicit_defaults_are_irrelevant_only_for_in_range_reads(self):
        lib = Ground()
        env = {"xs": [3, 4]}
        self.assertTrue(
            lib.eval(
                "forall i d, 0 <= i < Zlength xs -> Znth i xs d = Znth i xs d".replace(
                    "Znth i xs d", "(Znth i xs d)"
                ),
                env,
            )
        )
        with self.assertRaises(Unsupported):
            lib.eval(
                "forall i d, 0 <= i <= Zlength xs -> (Znth i xs d) = 3", {"xs": [3]}
            )
        with self.assertRaises(Unsupported):
            lib.eval("forall i d, 0 <= i < Zlength xs -> (Znth i xs d) = d", env)

    def test_row_and_erased_cells_require_same_complete_layout(self):
        erased = 'Definition uninit (p : addr) : Assertion := (&((p) # "Parcel" ->ₛ "code") # Int |->_) ** (&((p) # "Parcel" ->ₛ "token") # Int |->_)'
        permission = "Definition undefstoreA (b : addr) (i : Z) : Assertion := uninit (b + i * span)"
        for valid in (True, False):
            lib = Ground()
            rows = [
                *ROWS[:3],
                erased if valid else erased.replace("token", "code"),
                *ROWS[3:6],
                permission,
                *ROWS[6:],
            ]
            lib.declare(rows)
            lib.store(rows, "Each", layout(), family="Table")
            item = assertion("", "write(a, payload); Table.undef_seg(b, 1, 2)")
            env = {"payload": Product("Entry", (5, 9))}
            if valid:
                self.assertEqual(
                    _entry(lib, item, env),
                    [
                        "store(((a) + (0)), 9, signed int)",
                        "store(((a) + (4)), 5, signed int)",
                        "has_permission(((b) + (8)), signed int)",
                        "has_permission(((b) + (12)), signed int)",
                    ],
                )
            else:
                with self.assertRaises(Unsupported):
                    _entry(lib, item, env)

    def test_imported_names_are_scoped_and_rechecked_on_content_change(self):
        def imported(second):
            lib = Ground()
            lib.selectors = {"cost": ("Bid", 0)}
            lib.providers = {
                "A": [
                    "Module View",
                    """Notation "q '.(weight)'" := (cost q) (at level 1)""",
                    "End View",
                    "Import View",
                    "Local Open Scope Z",
                    "Definition limited (xs : list Bid) : Prop := Forall (fun (q: Bid) => q.(weight) <= 5) xs",
                ],
                "B": second,
            }
            lib.imports()
            return lib

        lib = imported([])
        self.assertTrue(lib.apply("limited", [[Product("Bid", (5,))]]))
        self.assertFalse(lib.apply("limited", [[Product("Bid", (6,))]]))
        conflict = imported(["Axiom limited : list Bid -> Prop"])
        with self.assertRaises(Unsupported):
            conflict.apply("limited", [[Product("Bid", (5,))]])

    def test_relation_must_cover_all_inputs_with_one_legal_result(self):
        c = {
            **self.entry,
            "result": "r",
            "return_binder": decl("r", "Z"),
            "return_layout": {"kind": "basic", "name": "int"},
        }

        def attempt(program=SELECTOR, upper=7, spatial=""):
            return outcome(
                c,
                self.context(program),
                checked_branch(assertion("")),
                checked_branch(
                    assertion(f"prefer(put(n, n), put(0, 0), r); r <= {upper}", spatial)
                ),
            )

        self.assertEqual(attempt()["results"], [-5, 0, 7])
        self.assertIsNone(attempt(SELECTOR.replace("k = 0", "k < 0")))
        self.assertIsNone(attempt(upper=6))
        self.assertIsNone(attempt(spatial="has_permission(n, signed int)"))
        self.assertIsNone(attempt(SELECTOR.replace("z = -5", "z = -2147483649")))

    def test_scalar_relation_needs_no_record_declarations(self):
        ctx = self.context("")
        (self.dir / "Fields.v").write_text(r"""
Require Import Coq.ZArith.ZArith.
Local Open Scope Z_scope.
Definition choose (x n : Z) : Prop :=
 (n < 4 /\ x = 7) \/ (4 <= n /\ x = 5).
""")
        c = {
            **self.entry,
            "with": [],
            "result": "v",
            "return_binder": decl("v", "Z"),
            "return_layout": {"kind": "basic", "name": "int"},
        }
        before = checked_branch(assertion(""))
        after = checked_branch(assertion("choose(v, n)"))
        self.assertTrue(outcome(c, ctx, before, after))
        self.assertIsNone(
            outcome(c, ctx, before, checked_branch(assertion("choose(v, v)")))
        )
