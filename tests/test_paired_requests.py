"""Check compilation identities independently of either arm's verdict."""

import json
import tempfile
import unittest
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import paired_requests as study


class PublicEvidence(unittest.TestCase):
    def setUp(self):
        self.point = {
            "task": "fe/item",
            "id": "a",
            "inline": "PASS",
            "modular": "UNKNOWN",
            "paired": "UNKNOWN",
        }
        self.owner = {
            "task": "fe/item",
            "id": "a",
            "arm": "inline",
            "owner": "inline",
            "shared": False,
            "kind": "original",
            "index": 4,
            "groups": 1,
            "roots": 2,
            "status": "VALID",
            "request": "1" * 64,
            "compiler": "2" * 64,
            "evidence": "3" * 64,
            "log": "4" * 64,
        }
        self.copy = dict(self.owner, arm="modular", shared=True, index=2)

    def test_input_exclusion_requires_both_arms(self):
        bad = dict(self.point, inline="INVALID", modular="INVALID", paired="INVALID")
        self.assertEqual(study.summarize([bad], [])["inputs"], 1)
        for field in ("inline", "modular", "paired"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                study.summarize([{**bad, field: "UNKNOWN"}], [])
        with self.assertRaises(ValueError):
            study.summarize([bad], [self.owner])

    def test_each_arm_has_its_own_diagnostic(self):
        q = dict(
            self.owner,
            kind="projection",
            request="5" * 64,
            index=None,
            status="SUPPORTED",
        )
        p = dict(q, arm="modular", shared=True, status="RESOURCE_LIMIT")
        data = {
            "schema": study.SCHEMA,
            "binary_sha256": "a" * 64,
            "manifest_sha256": "b" * 64,
            "inputs": [self.point],
            "excluded_callbacks": 0,
            "receipts": [p, self.copy, q, self.owner],
        }
        data["summary"] = study.summarize(data["inputs"], data["receipts"])
        saved = json.loads(json.dumps(data))
        counts = study.audit(saved)
        for kind in study.KINDS:
            self.assertEqual(counts[kind]["requests"], 2)
            self.assertEqual(counts[kind]["compilations"], 1)
            self.assertEqual(counts[kind]["same_input_reuses"], 1)
        self.assertEqual(counts["reused_inputs"], 1)
        saved["summary"]["original"]["reused"] += 1
        with self.assertRaisesRegex(ValueError, "summary"):
            study.audit(saved)

    def test_no_joins_across_jobs_contexts_outputs_or_request_kinds(self):
        other = dict(self.point, task="fe/other")
        for change in (
            {"task": other["task"]},
            {"request": "f" * 64},
            {"log": "e" * 64},
            {"evidence": "d" * 64},
            {"compiler": "c" * 64},
            {"roots": 3},
            {"shared": False},
            {"owner": "modular", "shared": False},
            {"status": "INVALID"},
            {"kind": "projection", "index": None, "status": "SUPPORTED"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                study.summarize(
                    [self.point, other], [self.owner, dict(self.copy, **change)]
                )
        for items in ([self.copy], [self.owner, self.copy, self.copy]):
            with self.assertRaises(ValueError):
                study.summarize([self.point], items)

    def test_repeated_owner_is_an_extra_compilation(self):
        inputs = [self.point, dict(self.point, id="b")]
        b = dict(self.owner, id="b")
        diff = study.summarize(inputs, [b, self.copy])["original"]
        self.assertEqual(diff["other_input_reuses"], 1)
        more = study.summarize(inputs, [self.owner, b, self.copy])["original"]
        self.assertEqual(more["ambiguous_input_reuses"], 1)
        self.assertEqual(more["compilations"], 2)
        self.assertEqual(more["same_input_reuses"], 0)


class Extraction(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name) / "inline"
        self.directory.mkdir()
        self.raw = b"Definition f_return_wit_1 := True.\n"
        self.goal = self.directory / "input_goal.v"
        self.goal.write_bytes(self.raw)
        self.manifest = self.directory / "manifest.json"
        self.manifest.write_text("{}")
        self.compiler = self.directory / "compiler"
        self.compiler.write_bytes(b"test")
        self.record = {
            "kind": "return",
            "path": "x",
            "goal": "y",
            "status": "UNKNOWN",
            "proof_roots": ["f_return_wit_1"],
        }
        self.ctx = (
            self.raw,
            "context",
            [self.record],
            {"proof_of_f_return_wit_1": 0},
            "pre",
            {},
        )
        self.case = {
            "id": "a",
            "vc": {
                "manifest": str(self.manifest),
                "target_layout": {"bits": 32},
                "immutable_sha256": {"goal": study.sha(self.goal)},
            },
            "vc_results": [
                dict(self.record, original_status="UNKNOWN", status="VALID")
            ],
            "support": {"stage": "execution"},
        }
        program = (
            "Lemma checked_0 : f_return_wit_1.\nProof. unfold f_return_wit_1. exact I. Qed.\n"
            "Print Assumptions checked_0.\n"
        )
        self.proof = {
            "vc_index": 0,
            "proof_roots": self.record["proof_roots"],
            "proof_program": program,
            "proof_program_sha256": sha256(program.encode()).hexdigest(),
            "input": study.path_record(self.case["vc"]["target_layout"], self.record),
            "status": "VALID",
            "reason": "original_decide_kernel_checked",
            "supported": True,
            "decision_backend": "auto-decide",
            "certificate": "KERNEL_CHECKED",
            "assumptions": [],
            "goal_sha256": study.sha(self.goal),
            "manifest_sha256": study.sha(self.manifest),
            "compiler": {
                "path": str(self.compiler),
                "sha256": study.sha(self.compiler),
                "version": "test",
                "qcp_prelude_object_sha256": "pre",
                "paired_original": self.marker(program),
            },
        }
        self.artifact = self.directory / "auto/a/vc-0000.json"
        self.artifact.parent.mkdir(parents=True)

    def marker(self, program):
        full = self.raw + (program + f"\nRequire {study._RUNTIME_PRELUDE}.\n").encode()
        return {
            "owner": "inline",
            "shared": False,
            "request_sha256": "a" * 64,
            "log_sha256": "b" * 64,
            "compiler_sha256": study.sha(self.compiler),
            "program_sha256": sha256(full).hexdigest(),
        }

    def attach(self, proof):
        self.artifact.write_text(json.dumps(proof))
        dec = {k: proof[k] for k in ("status", "vc_index", "certificate", "reason")}
        dec.update(artifact=str(self.artifact), sha256=study.sha(self.artifact))
        self.case["auto_route"] = {"results": [dec]}
        self.case["vc_results"][0]["auto_decision"] = dec

    def extract(self):
        with patch.object(study, "context", return_value=self.ctx):
            return list(study.requests(self.case, self.directory, study.sha))

    def test_changed_artifact_even_if_both_owners_agree(self):
        self.attach(self.proof)
        (item,) = self.extract()
        self.assertEqual(item[0], "original")
        self.artifact.write_text("{}")
        with self.assertRaisesRegex(ValueError, "artifact"):
            self.extract()
        for change in (
            {"goal_sha256": "d" * 64},
            {"manifest_sha256": "e" * 64},
            {"assumptions": ["Untrusted.x"]},
            {"proof_roots": ["other"]},
            {"input": dict(self.proof["input"], layout={"bits": 64})},
            {"batch_roots": self.proof["proof_roots"]},
            {"proof_program": "Abort."},
            {"checked_layout_sizes": [{"identity": "unconfirmed", "bytes": 4}]},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.attach(dict(self.proof, **change))
                self.extract()

    def test_script_boundary_and_missing_marker(self):
        proof = deepcopy(self.proof)
        proof["compiler"]["paired_original"]["program_sha256"] = proof[
            "proof_program_sha256"
        ]
        self.attach(proof)
        with self.assertRaisesRegex(ValueError, "compiler input"):
            self.extract()
        proof["compiler"].pop("paired_original")
        self.attach(proof)
        with self.assertRaisesRegex(ValueError, "original marker"):
            self.extract()

    def test_orphaned_artifact_cannot_disappear_from_the_totals(self):
        self.attach(self.proof)
        self.case["auto_route"]["results"].clear()
        del self.case["vc_results"][0]["auto_decision"]
        with self.assertRaisesRegex(ValueError, "decision inventory"):
            self.extract()

    def test_projection_includes_the_auxiliary_target_and_preserves_order(self):
        mapping = {"spatial": [{"target": "spatial_aux"}]}
        s = self.case["support"] = {
            "stage": "complete",
            "status": "SUPPORTED",
            "reason": "finite_linear",
            "mapping": mapping,
            "direct_reason": "imported_theory",
            "path_queries": 1,
            "spatial_queries": 1,
            "decisions": ["sat", "unsat"],
            "replay": {"sat": 1, "unsat": 1},
        }
        self.case["auto_route"] = {"results": []}
        self.case["vc"]["coq_dependencies"] = [{"module": "Library"}]
        program = (
            study._QUOTE
            + study._ROOT
            + 'Goal f_return_wit_1. Proof. unfold f_return_wit_1. idtac "ROOT_0". '
            'tsp_root. idtac "END_0". Abort.\n'
            'Goal spatial_aux. Proof. unfold spatial_aux. idtac "ROOT_1". '
            'tsp_root. idtac "END_1". Abort.\n'
        )
        with patch.object(study, "map_obligations", return_value=mapping):
            with self.assertRaisesRegex(ValueError, "projection marker"):
                self.extract()
            s["paired_projection"] = self.marker(program)
            (item,) = self.extract()
            self.assertEqual((item[0], item[1]["roots"]), ("projection", 2))
            for change in (
                {"path_queries": 2},
                {"replay": {"unsat": 2}},
                {"mapping": {}},
                {"direct_reason": None},
                {"status": "INCOMPLETE"},
            ):
                with (
                    patch.dict(s, change),
                    self.subTest(change=change),
                    self.assertRaises(ValueError),
                ):
                    self.extract()

    def test_foreign_arm_and_mutated_manifest(self):
        self.case.update(stdout=str(self.goal), auto_route={})
        self.case["vc"].update(source=str(self.goal), files={"goal": str(self.goal)})
        with self.assertRaisesRegex(ValueError, "foreign arm"):
            study.context(self.case, self.directory / "modular", study.sha)
        with self.assertRaisesRegex(ValueError, "changed manifest"):
            study.context(self.case, self.directory, study.sha)


if __name__ == "__main__":
    unittest.main()
