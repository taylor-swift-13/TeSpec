"""Whole-parent models must preserve all branches, local identities and C bounds."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import z3

from spectest.auto_parent_model import refute_original_parent
from tests.test_auto_parent_evidence import PRELUDE, LAYOUT

ROOT = "proof_of_observe_entail_wit_1"
ADDRESS = '(&( "buffer_spec_71" ))'
CELL = '(&( "result_spec_72" ))'
SOURCE = """int observe(void) /*@ Require emp Ensure emp */ {
  int buffer[2] = {1, 2};
  int result = 0;
  return 0;
}
"""
LOCAL = "Temp buffer buffer_71_addr; Temp result result_72_addr"


def arm(pre, post, guard=""):
    return ("forall (r: Z) (xs: (@list Z)) " + guard + ",\n" + pre + "\n|--\n" + post)


def arrays(items="xs", length=2, base=ADDRESS):
    return f"IntArray.full {base} {length} {items}"


def cell(value="r", base=CELL):
    return f"{base} # Int |-> {value}"


class ParentModelTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def prepare(self, arms, source=SOURCE, prefix=PRELUDE):
        goal = (prefix + "Definition observe_entail_wit_1 :=\n(\n"
                + "\n) \\/\n(\n".join(arms) + "\n).\n")
        goal += "Module Type VC_Correct.\nAxiom " + ROOT + " : observe_entail_wit_1.\nEnd VC_Correct.\n"
        g = self.root / "Goal.v"
        g.write_text(goal)
        c = self.root / "source.c"
        c.write_text(source)
        vc = {"files": {"goal": str(g)},
              "immutable_sha256": {"goal": hashlib.sha256(g.read_bytes()).hexdigest()},
              "manifest": str(self.root / "manifest.json"), "target_layout": LAYOUT,
              "runtime_dependencies": [], "coq_dependencies": [],
              "qcip_root": str(Path(__file__).resolve().parents[1] / "runtime/qcip")}
        Path(vc["manifest"]).write_text(json.dumps(vc))
        case = {"vc": vc, "generated_source": str(c),
                "generated_source_sha256": hashlib.sha256(c.read_bytes()).hexdigest(),
                "execution_strategy": "modular", "scope": "execution",
                "execution_completed": True, "precondition_result": "SAT",
                "phases": {"safety": "PASS"}, "command": [],
                "vc_results": [{"status": "INVALID", "kind": "entailment",
                                "proof_roots": [ROOT.removeprefix("proof_of_")],
                                "path": f"PROP[]LOCAL[{LOCAL}]SEP[]",
                                "goal": f"PROP[]LOCAL[{LOCAL}]SEP[]"}]}
        return case, goal

    def weak_arms(self):
        original = arrays() + " ** " + cell()
        required = arrays("(cons 1 (cons 2 (@nil Z)))") + " ** " + cell("0")
        pure = '“ (r = 0) ” && “ (xs = (cons 1 (cons 2 (@nil Z)))) ” && emp'
        return [arm(original, required), arm("TT && emp", pure)]

    def solve(self, arms=None, source=SOURCE, **changes):
        case, goal = self.prepare(arms or self.weak_arms(), source)
        case.update(changes)
        return refute_original_parent(case, "observe", goal, ROOT, "entailment", 2000)

    def test_equal_size_different_values_refute_every_original_branch(self):
        result = self.solve()
        self.assertIsNotNone(result)
        self.assertEqual(result["all_original_disjuncts"], 2)
        self.assertEqual([len(h) for h in result["heaps"]], [12, 0])
        self.assertEqual(len(result["list_witnesses"]["xs"]), 2)
        self.assertEqual(result["concrete_replay_result"], "sat")
        self.assertEqual(result["certificate"], "NOT_CHECKED")
        for key in ("smt2", "replay_smt2"):
            solver = z3.Solver()
            solver.from_string(result[key])
            self.assertEqual(solver.check(), z3.sat)

    def test_cancelled_array_binder_is_scoped_to_the_original_arm(self):
        arms = self.weak_arms()
        arms[1] = 'forall (r: Z), TT && emp |-- “ (r = 0) ” && emp'
        model = self.solve(arms)
        self.assertIsNotNone(model)
        self.assertEqual(len(model["list_witnesses"]["xs"]), 2)
        arms[1] = 'forall (r: Z), TT && emp |-- “ (r = r) ” && emp'
        self.assertIsNone(self.solve(arms))
        arms[1] = 'forall (r: Z) (xs: Z), TT && emp |-- “ (xs = 0) ” && emp'
        self.assertIsNone(self.solve(arms))

    def test_one_true_parent_branch_prevents_refutation(self):
        same = arrays() + " ** " + cell()
        arms = self.weak_arms()
        for index in (0, 1):
            revised = list(arms)
            revised[index] = arm(same, same)
            self.assertIsNone(self.solve(revised))

    def test_existential_consequent_cannot_be_replaced_by_a_bad_sample(self):
        left = arrays() + " ** " + cell()
        post = f"EX (v: Z), {arrays()} ** {cell('v')}"
        self.assertIsNone(self.solve([arm(left, post), self.weak_arms()[1]]))

    def test_every_pure_guard_is_kept(self):
        arms = self.weak_arms()
        # The first disjunct has no feasible antecedent and is therefore true.
        arms[0] = arms[0].replace("(xs: (@list Z))", "(xs: (@list Z)) (PreH1 : (r < 0)) (PreH2 : (r >= 0))")
        self.assertIsNone(self.solve(arms))

    def test_missing_local_frame_is_not_a_value_counterexample(self):
        missing = arm(arrays(), arrays() + " ** " + cell("0"))
        self.assertIsNone(self.solve([missing, self.weak_arms()[1]]))

    def test_generated_local_identity_must_match_native_record(self):
        arms = [a.replace("buffer_spec_71", "buffer_spec_99") for a in self.weak_arms()]
        self.assertIsNone(self.solve(arms))
        case, goal = self.prepare(self.weak_arms())
        case["vc_results"][0]["goal"] = case["vc_results"][0]["goal"].replace("buffer_71_addr", "buffer_99_addr")
        self.assertIsNone(refute_original_parent(case, "observe", goal, ROOT, "entailment", 2000))

    def test_declared_object_bound_is_checked(self):
        self.assertIsNone(self.solve(source=SOURCE.replace("buffer[2]", "buffer[1]").replace("{1, 2}", "{1}")))
        arms = [a.replace("IntArray.full " + ADDRESS + " 2", "IntArray.full " + ADDRESS + " 3") for a in self.weak_arms()]
        self.assertIsNone(self.solve(arms))

    def test_inline_ground_arms_need_all_disjuncts_and_a_bound_local_address(self):
        left = arrays("(cons 1 (cons 2 (@nil Z)))")
        right = arrays("(cons 1 (cons 3 (@nil Z)))")
        invalid = left + " |-- " + right
        valid = left + " |-- " + left
        context = dict(execution_strategy="inline", result_scope="concrete-execution")
        proof = self.solve([invalid, invalid], **context)
        self.assertEqual(proof["all_original_disjuncts"], 2)
        self.assertEqual(proof["concrete_replay_result"], "sat")
        self.assertIsNone(self.solve([invalid, valid], **context))
        self.assertIsNone(self.solve([invalid, invalid.replace("buffer_spec_71", "buffer_spec_99")], **context))

    def test_address_aliasing_cannot_create_a_fake_antecedent(self):
        arms = [a.replace(CELL, ADDRESS) for a in self.weak_arms()]
        self.assertIsNone(self.solve(arms))

    def test_scoped_pointer_objects_do_not_admit_shadowing_or_recursion(self):
        source = ("struct item { int value; };\n"
                  "int other(void) { return other(); }\n"
                  + SOURCE.replace("return 0;", "{ struct item *p; } return 0;"))
        self.assertIsNotNone(self.solve(source=source))
        self.assertIsNone(self.solve(source=source.replace("*p;", "*result;")))
        self.assertIsNone(self.solve(source=source.replace("*p;", "p;")))
        self.assertIsNone(self.solve(source=source.replace("return 0;", "return observe();")))

    def test_reachability_limits_preserve_unknown(self):
        for source in (SOURCE.replace("return 0;", "if (result) return 1; return 0;"),
                       SOURCE.replace("return 0;", "while (0) {result++;} return 0;"),
                       SOURCE.replace("return 0;", "{int result=1;} return 0;"),
                       SOURCE.replace("observe(void)", "observe(int input)"),
                       "#define BUFFER 2\n" + SOURCE,
                       SOURCE.replace("return 0;", "return observe();")):
            self.assertIsNone(self.solve(source=source), source)
        self.assertIsNone(self.solve(source=SOURCE.replace("Require emp", "With ghost Require ghost==1 && emp")))
        for changes in ({"execution_strategy": "inline"}, {"execution_completed": False},
                        {"precondition_result": "UNKNOWN"}, {"phases": {"safety": "UNKNOWN"}},
                        {"bindings": {"ghost": 1}}, {"arguments": {"input": 1}}):
            self.assertIsNone(self.solve(**changes))
        case, goal = self.prepare(self.weak_arms())
        case["vc_results"].insert(0, {"status": "UNKNOWN", "proof_roots": []})
        self.assertIsNone(refute_original_parent(case, "observe", goal, ROOT, "entailment", 2000))

    def test_changed_goal_source_or_context_is_rejected(self):
        case, goal = self.prepare(self.weak_arms())
        self.assertIsNone(refute_original_parent(case, "observe", goal + " ", ROOT, "entailment", 2000))
        Path(case["generated_source"]).write_text(SOURCE + " ")
        self.assertIsNone(refute_original_parent(case, "observe", goal, ROOT, "entailment", 2000))
        case, goal = self.prepare(self.weak_arms(), prefix=PRELUDE + "Definition IntArray := 0.\n")
        self.assertIsNone(refute_original_parent(case, "observe", goal, ROOT, "entailment", 2000))

    def test_renamed_functions_objects_and_changed_contents(self):
        source = SOURCE.replace("observe", "inspect").replace("buffer", "payload").replace("result", "value")
        arms = [a.replace("buffer_spec", "payload_spec").replace("result_spec", "value_spec")
                .replace("cons 1 (cons 2", "cons 8 (cons 9") for a in self.weak_arms()]
        case, goal = self.prepare(arms, source)
        case["vc_results"][0]["path"] = case["vc_results"][0]["path"].replace("buffer", "payload").replace("result", "value")
        case["vc_results"][0]["goal"] = case["vc_results"][0]["path"]
        self.assertIsNotNone(refute_original_parent(case, "inspect", goal, ROOT, "entailment", 2000))


class ParentModelIntegrationTests(unittest.TestCase):
    def test_weak_contract_fails_and_strong_contract_passes(self):
        from spectest.core import run_job
        from spectest.auto_route import run_auto

        repo = Path(__file__).resolve().parents[1]
        contents = "cons(7,cons(8,nil))"
        weak = "exists (after:list Z), IntArray::full(base,2,after)"
        strong = "__return==7 && IntArray::full(base,2," + contents + ")"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for label, post, expected in (("weak", weak, "FAIL"), ("strong", strong, "PASS")):
                work = root / label
                work.mkdir()
                source = work / "example.c"
                source.write_text(
                    '#include "verification_stdlib.h"\n#include "int_array_def.h"\n'
                    'int obtain(int *base) /*@ Require IntArray::full(base,2,' + contents + ') Ensure '
                    + post + ' */ {return base[0];}\n'
                    'int observe(void) /*@ Require emp Ensure __return==0 && emp */ {'
                    'int payload[2]={7,8}; int value=obtain((int*)&payload);'
                    '/*@ Assert value==7 && IntArray::full(payload,2,' + contents + ') */ return 0;}\n')
                job = work / "job.json"
                job.write_text(json.dumps({
                    "source": str(source), "function": "observe",
                    "binds": [{"id": "entry", "args": {}, "values": {}}],
                    "qcp": {"binary": str(repo / "bin/tespec-symexec"),
                            "qcip_root": str(repo / "runtime/qcip"), "architecture_bits": 32,
                            "execution": "modular", "call_vc": True, "assertion_vc": True,
                            "include_dirs": [str(repo / "runtime/qcip/QCP_examples/QCP_demos_human")]}}))
                native = run_job(job, work / "native", backend="native")
                before = deepcopy(native)
                result = run_auto(native, work / "auto")
                self.assertEqual(result["results"][0]["status"], expected, result)
                self.assertEqual(native, before)
                self.assertFalse(result["itp_vcs"])
                if label == "weak":
                    witnesses = result["results"][0]["auto_route"]["parent_counterexamples"]
                    self.assertTrue(any(w["method"] == "original_parent_finite_model"
                                        and w["all_original_disjuncts"] == 2 for w in witnesses))

if __name__ == "__main__":
    unittest.main()
