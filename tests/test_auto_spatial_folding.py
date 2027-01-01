"""Exercise folding on a fresh recursive type with no frontend witness hints."""

import os
import shutil
import subprocess
import time
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from spectest.auto_decide import (
    _batch_program,
    _batch_roots,
    _proof_program,
    _verified_assumptions,
)
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root

_PRELUDE = b"""From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
"""
_LIBRARY = (
    _PRELUDE
    + """
Inductive model := Empty | Token (v: Z) | Join (l r: model).
Fixpoint holds (p: Z) (m: model) : Assertion :=
  match m with
  | Empty => “ p = 0 ” && emp
  | Token v => “ p <> 0 ” && p # Int |-> v
  | Join left_part right_part => “ p <> 0 ” &&
      EX a b: Z, p # Ptr |-> a ** (p + 4) # Ptr |-> b **
               holds a left_part ** holds b right_part
  end.
Definition covered (p: Z) : Assertion := EX m: model, holds p m.
Definition indirect (p: Z) : Assertion := covered p.

Inductive itinerary := Halt | Visit (tail : itinerary).
Fixpoint follow (stop x: Z) (s: itinerary) : Assertion :=
  match s with
  | Halt => “ x = stop ” && emp
  | Visit suffix => EX y: Z, “ y <> 8 ” && x # Ptr |-> y ** follow stop y suffix
  end.
Definition route (x stop: Z) : Assertion := EX s: itinerary, follow stop x s.
Definition reserve (x: Z) (s: itinerary) : Assertion :=
  match s with Halt => x # Int |-> 1 | Visit _ => “ False ” && emp end.
Definition occupied (x: Z) : Assertion := EX s: itinerary, reserve x s.
""".encode()
)
_SOURCE = (
    _PRELUDE
    + b"""Require Import FoldExample.
Definition branch :=
  (44 # Int |-> -7) ** (80 # Ptr |-> 44) ** (84 # Ptr |-> 96) ** (96 # Int |-> 5).
Definition valid := branch |-- covered 80.
Definition missing := (80 # Ptr |-> 44) ** (84 # Ptr |-> 0) |-- covered 80.
Definition extra := branch ** (128 # Int |-> 3) |-- covered 80.
Definition changed := branch |-- covered 44 ** (96 # Int |-> 7) **
                               (80 # Ptr |-> 44) ** (84 # Ptr |-> 96).
"""
)
_QUERY = {"path": "store(80, 44, PTR)", "goal": "covered(80)"}


def library(folder):
    path = Path(folder) / "FoldExample.v"
    path.write_bytes(_LIBRARY)
    return {
        "files": {"goal": "FoldGoals.v"},
        "coq_dependencies": [
            {
                "module": "FoldExample",
                "source": str(path),
                "staged": str(path),
                "sha256": sha256(_LIBRARY).hexdigest(),
            }
        ],
        "generated_coq_dependencies": [],
        "runtime_dependencies": [],
        "qcip_root": str(bundled_qcip_root()),
    }


class SpatialFoldingTests(unittest.TestCase):
    def test_only_request_search_for_visible_model_and_concrete_cell(self):
        with TemporaryDirectory() as folder:
            manifest = library(folder)
            for query, expected in (
                (_QUERY, True),
                ({"goal": "indirect(80)", "path": "store((76 + 4), 44, PTR)"}, True),
                (dict(_QUERY, path="store(p, x, PTR)"), False),
                (dict(_QUERY, goal="unseen(80)"), False),
            ):
                program = imported_tactics(manifest, _SOURCE, query)
                self.assertEqual("Ltac fold_views" in program, expected)

    def checked_roots(self, roots, source, query):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        with TemporaryDirectory() as folder:
            manifest = library(folder)
            program = _proof_program(
                roots,
                structural=True,
                imported=imported_tactics(manifest, source, query),
            )
            log = _compile_original(
                manifest,
                None,
                source,
                _batch_program(program, roots),
                time.monotonic() + 30,
            )
        _verified_assumptions(log, len(roots))
        return _batch_roots(log, roots)

    def test_whole_heap_and_scalar_obligations_survive_narrowing(self):
        roots = ["valid", "missing", "extra", "changed"]
        self.assertEqual(self.checked_roots(roots, _SOURCE, _QUERY), ["valid"])

    def test_emptiness_requires_a_forced_base_and_an_empty_base_heap(self):
        source = _SOURCE + rb"""
Definition forced := False \/ (forall k : Z, k = 8 -> route k k |-- TT && emp).
Definition direct := route 8 8 |-- emp.
Definition open_route := route 12 12 |-- TT && emp.
Definition framed := route 8 8 ** (24 # Int |-> 0) |-- TT && emp.
Definition nonempty_base := occupied 16 |-- TT && emp.
"""
        # Fixing the first parameter of follow to 8 contradicts every Visit.
        # At 12 even the one-step itinerary Visit Halt is possible.
        roots = ["forced", "direct", "open_route", "framed", "nonempty_base"]
        query = {"path": "route(x, k)", "goal": "emp"}
        self.assertEqual(self.checked_roots(roots, source, query), ["forced", "direct"])


if __name__ == "__main__":
    unittest.main()
