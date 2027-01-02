"""Proof attempts must consume the whole footprint with one substitution."""
import os
import shutil
import subprocess
import time
import unittest
from unittest.mock import patch

from spectest import auto_decide
from spectest.auto_bound_entry import bound_post_program
from spectest.auto_original_arm import _compile_original
from spectest.auto_segments import eligible, packages
from spectest.core import bundled_qcip_root


class SegmentChecks(unittest.TestCase):
    def test_schedule_requires_a_source_cell_and_a_target_view(self):
        self.assertTrue(eligible("x |-> v |-- EX l, A.seg p 0 i l"))
        self.assertFalse(eligible("A.full p i l |-- EX x, p |-> x"))
        self.assertFalse(eligible("x |-> v |-- A.seg p 0 i l"))
        self.assertTrue(eligible("x |-> v |-- A.seg p 0 i l", require_witness=False))
        self.assertFalse(eligible("x |-> v |-- “ A.full p 1 a ” && emp", require_witness=False))
        self.assertFalse(eligible("x |-> v |-- EX l, q |-> l"))
        self.assertFalse(eligible("x |-> v ** A.full p i a |-- EX l, x |-> v ** A.full p i l"))
        self.assertFalse(eligible("x |-> v |-- EX l, “ A.seg p 0 i l ” && emp"))

    def test_existing_observation_and_unguarded_alternative_first(self):
        post = "EX (xs : list Z), “ Zlength xs = 1 ” && IntArray.full 8 1 xs"
        raw = f"Definition reorder := ((8 # Int |-> 3) |-- {post}) \\/ (emp |-- emp).\n".encode()
        program = bound_post_program(["reorder"], [], {}, {}, raw=raw, guided=True)
        proof = program.split("Lemma checked_0 : reorder.")[1]
        self.assertLess(proof.index("guided_return"), proof.index("unshelve segment_assignment"))

    def test_only_closed_predecessors_can_be_exported(self):
        roots = ["initial", "next", "local"]
        bodies = {k: "cells |-- safeExec P C Q" for k in roots}
        bodies["local"] = "safeExec X C Y -> cells |-- safeExec X D Y"
        src, uses = packages(roots, bodies, set(roots), "G.", "")
        self.assertEqual(list(uses), roots[:2])
        self.assertIn("unfold G.initial;", src)
        self.assertNotIn("G.local", src)
        self.assertEqual(src.count("pose proof (proj2 k)"), 1)
        self.assertEqual(src.count("is_ground V; is_ground G"), 2)

    def test_no_domain_imports_needed(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output([compiler, "-v"], text=True):
            self.skipTest("requires QCP Coq 8.20.1")
        head = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules ListNotations.
Local Open Scope sac.
Local Open Scope Z_scope.
(* Imported models may use their own sequence operations. *)
Definition existsb {A : Type} (_ : A -> bool) (_ : list A) := false.
Definition forallb {A : Type} (_ : A -> bool) (_ : list A) := false.
Definition shuffled (xs ys : list Z) := Coq.Sorting.Permutation.Permutation xs ys.
Definition pairs (xs : list Z) : Prop :=
  forall l x m y r, xs = (l ++ x :: m ++ y :: r)%list -> x < y.
Definition triples (xs : list Z) : Prop :=
  forall l x m y n z r, xs = (l ++ x :: m ++ y :: n ++ z :: r)%list -> x < y < z.
Definition indexed (xs : list Z) : Prop :=
  forall l r i, xs = (l ++ r)%list -> 0 <= i < Zlength xs -> Znth i xs 0 < 25.
Definition scan (xs : list Z) : Prop :=
  forall i, 0 <= i < Zlength xs ->
    exists j, 0 <= j < i+1 /\\
      (Znth j xs 0 = 17 \\/ Znth j xs 0 = 42) /\\
      (forall k, 0 <= k < j -> Znth k xs 0 < Znth j xs 0).
"""
        cells = "(12 # Int |-> 42) ** (8 # Int |-> 17)"
        post = "EX (xs : list Z), “ scan xs ” && “ Znth 1 xs 0 = 42 ” && IntArray.full 8 2 xs"
        order = "“ shuffled (42::17::42::nil) (17::42::42::nil) ” && IntArray.full 8 2 (17::42::nil)"
        cuts = "“ pairs (3::12::18::24::nil) ” && IntArray.full 8 2 (17::42::nil)"
        cases = {
            "ordered_cuts": f"{cells} |-- {cuts}",
            "triple_cuts": f"{cells} |-- {cuts.replace('pairs', 'triples')}",
            "bad_middle": f"{cells} |-- {cuts.replace('12::18', '18::12')}",
            "cut_fallback": f"{cells} |-- {cuts.replace('pairs', 'indexed')}",
            # Two appends on nine elements have a search bound of C(12,2) = 66.
            "over_budget": f"{cells} |-- {cuts.replace('12::', '4::5::6::7::8::12::')}",
            "shuffle": f"{cells} |-- {order}",
            "wrong_count": f"{cells} |-- {order.replace('17::42::42', '17::17::42')}",
            "reversed_cells": f"{cells} |-- {post}",
            "dependent": f"{cells} |-- “ exists i j : Z, 0<=i<2 /\\ 0<=j<i /\\ j+1=i ” && IntArray.full 8 2 (17::42::nil)",
            "no_pair": f"{cells} |-- “ exists i j : Z, 0<=i<1 /\\ 0<=j<i /\\ j+1=i ” && IntArray.full 8 2 (17::42::nil)",
            "wrong_cell": f"{cells} |-- IntArray.full 8 2 (17::41::nil)",
            "too_short": f"(8 # Int |-> 17) |-- {post}",
            "surplus": f"(16 # Int |-> 1) ** {cells} |-- {post}",
            "wrong_guard": f"{cells} |-- {post.replace('= 42', '= 43')}",
            "wrong_first": f"{cells.replace('17', '3')} |-- {post}",
            "uninitialized": f"{cells.replace('|-> 17', '|->_')} |-- {post}",
            "aliased": f"{cells.replace('12 #', '8 #')} |-- {post}",
            "wrong_type": f"{cells.replace('Int', 'Char')} |-- {post}",
            "no_mixing": f"{cells} |-- ({post.replace('= 42', '= 43')}) || ({post.replace('8 2', '12 2')})",
            "backtrack": f"{cells} |-- ({post.replace('= 42', '= 43')}) || ({post})",
        }
        raw = (head + "".join(f"Definition {k} := {v}.\n" for k, v in cases.items())).encode()
        manifest = dict(files={"goal": "Goals.v"}, coq_dependencies=[], generated_coq_dependencies=[],
                        runtime_dependencies=[], qcip_root=str(bundled_qcip_root()))
        names = list(cases)

        def isolate(search, *args, **kwargs):
            self.assertIn("unshelve segment_assignment", search + kwargs.get("preferred", ""))
            return "timeout 2 (unshelve segment_assignment)"

        with patch.object(auto_decide, "fair_search", isolate):
            program = bound_post_program(names, [], {}, {}, raw=raw)
        log = _compile_original(manifest, None, raw, auto_decide._batch_program(program, names),
                                time.monotonic() + 45)
        self.assertEqual(
            auto_decide._batch_roots(log, names),
            ["ordered_cuts", "triple_cuts", "cut_fallback", "shuffle", "reversed_cells", "dependent", "backtrack"],
        )
        auto_decide._verified_assumptions(log, len(names))
