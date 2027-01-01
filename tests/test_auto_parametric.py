"""Quantified search hints must close each original QCP obligation."""

import os
import shutil
import subprocess
import time
import unittest

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import (
    _audited_program, _batch_program, _batch_roots, _verified_assumptions,
)
from spectest.auto_original_arm import _compile_original
from spectest.auto_parametric import compact, families, proposals
from spectest.auto_root_witnesses import root_bodies
from spectest.core import bundled_qcip_root


class ParametricTests(unittest.TestCase):
    def test_group_by_equal_columns_and_keep_other_indices_fixed(self):
        bodies = {
            f"r{i}_{j}": f"(emp |-- “ (P {i} {j} {i} 1) ” && emp) \\/ False"
            for i in range(1, 9)
            for j in (0, 1)
        }
        groups = list(families(bodies))
        self.assertEqual([len(g.instances) for g in groups], [8, 8])
        self.assertTrue(all(g.value not in ("0", "1") for g in groups))
        self.assertTrue(compact(bodies, 3))
        self.assertFalse(compact(bodies, 2))
        code, uses = proposals(bodies, "Input.")
        self.assertEqual(code.count("tespec_family Input."), 2)
        self.assertNotIn("P ", code)
        self.assertEqual(set(uses), set(bodies))
        self.assertIn("left; exact (tespec_family_1 5%Z", uses["r5_1"])

    def test_nonvarying_and_jointly_varying_columns_do_not_merge(self):
        bodies = {str(i): f"emp |-- “ P {i} {i+1} ” && emp" for i in range(12)}
        self.assertFalse(compact(bodies, 8))
        self.assertFalse(list(families(dict.fromkeys(bodies, "emp |-- emp"))))

    def test_kernel_rejects_an_incorrect_specialization(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires QCP Coq 8.20.1")
        source = r"""From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.

Inductive reaches (z : Z) : Z -> Prop :=
  | initial : 0 <= z -> reaches z 0
  | advance : forall i, i <= z -> reaches z i -> reaches z (i + 1).
"""
        roots = []
        for i in (2, 4, 7, 11):
            roots.append(f"result_{i}")
            source += (
                f"Definition result_{i} := "
                f"(emp |-- EX (x : Z), “ x = {i} ” && “ reaches {i} 1 ” && emp) \\/ False.\n"
            )
        source += r"""
Definition shrinks := forall (n : Z), 0 < n ->
  emp |-- “ 0 <= n ÷ 3 ” && “ (n ÷ 3) < n ” && emp.
Definition no_shrink := forall (n : Z), 0 < n ->
  emp |-- “ (n ÷ 1) < n ” && emp.
"""
        roots.extend(["shrinks", "no_shrink"])
        raw = source.encode()
        program = bound_post_program(roots, [], {}, {}, raw=raw, batch_seconds=20)
        self.assertIn("Definition tespec_family_0", program)
        # Isolate the hints from alternative proof search. A correct family
        # specialized to 4 cannot close the distinct obligation for 7.
        _, use = proposals(root_bodies(raw, roots))
        use["result_7"] = use["result_4"]
        lemmas = [
            f"Lemma checked_{i} : {name}.\n"
            f"Proof. unfold {name}. {use.get(name, 'tespec_symbolic_prove')}. Qed.\n"
            for i, name in enumerate(roots)
        ]
        prelude, _, _ = program.partition("Lemma checked_0")
        program = _batch_program(_audited_program(prelude, lemmas, len(roots)), roots)
        manifest = {
            "files": {"goal": "Families.v"},
            "coq_dependencies": [], "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": (os.environ.get("TESPEC_TEST_RUNTIME")
                          or os.environ.get("QCIP_SOURCE_DIR") or str(bundled_qcip_root())),
        }
        log = _compile_original(manifest, None, raw, program, time.monotonic() + 30)
        _verified_assumptions(log, len(roots))
        self.assertEqual(
            _batch_roots(log, roots), ["result_2", "result_4", "result_11", "shrinks"]
        )
