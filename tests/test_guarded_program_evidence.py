"""Guarded replay publishes only positive kernel receipts for the intended VC."""
import json
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from spectest.auto_vc import path_record

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "tools/benchmark"), *sys.path]):
    from replay_guarded_auto import LEGACY_TERM_REASON, kernel_evidence


class GuardedProgramEvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        native = [dict(status="UNKNOWN", proof_roots=[name], kind="entailment")
                  for name in ("p", "neighbor")]
        executor = folder / "executor.json"
        executor.write_text(json.dumps({"spec_test": {"vc_results": native}}))
        manifest = folder / "manifest.json"
        manifest.write_text("{}")
        goal = "1" * 64
        self.item = dict(status="VALID", certificate="KERNEL_CHECKED", vc_index=0,
                         decision_backend="auto-decide", reason="original_decide_kernel_checked")
        self.case = dict(
            vc=dict(manifest=str(manifest), immutable_sha256={"goal": goal}),
            target_layout={}, stdout=str(executor), vc_results=[{"auto_decision": self.item}],
            auto_route={"executor_sha256": sha256(executor.read_bytes()).hexdigest()},
        )
        script = "Lemma checked_0 : p. Proof. unfold p. exact I. Qed."
        self.proof = dict(self.item, supported=True, goal_sha256=goal, proof_roots=["p"],
                          manifest_sha256=sha256(manifest.read_bytes()).hexdigest(),
                          proof_program=script, proof_program_sha256=sha256(script.encode()).hexdigest(),
                          compiler={"sha256": "2" * 64}, assumptions=[], input=path_record({}, native[0]))

    def check(self, **overrides):
        proof = dict(self.proof, **overrides)
        digest = sha256(json.dumps(proof).encode()).hexdigest()
        self.item["sha256"] = digest
        return kernel_evidence(self.case, self.item, proof, ["p"], digest)

    def test_current_program_and_batch_do_not_promote_neighbors(self):
        detail = self.check()
        self.assertEqual(detail["proof_program_sha256"], self.proof["proof_program_sha256"])
        self.assertEqual(self.check(batch_roots=["neighbor", "p"]), detail)
        for change in (dict(batch_roots=["p", "foreign"]), dict(batch_roots=["neighbor"]),
                       dict(proof_roots=["neighbor"]), dict(proof_roots=["p", "neighbor"])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.check(**change)

    def test_reject_substituted_program_context_and_outer_receipt(self):
        for change in (dict(goal_sha256="3" * 64), dict(proof_program="another program"),
                       dict(assumptions=["external"]), dict(proof_terms={"p": "I"}),
                       dict(manifest_sha256="4" * 64), dict(vc_index=1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.check(**change)
        self.check()
        with self.assertRaises(ValueError):
            kernel_evidence(self.case, self.item, self.proof, ["p"], "9" * 64)
        self.case["auto_route"]["executor_sha256"] = "a" * 64
        with self.assertRaises(ValueError):
            self.check()

    def test_historical_terms_have_exact_root_set_and_distinct_shape(self):
        item = dict(status="VALID", certificate="KERNEL_CHECKED", vc_index=0,
                    reason=LEGACY_TERM_REASON)
        proof = dict(item, proof_roots=["p"], proof_terms={"p": "I"},
                     goal_sha256=self.proof["goal_sha256"])
        detail = kernel_evidence(self.case, item, proof, ["p"], "9" * 64)
        self.assertEqual(detail, {"proof_terms": {"p": {"coq": "I", "sha256": sha256(b"I").hexdigest()}}})
        for change in (dict(proof_terms={"q": "I"}), dict(proof_program="mixed"),
                       dict(proof_terms={"p": ""}), dict(status="INVALID")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                kernel_evidence(self.case, item, dict(proof, **change), ["p"], "9" * 64)
