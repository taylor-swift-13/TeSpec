"""Kernel checks for composed entry facts, permuted slots and original negations."""

import os
import shutil
import subprocess
import time
import unittest

from spectest import auto_bound_entry, auto_entry_decide, core
from spectest.auto_decide import _verified_assumptions
from spectest.auto_original_arm import _compile_original
from spectest.concrete_memory import Memory
from spectest.coq_objects import entry_dependency_cache

PRELUDE = r"""
From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
"""


class EntryCompositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            raise unittest.SkipTest("requires the QCP Coq 8.20.1 environment")

    def check_goal(self, source, suffix):
        manifest = {
            "files": {"goal": "EntryComposition.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(core.bundled_qcip_root()),
        }
        log = _compile_original(
            manifest,
            None,
            (PRELUDE + source).encode(),
            suffix,
            time.monotonic() + 30,
        )
        _verified_assumptions(log, 1)
        return log

    @entry_dependency_cache()
    def test_disjoint_hidden_sequences_and_interleaved_payloads(self):
        source = r"""
Definition target (x i : Z) : Prop := i = x + 41.
Definition has_target (x : Z) : Prop := exists i, target x i.
Definition block_at (p x : Z) : Assertion :=
  EX slots : list Z,
  “ Zlength slots = 1 ” && PtrArray.full p 1 slots **
    IntArray.full (Znth 0 slots 0) 1 (x :: nil).
Definition request := exists (x : Z) (_ : Inhabited (list Z)),
  ~ ((“ x = 9 ” && “ has_target x ” && “ target x 50 ” &&
      block_at 2048 x ** CharArray.full 32 1 (65 :: nil) **
      block_at 1024 7) |-- “ False ”).
"""
        memory = Memory(32)
        for address, ctype, value in (
            (32, "char", 65),
            (1024, "void*", 4096),
            (2048, "void*", 8192),
            (4096, "int", 7),
            (8192, "int", 9),
        ):
            memory.put(address, ctype, value)
        suffix = auto_bound_entry._program(["request"], memory, {})
        self.check_goal(source, suffix)
        # A sibling can suggest a witness, but cannot supply an assumption.
        # Keep the heap identical and invalidate only the proposing conjunct.
        with self.assertRaises(subprocess.CalledProcessError):
            self.check_goal(source.replace("target x 50", "target x 51"), suffix)

    @entry_dependency_cache()
    def test_inner_witness_must_still_cover_the_exact_heap(self):
        source = r"""
Definition request := exists v : Z,
  ~ ((EX (p : Z) (xs : list Z),
      “ v = 17 ” && “ p <> 0 ” && “ (xs ++ (v :: nil))%list = (-5 :: 8 :: 17 :: nil) ” &&
      store_ptr 32 p ** IntArray.full p 2 xs) |-- “ False ”).
"""
        memory = Memory(32, local_witnesses=(96, [-5, 8]))
        memory.put(32, "void*", 96)
        memory.put(96, "int", -5)
        memory.put(100, "int", 8)
        self.check_goal(source, auto_bound_entry._program(["request"], memory, {}))
        memory.put(104, "int", 17)
        with self.assertRaises(subprocess.CalledProcessError):
            self.check_goal(source, auto_bound_entry._program(["request"], memory, {}))

    @entry_dependency_cache()
    def test_refutation_checks_the_entire_original_entry(self):
        source = r"""
Definition embeds (xs : list Z) : Prop :=
  exists left right, xs = (left ++ (7 :: 8 :: nil) ++ right)%list.
Definition request := exists xs : list Z,
  ~ ((“ xs = (1 :: 7 :: 3 :: nil) ” && “ embeds xs ” && emp) |-- “ False ”).
"""
        suffix = auto_entry_decide._entry_program(["request"], refute_ground=True)
        self.assertIn("TESPEC_ENTRY_UNSAT", self.check_goal(source, suffix))
        with self.assertRaises(subprocess.CalledProcessError):
            self.check_goal(source.replace("7 :: 3", "7 :: 8"), suffix)
