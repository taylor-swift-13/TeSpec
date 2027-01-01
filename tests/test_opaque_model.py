"""A transfer countermodel is separate evidence, never an input verdict."""

import os
import shutil
import subprocess
import tempfile
import time
import unittest
from copy import deepcopy
from pathlib import Path

from spectest.core import bundled_qcip_root
from tools.benchmark import opaque_model as model


HEADER = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
"""
RULES = """Parameter Whole : Z -> Z -> Assertion.
Parameter Piece : Z -> Assertion.
Parameter Token : Assertion.
Axiom borrow : forall i j, Whole i j |-- Token ** Piece i.
Axiom restore : forall i j, Piece i ** Token |-- Whole i j.
"""


def vc(body):
    return (f"Definition test_goal := {body}.\n"
            "Module Type VC_Correct. Axiom proof_of_test_goal : test_goal. End VC_Correct.\n")


class OpaqueModelTests(unittest.TestCase):
    def test_read_the_signature_instead_of_listing_laws(self):
        raw = RULES + '(* Axiom bogus : False. *) Definition s := "Parameter extra : Assertion.".'
        signature = model.interface(raw.encode())
        self.assertEqual(signature["Parameter"], ["Whole", "Piece", "Token"])
        self.assertEqual(signature["Axiom"], ["borrow", "restore"])
        for extra in ("Parameter Whole : Assertion.", "Parameter size : Z.",
                      "Axioms A B : True.", "Theorem extra : False. Admitted."):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                model.interface((RULES + extra).encode())
        with self.assertRaises(ValueError):
            model.program(signature, "test_goal", ["M.x. Admitted"])

    def test_only_imported_arguments_in_this_goal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Args.v"
            path.write_text("Parameter x : Z. Parameter hidden : Z.")
            dep = dict(staged=str(path), module="Args", sha256=model.sha(path))

            def resolve(body, deps):
                return model.parameters(vc(body).encode(), "test_goal", ["Whole"], deps)

            self.assertIsNone(resolve('True (* Whole x *)', [dep]))
            self.assertEqual(resolve("Whole x 3", [dep]), ["Args.x"])
            with self.assertRaises(ValueError):
                resolve("exists (x : Z), Whole x 3", [dep])
            with self.assertRaises(ValueError):
                resolve("Whole x 3", [dep, dict(dep, module="Other")])
            path.write_text("Parameter x : Z.")
            with self.assertRaises(ValueError):
                resolve("Whole x 3", [dep])

    def test_check_original_goals_assumptions_and_cohort(self):
        report = model.read(model.DATA / "conditions-opaque.json")
        ledger = model.read(model.DATA / "conditions-rejections.json")
        model.audit(report, ledger)

        def reject(edit):
            changed = deepcopy(report)
            edit(changed)
            with self.assertRaises(ValueError):
                model.audit(changed, ledger)

        reject(lambda r: r["inputs"].pop())
        reject(lambda r: r["inputs"].append(r["inputs"][0]))
        reject(lambda r: r["assumptions"].append("untrusted"))
        reject(lambda r: r["interface"]["Axiom"].pop())
        reject(lambda r: r.update(verdict_changes=1))
        for field in report["inputs"][0]:
            with self.subTest(field=field):
                reject(lambda r: r["inputs"][0].update({field: "changed"}))

    def test_kernel_rejects_introduction_from_an_inhabited_premise(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output([compiler, "-v"], text=True):
            self.skipTest("requires QCP Coq 8.20.1")
        manifest = dict(files={"goal": "Tokens.v"}, coq_dependencies=[],
                        generated_coq_dependencies=[], runtime_dependencies=[],
                        qcip_root=os.environ.get("TESPEC_TEST_RUNTIME") or str(bundled_qcip_root()))

        def replay(rules, premise="Whole i 2 ** emp"):
            source = HEADER + rules + "\n" + vc(f"exists i : Z, ~ (({premise}) |-- “ False ”)")
            script = model.program(model.interface(rules.encode()), "test_goal", [])
            log = model._compile_original(manifest, None, source.encode(), script, time.monotonic() + 60)
            model._verified_assumptions(log, 3)

        replay(RULES)
        with self.assertRaises(subprocess.CalledProcessError) as failed:
            replay(RULES + "Axiom seed : emp |-- Token.")
        self.assertIn(b"no empty resource premise", failed.exception.stderr)
        with self.assertRaises(subprocess.CalledProcessError) as failed:
            replay(RULES, "emp")
        self.assertIn(b"entry lacks a required resource", failed.exception.stderr)
