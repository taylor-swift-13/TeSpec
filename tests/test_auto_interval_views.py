"""A cut is a proof proposal. Check the original goal and adversarial variants."""
import os
import shutil
import subprocess
import time
import unittest

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import _batch_program, _batch_roots, _verified_assumptions
from spectest.auto_interval_views import intervals
from spectest.auto_original_arm import _compile_original
from spectest.auto_root_witnesses import proposals
from spectest.core import bundled_qcip_root

HEADER = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
"""
PART = """forall (xs : list Z) (k n : Z), 0 <= k <= n ->
  IntArray.full 80 n xs ** 60 # Int |-> 8 |--
  EX w : list Z, “ w = xs ” &&
    IntArray.seg 80 0 k (sublist 0 k w) ** IntArray.seg 80 k n (sublist k n w) **
    60 # Int |-> 8"""
JOIN = """forall (xs ys : list Z) (k n : Z), 0 <= k <= n ->
  UIntArray.seg 80 0 k xs ** UIntArray.seg 80 k n ys |--
  EX w : list Z, “ w = xs ++ ys ” && UIntArray.full 80 n w"""
CASES = {
    "forward_cut": PART,
    "alternate_join": r"False \/ (" + JOIN + ")",
    "wrong_frame": PART[:-1] + "9",
    "overlap": PART.replace("seg 80 k n", "seg 80 0 n"),
    "wrong_value": JOIN.replace("= xs ++ ys", "= ys ++ xs"),
    "wrong_address": JOIN.replace("full 80", "full 84"),
}


class IntervalViews(unittest.TestCase):
    def test_scope(self):
        code, selected = intervals({"plain": "emp |-- emp", "one": PART})
        self.assertEqual(selected, {"one"})
        self.assertIn("partition_IntArray", code)
        self.assertNotIn("partition_UIntArray", code)
        self.assertEqual(intervals({"plain": "emp |-- emp"}), ("", set()))

    def test_branch_local_aliases_repeated_slots_and_unusable_arm(self):
        arm = """forall (v : Z) (E : (v = 4)),
          ((32) # Int |-> v) ** ((36) # Int |-> 4) ** ((40) # Int |-> 7) |--
          (EX (x : (@list Z)), “ (ok x) ” && (region 32 x)) ||
          (EX (y : (@list Z)), “ (ok y) ” && (region 32 y))"""
        stem = "Definition t := (False) " + r"\/" + " ("
        raw = (stem + arm + ").").encode()
        choices = [([7, 4, 4],), ([4, 4, 7],)]
        self.assertEqual(proposals(raw, ["t"]), {"t": [
            ("right", 2, "left", choices), ("right", 2, "right", choices)]})
        self.assertEqual(proposals(raw.replace(b"(v = 4)", b"(v = v)"), ["t"]), {})

    def test_unrelated_cells_cannot_suggest_a_logical_output(self):
        src = """Definition t := ((40) # Int |-> 5) ** ((44) # Int |-> 9) |--
            EX (w : (@list Z)), “ (2 = ((@Zlength Z) (w))) ” && (block 40 w)."""
        self.assertEqual(proposals(src.encode(), ["t"])["t"][0][-1], [([9, 5],), ([5, 9],)])
        for variant in (src.replace("(2 =", "(1 ="), src.replace("40 w", "40 input"),
                        src.replace("40 w", "80 w")):
            self.assertEqual(proposals(variant.encode(), ["t"]), {})

    def test_symbolic_cut_and_join(self):
        coqc = shutil.which(os.environ.get("COQC", "coqc"))
        if not coqc or "version 8.20.1" not in subprocess.check_output([coqc, "-v"], text=True):
            self.skipTest("requires QCP Coq 8.20.1")
        roots = list(CASES)
        raw = (HEADER + "".join(f"Definition {k} := {v}.\n" for k, v in CASES.items())).encode()
        program = bound_post_program(roots, [], {}, {}, raw=raw, batch_seconds=45)
        self.assertEqual(program.count("timeout 2 interval_views"), len(roots))
        manifest = {
            "files": {"goal": "Intervals.v"}, "coq_dependencies": [],
            "generated_coq_dependencies": [], "runtime_dependencies": [],
            "qcip_root": os.environ.get("TESPEC_TEST_RUNTIME") or str(bundled_qcip_root()),
        }
        log = _compile_original(manifest, None, raw, _batch_program(program, roots),
                                time.monotonic() + 45)
        _verified_assumptions(log, len(roots))
        self.assertEqual(_batch_roots(log, roots), ["forward_cut", "alternate_join"])
