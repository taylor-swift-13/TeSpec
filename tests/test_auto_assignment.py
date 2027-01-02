"""One existential environment must validate the entire original entailment."""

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
from spectest.auto_assignment import applicable, equations
from spectest.auto_bound_entry import bound_post_program
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root
from tests.test_auto_forward import _LIBRARY, _SOURCE


class Assignment(unittest.TestCase):
    def test_reuse_path_evidence_before_constructing_a_fresh_tuple(self):
        raw = "Definition guard := emp |-- EX (x : Z), “ x = 1 ” && emp.\n".encode()
        imported = "Ltac forward_chain := fail.\n"
        for cuts in ({"guard": "use_guard"}, {}):
            with patch("spectest.auto_path_guards.projections", return_value=("", cuts)):
                program = bound_post_program(
                    ["guard"], [], {}, {}, guided=True, imported=imported, raw=raw
                )
            proof = program.split("Lemma checked_0 : guard.")[1]
            self.assertEqual(proof.count("unshelve assign_resources"), 1)
            attempt = proof.index("unshelve assign_resources")
            if cuts:
                self.assertLess(proof.index("use_guard"), attempt)
            else:
                self.assertLess(attempt, proof.index("bound_post"))

    def test_schedule_requires_a_mixed_entailment(self):
        self.assertFalse(applicable("EX x, “ x = 1 ”"))
        self.assertFalse(applicable("p |-- EX x, q x"))
        self.assertTrue(applicable("p |-- EX x, “ r x ” && q x"))
        self.assertTrue(applicable("TT && emp |-- “ r ” && emp"))
        rules = equations([("side", ": P |-- Q"), ("advance", ": forall i, f i = i")])
        self.assertIn("step advance", rules)
        self.assertNotIn("step side", rules)

    def test_permutations_guards_and_incompatible_uses(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        heap = "(8 # Int |-> 7) ** (12 # Int |-> 7)"
        wanted = "(12 # Int |-> x) ** (8 # Int |-> x)"
        needs = f"EX (x : Z), “ pulse 5 2 29 ” && “ x = 7 ” && ({wanted})"
        cases = {
            "permuted": f"{heap} |-- {needs}",
            "inconsistent": f"(8 # Int |-> 6) ** (12 # Int |-> 7) |-- {needs}",
            "wrong_guard": f"{heap} |-- {needs.replace('x = 7', 'x = 6')}",
            "beyond_bound": f"{heap} |-- {needs.replace('2 29', '3 61')}",
            "unspent": f"{heap} |-- EX (x : Z), “ x = 7 ” && (8 # Int |-> x)",
            "spent_twice": f"(8 # Int |-> 7) |-- {needs.replace('12 #', '8 #')}",
            "cancelled": "False \\/ (TT && emp |-- “ pulse 5 2 29 ” && emp)",
            "nested": "forall a, pulse 5 2 a -> emp |-- EX (b : Z), “ b = a ” && “ pulse 5 2 b ” && emp",
            "no_mixing": (
                "(8 # Int |-> 7) |-- "
                "(EX (x : Z), “ x = 6 ” && (8 # Int |-> x)) || "
                "(EX (y : Z), “ y = 7 ” && (12 # Int |-> y))"
            ),
            "backtrack": (
                "(8 # Int |-> 7) |-- "
                "(EX (x : Z), “ x = 6 ” && (8 # Int |-> x)) || "
                "(EX (y : Z), “ y = 7 ” && (8 # Int |-> y))"
            ),
        }
        raw = _SOURCE + "".join(
            f"Definition {name} := {goal}.\n" for name, goal in cases.items()
        ).encode()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "TraceModel.v"
            path.write_bytes(_LIBRARY)
            manifest = {
                "files": {"goal": "Goals.v"},
                "coq_dependencies": [{
                    "module": "TraceModel", "source": str(path), "staged": str(path),
                    "sha256": sha256(_LIBRARY).hexdigest(),
                }],
                "generated_coq_dependencies": [],
                "runtime_dependencies": [],
                "qcip_root": str(bundled_qcip_root()),
            }
            roots = list(cases)
            imported = imported_tactics(manifest, raw, {"goal": "pulse(x,n,a)"})

            def isolate(search, *args, **kwargs):
                self.assertIn("unshelve assign_resources", search)
                return "timeout 3 (unshelve assign_resources)"

            with patch.object(auto_decide, "fair_search", isolate):
                program = bound_post_program(roots, [], {}, {}, raw=raw, imported=imported)
            log = _compile_original(
                manifest, None, raw, auto_decide._batch_program(program, roots),
                time.monotonic() + 45,
            )
            self.assertEqual(
                auto_decide._batch_roots(log, roots),
                ["permuted", "cancelled", "nested", "backtrack"],
            )
            auto_decide._verified_assumptions(log, len(roots))

    def test_successor_steps_preserve_read_bounds_and_share_the_frame(self):
        from tests.test_pure_fibers import HEADER, LIBRARY

        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        theory = LIBRARY + r"""
Definition inspected (xs : list Z) (n : Z) :=
  forall k, 0 <= k < n -> Znth k xs 0 <> 0.
Definition accepted (n i : Z) := recorded n i.
Definition processed (n i : Z) := accepted n i.
Lemma accept : forall n i, recorded n i -> accepted n i.
Proof. unfold accepted. auto. Qed.
Lemma finish : forall n i, accepted n i -> processed n i.
Proof. unfold processed. auto. Qed.
Global Opaque accepted processed.
"""
        step = """forall (xs : list Z) (i : Z), 0 <= i -> i < Zlength xs ->
          inspected xs i -> Znth i xs 42 <> 0 ->
          8 # Int |-> i |-- EX j : Z, “ inspected xs (j + 1) ” && 8 # Int |-> j"""
        chain = """forall (xs : list Z) (i : Z), limits (Zlength xs) i ->
          emp |-- “ processed (Zlength xs) (i + 1) ” && emp"""
        cases = {
            "extend_index": step,
            "outside": step.replace("i < Zlength", "i <= Zlength"),
            "moved": step.replace("&& 8 #", "&& 12 #"),
            "three_steps": chain,
            "no_limit": chain.replace("limits (Zlength xs) i ->", ""),
        }
        roots = list(cases)
        raw = (HEADER + "Require Import Facts.\n" + "".join(
            f"Definition {name} := {body}.\n" for name, body in cases.items()
        )).encode()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "Facts.v"
            path.write_text(theory)
            dep = dict(module="Facts", source=str(path), staged=str(path),
                       sha256=sha256(path.read_bytes()).hexdigest())
            manifest = dict(files={"goal": "Goals.v"}, coq_dependencies=[dep],
                            generated_coq_dependencies=[], runtime_dependencies=[],
                            qcip_root=str(bundled_qcip_root()))
            imported = imported_tactics(manifest, raw, {
                "path": "limits(n,i)", "goal": "EX j processed(n,j) && accepted(n,j) && recorded(n,j)"
            })

            def isolate(search, *args, **kwargs):
                self.assertIn("unshelve assign_premises", search)
                return "timeout 1 (unshelve assign_premises)"

            with patch.object(auto_decide, "fair_search", isolate):
                program = bound_post_program(roots, [], {}, {}, raw=raw, imported=imported)
            log = _compile_original(
                manifest, None, raw, auto_decide._batch_program(program, roots),
                time.monotonic() + 45,
            )
            auto_decide._verified_assumptions(log, len(roots))
            self.assertEqual(auto_decide._batch_roots(log, roots), ["extend_index", "three_steps"])
