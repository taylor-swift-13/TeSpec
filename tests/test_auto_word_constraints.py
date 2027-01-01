"""Word equations constrain both fresh witnesses and universal source branches."""

import os
import shutil
import subprocess
import time
import unittest

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import _batch_program, _batch_roots, _verified_assumptions
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root

HEADER = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
Definition payload (p n : Z) (xs : list Z) := IntArray.full p n xs.
Global Opaque payload.
"""
# Distinct positions can carry identical values. A single arrangement is
# insufficient for the statement quantified over all possible memories.
SPLIT = """forall xs : list Z,
  Permutation ((@cons Z) 4 (9 :: 4 :: nil)) xs ->
  payload 64 3 xs ** 88 # Int |-> 7 |--
  EX pre : list Z, EX s : list Z, EX pivot : Z, EX all : list Z,
   “ all = pre ++ pivot :: s ” && “ Zlength pre = 1 ” &&
   “ Permutation all (4 :: 4 :: 9 :: nil) ” &&
   “ (pivot = 4 \\/ pivot = 9) ” &&
   88 # Int |-> 7 ** payload 64 3 all"""
NESTED = """payload 64 3 ((@cons Z) 3 (2 :: 1 :: nil)) |--
  EX a : list Z, EX b : list Z, EX c : list Z, EX v : Z, EX w : list Z,
    “ Permutation (1 :: 2 :: 3 :: nil) w ” &&
    “ w = a ++ ((v :: b) ++ c) ” &&
    “ Zlength a = 1 ” && “ 2 = Zlength (a ++ v :: b) ” &&
    “ v = 2 ” && payload 64 3 w"""
CUT = """UIntArray.full 80 4 ((@cons Z) 5 (7 :: 8 :: 5 :: nil)) |--
  EX xs : list Z, EX ys : list Z, EX zs : list Z,
    “ (5 :: 7 :: 8 :: 5 :: nil) = xs ++ ys ” &&
    “ 2 = Zlength xs ” && “ Permutation xs zs ” &&
    UIntArray.seg 80 0 2 zs ** UIntArray.seg 80 2 4 ys"""
HOLE = """IntArray.missing_i 80 1 0 3 ((@cons Z) 4 (9 :: 6 :: nil)) |--
  EX xs : list Z, EX ys : list Z,
    “ Permutation (4 :: nil) (xs ++ ys) ” && “ Zlength xs = 1 ” &&
    IntArray.seg 80 0 1 xs ** IntArray.missing_i 80 1 1 2 (9 :: ys) **
    IntArray.seg 80 2 3 (6 :: nil)"""
TARGETS = {
    "separate": SPLIT,
    "omitted": SPLIT.replace(r"pivot = 4 \/ pivot = 9", "pivot = 9"),
    "stale": SPLIT.replace("88 # Int |-> 7 ** payload", "88 # Int |-> 8 ** payload"),
    "nested": NESTED,
    "past_end": NESTED.replace("Zlength a = 1", "Zlength a = 9"),
    "negative": NESTED.replace("Zlength a = 1", "Zlength a = -1"),
    "wrong_cell": NESTED.replace("v = 2", "v = 1"),
    "cut_right": r"False \/ (" + CUT + ")",
    "cut_left": "(" + CUT + r") \/ False",
    "cut_wrong": CUT.replace("8 :: 5 :: nil) =", "8 :: 6 :: nil) ="),
    "cut_overlap": CUT.replace("80 2 4", "80 1 4"),
    "gap": HOLE,
    "gap_stale": HOLE.replace("80 2 3 (6", "80 2 3 (7"),
}
SOURCE = (HEADER + "".join(f"Definition {k} := {v}.\n" for k, v in TARGETS.items())).encode()


class WordConstraints(unittest.TestCase):
    def test_search_is_local(self):
        raw = SOURCE + b"Definition other := emp |-- emp.\n"
        program = bound_post_program(["separate", "other"], [], {}, {}, raw=raw)
        self.assertEqual(program.count("timeout 3 finite_words"), 1)
        self.assertNotIn("word_open", bound_post_program(["other"], [], {}, {}, raw=raw))

    def test_original_roots(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output([compiler, "-v"], text=True):
            self.skipTest("requires QCP Coq 8.20.1")
        roots = list(TARGETS)
        program = bound_post_program(roots, [], {}, {}, raw=SOURCE, batch_seconds=45)
        manifest = {
            "files": {"goal": "WordCases.v"},
            "coq_dependencies": [], "generated_coq_dependencies": [], "runtime_dependencies": [],
            "qcip_root": os.environ.get("TESPEC_TEST_RUNTIME") or str(bundled_qcip_root()),
        }
        log = _compile_original(
            manifest, None, SOURCE, _batch_program(program, roots), time.monotonic() + 45
        )
        _verified_assumptions(log, len(roots))
        self.assertEqual(_batch_roots(log, roots), ["separate", "nested", "cut_right", "cut_left", "gap"])
