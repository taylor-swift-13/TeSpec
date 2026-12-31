"""Path-local exit evidence and partial success in a shared Rocq process."""

import os
import shutil
import subprocess
import time
import unittest
from unittest.mock import patch

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import (
    _batch_program,
    _batch_roots,
    _verified_assumptions,
    checkpoint_width,
    prove_original_batch,
)
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root
from spectest.heap_encoding import Unsupported

_SOURCE = r"""From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.

(* Imported interfaces can export their own unrelated membership. *)
Definition In (_ : Z) (_ : Z) := False.

Definition transferred := forall (a b : Z),
  IntArray.undef_seg a 2 125 ** (a + 4) # Int |-> 9 **
  a # Int |-> 4 ** b # Int |-> 8
  |-- EX x : Z, EX ys : list Z, “ ys = (4 :: 9 :: nil)%list ” &&
      b # Int |-> 8 ** IntArray.full x 2 ys ** IntArray.undef_seg x 2 125.
Definition rejected := emp |-- “ (5 = 3) ” && emp.
Definition guard (x : Z) := x = 6 \/ x = 8.
Definition unreachable := forall x : Z, x = 7 -> guard x ->
  emp |-- “ (5 = 3) ” && emp.
Definition reachable := forall x : Z, x = 6 -> guard x ->
  emp |-- “ (5 = 3) ” && emp.
Definition accepted (i : Z) := 1 <= i < 6 /\ guard (i+2).
Definition last_point := emp |--
  “ (exists i, accepted i /\ (forall j, i < j < 6 -> ~ accepted j) /\ i = 4) \/
    (forall i, 1 <= i < 6 -> ~ accepted i) ” && emp.
Definition finite_image := emp |--
  “ (forall i, List.In i (0 :: 3 :: nil) <-> 0 <= i <= 4 /\ i mod 3 = 0) ” && emp.
"""

_CHECKS = r"""
Goal forall p : Z,
  IntArray.undef_seg p 1 3 ** p # Int |-> 4
  |-- EX x : Z, IntArray.full x 1 (4 :: nil) ** IntArray.undef_seg x 1 4.
Proof. Fail solve [guided_return]. Abort.
Goal emp |-- “ (forall i, List.In i (0 :: nil) <-> 0 <= i <= 4 /\ i mod 3 = 0) ” && emp.
Proof. Fail solve [guided_return]. Abort.
"""


class ExitCompositionTests(unittest.TestCase):
    def test_audit_requires_one_marker_per_root_in_source_order(self):
        roots = ["a", "b"]
        a = "TESPEC_BATCH 0 CHECKED\n"
        b = "TESPEC_BATCH 1 OPEN\n"
        self.assertEqual(_batch_roots(a + b, roots), ["a"])
        for broken in (a, a + a, b + a, a + b + a, a + b.replace("OPEN", "OTHER")):
            with self.assertRaises(Unsupported):
                _batch_roots(broken, roots)

    def test_positive_vc_requires_all_of_its_own_roots(self):
        rows = [
            {
                "layout": {},
                "check_mode": "exact",
                "vc": {"kind": "return", "proof_roots": roots},
            }
            for roots in (["a", "b"], ["c"], ["d"])
        ]
        notes = [{}, {}, {}]
        evidence = {"proof_roots": ["a", "c"], "batch_roots": ["a", "b", "c", "d"]}
        with patch(
            "spectest.auto_decide.check_original_decision", return_value=evidence
        ) as check:
            answers = prove_original_batch({}, rows, 1000, diagnostics=notes)
        self.assertEqual(check.call_count, 1)
        self.assertEqual(
            check.call_args.args[1]["vc"]["proof_roots"], evidence["batch_roots"]
        )
        self.assertIsNone(answers[0])
        self.assertEqual(notes[0]["reason"], "batch_open_root")
        self.assertEqual(answers[1]["proof_roots"], ["c"])
        self.assertEqual(answers[1]["status"], "VALID")
        self.assertIsNone(answers[2])

    def test_many_roots_are_checked_once_even_when_shared(self):
        roots = [f"r{i}" for i in range(10)]
        rows = [
            {"layout": {}, "check_mode": "exact",
             "vc": {"kind": "entailment", "proof_roots": subset}}
            for subset in (roots, roots[:2], ["r1", "r1"], ["r0", []])
        ]
        notes = [{} for _ in rows]
        with patch("spectest.auto_decide.check_original_decision",
                   return_value={"proof_roots": roots[:-1]}) as check:
            answers = prove_original_batch({}, rows, 1000, diagnostics=notes)
        self.assertEqual(check.call_count, 1)
        self.assertEqual(check.call_args.args[1]["vc"]["proof_roots"], roots)
        self.assertIsNone(answers[0])
        self.assertEqual(notes[0]["reason"], "batch_open_root")
        self.assertEqual(answers[1]["proof_roots"], roots[:2])
        self.assertEqual(notes[2:], [{"reason": "original_decide_roots"}] * 2)

    def test_partition_preserves_complete_queries_and_deadline(self):
        rows = [
            {"layout": {}, "check_mode": "exact",
             "vc": {"kind": "return", "proof_roots": subset}}
            for subset in (["a", "b"], ["b", "c"], ["d", "e"])
        ]
        with patch("spectest.auto_decide._ROOT_LIMIT", 3), patch(
            "spectest.auto_decide.check_original_decision",
            side_effect=[{"proof_roots": ["a", "b", "c"]}, {"proof_roots": ["d", "e"]}],
        ) as check:
            answers = prove_original_batch({}, rows, 1000)
        a, b = check.call_args_list
        self.assertEqual(a.args[1]["vc"]["proof_roots"], ["a", "b", "c"])
        self.assertEqual(b.args[1]["vc"]["proof_roots"], ["d", "e"])
        self.assertEqual(a.args[2], b.args[2])
        self.assertEqual([x["proof_roots"] for x in answers],
                         [r["vc"]["proof_roots"] for r in rows])

    def test_checkpoints_do_not_renew_or_erase_a_finished_object(self):
        rows = [
            {"layout": {}, "check_mode": "exact",
             "vc": {"kind": "entailment", "proof_roots": part}}
            for part in (["a", "b", "c"], ["b"], ["d"], ["e"], ["f"])
        ]
        notes = [{} for _ in rows]
        self.assertEqual(checkpoint_width(2500), 2)
        self.assertIsNone(checkpoint_width(1000))
        with patch("spectest.auto_decide.time.monotonic", side_effect=[0, 0.1, 1, 3]), patch(
            "spectest.auto_decide.check_original_decision",
            side_effect=[{"proof_roots": ["a", "b", "c"]}, subprocess.TimeoutExpired("coqc", 1)],
        ) as check:
            result = prove_original_batch({}, rows, 2500, diagnostics=notes)
        self.assertEqual([x.args[2] for x in check.call_args_list], [2.5, 2.5])
        self.assertEqual([x.args[1]["vc"]["proof_roots"] for x in check.call_args_list],
                         [["a", "b", "c"], ["d", "e"]])
        self.assertEqual([r and r["status"] for r in result],
                         ["VALID", "VALID", None, None, None])
        self.assertEqual([n.get("reason") for n in notes],
                         [None, None, "timeout", "timeout", "group_budget_exhausted_before_start"])

    def test_batch_lemma_order_is_audited_before_compilation(self):
        good = "Lemma checked_0 : a.\nProof. exact I. Qed.\n"
        for program in (good + good, good.replace(" : a", " : b"), good.replace("_0", "_1")):
            with self.assertRaises(Unsupported):
                _batch_program(program, ["a"])

    def test_kernel_checks_guards_and_every_owned_cell_in_a_mixed_batch(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        roots = [
            "transferred",
            "rejected",
            "unreachable",
            "reachable",
            "finite_image",
            "last_point",
        ]
        program = _batch_program(
            bound_post_program(roots, [], {}, {}, guided=True), roots
        )
        program = program.replace(
            "Definition checked_0 :=", _CHECKS + "Definition checked_0 :="
        )
        manifest = {
            "files": {"goal": "ExitComposition.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        log = _compile_original(
            manifest,
            None,
            _SOURCE.encode(),
            program,
            time.monotonic() + 35,
        )
        _verified_assumptions(log, len(roots))
        self.assertEqual(
            _batch_roots(log, roots),
            ["transferred", "unreachable", "finite_image", "last_point"],
        )
