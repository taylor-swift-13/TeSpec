"""A declaration can block a repeated tactic, never certify an original goal."""

import json
import subprocess
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from spectest import auto_bound_entry, auto_decide, retry_policy
from spectest.concrete_memory import Memory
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

    def test_only_reachable_signals_schedule_a_probe(self):
        dep = self.case["vc"]["coq_dependencies"][0]
        path = Path(self.case["vc"]["manifest"]).with_name("Library.v")
        path.write_text("Parameter token : Prop.\nDefinition indirect := token.\n"
                        "Definition weight := (1.0)%R.\nDefinition unrelated := True.\n")
        dep.update(staged=str(path), sha256=sha256(path.read_bytes()).hexdigest())
        for term in ("token", "indirect", "weight", "unrelated"):
            raw = f"Definition p := {term}.\n".encode()
            self.assertEqual(retry_policy._at_risk(self.case["vc"], raw, "p"), term != "unrelated")
        self.assertTrue(retry_policy._at_risk({}, b"Definition p := (0.0)%R.\n", "p"))

    def test_initial_probe_reports_the_exact_root_and_earns_no_credit(self):
        def compile_original(vc, guard, raw, suffix, deadline, *, compiler_evidence):
            self.assertEqual(suffix, program(["p"], {}))
            compiler_evidence["sha256"] = "compiler"
            return FOREIGN

        with patch.object(retry_policy, "_at_risk", return_value=True), \
             patch.object(auto_decide, "_compile_original", side_effect=compile_original) as compile_vc, \
             patch("spectest.auto_decide_negative.refute_original_decide", return_value=None):
            self.batch.discharge(credits=self.credits)
        compile_vc.assert_called_once()
        self.assertEqual(self.prior["status"], "UNKNOWN")
        proof = self.prior["original_decision"]["proof"]
        self.assertEqual(proof["reason"], "original_statement_outside_policy")
        self.assertEqual((proof["root"], proof["outside"]), ("p", ["Library.unchecked"]))
        self.assertEqual(proof["preflight"]["audit_sha256"], sha256(FOREIGN.encode()).hexdigest())
        self.assertLessEqual(proof["preflight"]["cost_ms"], self.credits.events[0]["cost_ms"])
        self.assertEqual(self.credits.events[0]["saved_ms"], 0)

    def test_inconclusive_probe_keeps_original_deadline_and_proof(self):
        for outcome in (transcript(CLOSED), FOREIGN + FOREIGN, subprocess.TimeoutExpired("coqc", 1)):
            with self.subTest(outcome=str(outcome)[:30]), \
                 patch.object(retry_policy, "_at_risk", return_value=True), \
                 patch.object(retry_policy, "monotonic_ns", return_value=10**9), \
                 patch.object(auto_decide, "_compile_original",
                              side_effect=[outcome, transcript(CLOSED)]) as compile_vc:
                result = auto_decide.check_original_decision(self.case, self.record, 10.)
                self.assertEqual(result["certificate"], "KERNEL_CHECKED")
                self.assertEqual([c.args[4] for c in compile_vc.call_args_list], [3.25, 10.])

    def test_blocked_entry_keeps_alternative_native_match(self):
        memory = Memory.from_binding(32, [])
        case = dict(self.case, generated_inputs=[], arguments={}, type_bindings={}, spec=None,
                    target_layout={}, preconditions=[dict(goal="p")])
        execute = Mock(return_value=dict(case, status="PASS", precondition_result="SAT",
                                        instance=dict(entry_branch=1, initial_memory=[])))
        candidate = (None, [], memory)
        blocked = retry_policy.StatementOutsidePolicy(
            dict(reason="original_statement_outside_policy", preflight=dict(cost_ms=2)))
        with patch.object(auto_bound_entry, "_eligible", return_value=True), \
             patch.object(auto_bound_entry, "_check", side_effect=blocked), \
             patch("spectest.auto_entry_decide.decide_entry") as reject:
            result = auto_bound_entry._admit(case, (execute, Path("."), candidate, [candidate]), 9000)
        reject.assert_not_called()
        self.assertEqual(result["entry_match"]["status"], "MATCHED")
        self.assertEqual(result["entry_match"]["attempts"][-1]["reason"], "native_exact_bound_heap")

    def test_unavailable_entry_is_charged_without_refund_or_refutation(self):
        native = dict(results=[dict(self.case, generated_inputs=[], status="UNKNOWN")], summary={})
        candidate = (None, [], Memory.from_binding(32, []))
        pending = {"call": (Mock(), Path("."), candidate, [])}
        blocked = retry_policy.StatementOutsidePolicy(
            dict(reason="original_statement_outside_policy", preflight=dict(cost_ms=2)))
        with patch.object(auto_bound_entry, "_eligible", return_value=True), \
             patch.object(auto_bound_entry, "_check", side_effect=blocked), \
             patch.object(auto_bound_entry, "_write_resolved_binds"), \
             patch("spectest.auto_entry_decide.decide_entry") as reject, \
             patch("time.monotonic_ns", return_value=0), \
             patch("spectest.proof_credits.monotonic_ns", return_value=2_000_001):
            result = auto_bound_entry.admit_entries(native, pending, 9000, Path("."), credits=self.credits)
        reject.assert_not_called()
        self.assertEqual(result["results"][0]["entry_match"]["status"], "UNKNOWN")
        event, = self.credits.events
        self.assertEqual((event["phase"], event["cost_ms"], event["saved_ms"]), ("entry", 3, 0))

    def test_late_audit_or_limited_budget_cannot_suppress_search(self):
        with patch.object(retry_policy, "_at_risk", return_value=True), \
             patch.object(retry_policy, "_probe", return_value={"reason": "outside"}) as probe, \
             patch.object(retry_policy, "monotonic_ns", side_effect=[10**9, 10**9, 3_250_000_001]):
            retry_policy.preflight(self.case, self.record, 8.99)
            probe.assert_not_called()
            retry_policy.preflight(self.case, self.record, 10.)
            probe.assert_called_once()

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
