"""Adversarial checks for the archived projection study."""

import json
import tempfile
import unittest
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from spectest.auto_vc import path_record
from tools.benchmark import projection_controls as study


class ProjectionControlTests(unittest.TestCase):
    def test_archived_refutations_require_the_original_generator_and_prelude(self):
        archive = study.read(study.ROOT / "paper/evidence/observers-projections.json")
        generator = archive["script_sha256"]
        for kind in ("P", "R"):
            row, target = study.select(archive["inputs"], kind)
            control = archive["controls"][kind]
            study.verify_added_control(row, target, control, script_sha256=generator)
            with self.assertRaisesRegex(ValueError, "unbound guard"):
                study.verify_added_control(row, target, control)
            with patch.object(study, "_TACTICS", study._TACTICS + "\n"):
                study.verify_added_control(row, target, control, script_sha256=generator)
            with tempfile.TemporaryDirectory() as directory:
                corrupted = Path(directory) / "prelude.v.inc"
                corrupted.write_bytes(study._ARCHIVED_PRELUDE.read_bytes() + b"\n")
                with (
                    patch.object(study, "_ARCHIVED_PRELUDE", corrupted),
                    self.assertRaisesRegex(ValueError, "archived refutation prelude"),
                ):
                    study.verify_added_control(row, target, control, script_sha256=generator)
            changed = deepcopy(control)
            proof = changed["refutation"]
            proof["proof_sha256"] = sha256(
                study.refutation_program(proof["roots"]).encode()
            ).hexdigest()
            with self.assertRaisesRegex(ValueError, "unbound guard"):
                study.verify_added_control(
                    row, target, changed, script_sha256=generator
                )

    def predicate_row(self):
        answers = {"P:a(2)": False, "P:b(2)": True, "P:c(3)": True, "P:d(2)": None}
        _, fields = study.proposal_channels({"predicate_queries": answers})
        return dict(
            fields,
            predicate_transcript=answers,
            entry="C",
            status="PASS",
            original_vcs=7,
            task="fe/t",
            input="i",
            mode="modular",
            goal_sha256="f" * 64,
            guards=[
                {
                    "term": "P:a(2)",
                    "value": "0",
                    "guard_vc": 3,
                    "certificate": "KERNEL_CHECKED",
                    "status": "VALID",
                }
            ],
        )

    def test_predicate_control_targets_the_true_answer_and_abstains_on_one_exclusion(
        self,
    ):
        row = self.predicate_row()
        large = dict(row, original_vcs=8, input="a")
        selected, target = study.select([large, dict(row, status="UNKNOWN"), row], "P")
        self.assertIs(selected, row)
        self.assertEqual(
            target,
            {
                "term": "P:b(2)",
                "value": "1",
                "withheld": "P:a(2)",
                "withheld_guard_vc": 3,
            },
        )
        queries = study.effect_queries.GroundQueries({})
        with patch.object(
            type(queries),
            "evaluate",
            lambda self, key: row["predicate_transcript"].get(key),
        ):
            with study.perturb(row, target):
                self.assertEqual(queries.answer("P:a(2)"), b"?")
                self.assertEqual(queries.answer("P:b(2)"), b"0")
                self.assertEqual(queries.answer("P:c(3)"), b"1")
            with (
                self.assertRaisesRegex(ValueError, "unexercised"),
                study.perturb(row, target),
            ):
                queries.evaluate("P:a(2)")
        for row_change in (
            {"entry": "callback"},
            {"guards": [dict(row["guards"][0], certificate="NOT_CHECKED")]},
            {"predicate_transcript": {"P:a(2)": False, "P:b(2)": True}},
        ):
            with self.assertRaises(ValueError):
                study.select([row | row_change], "P")

    def test_image_increments_exactly_one_batch_member_and_keeps_old_scalar_controls(
        self,
    ):
        batch = {"R:image(?,2)": "7", "Z:f(2)": "2", "B:p(2)": "1"}
        for term, new in zip(batch, ("8", "1", "0"), strict=True):
            target = {"term": term, "value": batch[term]}
            with (
                patch.object(
                    study.effect_words, "scalar_proposals", return_value=batch
                ),
                study.perturb({"proposals_sha256": study.digest(batch)}, target),
            ):
                self.assertEqual(
                    study.effect_words.scalar_proposals(), {**batch, term: new}
                )

    def test_negative_receipt_must_match_the_pending_guard_and_the_new_goal(self):
        row, target = study.select([self.predicate_row()], "P")
        answers = {"P:a(2)": None, "P:b(2)": False}
        _, mutant = study.proposal_channels({"predicate_queries": answers})
        roots = ["guard_a"]
        mutant.update(
            predicate_transcript=answers,
            original_vcs=3,
            goal_sha256="e" * 64,
            guards=[
                {
                    "guard_vc": 2,
                    "term": "P:b(2)",
                    "value": "0",
                    "roots": roots,
                    "status": "UNKNOWN",
                    "receipt_sha256": "1" * 64,
                    "reason": "result_projection",
                }
            ],
        )
        refutation = {
            "polarity": "negated",
            "certificate": "KERNEL_CHECKED",
            "assumptions": [],
            "roots": roots,
            "goal_sha256": mutant["goal_sha256"],
            "receipt_sha256": "2" * 64,
            "compiler_sha256": "3" * 64,
            "proof_sha256": sha256(
                study.refutation_program(roots).encode()
            ).hexdigest(),
        }
        control = {
            "term": target["term"],
            "original": "1",
            "replacement": "0",
            "status": "UNKNOWN",
            "test_result": "UNKNOWN",
            "overall": "UNKNOWN",
            "complete": False,
            "execution_completed": True,
            "satisfied": None,
            "withheld": "P:a(2)",
            "withheld_guard_vc": 3,
            "pending": [2],
            "mutated_guard_vcs": [2],
            "mutant": mutant,
            "refutation": refutation,
        }
        study.verify_added_control(row, target, control)
        for path, bad in (
            (("pending",), []),
            (("overall",), "FAIL"),
            (("withheld_guard_vc",), 2),
            (("mutant", "predicate_transcript", "P:b(2)"), True),
            (("mutant", "guards", 0, "status"), "VALID"),
            (("mutant", "guards", 0, "term"), "P:a(2)"),
            (("refutation", "polarity"), "positive"),
            (("refutation", "goal_sha256"), row["goal_sha256"]),
            (("refutation", "proof_sha256"), "x" * 64),
            (("refutation", "roots"), ["other"]),
            (("refutation", "assumptions"), ["fake"]),
        ):
            changed = deepcopy(control)
            node = changed
            for k in path[:-1]:
                node = node[k]
            node[path[-1]] = bad
            with self.subTest(path=path), self.assertRaises(ValueError):
                study.verify_added_control(row, target, changed)

    def test_dynamic_requests_are_not_batch_values(self):
        bit = "P:accept(2,[5,-4])"
        requests = {bit: False, "P:accept(0,[])": True, "P:stuck(3)": None}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "executor.json"
            guards = [{"term": bit, "value": "0", "guard_vc": i} for i in (0, 1)]
            vcs = [{"kind": "partial_solve", "status": "UNKNOWN"} for _ in guards]
            instance = {"complete": False, "result_projections": guards}
            path.write_text(
                json.dumps({"spec_test": {"instance": instance, "vc_results": vcs}})
            )
            case = {
                "predicate_queries": requests,
                "command": ["symexec"],
                "instance": instance,
                "execution_completed": False,
                "stdout": str(path),
                "vc_results": vcs,
                "status": "UNKNOWN",
                "test_result": "UNKNOWN",
            }
            row = study.audit(case, {})
            self.assertNotIn("query_seconds", row)
            self.assertEqual(row["predicate_queries_sha256"], study.digest(requests))
            stats = study.summary([dict(row, entry="C", status="UNKNOWN")])
            self.assertEqual(stats["query_inputs"], 1)
            self.assertEqual(stats["batch_inputs"], 0)
            self.assertEqual(stats["batch_proposals"], 0)
            self.assertEqual(stats["predicate_queries"], 3)
            self.assertEqual(stats["predicate_answers"], 2)
            self.assertEqual(stats["proposals"], 2)
            self.assertEqual(stats["kinds"], {"P": 2})
            self.assertEqual(stats["kernel_checked_guard_vcs"], 0)
            for answers in [
                {},
                {bit: True},
                {bit: None},
                {bit: 0},
                {bit: "0"},
                {"B:f(1)": False},
            ]:
                with self.subTest(answers=answers), self.assertRaises(ValueError):
                    study.audit(dict(case, predicate_queries=answers), {})

    def test_relation_image_and_predicate_have_separate_transcripts(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "manifest.json"
            manifest.write_text("{}")
            values = {"R:score(-7,?)": "2", "Z:size([7])": "1", "B:ok(7)": "0"}
            bits = {"P:ok(7)": True}
            batch = ";".join(f"{k}={v}" for k, v in values.items())
            query = {
                "manifest": str(manifest),
                "duration_seconds": 0.25,
                "proposals": values,
            }
            case = {
                "command": ["symexec", "--effect-values", batch + ";word(7)=1,3"],
                "projection_query": query,
                "predicate_queries": bits,
            }
            submitted, row = study.proposal_channels(case)
            self.assertEqual(submitted, {**values, "P:ok(7)": "1"})
            self.assertEqual(row["proposals_sha256"], study.digest(values))
            self.assertEqual(row["predicate_queries_sha256"], study.digest(bits))
            stats = study.summary([dict(row, entry="C", status="UNKNOWN")])
            for field in (
                "query_inputs",
                "batch_inputs",
                "predicate_inputs",
                "relation_proposals",
            ):
                self.assertEqual(stats[field], 1)
            self.assertEqual(stats["proposals"], 4)
            self.assertEqual(stats["batch_proposals"], 3)
            self.assertEqual(stats["query_seconds"], 0.25)
            for altered in (
                batch.replace("=2", "=3"),
                batch + ";R:score(-7,?)=2",
                batch + ";P:ok(7)=1",
            ):
                with self.subTest(altered=altered), self.assertRaises(ValueError):
                    study.audit(
                        dict(case, command=["symexec", "--effect-values", altered]), {}
                    )
            for key in ("R:score(-7,2)", "R:score(?,?)", "R:score(7?,2)", "P:ok(7)"):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    study.proposal_channels(
                        {
                            "projection_query": dict(query, proposals={key: "1"}),
                            "command": ["symexec", "--effect-values", key + "=1"],
                        }
                    )

    def test_guard_must_check_its_own_original_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            manifest, artifact = folder / "manifest.json", folder / "receipt.json"
            manifest.write_text("{}")
            vc = {
                "kind": "partial_solve",
                "status": "UNKNOWN",
                "path": "emp",
                "goal": "f(9) == 11",
                "proof_roots": ["wit"],
            }
            p = {"term": "Z:f(9)", "value": "11", "guard_vc": 0}
            decision = {
                "status": "VALID",
                "vc_index": 0,
                "artifact": str(artifact),
                "certificate": "KERNEL_CHECKED",
            }
            case = {
                "vc_results": [dict(vc, status="VALID", auto_decision=decision)],
                "target_layout": {},
                "auto_route": {"results": [decision]},
                "vc": {"manifest": str(manifest), "immutable_sha256": {"goal": "abc"}},
            }
            proof = {
                **decision,
                "reason": "original_decide_kernel_checked",
                "prior_reason": "result_projection",
                "decision_backend": "auto-decide",
                "goal_sha256": "abc",
                "manifest_sha256": study.sha(manifest),
                "proof_program": "proof",
                "proof_program_sha256": sha256(b"proof").hexdigest(),
                "compiler": {"sha256": "a" * 64},
                "assumptions": [],
                "supported": True,
                "proof_roots": ["wit"],
                "input": path_record({}, vc),
            }

            def checked(**updates):
                artifact.write_text(json.dumps(proof | updates))
                decision["sha256"] = study.sha(artifact)
                return study.guard_receipt(case, [vc], {"proof_of_wit": 0}, p)

            self.assertEqual(checked()["roots"], ["wit"])
            for change in [
                {"proof_roots": ["other"]},
                {"vc_index": 1},
                {"proof_program": "changed"},
                {"goal_sha256": "def"},
                {"certificate": "NOT_CHECKED"},
                {"prior_reason": "ordinary_vc"},
                {"input": path_record({}, dict(vc, goal="other"))},
            ]:
                with self.subTest(change=change), self.assertRaises(ValueError):
                    checked(**change)

    def test_an_unused_or_decided_mutant_is_not_a_negative_control(self):
        p = {"term": "B:p(3)", "value": "0", "guard_vc": 0}
        sample = {
            "instance": {
                "result_projections": [p],
                "pending_effect_vcs": [0],
                "complete": False,
            },
            "execution_completed": True,
            "satisfied": None,
            "status": "UNKNOWN",
            "test_result": "UNKNOWN",
            "overall": "UNKNOWN",
            "vc_results": [
                {"kind": "partial_solve", "status": "UNKNOWN", "proof_roots": ["wit"]}
            ],
        }
        self.assertEqual(study.verify_rejection(sample, p["term"], "0"), [0])
        with self.assertRaises(ValueError):
            study.verify_rejection(sample, p["term"], "1")
        with self.assertRaises(ValueError):
            invalid = dict(
                sample["instance"],
                result_projections=[dict(p, guard_vc=-1)],
                pending_effect_vcs=[-1],
            )
            study.verify_rejection(dict(sample, instance=invalid), p["term"], "0")
        for change in [
            {"status": "FAIL"},
            {"overall": "PASS"},
            {"test_result": "FAIL"},
            {"satisfied": False},
            {"execution_completed": False},
            {"instance": dict(sample["instance"], pending_effect_vcs=[])},
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                study.verify_rejection(sample | change, p["term"], "0")

    def test_summary_separates_candidates_occurrences_and_proof_roots(self):
        g = {
            "term": "Z:f(2)",
            "roots": ["w"],
            "certificate": "KERNEL_CHECKED",
            "guard_vc": 0,
        }
        row = {
            "entry": "C",
            "task": "qcp/1",
            "input": "c",
            "mode": "modular",
            "query_seconds": 0.1,
            "proposals": 3,
            "status": "PASS",
            "original_vcs": 4,
        }
        rows = [
            row,
            dict(row, input="b", guards=[g, dict(g, guard_vc=1, roots=["w2"])]),
            dict(row, input="d", guards=[g]),
            {"entry": "callback", "status": "NOT_RUN"},
        ]
        stats = study.summary(rows)
        self.assertEqual(stats["inputs"], 4)
        self.assertEqual(stats["projected_inputs"], 2)
        self.assertEqual(stats["proposals"], 9)
        self.assertEqual(stats["query_seconds"], 0.3)
        self.assertEqual(stats["guard_vcs"], 3)
        self.assertEqual(stats["kernel_checked_guard_roots"], 3)
        self.assertNotIn("predicate_inputs", stats)
        self.assertNotIn("relation_proposals", stats)
        self.assertEqual(study.select(rows, "Z")[0]["input"], "d")
        with self.assertRaises(ValueError):
            study.select(rows, "B")

    def test_missing_native_guard_is_detected_even_if_query_was_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "executor.json"
            path.write_text(
                json.dumps({"spec_test": {"instance": {"result_projections": [{}]}}})
            )
            with self.assertRaisesRegex(ValueError, "changed native projections"):
                study.audit({"instance": {"entry_only": True}, "stdout": str(path)}, {})
