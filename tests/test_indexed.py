"""Only the same heap, checked index and whole witness may prove a view."""

import os
import shutil
import subprocess
import time
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from spectest import auto_decide
from spectest.auto_bound_entry import bound_post_program
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_indexed import projectors, proposals
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root


class Indexed(unittest.TestCase):
    def test_select_visible_consequences(self):
        rules = projectors([
            ("View.size", "forall p l, live p l |-- “ Zlength l = 2 ”"),
            ("View.keep", "live p l |-- live p l"),
            ("View.forge. Abort.", "live p l |-- “ False ”"),
        ])
        self.assertIn("use View.size", rules)
        self.assertNotIn("keep", rules)
        self.assertNotIn("Abort", rules)
        self.assertEqual(proposals({"r": "emp |-- emp"}, rules), ("", set()))

    def test_checked_indices_and_frames(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
                [compiler, "-v"], text=True):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        header = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
"""
        library = (header + """
Definition live (p n:Z) (l:list Z) := IntArray.full p n l.
Lemma extent : forall p n l, live p n l |-- “ Zlength l = n ”.
Proof. intros. apply IntArray.full_Zlength. Qed.
Global Opaque live.
""").encode()
        src = "forall xs, live 8 3 xs |-- EX (ys : list Z), “ Zlength ys = 3 ” && live 8 3 ys"
        seg = ("forall xs i, i <= 6 -> 6 <= i -> IntArray.seg 8 2 i xs |-- "
               "EX (ys : list Z), “ Zlength ys = 4 ” && IntArray.seg 8 2 i ys ** "
               "IntArray.undef_seg 8 i 6")
        read = ("forall (xs:list Z) (i n:Z), 0 <= i < n -> "
                "(forall (k : Z), 0 <= k < n -> 0 < Znth k xs 0) -> "
                "IntArray.full 8 n xs |-- EX (ys:list Z), "
                "“ 0 < Znth i ys 0 ” && IntArray.full 8 n ys")
        cases = {
            "extent_known": src, "bad_extent": src.replace("ys = 3", "ys = 4"),
            "moved": src.replace("live 8 3 ys", "live 12 3 ys"),
            "difference": seg, "extra_space": seg.replace("8 i 6", "8 i 7"),
            "wrong_offset": seg.replace("ys = 4", "ys = 6"),
            "inside": read, "outside": read.replace("i < n", "i <= n"),
            "extra_owner": read + " ** (12 # Int |-> 1)",
            "wrong_read": read.replace("0 < Znth i", "0 = Znth i"),
        }
        raw = (header + "Require Import OpaqueView.\n" + "".join(
            f"Definition {name} := {body}.\n" for name, body in cases.items())).encode()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "OpaqueView.v"
            path.write_bytes(library)
            manifest = {
                "files": {"goal": "Goals.v"}, "qcip_root": str(bundled_qcip_root()),
                "coq_dependencies": [dict(module="OpaqueView", source=str(path), staged=str(path),
                                          sha256=sha256(library).hexdigest())],
                "generated_coq_dependencies": [], "runtime_dependencies": [],
            }
            roots = list(cases)
            imported = imported_tactics(manifest, raw, {"goal": "live(8,3,xs)"})
            self.assertIn("use OpaqueView.extent", imported)
            self.assertNotIn("Ltac forward_chain ", imported)
            def isolate(search, *args, **kwargs):
                self.assertIn("unshelve assign_indexed", search)
                return "timeout 2 (unshelve assign_indexed)"
            with patch.object(auto_decide, "fair_search", isolate):
                program = bound_post_program(roots, [], {}, {}, raw=raw, imported=imported)
            # Reinvest only the last pass. Move the entire indexed attempt
            # instead of invoking it twice inside the same root budget.
            with auto_decide.last_attempt():
                retry = bound_post_program(["inside"], [], {}, {}, raw=raw, imported=imported)
            statement = retry.split("Proof. unfold inside. ")[1].split("Qed.")[0]
            self.assertEqual(statement.count("unshelve assign_indexed"), 1)
            self.assertTrue(statement.startswith("first [solve [timeout 1 (unshelve assign_indexed)"))
            log = _compile_original(manifest, None, raw, auto_decide._batch_program(program, roots),
                                    time.monotonic() + 45)
            self.assertEqual(auto_decide._batch_roots(log, roots),
                             ["extent_known", "difference", "inside"])
            auto_decide._verified_assumptions(log, len(roots))
