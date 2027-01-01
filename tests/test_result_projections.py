"""A computed return or an excluded successor must own an original QCP root."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from spectest.c_driver import capture
from spectest.core import JobError, _extern_logic_signatures, run_job
from spectest.effect_words import _scalar_terms
from spectest.instance import _effect_guards, check_observation
from spectest.itp_schedule import admitted_instance, bind_proof_roots, guarded_return_index
from spectest.run_certificates import prepare_run_certificates

ROOT = Path(__file__).resolve().parents[1]


class ProjectionTests(unittest.TestCase):
    def test_seed_only_referenced_observations_including_closed_words(self):
        source = """
/*@ Extern Coq (f: Z -> Z) (g: list Z -> bool) (h: Z -> Z) */
int a(int i) /*@ Require emp Ensure f(i) == __return && emp */;
int b(int i) /*@ With (xs: list Z) Require emp Ensure g(xs) == false && emp */;
int c(int i) /*@ Require emp Ensure __return == h(i) && emp */;
int target(int x, int *p) { /* c(x); */ return a(x) + b(*p); }
"""
        case = SimpleNamespace(arguments={"x": -2, "p": 4096}, values={"ys": [3, -4]})
        memory = SimpleNamespace(cells={4096: ("int", 3), 4100: ("void*", 123)})
        terms = _scalar_terms(
            source, "target", _extern_logic_signatures(source), case, memory
        )
        self.assertEqual(set(terms), {"Z:f(-2)", "Z:f(3)", "B:g([3,-4])"})

    @staticmethod
    def trace(strategy, *, cutoff=False, count=1, binding=False):
        record = {
            "schema": "sac-concrete-instance/v1",
            "initial_memory": [],
            "entry_branch": 1,
            "return_count": 0,
            "return_value": None,
            "final_memory": None,
        }
        if strategy == "modular":
            record["entry_only"] = True
        vcs = [
            {
                "kind": "partial_solve",
                "status": "UNKNOWN",
                "proof_roots": [] if cutoff else ["target_partial_solve_wit_1_pure"],
            },
            {"kind": "return", "status": "INVALID"},
        ]
        native = {
            "instance": record,
            "vc_results": vcs,
            "completed": not cutoff,
            "limit_reason": "loop_unroll_limit" if cutoff else None,
        }
        verdict = {
            "status": "FAIL",
            "test_result": "FAIL",
            "execution_strategy": strategy,
            "precondition_result": "SAT",
            "scope": "execution",
            "call_vc": True,
            "execution_completed": not cutoff,
            "vc_results": vcs,
            "result_scope": "contract-and-invariant-symbolic"
            if strategy == "modular"
            else "inline-with-symbolic-contracts",
        }
        if binding:
            record["binding_proposals"] = count
            vcs[0]["binding_guard"] = True
        else:
            guard = {"term": "Z:f(9)", "value": "12", "guard_vc": 0}
            record["result_projections"] = [guard] * count
        return verdict, native

    @staticmethod
    def observation(verdict, native):
        check_observation(verdict, json.dumps({"spec_test": native}), [])
        return verdict

    def test_pending_observations_never_validate_an_unchecked_counterexample(self):
        for strategy in ("inline", "modular"):
            with self.subTest(strategy=strategy):
                for cutoff in (True, False):
                    verdict = self.observation(*self.trace(strategy, cutoff=cutoff))
                    self.assertEqual(verdict["status"], "UNKNOWN")
                    self.assertEqual(verdict["test_result"], "UNKNOWN")
                    self.assertFalse(verdict["instance"]["complete"])
                    if cutoff or strategy == "inline":
                        self.assertFalse(admitted_instance(verdict))
                with self.assertRaisesRegex(JobError, "unbound result projection"):
                    self.observation(*self.trace(strategy, count=2))

    def test_unproved_bindings_withhold_positive_and_negative_results(self):
        for strategy in ("inline", "modular"):
            for cutoff in (False, True):
                for status in ("PASS", "FAIL"):
                    with self.subTest(strategy=strategy, cutoff=cutoff, status=status):
                        verdict, native = self.trace(strategy, cutoff=cutoff, binding=True)
                        verdict.update(status=status, test_result=status)
                        if status == "PASS":
                            native["vc_results"][1]["status"] = "VALID"
                        self.observation(verdict, native)
                        self.assertEqual(verdict["status"], "UNKNOWN")
                        self.assertEqual(verdict["test_result"], "UNKNOWN")
                        instance = verdict["instance"]
                        self.assertFalse(instance["complete"])
                        if cutoff:
                            self.assertFalse(admitted_instance(verdict))
                            self.assertNotIn("pending_effect_vcs", instance)
                        elif strategy == "modular":
                            self.assertEqual(instance["pending_effect_vcs"], [0])

    def test_guarded_body_needs_a_complete_exit_and_exact_prerequisites(self):
        verdict, native = self.trace("inline", binding=True)
        verdict.update(result_scope="concrete-execution", returncode=0,
                       phases={"execution": "PASS", "postcondition": "FAIL"})
        native["instance"].update(return_count=1, return_value="7", final_memory=[])
        native["vc_results"][1]["proof_roots"] = ["target_return_wit_1"]
        self.observation(verdict, native)
        self.assertTrue(admitted_instance(verdict))
        self.assertEqual(guarded_return_index(verdict), 1)
        self.assertIsNone(guarded_return_index(verdict, {"proof_of_target_return_wit_1": 0}))
        for change in ({"call_vc": False}, {"execution_completed": False},
                       {"precondition_result": "UNKNOWN"}, {"scope": "specification-only"}):
            with self.subTest(change=change):
                self.assertFalse(admitted_instance({**verdict, **change}))
        for change in (
            {"entry_branch": 0}, {"entry_only": True}, {"return_count": 0},
            {"initial_memory": None}, {"final_memory": None}, {"binding_proposals": 2},
            {"pending_effect_vcs": [1]}, {"pending_effect_vcs": [False]},
            {"external_calls": []}, {"result_projections": []}, {"complete": True},
        ):
            with self.subTest(change=change):
                altered = dict(verdict, instance={**verdict["instance"], **change})
                self.assertFalse(admitted_instance(altered))
                self.assertIsNone(guarded_return_index(altered))

    def test_shared_call_and_binding_guard_is_checked_once(self):
        verdict, native = self.trace("inline", binding=True)
        verdict["result_scope"] = "inline-with-concrete-models"
        native["declaration_call_policy"] = "checked-effects/v2"
        native["abstraction_events"] = [
            {"kind": "concrete-model", "function": "inspect", "count": 1}
        ]
        call = {
            "function": "inspect", "post": "emp", "result": "7", "consumed": 1,
            "returned": 0, "created": 0, "validation": "require", "guard_vc": 0,
        }
        native["instance"].update(
            external_calls=[call], return_count=1, return_value="7", final_memory=[]
        )
        self.observation(verdict, native)
        self.assertEqual(verdict["instance"]["pending_effect_vcs"], [0])
        self.assertFalse(verdict["instance"]["complete"])
        self.assertEqual(verdict["status"], "UNKNOWN")

    def test_empty_footprint_requires_the_binding_vc(self):
        call = {"consumed": 0, "returned": 0, "created": 0, "validation": "require", "guard_vc": 0}
        root = {"kind": "partial_solve", "status": "UNKNOWN"}
        with self.assertRaisesRegex(JobError, "unbound external call"):
            _effect_guards([call], [root])
        self.assertEqual(_effect_guards([call], [dict(root, binding_guard=True)]), [0])

    def test_binding_counts_and_trace_roots_must_match(self):
        for count in (None, 0, 2, -1, True):
            with self.subTest(count=count), self.assertRaisesRegex(JobError, "binding proposal"):
                verdict, native = self.trace("modular", binding=True, count=count)
                if count is None:
                    del native["instance"]["binding_proposals"]
                self.observation(verdict, native)
        for update in ({"proof_roots": []}, {"status": "VALID"}, {"kind": "safety"}):
            with self.subTest(update=update), self.assertRaisesRegex(JobError, "unbound call"):
                verdict, native = self.trace("modular", binding=True)
                native["vc_results"][0].update(update)
                self.observation(verdict, native)
        verdict, native = self.trace("modular")
        native["instance"]["binding_proposals"] = 1
        native["vc_results"][0]["binding_guard"] = True
        with self.assertRaisesRegex(JobError, "unbound result projection"):
            self.observation(verdict, native)

    def test_two_proposals_cannot_reuse_one_root_or_name_a_stale_root(self):
        interface = ["proof_of_target_partial_solve_wit_1_pure"]
        binding = {"all_interface_roots": interface, "interface_roots": interface}
        for second in (1, 2):
            verdict, native = self.trace("modular", binding=True, count=2)
            vcs = native["vc_results"]
            name = f"target_partial_solve_wit_{second}_pure"
            vcs.insert(1, dict(vcs[0], proof_roots=[name]))
            self.observation(verdict, native)
            self.assertEqual(verdict["instance"]["pending_effect_vcs"], [0, 1])
            with self.assertRaisesRegex(ValueError, "unknown_or_duplicate_native_root"):
                bind_proof_roots("target", vcs, binding)


@unittest.skipUnless(os.getenv("TESPEC_COQ_INTEGRATION"), "requires QCP runtime")
class ProjectionIntegration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_caller_atoms_must_share_one_guarded_witness(self):
        for mode in ("modular", "inline"):
            with self.subTest(mode=mode):
                self.check_caller_atoms(mode)

    def check_caller_atoms(self, mode):
        main = self.root / "main.c"
        main.write_text("int target(void); int main(void){ return target(); }")
        config = {
            "execution": mode,
            "memory_scope": "caller",
            "include_dirs": ["QCP_examples/QCP_demos_human", str(self.root)],
            "qcip_root": str(ROOT / "runtime/qcip"),
        }
        if mode == "inline":
            config["call_vc"] = True
        if binary := os.getenv("TESPEC_TEST_EXECUTOR"):
            config["binary"] = binary
        source = self.root / "target.c"
        job = self.root / "job.json"
        # Several facts mention the same hidden value. The caller supplies
        # two candidates for picked. Only one also occurs in relates.
        cases = [
            ("unique", "picked(8) && picked(7) && relates(4,7)", 7, 1, "PASS"),
            ("bad", "relates(4,7) && picked(7) && picked(8)", 8, 1, "UNKNOWN"),
            ("conflict", "relates(4,7) && picked(8)", 7, 0, "UNKNOWN"),
            ("ambiguous", "relates(4,7) && relates(4,8) && picked(7) && picked(8)", 7, 0, "UNKNOWN"),
        ]
        if mode == "inline":
            cases.append(("bad_exit", "relates(4,7) && picked(7) && picked(8)", 7, 1, "UNKNOWN"))
        for variant, facts, required, proposed, expected in cases:
            with self.subTest(variant=variant):
                picked = "x < 8" if variant == "bad_exit" else "0 <= x"
                (self.root / "Copies.v").write_text(f"""From Coq Require Import ZArith.
Local Open Scope Z_scope.
Definition relates (x y : Z) : Prop := x <= y.
Definition picked (x : Z) : Prop := {picked}.
Definition extra (x : Z) : Prop := x = {required}.
""")
                source.write_text(f"""#include "verification_stdlib.h"
/*@ Extern Coq (relates: Z -> Z -> Prop) (picked extra: Z -> Prop) */
/*@ Import Coq Require Import Copies */
int expose(void)
  /*@ Require emp Ensure __return == 0 && {facts} && emp */;
int consume(void)
  /*@ With (hint : Z)
      Require relates(4,hint) && picked(hint) && extra(hint) && emp
      Ensure __return == hint && emp */;
int target(void)
  /*@ Require emp Ensure __return == 7 && emp */
{{ expose(); return consume(); }}
""")
                job.write_text(json.dumps({
                    "source": source.name, "function": "target",
                    "binds": [capture(source, "target", main)], "qcp": config,
                }))
                [row] = run_job(job, self.root / mode / variant)["results"]
                self.assertEqual(row["status"], expected, row["reason"])
                self.assertEqual(row["instance"].get("binding_proposals", 0), proposed)
                guards = [v for v in row["vc_results"] if v.get("binding_guard")]
                self.assertEqual(len(guards), proposed)
                if not proposed:
                    self.assertEqual(row["reason"], "unresolved_call_permission"
                                     if mode == "modular" else "incomplete_concrete_execution")
                    continue
                if mode == "inline":
                    prior, current = row["instance"]["external_calls"]
                    self.assertEqual((prior["validation"], current["validation"]), ("post", "require"))
                    self.assertNotEqual(prior["guard_vc"], current["guard_vc"])
                    post = row["vc_results"][prior["guard_vc"]]
                    if variant == "bad_exit":
                        # The client and next precondition hold, but the selected
                        # exit of the first call violates one of its other facts.
                        self.assertEqual(guards[0]["status"], "VALID")
                        self.assertEqual(post["status"], "UNKNOWN")
                        self.assertIn(prior["guard_vc"], row["instance"]["pending_effect_vcs"])
                        self.assertFalse(row["instance"]["complete"])
                        continue
                    self.assertEqual(post["status"], "VALID")
                    self.assertEqual(row["vc_results"][current["guard_vc"]], guards[0])
                    self.assertNotIn("relates", guards[0]["path"])
                [guard] = guards
                for atom in ("relates(4, 7)", "picked(7)", "extra(7)"):
                    self.assertIn(atom, guard["goal"])
                if expected == "PASS":
                    self.assertEqual(guard["status"], "VALID")
                    self.assertEqual(guard["auto_decision"]["certificate"], "KERNEL_CHECKED")
                else:
                    self.assertEqual(guard["status"], "UNKNOWN")
                    self.assertIn(row["vc_results"].index(guard), row["instance"]["pending_effect_vcs"])

    def test_repeated_observation_is_a_candidate_not_an_injectivity_axiom(self):
        self.check_repeated_observation(";")

    def test_inline_body_requires_the_same_guard_before_return(self):
        self.check_repeated_observation("{ return *p; }")

    def check_repeated_observation(self, body):
        main = self.root / "main.c"
        main.write_text("int target(int*); int main(void){int n=7; return target(&n);}")
        source = self.root / "sample.c"
        job = self.root / "job.json"
        config = {
            "execution": "both",
            "memory_scope": "caller",
            "include_dirs": ["QCP_examples/QCP_demos_human"],
            "qcip_root": os.getenv("TESPEC_TEST_RUNTIME") or str(ROOT / "runtime/qcip"),
        }
        if binary := os.getenv("TESPEC_TEST_EXECUTOR"):
            config["binary"] = binary
        # Length one is compatible with many lists. The proposed [7] must
        # satisfy the extra element constraint before a return can be used.
        for head, answer, expected in (
            (7, 7, "PASS"), (7, 8, "FAIL"), (8, 7, "UNKNOWN"), (8, 8, "UNKNOWN")
        ):
            with self.subTest(head=head, answer=answer):
                source.write_text(f"""#include "verification_stdlib.h"
#include "verification_list.h"
#include "int_array_def.h"
int observe(int *p)
  /*@ With actual hint
      Require 1 == Zlength(actual) && 1 == Zlength(hint) &&
              Znth(0,hint,0) == {head} && IntArray::full(p,1,actual)
      Ensure __return == 7 && IntArray::full(p,1,actual) */{body}
int target(int *p)
  /*@ Require data_at(p,int,7) Ensure __return == {answer} && data_at(p,int,7) */
{{ return observe(p); }}
""")
                entry = capture(source, "target", main)
                job.write_text(json.dumps({
                    "source": source.name, "function": "target",
                    "binds": [entry], "qcp": config,
                }))
                report = run_job(job, self.root / f"run-{head}-{answer}")
                [row] = report["results"]
                self.assertEqual(row["status"], expected, row["reason"])
                self.assertEqual(row["instance"]["complete"], head == 7)
                for arm, branch in report["branches"].items():
                    branch_report = json.loads(Path(branch["report"]).read_bytes())
                    [case] = branch_report["results"]
                    self.assertEqual(case["instance"]["binding_proposals"], 1)
                    [guard] = [v for v in case["vc_results"] if v.get("binding_guard")]
                    if arm == "inline" and body != ";":
                        raw = json.loads(Path(branch_report["native_report"]).read_bytes())
                        [native] = raw["results"]
                        self.assertEqual(native["result_scope"], "concrete-execution")
                        self.assertEqual(native["status"], "UNKNOWN")
                        self.assertFalse(native["instance"]["complete"])
                        self.assertNotIn("external_calls", native["instance"])
                        self.assertEqual(native["instance"]["pending_effect_vcs"],
                                         [case["vc_results"].index(guard)])
                        self.assertEqual(case["instance"]["return_value"], 7)
                        self.assertEqual(case["instance"]["final_memory"],
                                         case["instance"]["initial_memory"])
                        self.assertGreater(case["auto_route"]["attempted"], 0)
                        self.assertEqual("replayed_return_vc" in case["auto_route"],
                                         expected == "FAIL")
                        if head == answer == 7:
                            request = prepare_run_certificates(
                                Path(branch_report["native_report"]), self.root / "original",
                                decision_only=True,
                            )
                            self.assertTrue(request["proof_required"])
                            native["instance"]["final_memory"] = []
                            altered = self.root / "altered.json"
                            altered.write_text(json.dumps(raw))
                            for decision in (False, True):
                                request = prepare_run_certificates(
                                    altered, self.root / f"stale-{decision}",
                                    decision_only=decision,
                                )
                                self.assertFalse(request["proof_required"])
                    self.assertEqual(guard["goal"].count("Zlength"), 2)
                    self.assertIn("Znth", guard["goal"])
                    if head != 7:
                        self.assertEqual(case["status"], "UNKNOWN")
                        self.assertEqual(guard["status"], "UNKNOWN")
                    elif arm == "inline" or expected == "PASS":
                        self.assertEqual(guard["status"], "VALID")
                        self.assertEqual(guard["auto_decision"]["certificate"], "KERNEL_CHECKED")

    def execute(self, name, post, caller, expected, *, inline=False, shadow=False):
        (self.root / "Closed.v").write_text(r"""From Coq Require Import ZArith List.
Local Open Scope Z_scope.
Definition eligible (x : Z) : Prop := 0 <= x.
Definition shape (x : Z) : Z := x + 3.
Definition bit (x : Z) : bool := Z.leb x 10.
Definition band (x : Z) : Prop := x < 10.
Definition outside (x : Z) : Prop := ~ band x.
Definition graph (r x : Z) : Prop := x > 0 /\ shape x = r.
Definition loose (r x : Z) : Prop := r = x \/ r = shape x.
""")
        override = ""
        if shadow:
            (self.root / "Over.v").write_text("""From Coq Require Import ZArith.
Local Open Scope Z_scope.
Definition shape (x : Z) : Z := x - 3.
""")
            override = "/*@ Import Coq Require Import Over */"
        (self.root / "sample.c").write_text(f"""#include "verification_stdlib.h"
/*@ Extern Coq (shape: Z -> Z) (bit: Z -> bool) (true: bool) (false: bool) (eligible: Z -> Prop)
    (band outside: Z -> Prop) (graph loose: Z -> Z -> Prop) */
/*@ Import Coq Require Import Closed */
{override}
int evaluate(int y)
  /*@ Require emp Ensure {post} && emp */;
int target(int x)
  /*@ Require eligible(x) && emp Ensure __return == {expected} && emp */
{{ {caller} }}
""")
        config = {
            "execution": "modular",
            "include_dirs": ["QCP_examples/QCP_demos_human", str(self.root)],
            "qcip_root": str(ROOT / "runtime/qcip"),
        }
        if inline:
            config.update(execution="inline", call_vc=False)
        if binary := os.getenv("TESPEC_TEST_EXECUTOR"):
            config["binary"] = binary
        job = self.root / "job.json"
        job.write_text(
            json.dumps(
                {
                    "source": "sample.c",
                    "function": "target",
                    "binds": [{"args": {"x": 9}, "memory": []}],
                    "qcp": config,
                }
            )
        )
        [row] = run_job(job, self.root / name)["results"]
        return row

    def test_each_projection_has_a_fresh_guard_and_no_concrete_exit(self):
        post = "__return == shape(y)"
        caller = (
            "int a = evaluate(x); int b = evaluate(x); if (a != b) return -1; return a;"
        )
        row = self.execute("good", post, caller, 12)
        self.assertEqual(row["status"], "PASS", row["reason"])
        self.assertFalse(row["instance"]["complete"])
        self.assertTrue(row["instance"]["entry_only"])
        indices = {p["guard_vc"] for p in row["instance"]["result_projections"]}
        self.assertEqual(len(indices), 2)
        for i in indices:
            vc = row["vc_results"][i]
            self.assertIn("shape(9) == 12", vc["goal"])
            self.assertNotIn("shape", vc["path"])
            self.assertEqual(vc["auto_decision"]["certificate"], "KERNEL_CHECKED")
        with patch("spectest.effect_words.scalar_proposals") as query:
            disabled = self.execute("disabled", post, caller, 12, inline=True)
            query.assert_not_called()
            self.assertNotIn("--effect-values", disabled.get("command", []))

    def test_exact_guard_for_pruning_and_wrong_hint_cannot_decide(self):
        post = (
            "((__return == 7 && bit(y) == true) || (__return == 9 && bit(y) == false))"
        )
        caller = "return evaluate(x);"
        row = self.execute("good", post, caller, 7)
        self.assertEqual(row["status"], "PASS", row["reason"])
        [transfer] = row["resource_transfers"]
        self.assertEqual((transfer["opened"], transfer["surviving"]), (2, 1))
        [p] = row["instance"]["result_projections"]
        guard = row["vc_results"][p["guard_vc"]]
        self.assertIn("bit(9) != false", guard["goal"])
        self.assertEqual(guard["auto_decision"]["certificate"], "KERNEL_CHECKED")
        with patch(
            "spectest.effect_words.scalar_proposals", return_value={"B:bit(9)": "0"}
        ):
            for expected in (7, 9):
                bad = self.execute(f"bad{expected}", post, caller, expected)
                self.assertEqual(bad["status"], "UNKNOWN", bad["reason"])
                self.assertEqual(bad["test_result"], "UNKNOWN")
                self.assertTrue(bad["instance"]["pending_effect_vcs"])

    def test_a_wrong_truth_hint_cannot_determine_a_verdict(self):
        post = "((__return == 7 && band(y)) || (__return == 8 && outside(y)))"
        caller = "return evaluate(x);"
        good = self.execute("yes", post, caller, 7)
        self.assertEqual(good["status"], "PASS")
        [used] = good["instance"]["result_projections"]
        self.assertEqual(used["term"], "P:outside(9)")
        guard = good["vc_results"][used["guard_vc"]]
        self.assertIn("!(outside(9))", guard["goal"])
        self.assertEqual(guard["auto_decision"]["certificate"], "KERNEL_CHECKED")
        with patch("spectest.effect_queries.GroundQueries.evaluate",
                   side_effect=lambda k: k == "P:outside(9)"):
            for expected in (7, 8):
                bad = self.execute(f"wrong{expected}", post, caller, expected)
                self.assertEqual(bad["status"], "UNKNOWN", bad["reason"])
                self.assertTrue(bad["instance"]["pending_effect_vcs"])

    def test_relational_result_requires_membership_and_uniqueness(self):
        post = "graph(__return, y)"
        caller = "return evaluate(x);"
        good = self.execute("function", post, caller, 12)
        self.assertEqual(good["status"], "PASS", good["reason"])
        [used] = good["instance"]["result_projections"]
        self.assertEqual(used["term"], "R:graph(?,9)")
        guard = good["vc_results"][used["guard_vc"]]
        self.assertEqual(guard["auto_decision"]["certificate"], "KERNEL_CHECKED")
        # 11 is outside the first graph. 12 belongs to the second, but
        # cannot be used to replace every result.
        for name, value in [("graph", 11), ("loose", 12)]:
            with patch("spectest.effect_words.scalar_proposals",
                       return_value={f"R:{name}(?,9)": str(value)}):
                bad = self.execute(name, name + "(__return, y)", caller, value)
                self.assertEqual(bad["status"], "UNKNOWN", bad["reason"])
                self.assertTrue(bad["instance"]["pending_effect_vcs"])

    def test_other_legitimate_outputs_are_not_pruned(self):
        post = "(__return == shape(y) || __return == 13)"
        row = self.execute("disjoint", post, "return evaluate(x);", 12)
        [transfer] = row["resource_transfers"]
        self.assertEqual((transfer["opened"], transfer["surviving"]), (2, 2))
        self.assertNotEqual(row["status"], "PASS")

    def test_open_post_binder_does_not_read_the_caller_argument(self):
        row = self.execute(
            "binder", "exists x, __return == shape(x)", "return evaluate(x);", 12
        )
        self.assertEqual(row["projection_query"]["proposals"], {"Z:shape(9)": "12"})
        self.assertNotIn("result_projections", row["instance"])
        self.assertNotEqual(row["status"], "PASS")

    def test_same_spelling_in_another_module_proves_nothing(self):
        post, caller = "__return == shape(y)", "return evaluate(x);"
        good = self.execute("visible", post, caller, 6, shadow=True)
        self.assertEqual(good["status"], "PASS", good["reason"])
        self.assertEqual(good["projection_query"]["proposals"], {"Z:shape(9)": "6"})
        with patch(
            "spectest.effect_words.scalar_proposals", return_value={"Z:shape(9)": "12"}
        ):
            bad = self.execute("hidden", post, caller, 6, shadow=True)
            self.assertEqual(bad["status"], "UNKNOWN")
            self.assertTrue(bad["instance"]["pending_effect_vcs"])
