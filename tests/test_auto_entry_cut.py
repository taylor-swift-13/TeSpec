"""The physical heap and every original proof obligation survive the entry cut."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from spectest import auto_bound_entry, auto_entry_cut, auto_route, core


class EntryCutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        binary = Path(os.environ.get("TESPEC_TEST_EXECUTOR") or os.environ.get("SAC_SYMEXEC")
                      or core.bundled_qcp_binary())
        coqc = shutil.which(os.environ.get("COQC", "coqc"))
        if not binary.is_file() or not coqc or "version 8.20.1" not in subprocess.check_output(
                [coqc, "-v"], text=True):
            raise unittest.SkipTest("requires QCP and Coq 8.20.1")
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        folder = cls.folder = Path(temp.name)
        dep = folder / "dependencies/coq/Views.v"
        dep.parent.mkdir(parents=True)
        dep.write_text("""From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
Definition box (p v : Z) : Assertion := p # Int |-> v.
""")
        source = folder / "sample.c"
        source.write_text("""/*@ Import Coq Require Import Views */
/*@ Extern Coq (box : Z -> Z -> Assertion) */
int read_box(int *p)
/*@ With v Require box(p,v) Ensure __return == v && box(p,v) */;
int use_box(int *p, int *q)
/*@ With a Require box(p,a) * data_at(q,int,99)
           Ensure __return == a && box(p,a) * data_at(q,int,99) */
{ return read_box(p); }
""")
        job = folder / "job.json"
        job.write_text(json.dumps({
            "source": str(source), "function": "use_box",
            "qcp": {"execution": "modular", "binary": str(binary.resolve()),
                    "qcip_root": os.environ.get("TESPEC_TEST_RUNTIME") or str(core.bundled_qcip_root()),
                    "timeout_seconds": 60},
            "binds": [{
                "id": "fixed", "args": {"p": 4096, "q": 8192}, "values": {"a": 19},
                "memory": [{"address": 4096, "type": "int", "value": 19},
                           {"address": 8192, "type": "int", "value": 99}],
            }],
        }))
        pending = {}
        native = core._run_job(job, folder / "native", backend="native", entry_attempts=pending)
        cls.original, = native["results"]
        execute, directory, cls.candidate, alternatives = pending["fixed"]

        def observe(*args, **kw):
            result = execute(*args, **kw)
            if kw.get("entry_cut"):
                cls.cut = kw["entry_cut"]
            else:
                cls.physical = deepcopy(result)
            return result

        pending["fixed"] = observe, directory, cls.candidate, alternatives
        with patch.object(core, "_run_measured", wraps=core._run_measured) as measured:
            cls.report = auto_bound_entry.admit_entries(native, pending, 20000, folder)
            cls.timeout = measured.call_args.kwargs["timeout"]
        cls.replay, = cls.report["results"]
        cls.attempt, = cls.replay["entry_match"]["attempts"]

    def test_same_c_and_heap_checked_on_both_sides_of_the_call(self):
        case, = auto_route.run_auto(self.report, self.folder / "auto")["results"]
        self.assertEqual(case["status"], "PASS")
        self.assertEqual(self.attempt["proof"]["certificate"], "KERNEL_CHECKED")
        self.assertEqual(case["entry_cut"]["physical"]["reason"], "unresolved_call_permission")
        self.assertEqual(case["instance"], self.physical["instance"])
        self.assertEqual(case["memory_search"], self.physical["memory_search"])
        self.assertLessEqual(self.timeout, 20)
        self.assertGreater(case["native_elapsed_seconds"], self.physical["native_elapsed_seconds"])
        body = Path(case["generated_source"]).read_text()
        start = body.index("\n  /*@ Assert ")
        end = body.index("*/\n", start) + 3
        self.assertEqual(body[:start] + body[end:], Path(self.physical["generated_source"]).read_text())
        self.assertIn("box(p,a) * data_at(q,int,99)", body[start:end])
        self.assertGreater(case["resource_transfers"][0]["frame"], 0)
        cut, post = case["vc_results"]
        self.assertEqual([cut["kind"], post["kind"]], ["entailment", "return"])
        self.assertEqual((cut["status"], post["status"]), ("VALID", "VALID"))
        self.assertEqual(cut["proof_roots"], case["entry_cut"]["proof_roots"])

    def test_abstract_countermodel_cannot_refute_concrete_entry_or_hide_itp_task(self):
        with (
            patch.object(auto_route, "_solve_auto_record",
                         return_value={"status": "INVALID", "reason": "countermodel"}),
            patch.object(auto_route, "_same_counterexample", return_value=True),
        ):
            case, = auto_route.run_auto(self.report, self.folder / "negative")["results"]
        self.assertEqual(case["status"], "UNKNOWN")
        self.assertEqual(case["auto_route"]["results"][0]["status"], "INVALID")
        self.assertEqual(case["vc_results"][0]["status"], "UNKNOWN")
        self.assertEqual(case["auto_route"]["decision_goals"], self.replay["residual_vcs"])

    def test_reject_changed_context_or_missing_obligations(self):
        for change in (
            lambda c: c["arguments"].update(q=4096),
            lambda c: c["bindings"].update(a=18),
            lambda c: c["target_layout"].update(architecture_bits=64),
            lambda c: c["instance"]["initial_memory"][0].update(value=0),
            lambda c: c["memory_search"].update(caller_frame=[{}]),
            lambda c: c["vc"].update(coq_dependencies=[]),
            lambda c: c["command"].remove("--assertion-vc"),
            lambda c: c["vc_results"][0].update(proof_roots=[]),
            lambda c: c["vc_results"].pop(),
            lambda c: c.update(status="FAIL"),
        ):
            replay = deepcopy(self.replay)
            change(replay)
            with self.subTest(change=change), self.assertRaises(ValueError):
                auto_entry_cut._validate(self.original, self.physical, replay,
                                         self.cut, self.candidate[2])
        with self.assertRaisesRegex(ValueError, "changed_cut_execution"):
            auto_entry_cut._validate(self.original, self.physical, self.replay,
                                     replace(self.cut, source=self.cut.source + " "), self.candidate[2])

    def test_conditional_split_cannot_hide_a_provable_entry_cut(self):
        # Use the same proven entry and replay, but let a conjectured split
        # take the first derivation all the way to a symbolic exit.
        alt = deepcopy(self.physical)
        alt.update(execution_completed=True, executor_error=None, reason="residual_vc_requires_proof", vc_results=[
            dict(kind="partial_solve", status="UNKNOWN", binding_guard=True,
                 proof_roots=["use_box_partial_solve_wit_1_pure"]),
            dict(kind="return", status="VALID"),
        ])
        alt["instance"].update(binding_proposals=1, pending_effect_vcs=[0])
        self.assertEqual(auto_entry_cut._blocked_entry(alt), self.physical["instance"])
        auto_entry_cut._validate(self.original, alt, self.replay, self.cut, self.candidate[2])
        for change in (
            lambda c: c["instance"].update(pending_effect_vcs=[0, 1]),
            lambda c: c["instance"].update(binding_proposals=2),
            lambda c: c["instance"].update(complete=True),
            lambda c: c["vc_results"][0].update(proof_roots=[]),
            lambda c: c["vc_results"][0].update(binding_guard=False),
            lambda c: c["vc_results"][1].update(status="INVALID"),
            lambda c: c["instance"]["initial_memory"][0].update(value=0),
        ):
            other = deepcopy(alt)
            change(other)
            with self.subTest(change=change), self.assertRaises(ValueError):
                auto_entry_cut._validate(self.original, other, self.replay, self.cut, self.candidate[2])

    def test_no_fresh_budget_and_no_promotion_of_a_failed_attempt(self):
        execute = Mock(return_value=dict(self.physical, status="FAIL", native_elapsed_seconds=4))
        for changes, deadline in (({}, 0), ({"execution_strategy": "inline"}, float("inf")),
                                  ({"assertion_vc": False}, float("inf"))):
            auto_entry_cut.retry_cut(self.original, dict(self.physical, **changes), execute,
                                     self.folder, self.candidate, None, self.attempt, deadline)
        execute.assert_not_called()
        attempt = deepcopy(self.attempt)
        attempt["proof"]["certificate"] = "NOT_CHECKED"
        auto_entry_cut.retry_cut(self.original, self.physical, execute, self.folder, self.candidate,
                                 None, attempt, time.monotonic() + 5)
        execute.assert_not_called()
        fallback = auto_entry_cut.retry_cut(
            self.original, self.physical, execute, self.folder, self.candidate,
            None, deepcopy(self.attempt), time.monotonic() + 5,
        )
        execute.assert_called_once()
        self.assertEqual(fallback, dict(self.physical, native_elapsed_seconds=4))
