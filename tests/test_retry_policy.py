"""A declaration can block a repeated tactic, never certify an original goal."""

import json
import subprocess
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from spectest.proof_credits import ProofCredits
from spectest.resource_relation import Residuals
from spectest.retry_policy import retry_budget
from tests.test_declaration_footprint import CLOSED, transcript
from tools.benchmark.declaration_footprint import program


FOREIGN = transcript("Axioms:\nLibrary.unchecked : Prop\n")


class RetryPolicyTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        goal = Path(tmp.name) / "Goal.v"
        goal.write_text("Definition p := True.\nModule Type VC_Correct.\n"
                        "Axiom proof_of_p : p.\nEnd VC_Correct.\n")
        self.raw = goal.read_bytes()
        self.sha = sha256(self.raw).hexdigest()
        vc = dict(files=dict(goal=str(goal)), immutable_sha256=dict(goal=self.sha),
                  target_layout={}, coq_dependencies=[dict(module="Library")])
        path = goal.with_suffix(".json")
        path.write_text(json.dumps(vc))
        self.case = dict(id="call", vc=dict(vc, manifest=str(path)))
        self.record = dict(check_mode="exact", layout={}, vc=dict(kind="return", proof_roots=["p"]))
        self.batch = Residuals(self.case, 9000)
        self.prior = self.batch.defer(self.record, dict(
            status="UNKNOWN", original_decision=dict(proof=dict(reason="timeout"))))
        self.credits = ProofCredits(9000)
        self.credits.balance_ms = 9000

    def test_identity_cannot_certify_or_refute(self):
        def compile_original(vc, guard, raw, suffix, deadline, *, compiler_evidence):
            self.assertEqual((vc, guard, raw), (self.case["vc"], None, self.raw))
            self.assertEqual(suffix, program(["p"], {}))
            self.assertEqual(deadline, 3.25)
            compiler_evidence["sha256"] = "compiler"
            return FOREIGN

        with patch("spectest.auto_decide._compile_original", side_effect=compile_original), \
             patch("spectest.retry_policy.monotonic_ns", side_effect=[10**9, 2*10**9]), \
             patch("spectest.auto_decide.prove_original_batch") as retry:
            self.batch.resume(self.credits, 1)
        retry.assert_not_called()
        self.assertEqual(self.prior, dict(status="UNKNOWN", original_decision=dict(proof=dict(
            reason="timeout", credit_attempt=dict(
                reason="original_statement_outside_policy", root="p", budget_ms=9000,
                compiler_sha256="compiler", goal_sha256=self.sha, outside=["Library.unchecked"])))))

    def test_ambiguous_or_permitted_audit_retries_only_with_unspent_time(self):
        def compile_original(*args, compiler_evidence):
            compiler_evidence["sha256"] = "compiler"
            if isinstance(log, Exception):
                raise log
            return log

        for log in (transcript(CLOSED), transcript("Axioms:\nclassic : Prop\n"),
                    transcript("Axioms:\nOther.classic : Prop\n"),
                    transcript("Axioms:\nother : Prop\nTheory:\nType-in-Type\n"),
                    FOREIGN + FOREIGN, FOREIGN.split("TESPEC_LOCATE ")[0],
                    subprocess.TimeoutExpired("coqc", 2)):
            with self.subTest(log=str(log)[:60]):
                credits = ProofCredits(9000)
                credits.balance_ms = 9000
                with patch("spectest.auto_decide._compile_original", side_effect=compile_original), \
                     patch("spectest.retry_policy.monotonic_ns", side_effect=[0, 1_500_000_001]), \
                     patch("spectest.auto_decide.prove_original_batch", return_value=[None]) as retry:
                    self.batch.resume(credits, 1)
                self.assertEqual(retry.call_args.args, (self.case, [self.record], 7499))
                self.assertEqual(self.prior["original_decision"]["proof"]["credit_attempt"],
                                 dict(budget_ms=9000))

    def test_no_probe_for_other_routes_or_unbound_inputs(self):
        gaps = self.batch.pending
        with patch("spectest.auto_decide._compile_original") as compiler:
            for limit in (0, 1000, 7999):
                self.assertEqual(retry_budget(self.case, gaps, limit, [{}]), limit)
            for obj, change in (
                (self.case, {"auto_guard_recheck": {"guard": 1}}),
                (self.case["vc"], {"coq_dependencies": []}),
                (self.record, {"layout": {"different": True}}),
                (self.record["vc"], {"proof_roots": ["p", "q"]}),
                (self.record["vc"], {"proof_roots": ["q"]}),
                (self.prior["original_decision"]["proof"], {"reason": "batch_open_root"}),
            ):
                with patch.dict(obj, change):
                    retry_budget(self.case, gaps, 9000, [{}])
            with patch("spectest.goal_module.worth_sharing", return_value=True):
                retry_budget(self.case, gaps, 9000, [{}])
            with patch("spectest.retry_policy.checked_sizes", return_value={"layout": 4}):
                retry_budget(self.case, gaps, 9000, [{}])
            Path(self.case["vc"]["files"]["goal"]).write_bytes(self.raw + b"\n")
            retry_budget(self.case, gaps, 9000, [{}])
        compiler.assert_not_called()

    def test_exhausted_credit_does_not_restart_a_deadline(self):
        with patch("spectest.auto_decide._compile_original", return_value=transcript(CLOSED)), \
             patch("spectest.retry_policy.monotonic_ns", side_effect=[0, 9*10**9]), \
             patch("spectest.auto_decide.prove_original_batch") as retry:
            self.batch.resume(self.credits, 1)
        retry.assert_not_called()
        self.assertEqual(self.prior["status"], "UNKNOWN")
        self.assertEqual(self.prior["original_decision"]["proof"]["credit_attempt"],
                         dict(reason="group_budget_exhausted_before_start", budget_ms=9000))
