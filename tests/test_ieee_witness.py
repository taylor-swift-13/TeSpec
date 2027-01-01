"""Only observed, finite IEEE data can propose a new logical witness."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from spectest.auto_bound_entry import _cell_assertion
from spectest.concrete_memory import Memory


class WitnessTests(unittest.TestCase):
    def test_observed_ieee_lists_never_change_explicit_bindings(self):
        from spectest.core import BindCase
        from spectest.instance import propose

        for kind, width, view in (
            ("float", 32, "FloatArray"),
            ("double", 64, "DoubleArray"),
        ):
            source = (
                f"int f({kind} *p) /*@ With (xs : list fp{width}) "
                f"Require {view}::full(p,1,xs) Ensure emp */ {{return 0;}}"
            )
            cells = [{"address": 128, "type": kind, "value": -0.0}]
            for supplied in ({}, {"xs": [3.25]}, {"xs": [0.0]}):
                fixed = BindCase("one", {"p": 128}, supplied, {}, None, cells)
                case, names = propose(source, {}, "f", fixed, 32)
                if supplied:
                    self.assertEqual(names, [])
                    self.assertEqual(case.values, supplied)
                else:
                    self.assertEqual(names, ["xs"])
                    term = case.values["xs"]["rocq"]
                    self.assertIn("B754_zero", term)
                    self.assertIn("true", term)

    def test_no_extra_symbols_outside_finite_cells(self):
        from spectest.auto_bound_entry import _program
        from spectest.ieee_witness import finite_term

        memory = Memory(32)
        memory.put(32, "int", 7)
        text = _program(["sample"], memory, {})
        self.assertNotIn("naive_C_Rules.store_float", text)
        self.assertNotIn("naive_C_Rules.store_double", text)
        for kind, width, inf in (
            ("float", 32, 0x7F800000),
            ("double", 64, 0x7FF0000000000000),
        ):
            for mask in (0, 1, 1 << (width - 1)):
                word = inf | mask
                self.assertIsNone(finite_term(width, word))
                token = f"fp{width}:0x{word:x}"
                goals = {}
                self.assertEqual(
                    _cell_assertion(32, kind, token, checks=goals),
                    _cell_assertion(32, kind, token),
                )
                self.assertEqual(goals, {})

    @unittest.skipUnless(
        shutil.which(os.environ.get("COQC", "coqc")), "requires QCP Rocq"
    )
    def test_rocq_round_trip_and_corrupted_words(self):
        from spectest.core import _coq_load_path_args, bundled_qcip_root
        from spectest.ieee_witness import finite_term

        source = [
            "From SimpleC.Verification Require Import VCPrelude.",
            "Local Open Scope Z_scope.",
        ]
        for width, mantissa in ((32, 23), (64, 52)):
            sign = 1 << (width - 1)
            normal = 1 << mantissa
            for prefix in (0, sign):
                for mag in (0, 1, normal - 1, normal, normal + 1, sign - normal - 1):
                    word = prefix | mag
                    term = finite_term(width, word)
                    bits = f"SimpleC.SL.FloatLib.bits_of_fp{width} {term}"
                    source.append(
                        f"Goal {bits} = {word}. Proof. vm_compute; reflexivity. Qed."
                    )
                    source.append(
                        f"Goal {bits} = {word ^ 1}. Proof. Fail solve [vm_compute; reflexivity]. Abort."
                    )
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / "RoundTrip.v"
            target.write_text("\n".join(source))
            flags = _coq_load_path_args(bundled_qcip_root() / "SeparationLogic", root)
            subprocess.run(
                [os.environ.get("COQC", "coqc"), "-q", *flags, str(target)],
                check=True,
                timeout=20,
            )
