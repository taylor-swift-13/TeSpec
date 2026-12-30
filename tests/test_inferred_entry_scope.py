"""Inferred witnesses on a fixed C entry still use the compiled QCP scope."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from spectest import auto_bound_entry as entry
from spectest import core
from spectest.auto_job import _entry_scope
from spectest.concrete_memory import Memory
from spectest.heap_encoding import Unsupported


class InferredEntryScopeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "input.c"
        self.path.write_text(
            "/*@ Import Coq Require Import Base */\n"
            "/*@ Import Coq Require Import LocalSpec */\n"
        )
        providers = {
            name: {"source": name + ".v", "module": name, "sha256": name}
            for name in ("Base", "LocalSpec")
        }
        self.audit = {
            "modules": providers,
            "issues": [{"reason": "ambiguous_predicate", "name": "valid"}],
            "predicates": {"valid": ["LocalSpec.v", "Base.v"]},
        }
        self.case = {
            "generated_source": str(self.path),
            "generated_source_sha256": core._sha256(self.path),
            "memory_search": {"fixed": True},
            "generated_inputs": ["xs", "n"],
            "bindings": {"xs": [5], "n": 1},
            "arguments": {"p": 128},
            "type_bindings": {"T": "Z"},
            "vc": {
                "coq_dependencies": [dict(rec) for rec in providers.values()],
                "manifest": "manifest.json",
            },
        }

    def test_only_with_values_may_be_inferred(self):
        self.assertEqual(_entry_scope(self.case, self.audit), {"valid": ["Base", "LocalSpec"]})
        for changes in (
            {"generated_inputs": None},
            {"generated_inputs": ["xs", "missing"]},
            {"arguments": {"n": 1}},
            {"type_bindings": {"n": "Z"}},
            {"memory_search": {"fixed": False}},
        ):
            with self.subTest(changes=changes):
                self.assertFalse(_entry_scope({**self.case, **changes}, self.audit))

    def test_inferred_values_cannot_resolve_ambiguous_or_changed_imports(self):
        self.case["vc"]["coq_dependencies"][0]["sha256"] = "changed"
        self.assertFalse(_entry_scope(self.case, self.audit))
        self.case["vc"]["coq_dependencies"][0]["sha256"] = "Base"
        self.path.write_text("/*@ Import Coq Require Import Base LocalSpec */")
        with self.assertRaisesRegex(Unsupported, "dependency_hash_mismatch"):
            _entry_scope(self.case, self.audit)
        self.case["generated_source_sha256"] = core._sha256(self.path)
        self.assertFalse(_entry_scope(self.case, self.audit))

    def test_failed_ghost_proposal_cannot_reject_the_c_entry(self):
        self.case.update(
            entry_scope=_entry_scope(self.case, self.audit),
            status="UNKNOWN", reason="concrete_entry_unavailable",
            precondition_result="UNKNOWN", instance={"entry_branch": 0},
            preconditions=[{"goal": "entry_wit", "status": "UNKNOWN"}],
        )
        pending = (None, self.path.parent, (None, None, Memory(32)), [])
        with (
            patch.object(entry, "_check", side_effect=Unsupported("unresolved")),
            patch("spectest.auto_entry_decide.decide_entry") as refute,
        ):
            result = entry._admit(self.case, pending, 1000)
        refute.assert_not_called()
        self.assertEqual(result["entry_match"]["status"], "UNKNOWN")
        self.assertEqual(result["entry_match"]["attempts"][0]["reason"], "unresolved")

    def test_compiler_must_confirm_exactly_the_predicted_owner(self):
        self.case.update(
            entry_scope=_entry_scope(self.case, self.audit),
            preconditions=[{"goal": "entry_wit"}],
            target_layout={
                "schema": "sac-target-layout/v1", "architecture_bits": 32,
                "pointer_size": 4, "memory_rules": "naive_C_Rules",
                "aliases": [], "aggregates": [],
            },
        )
        with patch.object(entry, "check_original_decision") as decide:
            for owners in ([], ["Base"], ["LocalSpec", "Base"]):
                decide.return_value = {"compiler": {"resolved_symbols": {"valid": owners}}}
                with self.subTest(owners=owners), self.assertRaisesRegex(
                    Unsupported, "ambiguous_predicate_reference"
                ):
                    entry._check(self.case, Memory(32), 0)
