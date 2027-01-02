"""Check that named integers contribute only proposals for a frozen root."""

import os
import shutil
import subprocess
import time
import unittest

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import _batch_program, _batch_roots, _verified_assumptions
from spectest.auto_original_arm import _compile_original
from spectest.auto_root_witnesses import proposals
from spectest.core import bundled_qcip_root
from spectest.heap_encoding import CONSTANTS

_WORD = "((@cons Z) ((INT_MIN)) (((@cons Z) (INT_MAX) ((@nil Z)))))"
_SOURCE = f"""From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
Definition slice :=
  emp |-- EX (xs: (@list Z)) (ys: (@list Z)),
  “ (((@app Z) (((@rev Z) (xs))) (ys)) = {_WORD}) ”
  && “ (((@Zlength Z) (xs)) = 1) ” && emp.
Definition UCHAR_MAX : Z := 17.
Definition conflict :=
  emp |-- EX (xs: (@list Z)),
  “ (xs = ((@cons Z) (UCHAR_MAX) ((@nil Z)))) ”
  && “ (xs = ((@cons Z) (255) ((@nil Z)))) ” && emp.
"""


class RootIntegerProjections(unittest.TestCase):
    def single_arm(self, hints, name):
        (arm, binders, branch, choices), = hints[name]
        self.assertEqual((arm, binders, branch), ("", 0, ""))
        return choices

    def test_implicit_constants_and_decimal_literals_propose_the_same_cuts(self):
        source = f"""Definition cut :=
  ((64) # Int |-> (INT_MIN)) ** ((88) # Int |-> INT_MAX)
  |-- EX (a: (@list Z)) (b: (@list Z)),
    “ (((@app Z) (a) (b)) = {_WORD}) ” && (view 64 a) ** (view 88 b).
"""
        observed = proposals(source.encode(), ["cut"])
        explicit = source.replace("INT_MIN", "-2147483648").replace(
            "INT_MAX", "2147483647"
        )
        self.assertEqual(observed, proposals(explicit.encode(), ["cut"]))
        choices = self.single_arm(observed, "cut")
        self.assertEqual(choices[0], ([-2147483648], [2147483647]))
        self.assertEqual(len(choices), 3)

    def test_literal_vocabulary_and_local_binders(self):
        for name, value in CONSTANTS.items():
            with self.subTest(name=name):
                src = f"""Definition literal :=
  emp |-- EX (xs: (@list Z)), “ (xs = ((@cons Z) ({name}) ((@nil Z)))) ” && emp.
Definition bound :=
  emp |-- EX ({name}: Z) (xs: (@list Z)), “ ({name} = 9) ”
  && “ (xs = ((@cons Z) ({name}) ((@nil Z)))) ” && emp.
"""
                hints = proposals(src.encode(), ["literal", "bound"])
                self.assertEqual(self.single_arm(hints, "literal"), [([value],)])
                self.assertEqual(self.single_arm(hints, "bound"), [(9, [9])])

    def test_kernel_rejects_conflicting_interpretation_of_a_limit(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        roots = ["slice", "conflict"]
        raw = _SOURCE.encode()
        hints = proposals(raw, roots)
        self.assertEqual(self.single_arm(hints, "slice"), [([-2147483648], [2147483647])])
        self.assertEqual(self.single_arm(hints, "conflict"), [([255],)])
        program = _batch_program(
            bound_post_program(roots, [], {}, {}, check_return=False, raw=raw), roots
        )
        manifest = {
            "files": {"goal": "IntegerProjections.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        log = _compile_original(manifest, None, raw, program, time.monotonic() + 30)
        self.assertEqual(_batch_roots(log, roots), ["slice"])
        _verified_assumptions(log, len(roots))
