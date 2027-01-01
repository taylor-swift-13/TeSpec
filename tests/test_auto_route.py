"""Original-parent and immutable-input checks for the automatic route."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from spectest.auto_route import _same_counterexample, run_auto
from spectest.core import run_job


def parent(arms):
    return "Definition result :=\n(\n" + "\n) \\/\n(\n".join(arms) + "\n).\n"


def arm(guard, pre="((p) # Int |-> x)", post="emp"):
    return f"forall (p: Z) (x: Z) {guard},\n {pre}\n|--\n {post}"


class OriginalParentTests(unittest.TestCase):
    def test_missing_private_parameter_cells_need_independent_evidence(self):
        import hashlib
        from spectest.auto_route import _checked_c_source, _missing_value_parameter_cells, _value_aggregate_parameters

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "unit.c"
            p.write_text("void send(struct Packet parcel, Box copy, struct Packet *user) "
                         "/*@ Require emp Ensure emp */ {}")
            case = {"generated_source": str(p),
                    "generated_source_sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                    "target_layout": {"aliases": [{"name": "Box", "type": {"kind": "struct"}}]}}
            def missing(pre, post):
                params = _value_aggregate_parameters(_checked_c_source(case), case["target_layout"], "send")
                return _missing_value_parameter_cells(params, parent([arm("", pre, post)]), "proof_of_result")
            self.assertEqual(missing("emp", "(parcel + 4) # Int |-> 1"), ["parcel"])
            self.assertEqual(missing("emp", "(copy + 0) # Char |-> 1"), ["copy"])
            self.assertEqual(missing("emp", "(user + 4) # Int |-> 1"), [])
            self.assertEqual(missing("parcel # Int |-> 0", "(parcel + 0) # Int |-> 1"), [])
            self.assertEqual(missing("emp", "(other_parcel + 4) # Int |-> 1"), [])
            self.assertEqual(missing("emp", "(base + (parcel)) # Int |-> 1"), [])
            p.write_text(p.read_text() + " ")
            with self.assertRaisesRegex(ValueError, "generated_source_changed"):
                missing("emp", "parcel # Int |-> 1")

    def test_internal_result_diagnostic_requires_partial_exact_ownership_in_every_arm(self):
        from spectest.auto_route import _partial_return_temporary

        def branch(base, offsets):
            return {"spatial": [{"kind": "cell", "address": f"({base} + {offset})", "type": "i32"}
                                for offset in offsets]}
        for base, expected in [("record_return_821_free", ["record_return_821_free"]), ("caller_821_free", [])]:
            full, one = branch(base, [0, 4]), branch(base, [4])
            ir = {"mode": "exact", "pre": [full], "post": [one]}
            self.assertEqual(_partial_return_temporary(ir, "struct Box build(void)"), expected)
            for guarded in (dict(ir, mode="frame"), dict(ir, post=[one, full]),
                            dict(ir, post=[branch(base, [])]), dict(ir, pre=[full, full])):
                self.assertEqual(_partial_return_temporary(guarded, ""), [])
            self.assertEqual(_partial_return_temporary(ir, "int record_return;"), [])

    def test_negative_requires_equivalent_guards_in_every_alternative(self):
        prefix = "(PreH1 : (x >= 0))"
        restricting = "(PreH1 : (x > 0))"
        for guards in ((prefix, restricting), (restricting, prefix)):
            with self.subTest(guards=guards):
                self.assertFalse(_same_counterexample(parent([arm(g) for g in guards]),
                                                      "proof_of_result", True, 1000))
        positive = parent([arm("(PreH1 : (x = (INT_MIN)))"),
                           arm("(PreH1 : (x = INT_MIN)) (PreH2 : (x <= INT_MAX))")])
        self.assertTrue(_same_counterexample(positive, "proof_of_result", True, 1000))

    def test_nonempty_heap_only_refutes_alternatives_demanding_empty(self):
        guard = "(PreH1 : (x = 1))"
        for alt in [arm(guard, pre="emp"), arm(guard, post="TT")]:
            for arms in ([arm(guard), alt], [alt, arm(guard)]):
                self.assertFalse(_same_counterexample(parent(arms), "proof_of_result", True, 1000))
        text = parent([arm(guard), arm(guard, post="TT && emp")])
        self.assertFalse(_same_counterexample(text, "proof_of_result", False, 1000))
        self.assertTrue(_same_counterexample(text, "proof_of_result", True, 1000))


class AutoRunTests(unittest.TestCase):
    def test_completed_modular_boundaries_reach_auto_without_changing_raw_vcs(self):
        from spectest.itp_schedule import completed_boundary_residual, route_case_ids

        repo = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = folder / "paint.c"
            source.write_text(
                '#include "verification_stdlib.h"\n#include "char_array_def.h"\n'
                'void paint(char *a, unsigned int count) '
                '/*@ Require 0 <= count && count <= 4294967295 && CharArray::undef_full(a,count) '
                'Ensure exists (after: list Z), CharArray::full(a,count,after) */ { '
                'unsigned int k=0; '
                '/*@ Inv exists (prefix: list Z), a == a@pre && count == count@pre && '
                '0 <= k && k <= count@pre && CharArray::full(a@pre,k,prefix) * '
                'CharArray::undef_seg(a@pre,k,count@pre) */ '
                'while(k<count) { a[k]=7; k++; } }\n')
            job = folder / "job.json"
            job.write_text(json.dumps({
                "source": str(source), "function": "paint",
                "binds": [{"id": "n"+str(n), "args": {"a": 4096, "count": n}, "values": {}}
                          for n in (0, 1, 3)],
                "qcp": {"binary": str(repo / "bin/tespec-symexec"),
                        "qcip_root": str(repo / "runtime/qcip"),
                        "architecture_bits": 32, "execution": "modular",
                        "call_vc": True, "assertion_vc": True,
                        "include_dirs": [str(repo / "runtime/qcip/QCP_examples/QCP_demos_human"),
                                         str(repo / "arxiv/benchmark-support/selection/qcp-migration/simple")]}}))
            # Empty prefixes now match directly, even with a nonempty
            # uninitialized suffix. Keep this path free of proof requests.
            direct = run_job(job, folder / "direct", backend="native")
            self.assertEqual([c["status"] for c in direct["results"]], ["PASS"] * 3)
            self.assertFalse(route_case_ids(direct))
            # A fresh logical coordinate with no cell must still reach the
            # parent entailment. Keep all C inputs and address spans fixed.
            source.write_text(source.read_text().replace(
                "k <= count@pre &&", "k <= count@pre && (exists i, i >= 0) &&"
            ))
            native = run_job(job, folder / "native", backend="native")
            original = deepcopy(native)
            selected = route_case_ids(native)
            self.assertTrue({"n1", "n3"} <= selected)
            for case in native["results"]:
                if case["id"] in selected:
                    self.assertTrue(case["execution_completed"])
                    self.assertTrue(case["residual_vcs"])
                    self.assertIn(case["reason"], ("modular_boundary_frame_unknown",
                                                  "residual_vc_requires_proof"))
                    if case["reason"] == "modular_boundary_frame_unknown":
                        self.assertTrue(completed_boundary_residual(case))
                else:
                    self.assertEqual(case["status"], "PASS", case)
            result = run_auto(native, folder / "auto")
            self.assertEqual([c["status"] for c in result["results"]], ["PASS"] * 3)
            for item in result["results"]:
                if item["id"] in selected:
                    self.assertTrue(item["auto_route"]["parent_coverage"])
                else:
                    self.assertEqual(item["auto_route"]["status"], "NOT_RUN")
                    self.assertEqual(item["status"], "PASS")
            self.assertFalse(result["itp_vcs"])
            self.assertEqual(native, original)

            case = deepcopy(next(c for c in native["results"] if c["id"] in selected))
            from spectest.verdict import _executor_result
            legacy = json.loads(Path(case["stdout"]).read_text())
            legacy["spec_test"]["limit_reason"] = "modular_boundary_frame_unknown"
            legacy["spec_test"]["overall"] = "UNKNOWN"
            legacy["spec_test"]["test_result"] = "UNKNOWN"
            legacy_stdout = folder / "legacy-residual-stdout.json"
            legacy_stdout.write_text(json.dumps(legacy))
            case["stdout"] = str(legacy_stdout)
            case.update(_executor_result(legacy_stdout.read_text(), case["returncode"], case["vc"],
                                         expected_strategy="modular"))
            self.assertTrue(completed_boundary_residual(case))
            for change in (
                {"execution_completed": False},
                {"reason": "loop_unroll_limit"},
                {"executor_error": "executor failed"},
                {"residual_vcs": []},
                {"phases": dict(case["phases"], execution="UNKNOWN")},
                {"vc_results": [dict(r, proof_roots=[]) if r["status"] == "UNKNOWN" else r
                                for r in case["vc_results"]]},
            ):
                with self.subTest(change=change):
                    invalid = deepcopy(native)
                    invalid["results"] = [dict(deepcopy(case), **change)]
                    self.assertFalse(route_case_ids(invalid))
                    retained = run_auto(invalid, folder / ("rejected" + str(len(list(folder.iterdir())))))
                    self.assertEqual(retained["results"][0]["status"], "UNKNOWN")
                    self.assertEqual(retained["results"][0]["auto_route"]["status"], "NOT_RUN")

            # Empty boundaries with no residual must finalize natively, not
            # invoke Auto merely to clear a stale native diagnostic.
            from spectest.native_boundary import finalize_native_boundary
            from spectest.verdict import _executor_result
            empty = next(c for c in native["results"] if c["id"] == "n0")
            raw_case = deepcopy(empty)
            raw_case.pop("native_boundary_finalization", None)
            raw_case.update(_executor_result(Path(empty["stdout"]).read_text(), 0,
                                             empty["vc"], expected_strategy="modular"))
            # The current native completer can avoid the stale marker entirely.
            # Preserve a legacy protocol fixture to keep this compatibility guard tested.
            if raw_case["reason"] != "modular_boundary_frame_unknown":
                legacy = json.loads(Path(empty["stdout"]).read_text())
                legacy["spec_test"]["limit_reason"] = "modular_boundary_frame_unknown"
                legacy["spec_test"]["overall"] = "UNKNOWN"
                legacy["spec_test"]["test_result"] = "UNKNOWN"
                legacy_stdout = folder / "legacy-native-stdout.json"
                legacy_stdout.write_text(json.dumps(legacy))
                raw_case["stdout"] = str(legacy_stdout)
                raw_case.update(_executor_result(legacy_stdout.read_text(), 0, raw_case["vc"],
                                                 expected_strategy="modular"))
            self.assertTrue(finalize_native_boundary(deepcopy(raw_case), "paint"))
            for change in (
                {"execution_completed": False}, {"returncode": 1},
                {"phases": dict(raw_case["phases"], annotations="UNKNOWN")},
                {"vc_results": [dict(r, status="UNKNOWN") for r in raw_case["vc_results"]]},
                {"residual_vcs": ["proof_of_paint_entail_wit_1"]},
                {"reason": "loop_unroll_limit"},
                {"preconditions": [dict(raw_case["preconditions"][0], status="UNKNOWN")]},
            ):
                with self.subTest(finalization=change):
                    invalid = dict(deepcopy(raw_case), **change)
                    self.assertFalse(finalize_native_boundary(invalid, "paint"))
                    self.assertEqual(invalid["status"], "UNKNOWN")
            goal = Path(empty["vc"]["files"]["goal"])
            goal.write_text(goal.read_text() + "(* modified *)")
            self.assertFalse(finalize_native_boundary(raw_case, "paint"))

    def test_artifact_and_native_verdict_isolation(self):
        repo = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = folder / "single.c"
            source.write_text('#include "verification_stdlib.h"\n#include "int_array_def.h"\n'
                              'int sample(int *p) /*@ With xs Require IntArray::full(p,2,xs) '
                              'Ensure IntArray::full_shape(p,2) */ { int i=0; '
                              '/*@ Inv 0 <= i && i <= 2 && p == p@pre && IntArray::full(p,2,xs) */ '
                              'while(i<2) {i++;} return 0; }\n')
            job = folder / "job.json"
            job.write_text(json.dumps({"source": str(source), "function":"sample",
                           "binds":[{"id":"cell", "args":{"p":4096}, "values":{"xs":[7,9]}}],
                           "qcp":{"execution":"modular","binary":str(repo / "bin/tespec-symexec"),"qcip_root":str(repo / "runtime/qcip"),
                                  "include_dirs":[str(repo / "runtime/qcip/QCP_examples/QCP_demos_human")]}}))
            native = run_job(job, folder / "raw", backend="native")
            original = deepcopy(native)
            case = native["results"][0]
            self.assertEqual(case["status"], "UNKNOWN")
            result = run_auto(native, folder / "valid")
            self.assertEqual(result["results"][0]["status"], "PASS")
            self.assertFalse(result["itp_vcs"])
            self.assertEqual(native, original)
            goal = Path(case["vc"]["files"]["goal"])
            goal.write_text(goal.read_text() + "(* changed *)\n")
            corrupt = run_auto(native, folder / "corrupt")
            self.assertEqual(corrupt["results"][0]["status"], "UNKNOWN")
            self.assertIn("original_coq_file_changed", corrupt["results"][0]["auto_route"]["error"])
            self.assertEqual(native, original)
