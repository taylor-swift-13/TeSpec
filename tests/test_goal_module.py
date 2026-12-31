"""A declaration object may be shared. Every proof must still check its own root."""

import json
import os
import shutil
import subprocess
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from spectest import coq_objects, goal_module
from spectest.auto_decide import _proof_units, prove_original_batch
from spectest.certificates import goal_interface
from spectest.core import _coq_dependency_code, bundled_qcip_root
from spectest.errors import JobError
from spectest.heap_encoding import Unsupported

SOURCE = b"""From Coq Require Import ZArith.
Local Open Scope Z_scope.
Definition aux := 2.
Definition first_goal := aux + 1 = 3.
Definition second_goal := aux = 7.
Module Type VC_Correct.
Axiom proof_of_first_goal : first_goal.
Axiom proof_of_second_goal : second_goal.
End VC_Correct.
"""


class GoalModuleTests(unittest.TestCase):
    def test_only_generated_spines_are_eligible(self):
        def parse(data):
            return goal_module.eligible(data, "Example", ["first_goal"])

        self.assertIn("Local Open Scope Z_scope.", parse(SOURCE).header)
        for change in (
            b"Check nat.", b"Import M.", b"Local Open Scope nat_scope.",
            b"Definition aux := 7.", b'Definition v := 1 where "X" := 1.',
        ):
            self.assertIsNone(parse(SOURCE.replace(b"Module Type", change + b" Module Type")))
        self.assertIsNone(parse(SOURCE.replace(b" : first_goal.", b" : second_goal.")))
        self.assertIsNone(parse(SOURCE + b"Check nat."))
        self.assertIsNone(parse(SOURCE.replace(b"Definition first_goal", b"Definition other")))

    def test_interface_cannot_hide_a_definition_behind_an_assumption(self):
        source = """Definition r := Prop.
Definition proof_of_r := True.
Module Type VC_Correct.
Axiom proof_of_r : r.
Axiom proof_of_proof_of_r : proof_of_r.
End VC_Correct.
"""
        with self.assertRaisesRegex(JobError, "shadows"):
            goal_interface(source)

    def test_split_units_keep_the_group_deadline(self):
        budget = goal_module.GroupBudget(2)
        records = [{"vc": {"proof_roots": [f"root_{i}"]}} for i in range(258)]
        with patch("spectest.auto_decide.time.monotonic", return_value=1):
            units = _proof_units(records, [range(257), [257]], 20000, budget)
            _, _, first = next(units)
            self.assertEqual(first + budget.share(10), 26)
            _, _, split = next(units)
            self.assertEqual(split + budget.adjustment(), 26)
            _, _, last = next(units)
            self.assertEqual(last + budget.adjustment(), 16)

    def test_masking_does_not_confuse_strings_with_nested_comments(self):
        for text in ('"(*""*)"', '(* " (* *)\n . *)', '"é\n*)"', '(* x *)""(* y *)'):
            t = 'A.' + text + 'B.'
            self.assertEqual(_coq_dependency_code(t),
                             'A.' + ''.join('\n' if c == '\n' else ' ' for c in text) + 'B.')
        for t in ('(* unclosed', '(* (* *)', '"a""'):
            with self.assertRaises(JobError):
                _coq_dependency_code(t)

    def test_resolution_is_checked_at_each_use(self):
        mod = goal_module.eligible(SOURCE, "Example", ["first_goal"])
        text = b"Example.first_goal Example.first_goal"
        glob = "R0:17 Example <> first_goal def\nR19:36 Example <> first_goal def\n"
        mod.audit(text, glob)
        for changed in (glob.splitlines()[0], glob.replace(" Example ", " Other ", 1),
                        glob.replace("R19", "R18"), glob.replace("first_goal", "second_goal")):
            with self.assertRaises(Unsupported):
                mod.audit(text, changed)

    def test_shared_load_cannot_increase_total_budget(self):
        for n in (1, 2, 7):
            budget = goal_module.GroupBudget(n)
            rebate = budget.share(12)
            self.assertAlmostEqual(20 + rebate + (n - 1) * (20 - budget.debit), 20 * n)
            self.assertEqual(budget.adjustment(), rebate)
            self.assertEqual(budget.share(12), 0)
            budget.index = 1
            self.assertEqual(budget.adjustment(), -budget.debit)
            self.assertEqual(budget.share(12), 0)

    def test_independent_proofs_and_changed_declarations(self):
        cc = shutil.which(os.environ.get("COQC", "coqc"))
        if not cc or "version 8.20.1" not in subprocess.check_output([cc, "-v"], text=True):
            self.skipTest("requires the QCP Coq 8.20.1 environment")

        with (TemporaryDirectory() as tmp, coq_objects.entry_dependency_cache(),
              patch.object(goal_module, "worth_sharing", return_value=True)):
            source = Path(tmp, "Subject.v")
            meta = Path(tmp, "manifest.json")
            for data, solved in ((SOURCE, (0, 2)), (SOURCE.replace(b":= 2.", b":= 7."), (1,))):
                source.write_bytes(data)
                manifest = {
                    "manifest": str(meta), "target_layout": {},
                    "files": {"goal": str(source)}, "qcip_root": str(bundled_qcip_root()),
                    "immutable_sha256": {"goal": sha256(data).hexdigest()},
                    "coq_dependencies": [], "generated_coq_dependencies": [],
                    "runtime_dependencies": [],
                }
                meta.write_text(json.dumps(manifest))
                records = [
                    {"layout": {}, "check_mode": "exact", "vc": {"proof_roots": [root], "kind": k}}
                    for k, root in (("safety", "first_goal"), ("safety", "second_goal"),
                                    ("return", "first_goal"))
                ]
                notes = [{}, {}, {}]
                results = prove_original_batch({"vc": manifest}, records, 20000, diagnostics=notes)
                self.assertEqual(tuple(i for i, r in enumerate(results) if r), solved, notes)
                for i in solved:
                    proof = results[i]
                    self.assertEqual(proof["proof_roots"], records[i]["vc"]["proof_roots"])
                    self.assertEqual(proof["assumptions"], [])
                    self.assertEqual(proof["compiler"]["declarations"]["reused"], i == 2)
                    self.assertIn("Subject.", proof["proof_program"])
