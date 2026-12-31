"""Existential matching never authorizes a dropped cell or a guessed guard."""

import os
import shutil
import subprocess
import time
import unittest

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import (
    _batch_program,
    _batch_roots,
    _verified_assumptions,
    proof_search,
)
from spectest.auto_original_arm import _compile_original
from spectest.auto_spatial_search import can_bind_fold
from spectest.core import bundled_qcip_root

_HEADER = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
Fixpoint blocks (p : Z) (xs : list Z) : Assertion :=
  match xs with
  | nil => “ p = 0 ” && emp
  | x :: rest => “ p <> 0 ” && (EX q : Z,
      (p + 4) # Int |-> x ** p # Ptr |-> q ** blocks q rest)
  end.
Fixpoint guarded (ban p : Z) (xs : list Z) : Assertion :=
  match xs with
  | nil => “ p = 0 ” && emp
  | x :: rest => EX q : Z, “ q <> ban ” &&
      (p # Ptr |-> q ** (p + 4) # Int |-> x ** guarded ban q rest)
  end.
"""

_GOAL = """((84 # Int |-> 3 ** 64 # Ptr |-> 80 ** 68 # Int |-> 2 ** 80 # Ptr |-> 0)
 |-- EX (prefix : list Z) (v : Z) (suffix : list Z),
    “ prefix ++ v :: suffix = 2 :: 3 :: nil ” && “ v = 3 ” &&
    (blocks 64 (prefix ++ v :: suffix)))"""

_CASES = {
    "broken_link": _GOAL.replace("|-> 80", "|-> 96"),
    "checked_fold": _GOAL,
    "changed_value": _GOAL.replace("84 # Int |-> 3", "84 # Int |-> 4"),
    "leftover": _GOAL.replace("84 #", "100 # Int |-> 5 ** 84 #"),
    "duplicate": _GOAL.replace("(blocks 64", "(84 # Int |-> 3 ** blocks 64"),
    "unbound": "forall k : Z, " + _GOAL.replace("v = 3", "k = 3"),
    "delayed_guard": _GOAL.replace("blocks 64", "guarded 96 64"),
    "outer_guard_fails": _GOAL.replace("blocks 64", "guarded 80 64"),
    "inner_guard_fails": _GOAL.replace("blocks 64", "guarded 0 64"),
    "last_checked": "False \\/ " + _GOAL,
}
_SOURCE = (_HEADER + "".join(f"Definition {k} := {v}.\n" for k, v in _CASES.items())).encode()


class SpatialSearchTests(unittest.TestCase):
    def test_gate_uses_shared_unknowns_only(self):
        before = "(64 # Int |-> 7) |-- EX (x : T) (y : T), “ (x = build 7) ” && "
        self.assertTrue(can_bind_fold(before + "(Model.representation 64 x)"))
        self.assertFalse(can_bind_fold(before + "(Model.representation 64 y)"))
        self.assertFalse(can_bind_fold(before + "(64 # Int |-> x)"))
        self.assertFalse(can_bind_fold(before.replace("EX ", "EXCLUDED ") + "(r x)"))

    def program(self, seconds):
        roots = list(_CASES)
        return _batch_program(
            bound_post_program(
                roots, [], {}, {}, raw=_SOURCE, check_return=False, batch_seconds=seconds
            ),
            roots,
        )

    def test_fair_share_keeps_the_root_and_its_fallback(self):
        program = self.program(3 * (len(_CASES) + 1))
        for i, root in enumerate(_CASES):
            self.assertIn(f"Definition checked_{i} :=", program)
            self.assertIn(f"unfold {root}; timeout 3 (", program)
            self.assertIn(f") : {root}) in exact t", program)
        self.assertEqual(program.count("unshelve local_entailment"), len(_CASES))
        self.assertEqual(program.count("timeout 3 original"), len(_CASES))

    def test_competing_searches_share_a_root_budget(self):
        args = {"structural": True, "imported": True, "symbolic": True, "batch_seconds": 18}
        batch = proof_search(roots=range(5), **args)
        for step in ("symbolic_goal", "expand_target", "structural_entailment", "bound_post"):
            self.assertIn(f"timeout 1 {step}", batch)
        self.assertIn("timeout 3 original", batch)
        single = proof_search(roots=["root"], **args)
        self.assertIn("timeout 3 symbolic_goal", single)
        self.assertIn("timeout 4 bound_post", single)

    def test_mixed_batch_keeps_nonfold_siblings_in_budget(self):
        raw = _SOURCE + b"Definition flat := (64 # Int |-> 7) |-- EX (x: Z), (64 # Int |-> x).\n"
        program = bound_post_program(
            ["flat", "checked_fold"], [], {}, {}, raw=raw, check_return=False, batch_seconds=9
        )
        self.assertIn("unfold flat. timeout 3 (", program)
        self.assertIn("unfold checked_fold. timeout 3 (", program)
        self.assertEqual(program.count("unshelve local_entailment"), 1)

    def test_independent_kernel_verdicts(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        manifest = {
            "files": {"goal": "SpatialMatch.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        log = _compile_original(
            manifest, None, _SOURCE, self.program(8), time.monotonic() + 40
        )
        _verified_assumptions(log, len(_CASES))
        self.assertEqual(
            _batch_roots(log, list(_CASES)), ["checked_fold", "delayed_guard", "last_checked"]
        )
