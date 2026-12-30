"""Concrete entry proofs must never turn a caller's frame into callee access."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, patch

from spectest import auto_bound_entry as entry
from spectest import auto_owned_replay as replay
from spectest import core
from spectest.concrete_memory import Memory
from spectest.coq_objects import entry_dependency_cache
from spectest.heap_encoding import Unsupported

GOAL = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
Definition read_precondition_wit_1 :=
exists (xs: (@list Z)) ,
exists (v: Z) ,
exists (p: Z) ,
~ ((“ p <> 0 ” && “ v = 6 ” && “ p = 128 ” && “ xs = (6 :: nil)%list ” &&
    p # Int |-> v) |-- “ False ”).
Module Type VC_Correct.
Axiom proof_of_read_precondition_wit_1 : read_precondition_wit_1.
End VC_Correct.
"""

SOURCE = """int read(int *p)
/*@ original With v (xs : list Z) Require p != 0 && view(p,xs) Ensure __return == v */
/*@ With v (xs : list Z) Require p != 0 && view(p,xs) Ensure __return == v */
{ return *p; }
"""


class OwnedReplayTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        goal = self.root / "input_goal.v"
        goal.write_text(GOAL)
        layout = {
            "schema": "sac-target-layout/v1",
            "architecture_bits": 32,
            "pointer_size": 4,
            "memory_rules": "naive_C_Rules",
            "aliases": [],
            "aggregates": [],
        }
        vc = {
            "files": {"goal": str(goal)},
            "immutable_sha256": {"goal": core._sha256(goal)},
            "target_layout": layout,
            "qcip_root": str(core.bundled_qcip_root()),
            "function": "read",
            "coq_dependencies": [],
            "runtime_dependencies": [],
            "generated_coq_dependencies": [],
        }
        manifest = self.root / "manifest.json"
        manifest.write_text(json.dumps(vc))
        vc["manifest"] = str(manifest)
        cells = [
            {"address": 128, "type": "int", "value": 6},
            {"address": 132, "type": "int", "value": 12},
        ]
        self.full = Memory.from_binding(32, cells)
        self.full.bind("v", [128], 6)
        self.bound = core.BindCase("one", {"p": 128}, {"v": 6, "xs": [6]}, {}, None, cells)
        self.case = {
            "id": "one",
            "status": "UNKNOWN",
            "reason": "residual_vc_requires_proof",
            "precondition_result": "SAT",
            "scope": "execution",
            "execution_completed": True,
            "execution_strategy": "modular",
            "execution_semantics": "modular-symbolic/v1",
            "result_scope": "contract-and-invariant-symbolic",
            "annotation_policy": "check-preserve",
            "declaration_call_policy": "contract-symbolic/v1",
            "call_vc": True,
            "assertion_vc": True,
            "invariant_vc": True,
            "sampling_events": [],
            "abstraction_events": [],
            "resource_transfers": [],
            "bindings": self.bound.values,
            "arguments": self.bound.arguments,
            "generated_inputs": ["v"],
            "type_bindings": {},
            "spec": None,
            "target_layout": layout,
            "vc": vc,
            "preconditions": [{"goal": "read_precondition_wit_1", "status": "SAT"}],
            "residual_vcs": ["proof_of_read_return_wit_1"],
            "vc_results": [{"kind": "return", "status": "UNKNOWN"}],
            "memory_search": {
                "fixed": True,
                "plan": self.full.receipt(),
                "exact_memory_match": False,
                "caller_frame": cells[1:],
            },
            "instance": {
                "initial_memory": cells[:1],
                "entry_branch": 1,
                "predicate_view": True,
                "entry_only": True,
                "entry_confirmed": True,
                "complete": False,
            },
        }
        self.set_source(self.case, "original", SOURCE)
        self.fresh = deepcopy(self.case)
        self.fresh.update(
            status="PASS", residual_vcs=[], vc_results=[{"kind": "return", "status": "VALID"}]
        )
        self.fresh["instance"]["predicate_view"] = False
        self.set_source(
            self.fresh,
            "fresh",
            SOURCE.replace("original", "fresh").replace(
                "p != 0 && view(p,xs)", "data_at(128,int,6)", 1
            ),
        )
        self.execute = Mock(return_value=self.fresh)
        self.proof = {
            "proof": {
                "certificate": "KERNEL_CHECKED",
                "proof_roots": ["read_precondition_wit_1"],
                "goal_sha256": core._sha256(goal),
                "manifest_sha256": core._sha256(manifest),
            }
        }

    def set_source(self, case, name, text):
        path = self.root / (name + ".c")
        path.write_text(text)
        case.update(
            generated_source=str(path),
            generated_source_sha256=core._sha256(path),
            command=["tool", "--spec", name],
        )

    def attempt(self, *, first=None, annotation="", roots=None):
        origin = {
            k: "same"
            for k in (
                "binary_sha256",
                "runtime_source_sha256",
                "source_sha256",
                "included_source_sha256",
                "spec_sha256",
            )
        }
        candidate = self.bound, ["v"], self.full
        pending = self.execute, self.root, candidate, first or self.case, origin, annotation
        with (
            patch.object(replay, "_roots", return_value=roots or {}),
            patch.object(entry, "_check", return_value=self.proof),
        ):
            return replay.replay_owned_entries(
                {"provenance": origin, "results": [self.case]}, {"one": pending}, 1000
            )["results"][0]

    def test_replay_projects_only_owned_cells_and_keeps_the_original(self):
        before = deepcopy(self.case)
        result = self.attempt()
        projected = self.execute.call_args.kwargs["replay_owned"]
        self.assertEqual(projected.snapshot(), self.bound.memory[:1])
        self.assertEqual(result["memory_search"]["plan"]["cells"], self.bound.memory)
        self.assertEqual(self.case, before)
        self.assertEqual(result["status"], "PASS")
        (info,) = result["entry_match"]["attempts"]
        self.assertEqual(info["original_residual_vcs"], self.case["residual_vcs"])
        self.assertEqual(info["caller_frame"], self.bound.memory[1:])

    def test_guard_retry_may_only_add_the_checked_annotation(self):
        suffix = '\n/*@ include strategies "checked.strategies" */\n'
        first = deepcopy(self.case)
        self.set_source(first, "original", SOURCE + suffix)
        # The fallback and guarded output directories are distinct.
        self.case["generated_source"] = str(self.root / "plain.c")
        Path(self.case["generated_source"]).write_text(SOURCE)
        fresh = Path(self.fresh["generated_source"]).read_text()
        self.set_source(self.fresh, "fresh", fresh + suffix)
        result = self.attempt(first=first, annotation=suffix)
        self.assertEqual(result["status"], "PASS", result)
        self.execute.reset_mock()
        for annotation in ("", suffix + "/* changed */"):
            result = self.attempt(first=first, annotation=annotation)
            self.assertEqual(result["status"], "UNKNOWN")
        self.execute.assert_not_called()

    def test_a_checked_negative_is_not_filtered_out(self):
        root = "proof_of_read_return_wit_1"
        self.fresh.update(
            status="FAIL",
            reason="invalid_path_vc",
            returncode=0,
            residual_vcs=[root],
            vc_results=[{"kind": "return", "status": "INVALID"}],
        )
        self.assertEqual(self.attempt(roots={root: 0})["status"], "FAIL")
        self.assertEqual(self.attempt()["status"], "UNKNOWN")

    def test_missing_or_foreign_evidence_cannot_start_replay(self):
        for key, value in (
            ("certificate", "NOT_CHECKED"),
            ("proof_roots", ["other"]),
            ("goal_sha256", "wrong"),
        ):
            with self.subTest(key=key), patch.dict(self.proof["proof"], {key: value}):
                self.assertEqual(self.attempt()["status"], "UNKNOWN")
        for key, value in (
            ("entry_confirmed", False),
            ("entry_branch", 2),
            ("pending_effect_vcs", [1]),
        ):
            with self.subTest(key=key), patch.dict(self.case["instance"], {key: value}):
                self.assertEqual(self.attempt()["status"], "UNKNOWN")
        with patch.dict(self.full.sources, {"v": [132]}):
            self.assertEqual(self.attempt()["status"], "UNKNOWN")
        self.execute.assert_not_called()

    def test_no_switch_of_mode_ownership_contract_or_obligations(self):
        for case, field, replacement in (
            (self.fresh, "execution_strategy", "inline"),
            (self.fresh, "assertion_vc", False),
            (self.fresh, "resource_transfers", [{"frame": 1}]),
            (self.fresh, "residual_vcs", ["proof_of_hidden"]),
            (self.fresh, "vc_results", [{"status": "INVALID"}]),
            (self.fresh["instance"], "initial_memory", self.bound.memory),
            (self.fresh["instance"], "entry_confirmed", False),
            (self.fresh["memory_search"], "caller_frame", []),
            (self.fresh["vc"], "runtime_dependencies", [{"module": "Other", "sha256": "changed"}]),
        ):
            with self.subTest(field=field), patch.dict(case, {field: replacement}):
                self.assertEqual(self.attempt()["status"], "UNKNOWN")
        source = Path(self.fresh["generated_source"]).read_text()
        for text in (
            source.replace("__return == v", "1 == 1", 1),
            source.replace("return *p;", "return 6;"),
        ):
            self.set_source(self.fresh, "fresh", text)
            self.assertEqual(
                self.attempt()["owned_replay"]["reason"], "changed_replay_continuation"
            )

    def test_vc_binder_order_requires_all_values_and_checks_types(self):
        self.assertEqual(replay._witnesses(self.case), [[6], 6, 128])
        for values in ({"v": 6}, {"xs": 6, "v": 6}, {"p": 128, "xs": [6], "v": 6}):
            with self.subTest(values=values), self.assertRaises(Unsupported):
                replay._witnesses(dict(self.case, bindings=values))

    @entry_dependency_cache()
    def test_rocq_rejects_wrong_binder_caller_cells_and_changed_payload(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        owned = replay._footprint(self.case, self.full)
        terms = replay._witnesses(self.case)

        def check(heap, values):
            return entry._check(self.case, heap, time.monotonic() + 25, bound_witnesses=values)

        self.assertEqual(check(owned, terms)["proof"]["certificate"], "KERNEL_CHECKED")
        wrong = Memory.from_binding(32, [{"address": 128, "type": "int", "value": 5}])
        for heap, values in ((owned, [[4], 6, 128]), (self.full, terms), (wrong, terms)):
            with (
                self.subTest(values=values, heap=heap),
                self.assertRaises(subprocess.CalledProcessError),
            ):
                check(heap, values)
