"""Admission checks independent of any library or benchmark predicate name."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, patch

from spectest.auto_bound_entry import _admit, _cell_assertion, _layout_sizes, _validate_run
from spectest.concrete_memory import Memory
from spectest.core import run_job
from spectest.heap_encoding import Unsupported


class CellAssertionTests(unittest.TestCase):
    def test_failed_replay_preserves_both_diagnostics_without_admission(self):
        error = {"Main Error Message": "control flow failed", "line": 7}
        execute = Mock(return_value={
            "status": "ERROR",
            "reason": "field_layout_context_mismatch",
            "error": "missing goal",
            "executor_error": error,
        })
        pending = (execute, Path("."), (None, [], Memory.from_binding(32, [])), [])
        case = {"generated_inputs": [], "target_layout": {}, "vc": {}, "status": "UNKNOWN"}
        with (
            patch("spectest.auto_bound_entry._eligible", return_value=True),
            patch("spectest.auto_bound_entry._check", return_value={"proof": {"certificate": "KERNEL_CHECKED"}}),
        ):
            result = _admit(case, pending, 1000)
        self.assertEqual(result["reason"], "unconfirmed_entry_replay")
        self.assertEqual(result["entry_match"]["status"], "UNKNOWN")
        attempt, = result["entry_match"]["attempts"]
        self.assertEqual(attempt["execution_error"], "missing goal")
        self.assertEqual(attempt["executor_error"], error)

    def test_incomplete_projection_still_checks_the_entire_observed_heap(self):
        for fixed in (True, False):
            memory = Memory.from_binding(32, []) if fixed else Memory(32)
            memory.skipped.append("nonintegral extent")
            execute = Mock()
            pending = (execute, Path("."), (None, [], memory), [])
            with (
                self.subTest(fixed=fixed),
                patch("spectest.auto_bound_entry._eligible", return_value=True),
                patch("spectest.auto_bound_entry._check", side_effect=Unsupported("unknown")) as check,
            ):
                result = _admit({"generated_inputs": ["v"]}, pending, 1000)
                self.assertEqual(check.call_count, int(fixed))
                self.assertEqual(result["entry_match"]["status"], "UNKNOWN")
                execute.assert_not_called()

    def test_native_bits_remain_typed_in_the_entry_obligation(self):
        for kind, bits in [("float", 32), ("double", 64)]:
            h = Memory(32)
            h.put(128, kind, -0.0)
            self.assertEqual(
                _cell_assertion(128, *h.cells[128]),
                f"(naive_C_Rules.store_{kind} (128) (fp{bits}_of_bits {1 << (bits-1)}))",
            )
            self.assertEqual(
                _cell_assertion(128, kind, None),
                f"(naive_C_Rules.undef_store_{kind} (128))",
            )
            with self.assertRaisesRegex(Unsupported, "invalid_floating_cell"):
                _cell_assertion(128, kind, "fp32:0x0")
        with self.assertRaisesRegex(Unsupported, "unsupported_entry_cell"):
            _cell_assertion(128, "I128", None)


class BoundEntryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            raise unittest.SkipTest("requires the QCP Coq 8.20.1 environment")
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        dep = cls.folder / "dependencies/coq/Views.v"
        dep.parent.mkdir(parents=True)
        dep.write_text(
            """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
Definition packed (p a b : Z) : Assertion :=
    (p + 4) # Int |-> b ** p # Int |-> a.
Definition prefix_only (p a b : Z) : Assertion := p # Int |-> a.
Definition increasing (a b : Z) : Prop := a < b.
"""
        )
        source = cls.folder / "sample.c"
        source.write_text(
            """/*@ Import Coq Require Import Views */
/*@ Extern Coq (packed : Z -> Z -> Z -> Assertion)
               (prefix_only : Z -> Z -> Z -> Assertion)
               (increasing : Z -> Z -> Prop) */
struct block { int left; int right; };
int change(struct block *p)
/*@ good With x y
    Require increasing(x,y) && packed(p,x,y)
    Ensure __return == x && packed(p,y,x) */
/*@ wrong With x y
    Require packed(p,x,y)
    Ensure __return == y && packed(p,y,x) */
/*@ guard With x y
    Require increasing(y,x) && packed(p,x,y)
    Ensure __return == x && packed(p,y,x) */
/*@ extra With x y
    Require prefix_only(p,x,y)
    Ensure __return == x && packed(p,y,x) */
{
    int a = p->left;
    p->left = p->right;
    p->right = a;
    return a;
}
"""
        )
        path = cls.folder / "job.json"
        cls.job = {
            "source": str(source),
            "function": "change",
            "qcp": {"execution": "inline"},
            "binds": [
                {"id": s, "spec": s} for s in ("good", "wrong", "guard", "extra")
            ],
        }
        path.write_text(json.dumps(cls.job))
        cls.report = run_job(path, cls.folder / "out")
        cls.good, cls.wrong, cls.guard, cls.extra = cls.report["results"]

    def test_exact_heap_with_reordered_fields_and_unchanged_native_report(self):
        native = json.loads(Path(self.report["native_report"]).read_bytes())["results"][
            0
        ]
        self.assertEqual(native["reason"], "concrete_entry_unavailable")
        self.assertNotIn("entry_match", native)
        self.assertEqual(self.good["entry_match"]["status"], "MATCHED")
        attempt = self.good["entry_match"]["attempts"][0]
        self.assertEqual(
            attempt["proof"]["goal_sha256"], native["vc"]["immutable_sha256"]["goal"]
        )
        self.assertTrue(self.good["instance"]["complete"])
        self.assertTrue(self.good["memory_search"]["exact_memory_match"])
        self.assertEqual(self.good["instance"]["return_value"], 1)
        self.assertEqual(self.good["status"], "PASS")

    def test_cached_libraries_never_reuse_a_goal_or_a_verdict(self):
        first, second = (
            case["entry_match"]["attempts"][0]["proof"]
            for case in (self.good, self.wrong)
        )
        self.assertTrue(second["compiler"]["dependency_cache_hit"])
        self.assertNotEqual(first["goal_sha256"], second["goal_sha256"])
        self.assertEqual((self.good["status"], self.wrong["status"]), ("PASS", "FAIL"))

    def test_bad_return_is_not_filtered_out(self):
        self.assertEqual(self.wrong["entry_match"]["status"], "MATCHED")
        self.assertEqual(self.wrong["status"], "FAIL")
        self.assertEqual(len(self.wrong["entry_match"]["attempts"]), 1)

    def test_false_guard_or_unowned_cell_cannot_admit_a_probe(self):
        for case in (self.guard, self.extra):
            with self.subTest(case=case["id"]):
                self.assertEqual(case["entry_match"]["status"], "UNKNOWN")
                self.assertEqual(case["status"], "UNKNOWN")
                self.assertFalse(case["instance"]["complete"])

    def test_resolved_bind_replays_without_guessing_new_inputs(self):
        replay = json.loads(Path(self.report["resolved_binds"]).read_bytes())
        path = self.folder / "replay.json"
        path.write_text(json.dumps(dict(self.job, binds=replay[:1])))
        (case,) = run_job(path, self.folder / "replay")["results"]
        self.assertEqual(case["generated_inputs"], [])
        self.assertEqual(case["instance"], self.good["instance"])
        self.assertEqual(case["status"], "PASS")

    def test_explicit_wrong_payload_never_executes_a_different_heap(self):
        (bind, *_) = json.loads(Path(self.report["resolved_binds"]).read_bytes())
        bind["memory"][0]["value"] += 10
        path = self.folder / "wrong-memory.json"
        path.write_text(json.dumps(dict(self.job, binds=[bind])))
        (case,) = run_job(path, self.folder / "wrong-memory")["results"]
        self.assertEqual(case["generated_inputs"], [])
        self.assertNotEqual(case["status"], "PASS")
        self.assertFalse(case["instance"]["complete"])

    def test_rocq_reduction_checks_payload_and_exact_owned_heap(self):
        from spectest.auto_projection import project_decision

        case = json.loads(Path(self.report["native_report"]).read_bytes())["results"][0]
        record = dict(
            layout=case["target_layout"],
            local_semantics="same-program-environment/v1",
            check_mode="exact",
            vc=dict(
                kind="entailment", path="PROP[]\nLOCAL[]\nSEP[packed(4096, 1, 2)]\n"
            ),
        )
        for cells, valid in (
            ("store(4096, 1, signed int); store(4100, 2, signed int)", True),
            ("store(4096, 1, signed int); store(4100, 3, signed int)", False),
            ("store(4096, 1, signed int)", False),
            ("store(4096, 1, signed int); store(4096, 2, signed int)", False),
        ):
            with self.subTest(cells=cells):
                record["vc"]["goal"] = f"PROP[]\nLOCAL[]\nSEP[{cells}]\n"
                result = project_decision(case, record, 2000, 20000)
                if valid:
                    self.assertIsNotNone(result)
                    self.assertEqual(result["status"], "VALID")
                    self.assertEqual(result["certificate"], "NOT_CHECKED")
                else:
                    self.assertIsNone(result)

    def test_replay_rejects_stale_binding_layout_or_heap(self):
        memory = Memory(32)
        for cell in self.good["memory_search"]["plan"]["cells"]:
            memory.put(cell["address"], cell["type"], cell["value"])
        for key in ("bindings", "target_layout", "instance"):
            case = deepcopy(self.good)
            if key == "instance":
                case[key]["initial_memory"][0]["value"] += 1
            else:
                case[key] = {}
            with self.subTest(key=key), self.assertRaises(Unsupported):
                _validate_run(self.good, case, memory)

    def test_ambiguous_layout_does_not_supply_a_size(self):
        layout = deepcopy(self.good["target_layout"])
        self.assertEqual(_layout_sizes(layout)["block"], 8)
        layout["aliases"].append(
            {"name": "block", "type": {"kind": "basic", "name": "int"}}
        )
        self.assertNotIn("block", _layout_sizes(layout))
