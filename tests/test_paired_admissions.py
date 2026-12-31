"""A reusable admission needs two independently attributable receipts."""

import json
import tempfile
import unittest
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import paired_admissions as audit


class PairingTests(unittest.TestCase):
    def setUp(self):
        self.owner = audit.Receipt(
            "p", "inline", "inline", False, "a" * 64, "data", True
        )
        self.user = replace(self.owner, arm="modular", shared=True)

    def test_owner_may_follow_consumer_and_each_owner_counts(self):
        pair = audit.reconcile([self.user, self.owner], {"p"})
        self.assertEqual(pair["proof_requests"], 2)
        self.assertEqual(pair["proof_compilations"], 1)
        self.assertEqual(pair["owners_inline"], 1)
        self.assertEqual(pair["consumers_modular"], 1)
        self.assertEqual(pair["both_admitted"], 1)
        repeated = audit.reconcile(
            [self.owner, self.user, replace(self.owner, name="q")], {"p", "q"}
        )
        self.assertEqual(repeated["request_keys"], 1)
        self.assertEqual(repeated["proof_compilations"], 2)
        self.assertEqual(repeated["ambiguous_input_reuses"], 1)
        self.assertEqual(repeated["both_admitted"], 0)

    def test_different_keys_may_compile_independently(self):
        other = replace(
            self.user, owner="modular", shared=False, request="a" * 63 + "b"
        )
        counts = audit.reconcile([self.owner, other], {"p"})
        self.assertEqual(counts["proof_compilations"], 2)
        self.assertEqual(counts["reused_requests"], 0)

    def test_missing_owner_mixed_evidence_and_duplicate_fail_closed(self):
        for records in [
            [self.user],
            [self.owner, replace(self.user, request="a" * 63 + "b")],
            [self.owner, replace(self.user, evidence="different")],
            [self.owner, replace(self.user, owner="modular", shared=False)],
            [self.owner, self.user, self.user],
        ]:
            with self.subTest(records=records), self.assertRaises(ValueError):
                audit.reconcile(records, {"p"})

    def test_same_key_alone_does_not_establish_both_admissions(self):
        for user, confirmed in [
            (replace(self.user, admitted=False), {"p"}),
            (replace(self.user, name="q"), {"p", "q"}),
            (self.user, set()),
        ]:
            counts = audit.reconcile([self.owner, user], confirmed)
            self.assertEqual(counts["reused_requests"], 1)
            self.assertEqual(counts["both_admitted"], 0)

    def test_rejections_do_not_create_proof_receipts(self):
        counts = Counter()
        case = {
            "entry_match": {
                "status": "UNKNOWN",
                "attempts": [{"reason": "compiler_rejected"}, {"reason": "timeout"}],
            }
        }
        items = list(audit.receipts(case, "inline", None, "f", None, counts))
        self.assertFalse(items)
        self.assertEqual(
            counts, {"compiler_rejections": 1, "attempts_without_proof": 2}
        )
        case["entry_match"] = {
            "status": "MATCHED",
            "attempts": [{"reason": "exact_bound_heap"}],
        }
        with self.assertRaisesRegex(ValueError, "missing entry certificate"):
            list(audit.receipts(case, "inline", None, "f", None, counts))


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        source = self.dir / "original.c"
        source.write_text("int f(void);")
        goal = self.dir / "input_goal.v"
        goal.write_text(
            "Module Type VC_Correct. Axiom proof_of_pre : pre. End VC_Correct."
        )
        manifest = self.dir / "manifest.json"
        manifest.write_text(
            json.dumps(
                {
                    "case_id": "p",
                    "function": "f",
                    "source": str(source),
                    "target_layout": {},
                    "files": {"goal": str(goal)},
                    "immutable_sha256": {"goal": audit.sha(goal)},
                    "residual_goals": ["proof_of_pre"],
                    "qcip_root": str(self.dir),
                    "coq_dependencies": [],
                    "generated_coq_dependencies": [],
                    "runtime_dependencies": [],
                }
            )
        )
        prelude = patch.object(audit, "_check_runtime_prelude", return_value="pinned")
        prelude.start()
        self.addCleanup(prelude.stop)
        program = "eval unfold pre in pre. Print Assumptions checked_0."
        self.compiler = {
            "version": "test",
            "path": str(source),
            "sha256": audit.sha(source),
            "qcp_prelude_object_sha256": "pinned",
            "paired_entry": {
                "request_sha256": "a" * 64,
                "owner": "inline",
                "shared": False,
            },
        }
        self.proof = {
            "supported": True,
            "certificate": "KERNEL_CHECKED",
            "decision_backend": "auto-decide",
            "goal_sha256": audit.sha(goal),
            "manifest_sha256": audit.sha(manifest),
            "proof_program": program,
            "proof_program_sha256": sha256(program.encode()).hexdigest(),
            "assumptions": [],
            "proof_roots": ["pre"],
            "compiler": self.compiler,
        }
        self.attempt = {
            "original_manifest": str(manifest),
            "original_source": str(source),
            "original_source_sha256": audit.sha(source),
            "layout_premises": {},
            "target_layout_sha256": audit.digest({}),
            "reason": "unconfirmed_replay",
            "proof": self.proof,
        }
        self.case = {
            "id": "p",
            "target_layout": {},
            "preconditions": [{"goal": "pre"}],
            "entry_match": {"status": "UNKNOWN", "attempts": [self.attempt]},
        }

    def records(self):
        return list(
            audit.receipts(self.case, "inline", self.dir, "f", audit.sha, Counter())
        )

    def test_unconfirmed_replay_has_a_compilation_but_no_admission(self):
        (receipt,) = self.records()
        self.assertFalse(receipt.admitted)
        self.assertEqual(audit.reconcile([receipt], set())["proof_compilations"], 1)

    def test_stale_or_absent_evidence_is_not_counted(self):
        for target, field, value in [
            (self.proof, "proof_program", "tampered"),
            (self.proof, "proof_roots", ["wrong"]),
            (self.proof, "certificate", "NOT_CHECKED"),
            (self.proof, "assumptions", ["untrusted"]),
            (self.attempt, "target_layout_sha256", "wrong"),
            (self.proof, "manifest_sha256", "wrong"),
            (self.compiler, "sha256", "wrong"),
            (self.compiler, "paired_entry", None),
            (self.compiler["paired_entry"], "request_sha256", "1234567"),
            (self.compiler["paired_entry"], "shared", True),
        ]:
            with (
                self.subTest(field=field),
                patch.dict(target, {field: value}),
                self.assertRaises(ValueError),
            ):
                self.records()
        (self.dir / "input_goal.v").write_text("changed")
        with self.assertRaisesRegex(ValueError, "original goal"):
            self.records()

    def test_missing_completed_inventory_cannot_be_published(self):
        raw = self.dir / "run"
        raw.mkdir()
        (raw / "run.json").write_text(
            json.dumps(
                {"without_hints": True, "callback_fallback": True, "manifests": {}}
            )
        )
        with self.assertRaises(FileNotFoundError):
            audit.audit(raw)
