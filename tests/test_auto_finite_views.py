"""Index coverage and symbolic elements on the original Rocq proposition."""

import os
import shutil
import subprocess
import time
import unittest

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import (
    _batch_program,
    _batch_roots,
    _proof_program,
    _verified_assumptions,
)
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root

_HEADER = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
"""


def _gap(extent, step, limit):
    return f"""forall (xs : list Z) (H : Zlength xs = {extent})
      (K : forall (p : Z), forall (q : Z), (0 <= p < q /\\ q < {extent}) ->
                  Znth p xs 0 + 3 <= Znth q xs 0),
    TT && emp |-- “ forall k : Z, 0 <= k < {limit} ->
                     Znth 0 xs 0 + {step} * k <= Znth k xs 0 ” && emp"""


_CASES = {
    "small": _gap(2, 3, 2),
    "overrun": _gap(2, 3, 3),
    "stronger": _gap(2, 4, 2),
    "transitive": _gap(4, 3, 4),
    "preserved": r"""forall (a : Z) (old xs : list Z) (H : Zlength xs = 2)
      (P : Permutation old xs)
      (K : forall i j : Z, (0 <= i < j /\ j < 2) -> Znth i xs 0 < Znth j xs 0),
    IntArray.full a 2 xs |-- EX ys : list Z,
      “ Znth 0 ys 0 < Znth 1 ys 0 ” &&
      “ Permutation old (replace_Znth 0 (Znth 1 ys 0)
                           (replace_Znth 1 (Znth 0 ys 0) ys)) ” &&
      IntArray.full a 2 ys""",
    "plain": "emp |-- emp",
}
_SOURCE = (
    _HEADER + "".join(f"Definition {k} := {v}.\n" for k, v in _CASES.items())
).encode()


class FiniteViewTests(unittest.TestCase):
    def test_indexed_search_is_local_to_a_root(self):
        roots = list(_CASES)
        for program in (
            _proof_program(roots, structural=True, raw=_SOURCE),
            bound_post_program(roots, [], {}, {}, check_return=False, raw=_SOURCE),
        ):
            self.assertEqual(program.count("timeout 4 finite_view"), len(roots) - 1)
            self.assertNotIn("finite_view", program.split("unfold plain.")[-1])
        self.assertNotIn(
            "finite_view", _proof_program(["plain"], structural=True, raw=_SOURCE)
        )

    def test_kernel_checks_coverage_and_every_index(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        roots = list(_CASES)[:-1]
        program = _batch_program(
            _proof_program(roots, structural=True, raw=_SOURCE), roots
        )
        manifest = {
            "files": {"goal": "IndexedRelations.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        log = _compile_original(manifest, None, _SOURCE, program, time.monotonic() + 30)
        _verified_assumptions(log, len(roots))
        self.assertEqual(_batch_roots(log, roots), ["small", "transitive", "preserved"])
