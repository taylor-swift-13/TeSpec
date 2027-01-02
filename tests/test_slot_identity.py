"""Propose the value of the bound occurrence, independent of the other data."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from spectest.auto_bound_entry import _MATCH, _cell_fold


class SlotIdentityTests(unittest.TestCase):
    def test_signed_literals_choose_the_same_folding_order(self):
        for value in ("0", "-1", "(-3)", "(2)"):
            with self.subTest(value=value):
                self.assertTrue(_cell_fold(
                    f"(12) # Int |-> {value} ** P |-- Q ** R"
                ))
        for term in ("x", "(-x)", "(1 + x)"):
            self.assertFalse(_cell_fold(f"(12) # Int |-> {term} ** P |-- Q ** R"))

    def test_lookup_identifies_the_binder_before_committing_to_a_value(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler:
            self.skipTest("requires coqc")
        tactic = _MATCH[_MATCH.index("Ltac scalar_slot"):_MATCH.index("Ltac pointer_witness")]
        program = r"""
From Coq Require Import ZArith.
Local Open Scope Z_scope.
Definition Assertion := Prop.
Section Lookup.
Variables cell field : Z -> Z -> Assertion.
""" + tactic + r"""
Ltac observed x :=
  let cells := constr:(cell 12 x /\ field 16 91) in
  let k := constr:(fun y:Z => cell 12 x /\ field 16 y) in
  scalar_slot cells k ltac:(fun v => exists v).
Goal exists z:Z, z = 91.
Proof. observed (-1). reflexivity. Qed.
Goal exists z:Z, z = 91.
Proof. observed 0. reflexivity. Qed.
Goal exists z:Z, z = 91.
Proof. observed (-347). reflexivity. Qed.
Goal True.
Proof.
  let cells := constr:(cell 12 (-1) /\ field 20 91) in
  let k := constr:(fun y:Z => cell 12 (-1) /\ field 16 y) in
  tryif scalar_slot cells k ltac:(fun _ => idtac) then fail else exact I.
Qed.
End Lookup.
"""
        with tempfile.TemporaryDirectory() as work:
            Path(work, "Lookup.v").write_text(program)
            subprocess.run([compiler, "-q", "Lookup.v"], cwd=work, check=True, timeout=30)
