"""Controls on synthetic obligations. No archive or compiler is needed."""

import unittest
from copy import deepcopy
from hashlib import sha256

from spectest import auto_decide as ad

from tools.benchmark import frontier_links as links


def hash_text(s):
    return sha256(s.encode()).hexdigest()


def synthetic(predicate="1 = 1", path="P", memory=1):
    raw = f"Definition first := {predicate}.\nDefinition second := True.\n".encode()
    source = {
        "status": "UNKNOWN",
        "kind": "entailment",
        "goal": "Goal",
        "path": path,
        "name": None,
        "line": 9,
        "proof_roots": ["first"],
    }
    return {
        "goal": sha256(raw).hexdigest(),
        "data": raw,
        "context": "ctx",
        "manifest": "manifest",
        "case": {
            "target_layout": {},
            "vc_results": [source],
            "instance": {"initial_memory": [memory], "entry_branch": 1},
        },
        "native": [deepcopy(source)],
        "interface": {"proof_of_first": "first"},
        "owners": {"proof_of_first": 0, "proof_of_second": 1},
        "route": {},
        "items": {},
    }


def positive(arm):
    arm["case"]["vc_results"][0] = dict(
        arm["native"][0], status="VALID", original_status="UNKNOWN"
    )
    names = ["second", "first"]
    text = ad._audited_program(
        "Module TeSpecAutoDecide.\n",
        [
            f"Lemma checked_{i} : {n}.\nProof. unfold {n}. auto. Qed.\n"
            for i, n in enumerate(names)
        ],
        2,
    )
    proof = ad._batch_program(text, names)
    return {
        "status": "VALID",
        "certificate": "KERNEL_CHECKED",
        "decision_backend": "auto-decide",
        "reason": "original_decide_kernel_checked",
        "supported": True,
        "goal_sha256": arm["goal"],
        "manifest_sha256": "manifest",
        "proof_roots": ["first"],
        "batch_roots": names,
        "proof_program": proof,
        "proof_program_sha256": hash_text(proof),
        "assumptions": [],
        "compiler": {"sha256": "1" * 64, "qcp_prelude_object_sha256": "2" * 64},
    }


class Links(unittest.TestCase):
    def test_proof_phase_counts_only_the_successful_attempt(self):
        self.assertEqual(links.proof_phase({}), "initial")
        credit = dict(recovered_with_credit_ms=1500, first_proof={"slack_attempt": {}})
        self.assertEqual(links.proof_phase(credit), "credit")
        slack = dict(recovered_with_slack_ms=1000)
        self.assertEqual(links.proof_phase(slack), "slack")
        for receipt in (dict(**credit, **slack), dict(recovered_with_credit_ms=0)):
            with self.assertRaisesRegex(ValueError, "recovery receipt"):
                links.proof_phase(receipt)

    def test_driver_capture_and_external(self):
        old = {f: "same" for f in links.HASHES}
        old.update(driver="main", same_entry=True, external_sha256="body")
        for k in [*links.HASHES, "driver", "external_sha256"]:
            self.assertEqual(links.agree(old, {**old, k: "changed"}), "CHANGED_INPUT")
        self.assertEqual(
            links.agree(old, {**old, "same_entry": False}), "UNCONFIRMED_ENTRY"
        )
        self.assertEqual(links.agree(old, None), "ABSENT_CALL")

    def test_same_root_different_definition(self):
        original = links.identity(synthetic(), 0)[0]
        changed = links.identity(synthetic("1 = 0"), 0)[0]
        self.assertEqual(original["roots"][0]["name"], changed["roots"][0]["name"])
        self.assertNotEqual(original["roots"], changed["roots"])
        self.assertEqual(links.compare(original, changed), "CHANGED_VC")

    def test_context_and_initial_heap(self):
        old = links.identity(synthetic(), 0)[0]
        other = synthetic()
        other["context"] = "different imports"
        for mutation in [other, synthetic(path="different antecedent")]:
            self.assertEqual(
                links.compare(old, links.identity(mutation, 0)[0]), "CHANGED_VC"
            )
        self.assertEqual(
            links.compare(old, links.identity(synthetic(memory=2), 0)[0]),
            "CHANGED_ENTRY",
        )
        self.assertEqual(links.compare(old, None), "ABSENT_VC")
        self.assertEqual(links.compare(old, old), "NOT_SUBMITTED")

    def test_slot_is_not_the_vc_index(self):
        arm = synthetic()
        proof = positive(arm)
        evidence = links.kernel(arm, 0, proof)
        self.assertEqual(evidence["slots"], [1])
        self.assertTrue(
            links.proof_covered(
                {"roots": ["second", "first"], "checked": ["first"]}, evidence
            )
        )

    def test_open_slot_is_not_a_proof(self):
        arm = synthetic()
        evidence = links.kernel(arm, 0, positive(arm))
        self.assertFalse(
            links.proof_covered(
                {"roots": ["second", "first"], "checked": ["second"]}, evidence
            )
        )
        self.assertFalse(
            links.proof_covered(
                {"roots": ["first", "second"], "checked": ["first"]}, evidence
            )
        )

    def test_missing_and_substituted_parent(self):
        arm = synthetic()
        proof = positive(arm)
        for patch in [
            {"proof_roots": ["second"]},
            {"proof_roots": []},
            {"goal_sha256": "different"},
            {"manifest_sha256": "elsewhere"},
            {"certificate": "NOT_CHECKED"},
            {"batch_roots": ["second"]},
        ]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                links.kernel(arm, 0, {**proof, **patch})
        arm["owners"]["proof_of_first"] = 1
        with self.assertRaises(ValueError):
            links.kernel(arm, 0, proof)

    def test_rehashed_wrong_target(self):
        arm = synthetic()
        proof = positive(arm)
        for old, new in [
            ("constr_eq t first", "constr_eq t second"),
            (") : first) in exact t", ") : second) in exact t"),
            ("Print Assumptions checked_1.", "Print Assumptions checked_0."),
        ]:
            text = proof["proof_program"].replace(old, new)
            self.assertNotEqual(text, proof["proof_program"])
            with self.assertRaises(ValueError):
                links.kernel(
                    arm,
                    0,
                    dict(
                        proof, proof_program=text, proof_program_sha256=hash_text(text)
                    ),
                )

    def test_incomplete_multiroot_vc(self):
        arm = synthetic()
        proof = positive(arm)
        arm["case"]["vc_results"][0]["proof_roots"] = ["first", "second"]
        arm["owners"]["proof_of_second"] = 0
        with self.assertRaises(ValueError):
            links.kernel(arm, 0, proof)
        full = links.kernel(arm, 0, dict(proof, proof_roots=["first", "second"]))
        self.assertEqual(full["slots"], [1, 0])
        self.assertFalse(
            links.proof_covered(
                {"roots": ["second", "first"], "checked": ["first"]}, full
            )
        )


if __name__ == "__main__":
    unittest.main()
