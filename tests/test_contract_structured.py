"""Fixed values, closed proof scopes and spatial conversion replay."""

import os
import tempfile
import unittest
from pathlib import Path

import z3

from spectest import core
from spectest.contract_product_entry import _covers_outputs
from spectest.contract_ground_terms import conversions, expression, spatial_residual
from spectest.contract_values import Value, rank_of
from tests import test_contract_domain as domains


class StructuredTests(unittest.TestCase):
    def test_shared_observations_cover_all_return_alternatives(self):
        x, y = z3.Ints("x y")
        t = x * y + x
        self.assertTrue(_covers_outputs([t < 4, t == 4, t > 4]))
        self.assertFalse(_covers_outputs([t < 4, t > 4]))
        # An arbitrary integer can be negative, so the abstraction alone
        # cannot establish this cover. The concrete fallback must do it.
        self.assertTrue(_covers_outputs([x * x >= 0]))
        self.assertFalse(_covers_outputs([x * y >= 0]))

    def test_rank_comes_from_the_declaration(self):
        raw = [[], [[-1], [], [5, 0]]]
        tree = Value.read(rank_of("list (list(list(Z ) ) )"), raw)
        self.assertEqual(tree.unpack(), raw)
        self.assertIn("(@nil (list (Z)))", tree.rocq())
        self.assertNotEqual(Value.read(1, []).rocq(), Value.read(2, []).rocq())
        self.assertIsNone(rank_of("list(bool)"))
        for bad in [[1], [[True]], [[None]], [list(range(129))]]:
            with self.assertRaises(ValueError):
                Value.read(2, bad)

    def test_terms_close_whole_comparisons_only(self):
        self.assertEqual(
            expression("((m(xs) + 1) < 8)", {"xs": "[3]"}, {"m": ""}),
            "(((m [3]) + 1) < 8)",
        )
        for t in ["free(x)", "m(x) // 2", "forall (x : Z), x == 0", "x.y"]:
            with self.assertRaises(ValueError):
                expression(t, {"x": "2"}, {"m": ""})

    def test_diagnostic_remainder_preserves_sign_and_precedence(self):
        self.assertEqual(
            expression("(-v %% Zpow(2, i)) * 3", {"v": "5", "i": "2"}, {}),
            "((Z.rem (- 5) (Z.pow 2 2)) * 3)",
        )
        with self.assertRaises(ValueError):
            expression("v % 3", {"v": "5"}, {})

    def test_lexical_includes_do_not_leak_later_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)

            def imp(name):
                return f"/*@ Import Coq Require Import {name} */\n"

            (p / "a.h").write_text(imp("A") + '#include "b.h"\n' + imp("C"))
            (p / "b.h").write_text(imp("B"))
            prefix = '#include "a.h"\n' + imp("D")
            (p / "job.c").write_text(prefix + imp("Later"))
            text = core.source_with_local_includes(
                p / "job.c", primary_source=prefix, ordered=True
            )
            self.assertEqual(core._source_coq_imports(text), ["A", "B", "C", "D"])

    def test_conversion_needs_the_same_arguments_and_exact_table(self):
        arm = {
            "text": "PROP[ ]\nLOCAL[]\nSEP[ IntPtrArray2.full (p, n, rows) ]",
            "exists": [],
        }
        c = {
            "args": [{"symbol": k, "name": k, "type": "Z"} for k in ("p", "n")],
            "with": [{"symbol": "rows", "name": "rows", "type": "list(list(Z))"}],
            "require": [arm],
            "ensure": [],
        }
        point = {
            "id": "a",
            "bind": {"args": {"p": 4096, "n": 2}, "values": {"rows": [[], [4]]}},
        }
        [a] = conversions(c, point, {})
        proof = a | {"status": "CONVERT", "claim": a["prop"]}
        _, pinned = spatial_residual(c, point, {}, [proof])
        self.assertTrue(pinned)
        with self.assertRaises(ValueError):
            spatial_residual(c, point, {}, [])
        with self.assertRaises(ValueError):
            spatial_residual(c, point, {"Znth": ""}, [proof])
        point["bind"]["values"]["rows"] = [[4], []]
        with self.assertRaises(ValueError):
            spatial_residual(c, point, {}, [proof])


@unittest.skipUnless(
    os.environ.get("TESPEC_COQ_INTEGRATION") and os.environ.get("SAC_SYMEXEC"),
    "requires QCP and Rocq",
)
class StructuredDeclarationTests(unittest.TestCase):
    setUp = domains.DeclarationTests.setUp
    run_checks = domains.DeclarationTests.run_checks

    def test_recursive_measure_imported_through_header(self):
        (self.root / "Measure.v").write_text("""
          From Coq Require Import List ZArith.
          Local Open Scope Z_scope.
          Fixpoint weight (xs : list (list Z)) : Z :=
            match xs with nil => 0 | cons h t => Z.of_nat (length h) + weight t end.
        """)
        (self.root / "metric.h").write_text("""
          /*@ Extern Coq (weight : list (list Z) -> Z) */
          /*@ Import Coq Require Import Measure */
        """)
        code = """#include "metric.h"
          int f(int n) /*@ With xs
              Require weight(xs) == n && emp
              Ensure __return == weight(xs) && emp */;"""

        def bind(name, n, xs):
            return {
                "id": name,
                "args": {"n": n},
                "values": {"xs": xs},
                "law": {"entry": True},
            }

        rows = self.run_checks(
            code,
            bind("a", 2, [[3, 8], []]),
            bind("b", 1, [[3, 8], []]),
            bind("c", 0, []),
        )
        self.assertEqual([r["status"] for r in rows], ["PASS", "FAIL", "PASS"])
        self.assertEqual(rows[0]["witness"]["values"]["xs"], [[3, 8], []])
        self.assertEqual(rows[2]["witness"]["values"]["xs"], [])
        self.assertEqual(list(rows[0]["ground_evidence"]["modules"]), ["Measure"])

    def test_a_true_fact_cannot_authorize_a_wrong_cell(self):
        (self.root / "Facts.v").write_text("""
          From Coq Require Import List ZArith. Import ListNotations.
          Definition valid (i:Z) : Prop := NoDup [i; (i+1)%Z].
        """)
        code = """/*@ Extern Coq (valid : Z -> Prop) */
        /*@ Import Coq Require Import Facts */
        void f(int *p, int i) /*@ Require valid(i) && data_at(p,i)
                                     Ensure data_at(p,i) */;"""

        def bind(name, v):
            return {
                "id": name,
                "args": {"p": 4096, "i": 5},
                "law": {"entry": True},
                "memory": [{"address": 4096, "type": "int", "value": v}],
            }

        rows = self.run_checks(code, bind("match", 5), bind("mismatch", 6))
        self.assertEqual([r["status"] for r in rows], ["PASS", "FAIL"])

    @staticmethod
    def answer(name, n, value):
        return {"id": name, "args": {"n": n}, "outcome": {"return": value}}

    def test_recursive_result_refutation_requires_uniqueness(self):
        (self.root / "Paths.v").write_text("""
          From Coq Require Import ZArith.
          Local Open Scope Z_scope.
          Inductive step : Z -> Z -> Prop :=
          | halt n : n <= 0 -> step n 4
          | next n k : 0 < n -> step (n-2) k -> step n (k+3).
          Definition reached (n k : Z) := step n k.
        """)
        code = """/*@ Extern Coq (reached : Z -> Z -> Prop) */
          /*@ Import Coq Require Import Paths */
          int f(int n) /*@ Require emp Ensure reached(n, __return) && emp */;"""
        rows = self.run_checks(
            code,
            self.answer("valid", 5, 13),
            self.answer("other", 5, 14),
        )
        self.assertEqual([r["status"] for r in rows], ["PASS", "FAIL"])
        for row, sign in zip(rows, ["YES", "NO"], strict=True):
            receipt = row["ground_evidence"]
            self.assertEqual(len(receipt["witnesses_sha256"]), 64)
            self.assertEqual(receipt["claims"][0]["status"], sign)

    def test_alternatives_and_empty_support(self):
        (self.root / "Choice.v").write_text(r"""
          From Coq Require Import ZArith List.
          Import ListNotations.
          Local Open Scope Z_scope.
          Definition choose (n k : Z) : Prop :=
            exists x, In x (if n <? 0 then [] else [n;n;n+1]) /\ k=x+x.
        """)
        code = """/*@ Extern Coq (choose : Z -> Z -> Prop) */
          /*@ Import Coq Require Import Choice */
          int f(int n) /*@ Require emp Ensure choose(n, __return) && emp */;"""
        rows = self.run_checks(
            code,
            self.answer("first", 24, 48),
            self.answer("second", 24, 50),
            self.answer("outside", 24, 51),
            self.answer("empty", -1, -2),
        )
        self.assertEqual([r["status"] for r in rows], ["PASS", "PASS", "FAIL", "FAIL"])

    def test_missing_witness_is_not_a_refutation(self):
        (self.root / "Hidden.v").write_text(r"""
          From Coq Require Import ZArith.
          Local Open Scope Z_scope.
          Parameter undecided : Z -> Z -> Prop.
          Definition possible (n k : Z) := exists x, undecided n x /\ k = x + 1.
        """)
        code = """/*@ Extern Coq (possible : Z -> Z -> Prop) */
          /*@ Import Coq Require Import Hidden */
          int f(int n) /*@ Require emp Ensure possible(n, __return) && emp */;"""
        [row] = self.run_checks(code, self.answer("opaque", 3, 5))
        self.assertEqual(row["status"], "UNKNOWN")
        self.assertNotIn("ground_evidence", row)

    def test_any_nonzero_dividend_can_supply_the_cover(self):
        (self.root / "Guard.v").write_text("""
          From Coq Require Import ZArith.
          Local Open Scope Z_scope.
          Definition guarded (n k : Z) :=
            forall x, n mod x = 0 -> (-7) mod x = 0 -> x > 0 -> x <= k.
        """)
        code = """/*@ Extern Coq (guarded : Z -> Z -> Prop) */
          /*@ Import Coq Require Import Guard */
          int f(int n) /*@ Require emp Ensure guarded(n, __return) && emp */;"""
        rows = self.run_checks(
            code,
            self.answer("zero", 0, 7),
            self.answer("lower", 0, 4),
            self.answer("negative", -3, 1),
        )
        self.assertEqual([r["status"] for r in rows], ["PASS", "FAIL", "PASS"])

    def test_unordered_extension_must_cover_the_guard(self):
        (self.root / "Area.v").write_text(r"""
          From Coq Require Import List ZArith.
          Definition area (n k : Z) :=
            exists points : list (nat * nat),
              (forall t, In t points -> let '(i,j) := t in i+j < Z.to_nat n) /\
              (forall i j, i+j < Z.to_nat n -> In (i,j) points) /\
              NoDup points /\ Z.to_nat k = length points.
        """)
        code = """/*@ Extern Coq (area : Z -> Z -> Prop) */
          /*@ Import Coq Require Import Area */
          int f(int n) /*@ Require emp Ensure area(n, __return) && emp */;"""
        rows = self.run_checks(
            code,
            self.answer("area", 3, 6),
            self.answer("bigger", 3, 7),
            self.answer("empty", 0, 0),
        )
        self.assertEqual([r["status"] for r in rows], ["PASS", "FAIL", "PASS"])
