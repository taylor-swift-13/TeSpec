"""A closed observation keeps its own proof budget next to unrelated families."""

import os
import shutil
import subprocess
import time
import unittest

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import _batch_program, _batch_roots, _verified_assumptions
from spectest.auto_original_arm import _compile_original
from spectest.auto_path_guards import observations_first, projections
from spectest.auto_root_witnesses import root_bodies
from spectest.core import bundled_qcip_root


HEADER = r"""From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
Definition band (xs : list Z) :=
  forall i, 0 <= i < Zlength xs -> 2 <= Znth i xs 0 <= 5.
Definition hits (xs : list Z) (z : Z) :=
  exists i, 0 <= i < Zlength xs /\ Znth i xs 0 = z.
"""
DATA = "(@cons Z 3 (@cons Z 5 (@nil Z)))"
CASES = {
    "inside": f"forall (x : Z), 8 # Int |-> x |-- “ band {DATA} ” && “ 0 < 2 ”",
    "outside": f"emp |-- “ band (@cons Z 7 {DATA}) ”",
    "false_tail": f"emp |-- “ band {DATA} ” && “ 2 < 0 ”",
    "missing": f"(TT && emp |-- “ ~(hits {DATA} 6) ”) \\/ False",
    "present": f"(TT && emp |-- “ ~(hits {DATA} 5) ”) \\/ False",
}
FAMILY = {f"copy_{n}": f"emp |-- “ ({n} = {n}) ” && emp" for n in (8, 9, 10)}
SOURCE = (HEADER + "".join(
    f"Definition {k} := {v}.\n" for k, v in {**CASES, **FAMILY}.items()
)).encode()


class ClosedObservationTests(unittest.TestCase):
    def test_symbolic_payload_and_changed_heap_keep_their_search(self):
        bodies = {
            "local": f"forall (x : Z), emp |-- “ hits {DATA} x ”",
            "store": f"4 # Int |-> 2 |-- “ band {DATA} ” && 4 # Int |-> 3",
            "branch": f"emp |-- “ band {DATA} ” || “ False ”",
        }
        self.assertEqual(observations_first(bodies, bodies, {}), ("", {}, {}))
        roots = list(CASES)
        standalone = bound_post_program(roots, [], {}, {}, guided=True, raw=SOURCE, batch_seconds=8)
        self.assertNotIn("Ltac closed_observation", standalone)
        selected = root_bodies(SOURCE, roots)
        _, cuts = projections(selected)
        _, early, remaining = observations_first(selected, roots, cuts)
        self.assertEqual(set(early), set(roots))
        self.assertFalse(remaining)
        self.assertEqual(early["missing"], cuts["missing"])

    def test_kernel_checks_both_polarities_and_every_conjunct(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires QCP Coq 8.20.1")
        roots = [*CASES, *FAMILY]
        code = bound_post_program(roots, [], {}, {}, guided=True, raw=SOURCE, batch_seconds=8)
        self.assertEqual(code.count("timeout 3 prove_result_test"), 2)
        self.assertEqual(code.count("timeout 1 closed_observation"), 3)
        manifest = {
            "files": {"goal": "ClosedObservation.v"},
            "coq_dependencies": [], "generated_coq_dependencies": [], "runtime_dependencies": [],
            "qcip_root": os.environ.get("TESPEC_TEST_RUNTIME") or str(bundled_qcip_root()),
        }
        log = _compile_original(
            manifest, None, SOURCE, _batch_program(code, roots), time.monotonic() + 35
        )
        _verified_assumptions(log, len(roots))
        self.assertEqual(_batch_roots(log, roots), ["inside", "missing", *FAMILY])
