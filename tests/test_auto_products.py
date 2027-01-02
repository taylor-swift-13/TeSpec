"""Generated product proofs must establish guards, witnesses and the full frame."""

import hashlib
import os
import re
import shutil
import subprocess
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from spectest.auto_decide import _TACTICS, _audited_program, _verified_assumptions
from spectest.auto_original_arm import _compile_original
from spectest.auto_products import _COVER, _FINITE, proposals
from spectest.certificates import QUALIFIED
from spectest.core import bundled_qcip_root


_HEADER = """From SimpleC.Verification Require Import VCPrelude.
From Coq Require Import Sorting.Permutation.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
"""
_LIB = _HEADER + """
Definition reaches (x y : Z) : Prop := x <= y.
Definition admissible (x : Z) : Prop := 0 <= x.
Lemma lower : forall x y, reaches x y -> admissible x -> 0 <= y.
Proof. unfold reaches, admissible. intros. lia. Qed.
Global Opaque reaches admissible.
"""
_PURE = """forall x y : Z, reaches x y -> admissible x ->
    TT && emp |-- “ 0 <= y ” && emp"""
_ARRAY = """
From SimpleC.SL Require Import Mem SeparationLogic ArrayLib.
Module Blocks := ArrayLib (Slot).
Definition cell (p: addr) (x: Z) : Assertion :=
  (&((p) # "R" ->ₛ "col") # Int |-> x).
Lemma reassemble : forall p, build (key p) (weight p) = p.
Lemma restrict : forall xs i j, closed xs -> closed (sublist i j xs).
"""
_BODY = (
    "closed xs -> Blocks.full b n xs |-- EX tail, "
    "“ closed (sublist lo hi xs) ” && cell b item ** Blocks.full q m tail"
)


def _manifest(path, text, module="Layout"):
    data = text.encode()
    path.write_bytes(data)
    return {
        "files": {"goal": "ProductTests.v"},
        "coq_dependencies": [{
            "module": module, "source": str(path), "staged": str(path),
            "sha256": hashlib.sha256(data).hexdigest(),
        }],
        "generated_coq_dependencies": [],
        "runtime_dependencies": [],
        "qcip_root": os.environ.get("TESPEC_TEST_RUNTIME", str(bundled_qcip_root())),
    }


class ProductTests(unittest.TestCase):
    def propose(self, text, bodies, module="Layout", support=_TACTICS):
        with TemporaryDirectory() as folder:
            manifest = _manifest(Path(folder, "Layout.v"), text, module)
            sizes = {"width": (module + ".width", "R", 4)}
            return proposals(manifest, bodies, sizes, support)

    def test_premises_are_local_to_each_root(self):
        rules, active = self.propose(_LIB + _ARRAY, {
            "a": _PURE,
            "b": _PURE.replace("admissible x ->", ""),
            "c": "emp |-- emp",
            "d": _PURE.replace("reaches x y ->", ""),
        })
        self.assertEqual(active, {"a"})
        self.assertIn("Layout.lower", rules)
        self.assertNotIn("Blocks", rules)
        self.assertNotIn("product_repr_complete", rules)
        self.assertNotIn("product_bind", rules)
        self.assertEqual(self.propose(_LIB, {"v": "TT && emp |-- “ True ” && emp"}), ("", set()))

    def test_comparison_inside_another_conclusion_is_not_a_bound_rule(self):
        for prop in (r"0 <= y /\ y = y", r"y = y \/ 0 <= y", "0 <= y <-> 0 <= y"):
            source = _LIB.replace("-> 0 <= y.", f"-> {prop}.")
            with self.subTest(prop=prop):
                _, active = self.propose(source, {"a": _PURE})
                self.assertFalse(active)

    def test_renamed_view_and_qualified_symbols(self):
        for module, view, name in (("M", "Blocks", "restrict"), ("Outer.M", "Slots", "lift")):
            source = _ARRAY.replace("Blocks", view).replace("restrict", name)
            source += "Lemma invalïd : forall xs i j, closed xs -> closed (sublist i j xs).\n"
            body = _BODY.replace("Blocks", view)
            rules, active = self.propose(source, {"v": body, "other": "A.full b n xs"}, module)
            self.assertEqual(active, {"v"})
            for symbol in ("cell", view + ".full", name, "reassemble"):
                qualified = module + "." + symbol
                self.assertTrue(re.fullmatch(QUALIFIED, qualified))
                self.assertIn(qualified, rules)
            self.assertNotIn("invalïd", rules)
            self.assertNotIn("product_complete", rules)
            self.assertNotIn("product_restore", rules)
            self.assertNotIn("admissible", rules)

    def test_no_emission_on_unrelated_or_ambiguous_inputs(self):
        empty = ("", set())
        self.assertEqual(proposals(None, {}, {}, ""), empty)
        self.assertEqual(self.propose(_LIB, {"v": _PURE}, support=""), empty)
        self.assertEqual(self.propose(_LIB, {"v": _PURE}, module="M. Abort. X"), empty)
        for source in (
            _ARRAY.replace("SimpleC.SL", "Other"),
            _ARRAY.replace("ArrayLib (Slot)", "Foreign (Slot)"),
            _ARRAY + "Module ArrayLib := Replacement.",
            "Module Outer.\n" + _ARRAY + "End Outer.",
            _ARRAY + _ARRAY[_ARRAY.index("Definition cell"):].replace("cell", "other"),
        ):
            self.assertEqual(self.propose(source, {"v": _BODY}), empty)

    @unittest.skipUnless(os.getenv("TESPEC_COQ_INTEGRATION"), "QCP runtime required")
    def test_checked_rules_and_finite_support(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        cases = {
            "good": _PURE,
            "lost_premise": _PURE.replace("admissible x", "admissible (x+1)"),
            "bad_bound": _PURE.replace("0 <= y", "1 <= y"),
            "lost_frame": _PURE.replace("” && emp", "” && (8 # Int |-> 0)"),
        }
        raw = (_HEADER + "Require Import Layout.\n" + "".join(
            f"Definition {name} := {body}.\n" for name, body in cases.items()
        )).encode()
        with TemporaryDirectory() as folder:
            manifest = _manifest(Path(folder, "Layout.v"), _LIB)
            rules, active = proposals(manifest, cases, {"w": ("Layout.w", "R", 4)}, _TACTICS)
            self.assertEqual(active, set(cases))
            tests = ["Lemma checked_0 : good. Proof. unfold good. solve [product_replay]. Qed.\n"]
            tests.extend(
                f"Goal {name}. unfold {name}. Fail solve [product_replay]. Abort.\n"
                for name in cases if name != "good"
            )
            tests.append(r"""
Lemma checked_1 : forall (xs : list Z) n,
 (Permutation (7 :: 5 :: nil) xs /\
   (forall k, 0 <= k < Zlength xs -> exists j, 0 <= j < n /\ Znth j xs 0 = Znth k xs 0)) ->
 0 <= n <= Zlength xs ->
 “ xs = xs ” && emp |-- “ n = Zlength xs ” && emp.
Proof. intros. product_complete. intros m M. split; [assumption | exact (proj2 M)]. Qed.
Goal forall (xs : list Z) n,
 (Permutation (5 :: 5 :: nil) xs /\
   (forall k, 0 <= k < Zlength xs -> exists j, 0 <= j < n /\ Znth j xs 0 = Znth k xs 0)) ->
 0 <= n <= Zlength xs ->
 “ xs = xs ” && emp |-- “ n = Zlength xs ” && emp.
Proof. intros. Fail product_complete. Abort.
Lemma checked_2 : forall xs, Permutation (7 :: 5 :: nil) xs -> Zlength xs = 2 ->
 forall i, 0 <= i < 2 -> Znth i xs 0 <= 7.
Proof. intros xs P L. product_finite. Qed.
Goal forall xs, Permutation (7 :: 5 :: nil) xs -> Zlength xs = 2 ->
 forall i, 0 <= i < 2 -> Znth i xs 0 <= 5.
Proof. intros xs P L. Fail solve [product_finite]. Abort.
Goal forall xs, Permutation (7 :: 5 :: nil) xs -> Zlength xs = 2 ->
 forall i, 0 <= i <= 2 -> Znth i xs 9 <= 7.
Proof. intros xs P L. Fail solve [product_finite]. Abort.
""")
            program = _audited_program(_TACTICS + rules + _COVER + _FINITE, tests, 3)
            log = _compile_original(manifest, None, raw, program, time.monotonic() + 60)
            _verified_assumptions(log, 3)


if __name__ == "__main__":
    unittest.main()
