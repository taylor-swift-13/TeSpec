"""Exercise the decision procedure on original QCP roots with a real Coq checker."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from spectest.auto_decide import prove_original_decide
from spectest.auto_decide_negative import refute_original_decide
from spectest.auto_route import run_auto
from spectest.core import run_job

REPO = Path(__file__).resolve().parents[1]


class AutoDecideTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            raise unittest.SkipTest("requires the QCP Coq 8.20 environment")
        environment = patch.dict(os.environ, COQC=compiler)
        environment.start()
        cls.addClassCleanup(environment.stop)
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        library = cls.root / "dependencies/coq/Parity.v"
        library.parent.mkdir(parents=True)
        library.write_text(
            "From Coq Require Import ZArith Bool.\n"
            "Definition acceptable (n : Z) : Prop := Z.odd n = true /\\ (0 < n)%Z.\n"
        )
        source = cls.root / "sample.c"
        source.write_text(
            '#include "verification_stdlib.h"\n'
            "/*@ Import Coq Require Import Parity */\n"
            "/*@ Extern Coq (acceptable : Z -> Prop) */\n"
            "int sample(int x) /*@ Require emp Ensure acceptable(__return) && emp */\n"
            "{ return x; }\n"
        )
        job = cls.root / "job.json"
        job.write_text(
            json.dumps(
                {
                    "source": str(source),
                    "function": "sample",
                    "binds": [
                        {"id": f"n{n}", "values": {}, "args": {"x": n}} for n in (3, 4)
                    ],
                    "qcp": {
                        "execution": "inline",
                        "qcip_root": str(REPO / "runtime/qcip"),
                        "binary": str(REPO / "bin/tespec-symexec"),
                        "include_dirs": [
                            str(REPO / "runtime/qcip/QCP_examples/QCP_demos_human")
                        ],
                    },
                }
            )
        )
        cls.native = run_job(job, cls.root / "native", backend="native")

    def predicate_call(self, source, name, arity=1):
        """Read the actual binders used as arguments in the frozen postcondition."""
        argument = r"\s+([A-Za-z_][A-Za-z0-9_']*)"
        call = re.search(r"\(" + re.escape(name) + argument * arity + r"\s*\)", source)
        self.assertIsNotNone(call, f"missing {name} application in frozen goal")
        return call

    def test_interrupted_root_can_use_later_savings_but_only_after_first_pass(self):
        from spectest.auto_decide import prove_original_batch

        job = json.loads((self.root / "job.json").read_text())
        job["binds"].insert(1, {"id": "n5", "values": {}, "args": {"x": 5}})
        path = self.root / "credits.json"
        path.write_text(json.dumps(job))
        native = run_job(path, self.root / "credits-native", backend="native")
        order = []

        def interrupt(case, records, limit, *, diagnostics):
            order.append(case["id"])
            if len(order) == 1:
                for d in diagnostics:
                    d["reason"] = "timeout"
                return [None] * len(records)
            return prove_original_batch(case, records, limit, diagnostics=diagnostics)

        with patch("spectest.auto_decide.prove_original_batch", side_effect=interrupt):
            report = run_auto(native, self.root / "credits-auto")
        self.assertEqual(order, ["n3", "n5", "n4", "n3"])
        self.assertEqual([r["status"] for r in report["results"]], ["PASS", "PASS", "FAIL"])
        first, _, last = report["results"]
        item, = first["auto_route"]["results"]
        proof = json.loads(Path(item["artifact"]).read_bytes())
        self.assertEqual(proof["first_proof"]["reason"], "timeout")
        self.assertEqual(proof["certificate"], "KERNEL_CHECKED")
        self.assertEqual(proof["proof_roots"], first["vc_results"][0]["proof_roots"])
        self.assertEqual(proof["goal_sha256"], first["vc"]["immutable_sha256"]["goal"])
        self.assertEqual(last["auto_route"]["results"][0]["status"], "INVALID")
        events = report["proof_credits"]["events"]
        self.assertEqual([e["id"] for e in events], order)
        self.assertEqual([e["phase"] for e in events], ["positive"] * 3 + ["retry"])
        self.assertEqual(proof["recovered_with_credit_ms"], events[-1]["per_group_ms"])
        self.assertLessEqual(events[-1]["per_group_ms"], events[1]["saved_ms"])

    def test_one_timeout_splits_two_original_assertions_without_restarting_the_call(self):
        from spectest.auto_decide import check_original_decision
        from tools.benchmark.credit_study import verify_branch

        source = self.root / "interrupted.c"
        source.write_text((self.root / "sample.c").read_text().replace(
            "{ return x; }",
            "{ /*@ Assert acceptable(x) && emp */ x = x + 2; "
            "/*@ Assert acceptable(x) && emp */ return x; }",
        ))
        job = json.loads((self.root / "job.json").read_text())
        job["source"] = str(source)
        job["qcp"]["assertion_vc"] = True
        job["binds"] = [dict(id=f"n{n}", args=dict(x=n), values={}) for n in (3, 5, 7)]
        path = source.with_suffix(".json")
        path.write_text(json.dumps(job))
        native = run_job(path, self.root / "split-native", backend="native")
        before = deepcopy(native)
        calls = []

        def check(case, record, *args, **kwargs):
            if case["id"] == "n3" and record["vc"]["kind"] == "entailment":
                calls.append(tuple(record["vc"]["proof_roots"]))
                if len(calls) == 1:
                    raise subprocess.TimeoutExpired("coqc", 20)
            return check_original_decision(case, record, *args, **kwargs)

        with patch("spectest.auto_decide.check_original_decision", side_effect=check):
            report = run_auto(native, self.root / "split-auto")
        self.assertEqual(before, native)
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0], calls[1] + calls[2])
        self.assertEqual([r["status"] for r in report["results"]], ["PASS"] * 3)
        self.assertEqual(verify_branch(report)["events"][-1]["partitions"], [2])
        for item in report["results"][0]["auto_route"]["results"]:
            proof = json.loads(Path(item["artifact"]).read_bytes())
            self.assertEqual(proof["certificate"], "KERNEL_CHECKED")
            self.assertEqual("first_proof" in proof, proof["input"]["vc"]["kind"] == "entailment")

    def test_bound_return_and_store_check_the_original_higher_order_post(self):
        library = self.root / "dependencies/coq/Resume.v"
        library.write_text(
            r"""From Coq Require Import ZArith.
Definition applies (n : Z) (k : Z -> unit -> Prop) :=
  exists s : unit, True /\ forall r t, r = n /\ s = t -> k r t.
Definition accepted (n : Z) := applies n (fun r _ => r = 7%Z).
"""
        )
        source = self.root / "update.c"
        source.write_text(
            """#include "verification_stdlib.h"
/*@ Import Coq Require Import Resume */
/*@ Extern Coq (accepted : Z -> Prop) */
int update(int *p, int delta, int value)
/*@ Require data_at(p, int, 3)
    Ensure accepted(__return) && data_at(p, int, 7) */
{
    *p = value;
    return value + delta;
}
"""
        )
        job = json.loads((self.root / "job.json").read_text())
        job.update(
            source=str(source),
            function="update",
            binds=[
                {"id": name, "args": {"p": 4096, "delta": delta, "value": value}}
                for name, delta, value in [
                    ("correct", 0, 7),
                    ("wrong_return", -1, 7),
                    ("wrong_cell", 1, 6),
                ]
            ],
        )
        path = self.root / "update.json"
        path.write_text(json.dumps(job))
        report = run_job(path, self.root / "update", backend="auto")
        correct, wrong_return, wrong_cell = report["results"]
        for result, ret, value in zip(
            report["results"], (7, 6, 7), (7, 7, 6), strict=True
        ):
            instance = result["instance"]
            self.assertTrue(instance["complete"], result["reason"])
            self.assertEqual(instance["return_value"], ret)
            self.assertEqual(instance["final_memory"][0]["value"], value)
        self.assertEqual(correct["status"], "PASS", correct["reason"])
        (post,) = [v for v in correct["vc_results"] if v["kind"] == "return"]
        self.assertEqual(post["auto_decision"]["certificate"], "KERNEL_CHECKED")
        for wrong in (wrong_return, wrong_cell):
            self.assertIn(wrong["status"], ("UNKNOWN", "FAIL"))
            self.assertNotEqual(wrong["phases"]["postcondition"], "PASS")

    def test_original_concrete_proposition_drives_public_auto_verdict(self):
        original = deepcopy(self.native)
        self.assertEqual(
            [c["status"] for c in original["results"]], ["UNKNOWN", "UNKNOWN"]
        )
        report = run_auto(self.native, self.root / "auto", timeout_ms=10000)
        positive, negative = report["results"]
        self.assertEqual(positive["status"], "PASS", positive["auto_route"])
        self.assertTrue(positive["auto_route"]["parent_coverage"])
        (item,) = positive["auto_route"]["results"]
        decision = json.loads(Path(item["artifact"]).read_text())
        self.assertEqual(decision["certificate"], "KERNEL_CHECKED")
        self.assertEqual(decision["reason"], "original_decide_kernel_checked")
        self.assertEqual(
            decision["proof_roots"], positive["vc_results"][0]["proof_roots"]
        )
        self.assertEqual(
            decision["goal_sha256"], positive["vc"]["immutable_sha256"]["goal"]
        )
        self.assertEqual(negative["status"], "FAIL", negative["auto_route"])
        (refuted,) = negative["auto_route"]["results"]
        self.assertEqual(refuted["status"], "INVALID")
        self.assertEqual(refuted["reason"], "original_refutation_kernel_checked")
        self.assertEqual(refuted["certificate"], "KERNEL_CHECKED")
        witness = json.loads(Path(refuted["artifact"]).read_text())["counterexample"]
        goal = Path(negative["vc"]["files"]["goal"]).read_text()
        binder = self.predicate_call(goal, "acceptable")[1]
        self.assertEqual(witness["bindings"], {binder: {"type": "Z", "value": 4}})
        self.assertEqual(witness["state"], "SimpleC.SL.ConAssertion.empty_state")
        self.assertEqual(self.native, original)

    def test_imported_integer_constant_cannot_become_a_free_smt_variable(self):
        # This module has an attribute the passive export scanner cannot read.
        # Treating threshold as a fresh SMT integer would refute the n=7 VC.
        (self.root / "dependencies/coq/BoundOracle.v").write_text(
            "From Coq Require Import ZArith Classes.DecidableClass.\n"
            "Definition threshold : Z := 7%Z.\n"
            "#[global] Instance threshold_eq n : DecidableClass.Decidable (n = threshold) "
            ":= Z.Decidable_eq_Z n threshold.\n"
        )
        source = self.root / "threshold.c"
        source.write_text(
            '#include "verification_stdlib.h"\n'
            "/*@ Import Coq Require Import BoundOracle */\n"
            "/*@ Extern Coq (threshold : Z) */\n"
            "int sample(int x) /*@ Require emp Ensure __return == threshold && emp */ { return x; }\n"
        )
        job = json.loads((self.root / "job.json").read_text())
        job.update(
            source=str(source),
            binds=[{"id": f"n{n}", "args": {"x": n}, "values": {}} for n in (7, 8)],
        )
        path = self.root / "threshold.json"
        path.write_text(json.dumps(job))
        native = run_job(path, self.root / "threshold-native", backend="native")
        self.assertEqual(
            [c["status"] for c in native["results"]], ["UNKNOWN", "UNKNOWN"]
        )
        report = run_auto(native, self.root / "threshold-auto", timeout_ms=10000)
        self.assertEqual([c["status"] for c in report["results"]], ["PASS", "FAIL"])
        for case in report["results"]:
            self.assertEqual(
                case["evidence"],
                {"decision_backend": "auto-decide", "certificate": "NOT_CHECKED"},
            )
            (item,) = case["auto_route"]["results"]
            self.assertEqual(item["certificate"], "KERNEL_CHECKED")

    def test_incomplete_ownership_or_modified_goal_never_proves_record(self):
        case = deepcopy(self.native["results"][0])
        original = case["vc_results"][0]
        record = {
            "layout": case["target_layout"],
            "check_mode": "exact",
            "vc": original,
        }
        for roots in ([], [*original["proof_roots"], "sample_return_wit_2"]):
            with self.subTest(roots=roots):
                copy = dict(record, vc=dict(original, proof_roots=roots))
                self.assertIsNone(prove_original_decide(case, copy, 10000))
        case["vc"]["immutable_sha256"]["goal"] = "0" * 64
        self.assertIsNone(prove_original_decide(case, record, 10000))
        negative = deepcopy(self.native["results"][1])
        record = dict(record, vc=negative["vc_results"][0])
        negative["vc"]["immutable_sha256"]["goal"] = "0" * 64
        self.assertIsNone(refute_original_decide(negative, record, 10000))

    def test_too_small_a_budget_never_becomes_evidence(self):
        case = self.native["results"][0]
        record = {
            "layout": case["target_layout"],
            "check_mode": "exact",
            "vc": case["vc_results"][0],
        }
        diagnostic = {}
        self.assertIsNone(
            prove_original_decide(case, record, 1, diagnostics=diagnostic)
        )
        self.assertEqual(diagnostic["reason"], "timeout")
        negative = self.native["results"][1]
        self.assertIsNone(
            refute_original_decide(
                negative, dict(record, vc=negative["vc_results"][0]), 1
            )
        )

    def frozen_case(self, source):
        # Install a freshly hash-bound variant of the native goal for this test.
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        case = deepcopy(self.native["results"][1])
        manifest = case["vc"]
        goal = folder / Path(manifest["files"]["goal"]).name
        goal.write_text(source)
        manifest["files"]["goal"] = str(goal)
        manifest["immutable_sha256"]["goal"] = hashlib.sha256(
            goal.read_bytes()
        ).hexdigest()
        manifest["manifest"] = str(folder / "manifest.json")
        Path(manifest["manifest"]).write_text(json.dumps(manifest))
        return case, {
            "layout": case["target_layout"],
            "check_mode": "exact",
            "vc": case["vc_results"][0],
        }

    def symbolic_query(self, second):
        source = Path(self.native["results"][1]["vc"]["files"]["goal"]).read_text()
        root = "sample_return_wit_1"
        head = "forall (k : Z) (PreH1 : 1 < k) (PreH2 : k < 9), TT && emp |-- "
        arms = [f"({head}“ {fact} ” && emp)" for fact in ("k <= 7", second)]
        source, count = re.subn(
            rf"(?ms)^Definition {root}\s*:=.*?\.(?=\s|$)",
            lambda _: f"Definition {root} := " + r" \/ ".join(arms) + ".",
            source,
        )
        self.assertEqual(count, 1)
        case, record = self.frozen_case(source)
        case.update(
            assertion_vc=True,
            execution_strategy="modular",
            result_scope="contract-and-invariant-symbolic",
            instance={"entry_confirmed": True, "complete": False},
        )
        record["local_semantics"] = "same-program-environment/v1"
        record["vc"].update(
            kind="entailment",
            path="PROP[1 < k; k < 9]LOCAL[Temp x a; Temp x b]SEP[]",
            goal="PROP[k <= 7]LOCAL[Temp x b; Temp x a]SEP[]",
        )
        return case, record

    def test_symbolic_counterexample_needs_every_guard_and_alternative(self):
        case, record = self.symbolic_query("k = 2")
        diagnostic = {}
        proof = refute_original_decide(case, record, 10000, diagnostics=diagnostic)
        self.assertIsNotNone(proof, diagnostic)
        self.assertEqual(proof["certificate"], "KERNEL_CHECKED")
        self.assertEqual(proof["counterexample"]["bindings"]["k"]["value"], 8)
        case, record = self.symbolic_query("k < 9")
        self.assertIsNone(refute_original_decide(case, record, 10000))

    def test_symbolic_refutation_rejects_changed_scope_and_missing_entry(self):
        case, record = self.symbolic_query("k = 2")
        for alternative in (
            dict(case, assertion_vc=False),
            dict(case, instance={"entry_confirmed": False}),
            dict(case, sampling_events=[{"kind": "contract-sample"}]),
            dict(case, execution_completed=False),
        ):
            self.assertIsNone(refute_original_decide(alternative, record, 10000))
        for goal in (
            "PROP[]LOCAL[Temp x a]SEP[]",
            "PROP[]LOCAL[Temp x a; Temp x a]SEP[]",
            "PROP[]LOCAL[Temp x b; Temp x a]SEP[store(p, k, signed int)]",
        ):
            changed = dict(record, vc=dict(record["vc"], goal=goal))
            self.assertIsNone(refute_original_decide(case, changed, 10000))

    def test_one_refuted_arm_or_root_is_insufficient(self):
        source = Path(self.native["results"][1]["vc"]["files"]["goal"]).read_text()
        root = "sample_return_wit_1"
        call = self.predicate_call(source, "acceptable")
        mixed = source.replace(call[0], "True", 1)
        case, record = self.frozen_case(mixed)
        self.assertIsNotNone(prove_original_decide(case, record, 10000))
        self.assertIsNone(refute_original_decide(case, record, 10000))

        second = "sample_return_wit_2"
        source = source.replace(
            "Module Type VC_Correct.",
            f"Definition {second} := forall ({call[1]}: Z) (PreH1 : ({call[1]} = 4)), "
            f"TT && emp |-- “ True ” && emp.\n"
            f"Module Type VC_Correct.\nAxiom proof_of_{second} : {second}.\n",
        )
        case, record = self.frozen_case(source)
        record["vc"]["proof_roots"] = [root, second]
        self.assertIsNone(refute_original_decide(case, record, 10000))

    def test_refutation_requires_concrete_execution_and_a_pure_query(self):
        case = self.native["results"][1]
        record = {
            "layout": case["target_layout"],
            "check_mode": "exact",
            "vc": case["vc_results"][0],
        }
        for changed in (
            dict(case, execution_completed=False),
            dict(case, precondition_result="UNKNOWN"),
            dict(case, execution_strategy="modular"),
            dict(case, result_scope=None),
            dict(case, result_scope="inline-with-symbolic-contracts"),
            dict(case, sampling_events=[{"kind": "contract-sample"}]),
        ):
            self.assertIsNone(refute_original_decide(changed, record, 10000))
        for path in (
            "PROP[]LOCAL[Temp x 1]SEP[]",
            "PROP[]LOCAL[]SEP[data_at(1,int,2)]",
        ):
            scoped = dict(record, vc=dict(record["vc"], path=path))
            self.assertIsNone(refute_original_decide(case, scoped, 10000))

    def test_bodyless_callee_cannot_supply_a_concrete_return_counterexample(self):
        source = self.root / "caller.c"
        source.write_text(
            '#include "verification_stdlib.h"\n'
            "/*@ Import Coq Require Import Parity */\n"
            "/*@ Extern Coq (acceptable : Z -> Prop) */\n"
            "int external(int x) /*@ Require emp Ensure __return == x && emp */;\n"
            "int sample(int x) /*@ Require emp Ensure acceptable(__return) && emp */\n"
            "{ return external(x); }\n"
        )
        job = json.loads((self.root / "job.json").read_text())
        job["source"] = str(source)
        job["binds"] = [job["binds"][1]]
        path = self.root / "caller.json"
        path.write_text(json.dumps(job))
        (case,) = run_job(path, self.root / "symbolic-call", backend="native")["results"]
        self.assertEqual(case["result_scope"], "inline-with-concrete-models")
        self.assertTrue(case["instance"]["complete"])
        pending = [
            vc
            for vc in case["vc_results"]
            if vc["kind"] == "return" and vc["status"] == "UNKNOWN"
        ]
        self.assertTrue(pending)
        for vc in pending:
            record = {"layout": case["target_layout"], "check_mode": "exact", "vc": vc}
            self.assertIsNone(refute_original_decide(case, record, 10000))

    def test_logical_list_and_bool_bindings_are_checked_on_the_original_root(self):
        (self.root / "dependencies/coq/Shape.v").write_text(
            "From Coq Require Import ZArith List Bool.\n"
            "Definition acceptable_list (xs : list Z) (enabled : bool) : Prop := "
            "if enabled then List.length xs = 2%nat else False.\n"
        )
        source = self.root / "shape.c"
        source.write_text(
            '#include "verification_stdlib.h"\n'
            "/*@ Import Coq Require Import Shape */\n"
            "/*@ Extern Coq (true : bool) (false : bool) */\n"
            "/*@ Extern Coq (acceptable_list : list Z -> bool -> Prop) */\n"
            "int sample(int x) /*@ With (xs: list Z) (enabled: bool) "
            "Require emp Ensure acceptable_list(xs,enabled) && emp */ { return x; }\n"
        )
        job = json.loads((self.root / "job.json").read_text())
        job["source"] = str(source)
        job["binds"] = [
            {"id": name, "args": {"x": 4}, "values": {"xs": xs, "enabled": flag}}
            for name, xs, flag in (
                ("good", [-4, 0], True),
                ("bad_length", [-4], True),
                ("disabled", [], False),
            )
        ]
        path = self.root / "shape.json"
        path.write_text(json.dumps(job))
        native = run_job(path, self.root / "shape-native", backend="native")
        self.assertEqual(
            [case["status"] for case in native["results"]], ["UNKNOWN"] * 3
        )
        cases = run_auto(native, self.root / "shape-auto", timeout_ms=10000)["results"]
        self.assertEqual([case["status"] for case in cases], ["PASS", "FAIL", "FAIL"])
        for case, bind in zip(cases[1:], job["binds"][1:]):
            (item,) = case["auto_route"]["results"]
            evidence = json.loads(Path(item["artifact"]).read_text())
            self.assertEqual(evidence["reason"], "original_refutation_kernel_checked")
            self.assertEqual(evidence["certificate"], "KERNEL_CHECKED")
            goal = Path(case["vc"]["files"]["goal"]).read_text()
            xs, enabled = self.predicate_call(goal, "acceptable_list", 2).groups()
            observed = evidence["counterexample"]["bindings"]
            self.assertEqual(
                observed[xs],
                {"type": "list Z", "value": bind["values"]["xs"]},
            )
            self.assertEqual(
                observed[enabled],
                {"type": "bool", "value": bind["values"]["enabled"]},
            )

    def test_reflection_using_a_user_axiom_cannot_certify_a_vc(self):
        original = Path(self.native["results"][1]["vc"]["files"]["goal"]).read_text()
        injected = """From Coq Require Import Classes.DecidableClass.
Parameter oracle : Prop.
Axiom guessed : oracle.
#[global] Instance oracle_decision : DecidableClass.Decidable oracle :=
  {| DecidableClass.Decidable_witness := true;
     DecidableClass.Decidable_spec := conj (fun _ => guessed) (fun _ => eq_refl) |}.
"""
        call = self.predicate_call(original, "acceptable")
        source = original.replace(
            "Definition sample_return_wit_1 :=",
            injected + "Definition sample_return_wit_1 :=",
        ).replace(call[0], "oracle")
        case, record = self.frozen_case(source)
        self.assertIsNone(prove_original_decide(case, record, 10000))
