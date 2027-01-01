"""Independent body queries are additional to ordinary entry admission."""

import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from spectest import body_witness, core
from spectest.concrete_memory import Memory
from tools.benchmark import body_entries as audit


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.key = ("fe", "example", "second")
        self.call = {field: audit.digest(field) for field in audit.IDENTITY}
        self.call.update(entry="C", after_same_entry="True")
        self.ledger = {self.key: self.call}
        self.left = {
            "status": "MATCHED",
            "owner": "modular",
            "shared": True,
            **{
                k + "_sha256": audit.digest(k)
                for k in (
                    "selected",
                    "selected_goal",
                    "query",
                    "replay",
                    "goal",
                    "witness",
                    "request",
                    "evidence",
                )
            },
        }
        self.right = dict(self.left, shared=False)
        self.row = {
            "key": list(self.key),
            "same_entry": True,
            "input_sha256": audit.digest([self.call[k] for k in audit.IDENTITY]),
            "arms": {"inline": self.left, "modular": self.right},
        }
        self.rows = [self.row]
        self.data = {
            "schema": audit.SCHEMA,
            "captured_inputs": 1,
            "rows": self.rows,
            "binary_sha256": "1" * 64,
            "manifest_sha256": "2" * 64,
            "total": audit._summary(self.rows),
        }

    def verify(self):
        return audit.verify(self.data, self.ledger, "1" * 64, "2" * 64)

    def test_count_real_owners_and_separate_requests(self):
        counts = self.verify()
        self.assertEqual(counts["both_matched"], 1)
        self.assertEqual(counts["proof_requests"], 2)
        self.assertEqual(counts["proof_compilations"], 1)
        self.assertEqual(counts["reused_requests"], 1)
        self.left.update(owner="inline", shared=False, request_sha256="3" * 64)
        counts = audit._summary(self.rows)
        self.assertEqual(counts["proof_compilations"], 2)
        self.assertEqual(counts.get("reused_requests", 0), 0)
        self.assertEqual(counts["both_matched"], 1)

    def test_replay_failure_retains_owner_but_earlier_failure_has_no_receipt(self):
        self.right["status"] = "UNKNOWN"
        del self.right["replay_sha256"]
        counts = audit._summary(self.rows)
        self.assertEqual(counts["unconfirmed_proofs"], 1)
        self.assertEqual(counts["proof_compilations"], 1)
        self.assertEqual(counts["matches"], 1)
        self.assertEqual(counts.get("both_matched", 0), 0)
        self.row["arms"] = {"inline": {"status": "UNKNOWN"}, "modular": {"status": "ABSENT"}}
        counts = audit._summary(self.rows)
        self.assertEqual(counts["attempts_without_proof"], 1)
        self.assertEqual(counts.get("proof_requests", 0), 0)

    def test_no_sharing_across_jobs(self):
        other = deepcopy(self.row)
        other["key"][1] = "distinct"
        self.assertEqual(audit._summary([self.row, other])["proof_compilations"], 2)
        other["arms"]["modular"] = {"status": "ABSENT"}
        with self.assertRaisesRegex(ValueError, "owner"):
            audit._summary([self.row, other])

    def test_mismatched_receipts_and_spurious_selected_proofs(self):
        for change in (
            {"witness_sha256": "a" * 64},
            {"evidence_sha256": "b" * 64},
            {"goal_sha256": self.left["selected_goal_sha256"]},
            {"query_sha256": self.left["selected_sha256"]},
            {"owner": "inline"},
            {"extra": "/private/path"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.row["arms"]["inline"] = self.left | change
                audit._summary(self.rows)
        self.row["arms"]["inline"] = self.left
        self.row["same_entry"] = False
        with self.assertRaisesRegex(ValueError, "selected entries"):
            audit._summary(self.rows)

    def test_offline_checks_run_identity_input_counts_and_paths(self):
        for change in (
            {"binary_sha256": "3" * 64},
            {"manifest_sha256": "3" * 64},
            {"captured_inputs": 2},
            {"total": {}},
            {"path": "/tmp/scratch"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit.verify(self.data | change, self.ledger, "1" * 64, "2" * 64)
        self.call["main_sha256"] = "4" * 64
        with self.assertRaises(ValueError):
            self.verify()


class ReconstructionTests(unittest.TestCase):
    def test_unproved_attempt_has_no_compiler_receipt(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "selected.c"
            path.write_text("int f(void);")
            body = {
                "status": "UNKNOWN",
                "selected_source": str(path),
                "selected_source_sha256": audit.sha(path),
                "selected_manifest": "m",
            }
            case = {
                "body_entry": body,
                "generated_source": str(path),
                "generated_source_sha256": audit.sha(path),
                "vc": {"manifest": "m"},
            }
            self.assertEqual(audit._arm({}, "inline", case, None, audit.sha), {"status": "UNKNOWN"})
            body["status"] = "MATCHED"
            with self.assertRaisesRegex(ValueError, "missing body proof"):
                audit._arm({}, "inline", case, None, audit.sha)
            body.update(status="UNKNOWN", selected_manifest="different")
            with self.assertRaisesRegex(ValueError, "unconfirmed entry"):
                audit._arm({}, "inline", case, None, audit.sha)

    def test_replay_cannot_drop_body_receipt(self):
        with TemporaryDirectory() as tmp:
            task = Path(tmp)
            (task / "body-entry").mkdir()
            (task / "body-entry/input.c").touch()
            for source in ("input.c", "instantiated/input.c"):
                case = {"generated_source": str(task / source)}
                with self.subTest(source=source), self.assertRaisesRegex(ValueError, "unreported"):
                    audit._requested(case)

    def test_sources_tie_one_witness_to_query_and_replay(self):
        source = """int f(int n)
 /*@ selected <= lexical Require n == 3 && emp Ensure __return == 3 && emp */ ;
int f(int n)
 /*@ lexical With (w: Z) Require w == n && emp Ensure __return == w && emp */
{ return n; }
"""
        with TemporaryDirectory() as tmp:
            unit, original, query, replay = [Path(tmp, n + ".c") for n in ("u", "s", "q", "r")]
            unit.write_text(source)
            args = {"n": 3}
            witness = {"w": 3}
            selected, name = core.specialize_entry_source(source, "f", {}, "selected", argument_bindings=args)
            original.write_text(selected)
            query.write_text(
                core.specialize_entry_source(source, "f", witness, "lexical", argument_bindings=args)[0]
            )
            replay.write_text(body_witness.extend(selected, "f", name, ({"w": "Z"}, witness), source))
            job = {"function": "f", "source": str(unit), "qcp": {"include_dirs": []}}
            bound = core.BindCase("i", args, {}, {}, "selected", [])
            case = {
                "generated_source": str(replay),
                "command": ["--spec", name, "--input-file=" + str(replay)],
            }
            body = {
                "status": "MATCHED",
                "bindings": witness,
                "spec": "lexical",
                "selected_source": str(original),
                "original_source": str(query),
            }

            def reconstruct():
                return audit._sources(job, bound, case, body, Memory(32), None, "a" * 64)

            self.assertEqual(reconstruct(), witness)
            for path in (original, query, replay):
                text = path.read_text()
                path.write_text(text.replace("return n;", "return 0;"))
                with self.subTest(path=path.name), self.assertRaisesRegex(ValueError, "specialization"):
                    reconstruct()
                path.write_text(text)
            body["bindings"] = {"w": 4}
            with self.assertRaisesRegex(ValueError, "specialization"):
                reconstruct()

    def test_readback_uses_the_actual_heap(self):
        cell = {"address": 128, "type": "int", "value": 2}
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            source = p / "input.c"
            case = {"id": "p", "target_layout": {}, "vc": {"function": "f"}}
            (p / "vc").mkdir()
            (p / "vc/manifest.json").write_text(
                json.dumps({"source": str(source), "case_id": "p", "target_layout": {}, "function": "f"})
            )
            raw = {
                "file": str(source),
                "spec_test": {
                    "execution_strategy": "inline",
                    "target_layout": {},
                    "completed": False,
                    "scope": "execution",
                    "result_scope": "concrete-execution",
                    "overall": "UNKNOWN",
                    "limit_reason": "inline_unbound_annotation",
                    "precondition_result": "SAT",
                    "instance": {
                        "schema": "sac-concrete-instance/v1",
                        "entry_branch": 1,
                        "return_count": 0,
                        "initial_memory": [{"address": "128", "type": "signed int", "value": "2"}],
                    },
                },
            }
            (p / "executor.json").write_text(json.dumps(raw))
            audit._observe(source, case, "inline", Memory.from_binding(32, [cell]))
            with self.assertRaisesRegex(ValueError, "entry heap"):
                audit._observe(source, case, "inline", Memory.from_binding(32, [dict(cell, value=1)]))

    def test_closed_proof_cannot_be_moved_to_another_captured_heap(self):
        cell = {"address": 128, "type": "int", "value": 3}
        memory = Memory.from_binding(32, [cell])
        proof = {"proof_roots": ["pre"], "proof_program": audit.entry._program(["pre"], memory, {})}
        query = {"target_layout": {}, "bindings": {"w": 3}}
        body = {"layout_premises": {}, "proof": proof}
        with patch.object(audit.entry, "_layout_sizes", return_value={}):
            audit._program(query, memory, body)
            with self.assertRaisesRegex(ValueError, "captured memory"):
                audit._program(query, Memory(32), body)
