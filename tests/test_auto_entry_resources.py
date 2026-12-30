"""Scope, admission and exact resource checks for execution-guided binding."""

import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from spectest import auto_bound_entry as entry
from spectest import core
from spectest.auto_decide import _verified_assumptions
from spectest.auto_job import _entry_scope
from spectest.auto_original_arm import _compile_original
from spectest.concrete_memory import Memory


class GroundAdmissionTests(unittest.TestCase):
    def test_closed_function_and_structural_data_take_different_paths(self):
        leaf = {"ctor": "Leaf", "args": []}
        function = {"rocq": "fun x : Z => x", "type": "Z -> Z"}
        self.assertTrue(entry._finite_data({"ctor": "Box", "args": [leaf, [[3], []]]}))
        self.assertFalse(entry._finite_data(function))
        self.assertFalse(entry._finite_data({"ctor": "Box", "args": [[function]]}))
        self.assertNotIn(
            "GroundRelations", entry._program(["root"], Memory(32), {}, finite=False)
        )

    def test_only_unique_compiled_recursive_imports_can_be_staged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def library(directory):
                folder = root / "SeparationLogic" / directory
                folder.mkdir(parents=True)
                (folder / "Helper.v").touch()
                return folder / "Helper.vo"

            library("Verification").touch()  # -Q needs its explicit namespace.
            obj = library("stdlib")
            self.assertIsNone(core._runtime_short_import("Helper", root))
            obj.touch()
            self.assertEqual(
                core._runtime_short_import("Helper", root), "SimpleC.StdLib.Helper"
            )
            library("auxlibs").touch()
            self.assertIsNone(core._runtime_short_import("Helper", root))

    def test_import_order_requires_distinct_commands_and_pinned_owners(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.c"
            providers = {
                name: {"source": name + ".v", "module": name, "sha256": name}
                for name in ("First", "Second")
            }
            audit = {
                "modules": providers,
                "issues": [{"reason": "ambiguous_predicate", "name": "valid"}],
                "predicates": {"valid": ["First.v", "Second.v"]},
            }
            case = {
                "generated_inputs": [],
                "generated_source": str(path),
                "memory_search": {"fixed": True},
                "vc": {"coq_dependencies": [dict(rec) for rec in providers.values()]},
            }

            def ordered(*groups):
                path.write_text(
                    "\n".join(f"/*@ Import Coq Require Import {g} */" for g in groups)
                )
                case["generated_source_sha256"] = core._sha256(path)
                return _entry_scope(case, audit)

            self.assertEqual(ordered("First", "Second"), {"valid": ["First", "Second"]})
            self.assertEqual(ordered("Second", "First"), {"valid": ["Second", "First"]})
            self.assertFalse(ordered("First Second"))
            self.assertFalse(ordered("First", "Second", "First"))
            case["vc"]["coq_dependencies"][1]["sha256"] = "changed"
            self.assertFalse(ordered("First", "Second"))

    def test_hidden_addresses_and_quantified_guard_checked_together(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        source = """
From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
Definition links (p n : Z) : Assertion :=
  EX xs : list Z, “ Zlength xs = n ” && PtrArray.full p n xs **
    IntArray.full (Znth 0 xs 0) 2 (3 :: 5 :: nil) **
    IntArray.full (Znth 1 xs 0) 1 (7 :: nil).
Definition root := exists p: Z,
  ~ ((“ p = 8192 ” &&
      “ forall i: Z, 0 <= i < 128 -> Z.rem i 8 < 8 ” &&
      links p 2) |-- “ False ”).
"""
        memory = Memory(32)
        for address, ctype, value in (
            (4096, "int", 3),
            (4100, "int", 5),
            (5000, "int", 7),
            (8192, "void*", 4096),
            (8196, "void*", 5000),
        ):
            memory.put(address, ctype, value)
        manifest = {
            "files": {"goal": "Entry.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(core.bundled_qcip_root()),
        }
        compiler_info = {}
        log = _compile_original(
            manifest,
            None,
            source.encode(),
            entry._program(["root"], memory, {}),
            time.monotonic() + 30,
            compiler_evidence=compiler_info,
        )
        _verified_assumptions(log, 1)
        self.assertEqual(
            set(compiler_info["proof_dependencies"]),
            {"GroundIntervals", "GroundRelations"},
        )
