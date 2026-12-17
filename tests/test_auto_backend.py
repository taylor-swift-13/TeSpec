"""Auto protocol, concrete trace and end-to-end tests."""

from copy import deepcopy
from contextlib import redirect_stderr
import io
import importlib.util
import json
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from spectest.cli import _check_parser, _run_parser
from spectest.core import _parse_qcp_config
from spectest.errors import JobError
from spectest.auto_route import run_auto

LAYOUT = {
    "schema": "sac-target-layout/v1",
    "architecture_bits": 32,
    "byte_order": "big",
    "pointer_size": 4,
    "memory_rules": "naive_C_Rules",
    "field_address_semantics": "base-plus-byte-offset/v1",
    "aggregates": [],
    "aliases": [],
}
PRE = "PROP[]\nLOCAL[]\nSEP[store(4096, 7, signed int)]\n"
EMPTY = "PROP[]\nLOCAL[]\nSEP[]\n"


def sample(goal=EMPTY):
    vc = {
        "kind": "return", "proof_roots": ["read_return_wit_1"],
        "name": None,
        "line": 8,
        "status": "UNKNOWN",
        "path": PRE,
        "goal": goal,
    }
    case = {
        "execution_strategy": "inline", "execution_semantics": "inline-preserve/v1",
        "result_scope": "concrete-execution", "sampling_events": [], "preconditions": [],
        "status": "UNKNOWN",
        "overall": "UNKNOWN",
        "test_result": "UNKNOWN",
        "satisfied": None,
        "reason": "residual_vc_requires_proof",
        "scope": "execution",
        "execution_completed": True,
        "precondition_result": "SAT",
        "executor_error": None,
        "returncode": 0,
        "abstraction_events": [],
        "target_layout": LAYOUT,
        "mode": "entry-exit",
        "annotation_policy": "ignore",
        "residual_vcs": [
            "proof_of_read_return_wit_1_split_goal_spatial",
            "proof_of_read_return_wit_1",
        ],
        "phases": {
            "execution": "PASS", "precondition": "SAT",
            "safety": "PASS",
            "postcondition": "UNKNOWN",
            "annotations": "NOT_RUN",
        },
        "vc_results": [vc],
    }
    raw = {
        "spec_test": {
            "schema": "sac-spec-test/v1", "architecture_bits": 32,
            "scope": "execution", "mode": "expand", "completed": True,
            "precondition_result": "SAT", "annotation_policy": "ignore",
            "execution_strategy": "inline", "result_scope": "concrete-execution",
            "certificate": "NOT_CHECKED",
            "vc_semantics": "path-vc/v1",
            "query_semantics": "copy-only/v1",
            "execution_semantics": "inline-preserve/v1",
            "result_semantics": "three-valued-conjunction/v1",
            "vc_results": [vc],
        },
        "functionName": "read",
    }
    return deepcopy(case), deepcopy(raw)


def assert_unproved(test, case, proposal):
    # Synthetic manifests have no checked Rocq closure. Inspect both the
    # solver's proposal and the public verdict when reconstruction fails.
    test.assertEqual(case["reconstruction"]["proposed_status"], proposal)
    test.assertEqual(case["reconstruction"]["status"], "UNKNOWN")
    test.assertEqual(case["status"], "UNKNOWN")
    test.assertEqual(case["test_result"], "UNKNOWN")
    test.assertIsNone(case["satisfied"])
    test.assertTrue(case["auto_route"]["itp_required"])


class AutoBackendTests(unittest.TestCase):
    def apply(self, case, raw, mutate=None):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        stdout = root / "executor.json"
        residuals = deepcopy(case["residual_vcs"])
        case["stdout"] = str(stdout)
        native = raw["spec_test"]
        native.update(overall=case["status"], test_result=case["test_result"],
                      phases=deepcopy(case["phases"]))
        annotation_artifacts(case, raw, root)
        if mutate is not None:
            mutate(case, raw)
        stdout.write_text(json.dumps(raw))
        saved = stdout.read_bytes()
        report = {"schema": "qcp-spectest-report/v1", "function": raw["functionName"], "results": [case]}
        baseline = deepcopy(report)
        result = run_auto(report, root / "auto")
        self.assertEqual(report, baseline)
        case = result["results"][0]
        self.assertEqual(stdout.read_bytes(), saved)
        self.assertEqual(case["residual_vcs"], residuals)
        return case, root / "auto" / case["id"]

    def test_missing_trace_or_unbound_observation_cannot_become_a_concrete_pass(self):
        case, raw = sample(PRE)
        case["instance"] = {"complete": True, "return_value": 91}
        result, _ = self.apply(case, raw)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["auto_route"]["attempted"], 0)
        self.assertIn("error", result["auto_route"])
        case["instance"]["complete"] = False
        result, _ = self.apply(case, raw)
        self.assertEqual(result["auto_route"]["status"], "NOT_RUN")

    def test_missing_ownership_becomes_fail(self):
        case, root = self.apply(*sample())
        assert_unproved(self, case, "FAIL")
        self.assertEqual(case["phases"]["postcondition"], "FAIL")
        self.assertEqual(case["evidence"]["certificate"], "NOT_CHECKED")
        evidence = json.loads((root / "vc-0000.json").read_text())
        self.assertEqual(len(evidence["countermodel"]["heap"]), 4)
        self.assertTrue((root / "vc-0000.smt2").is_file())

    def test_valid_return_can_pass_with_complete_coverage(self):
        case, _ = self.apply(*sample(PRE))
        assert_unproved(self, case, "PASS")

    def test_unsupported_predicate_keeps_itp(self):
        case, _ = self.apply(*sample("PROP[]\nLOCAL[]\nSEP[listrep(4096)]\n"))
        self.assertEqual(case["status"], "UNKNOWN")
        self.assertTrue(case["auto_route"]["itp_required"])

    def test_nonreturn_vc_keeps_itp(self):
        case, raw = sample()
        case["vc_results"][0]["kind"] = raw["spec_test"]["vc_results"][0]["kind"] = (
            "assert"
        )
        case, _ = self.apply(case, raw)
        self.assertEqual(case["status"], "UNKNOWN")

    def test_unmapped_obligation_prevents_promotion(self):
        case, raw = sample()
        other = dict(case["vc_results"][0], kind="assert")
        case["vc_results"].append(other)
        raw["spec_test"]["vc_results"].append(deepcopy(other))
        case, _ = self.apply(case, raw)
        self.assertEqual(case["status"], "UNKNOWN")
        self.assertTrue(case["auto_route"]["itp_required"])

    def test_backend_error_keeps_itp(self):
        for error in (ModuleNotFoundError("z3"), RuntimeError("solver failed")):
            with (
                self.subTest(error=error),
                patch("spectest.auto_route._solve_record", side_effect=error),
            ):
                case, _ = self.apply(*sample())
                self.assertEqual(case["status"], "UNKNOWN")
                self.assertTrue(case["auto_route"]["itp_required"])

    def test_solver_unknown_keeps_itp(self):
        with patch(
            "spectest.auto_route._solve_record",
            return_value={"status": "UNKNOWN", "reason": "solver_unknown:timeout"},
        ):
            case, _ = self.apply(*sample())
            self.assertEqual(case["status"], "UNKNOWN")
            self.assertTrue(case["auto_route"]["itp_required"])

    def test_disabled_import_does_not_require_z3(self):
        command = [
            sys.executable,
            "-c",
            'import sys; import spectest.core; import spectest.cli; assert "z3" not in sys.modules; assert "spectest.spatial_smt" not in sys.modules',
        ]
        subprocess.run(command, check=True, capture_output=True)


def ineligible(field, value):
    def test(self):
        case, raw = sample()
        case[field] = value
        baseline = deepcopy(case)
        with patch(
            "spectest.auto_route._solve_record",
            return_value={"status": "VALID", "reason": "fixture_valid"},
        ) as solve:
            case, _ = self.apply(case, raw)
            solve.assert_not_called()
        info = case["auto_route"]
        if field == "status" and value in {"PASS", "FAIL", "INVALID"}:
            assert_unproved(self, case, value)
        else:
            for key in ("status", "reason", "phases", "overall", "test_result", "satisfied"):
                self.assertEqual(case[key], baseline[key])
        self.assertEqual(case["vc_results"], baseline["vc_results"])
        self.assertEqual(info["attempted"], 0)

    return test


for n, (field, value) in enumerate(
    [
        ("status", "ERROR"),
        ("status", "FAIL"),
        ("status", "PASS"),
        ("status", "INVALID"),
        ("scope", "specification-only"),
        ("execution_completed", False),
        ("precondition_result", "UNKNOWN"),
        ("precondition_result", "UNSAT"),
        ("returncode", 1),
        ("executor_error", "unreadable memory"),
        ("abstraction_events", ["unknown call"]),
    ]
):
    setattr(
        AutoBackendTests, f"test_ineligible_{n}_{field}", ineligible(field, value)
    )


def incomplete(which):
    def test(self):
        case, raw = sample(PRE)
        if which == "safety":
            case["phases"]["safety"] = "UNKNOWN"
        elif which == "annotations":
            case["phases"]["annotations"] = "UNKNOWN"
        elif which == "unmapped_goal":
            case["residual_vcs"].append("proof_of_read_safety_wit_1")
        elif which == "missing_identity":
            for obj in (case, raw["spec_test"]):
                obj["vc_results"][0].pop("proof_roots")
        elif which == "foreign_function":
            raw["functionName"] = "other"
        elif which == "no_residual":
            case["residual_vcs"] = []
        elif which == "missing_protocol":
            raw["spec_test"].pop("vc_semantics")
        elif which == "limit":
            raw["spec_test"]["limit_reason"] = "loop_unroll_limit"
        elif which == "mismatched_output":
            raw["spec_test"]["vc_results"][0]["goal"] = EMPTY
        case, _ = self.apply(case, raw)
        self.assertEqual(case["status"], "UNKNOWN")

    return test


for which in (
    "safety",
    "annotations",
    "unmapped_goal",
    "missing_identity",
    "foreign_function",
    "no_residual",
    "missing_protocol",
    "limit",
    "mismatched_output",
):
    setattr(AutoBackendTests, "test_no_pass_" + which, incomplete(which))



def annotation_sample(value=7):
    local = "LOCAL[Temp buffer buffer_addr; Temp slot slot_addr]"
    pre = "PROP[]\n" + local + "\nSEP[IntArray.full(buffer_addr, 4, cons(Z_1, -2, cons(Z_1, 7, cons(Z_1, 9, cons(Z_1, 11, nil(Z_1))))))]\n"
    post = "PROP[]\n" + local + "\nSEP[store(pointer_offset(buffer_addr, 1, 4, signed int), " + str(value) + ", signed int); IntArray.missing_i(buffer_addr, 1, 0, 4, cons(Z_1, -2, cons(Z_1, 7, cons(Z_1, 9, cons(Z_1, 11, nil(Z_1))))))]\n"
    vc = dict(kind="entailment", name=None, line=11, status="UNKNOWN", path=pre, goal=post)
    returned = dict(kind="return", name=None, line=12, status="VALID", path=EMPTY, goal=EMPTY)
    case, raw = sample()
    vc["proof_roots"] = ["inspect_entail_wit_1"]
    returned["proof_roots"] = ["inspect_return_wit_1"]
    case.update(mode="all-boundaries", annotation_policy="check-preserve")
    case["phases"].update(postcondition="PASS", annotations="UNKNOWN")
    case["vc_results"] = [vc, returned]
    case["abstraction_events"] = [{"kind":"annotation-check", "function":"inspect", "count":1}]
    case["residual_vcs"] = ["proof_of_inspect_entail_wit_1", "proof_of_inspect_entail_wit_1_split_goal_spatial"]
    raw.update(functionName="inspect")
    raw["spec_test"].update(vc_results=deepcopy(case["vc_results"]), mode="no-expand", scope="execution", completed=True,
        annotation_policy="check-preserve", abstraction_events=deepcopy(case["abstraction_events"]))
    return case, raw



def annotation_artifacts(case, raw, root):
    folder = root / "vc"
    folder.mkdir()
    source = root / "input.c"
    source.write_text("void inspect(void) {}\n")
    case.update(id="array_case", generated_source=str(source),
                generated_source_sha256=hashlib.sha256(source.read_bytes()).hexdigest())
    raw["fileName"] = str(source)
    raw["spec_test"]["target_layout"] = deepcopy(LAYOUT)
    names = list(case["residual_vcs"])
    auto = []
    if raw["functionName"] == "inspect" and not any("_return_wit_" in name for name in names):
        auto = ["proof_of_inspect_return_wit_1"]
    targets = [name.removeprefix("proof_of_") for name in names + auto]
    roots = [name for name in names + auto if "_split_goal_" not in name]
    texts = {
        "goal": "\n".join("Definition " + target + " := True." for target in targets)
            + "\nModule Type VC_Correct.\n"
            + "\n".join("Axiom " + name + " : " + name.removeprefix("proof_of_") + "." for name in roots)
            + "\nEnd VC_Correct.\n",
        "proof_manual": "\n".join("Lemma " + name + " : " + name.removeprefix("proof_of_") + ".\nProof. Abort." for name in names),
        "proof_auto": "\n".join("Lemma " + name + " : " + name.removeprefix("proof_of_") + ".\nProof. exact I. Qed." for name in auto),
        "goal_check": "Require Import input_goal input_proof_auto input_proof_manual.\nModule VC_Correctness : VC_Correct.\nInclude input_proof_auto.\nInclude input_proof_manual.\nEnd VC_Correctness.\n",
    }
    files = {}
    for kind, text in texts.items():
        p = folder / ("input_" + kind + ".v")
        p.write_text(text)
        files[kind] = str(p)
    manifest = {"schema":"qcp-spectest-vc-manifest/v1", "function":raw["functionName"], "coq_dependencies": [], "status":"residual", "case_id":"array_case", "source":str(source),
        "residual_goals":names, "missing_files":[], "files":files, "target_layout":LAYOUT,
        "immutable_sha256":{kind:hashlib.sha256(Path(files[kind]).read_bytes()).hexdigest()
                            for kind in ("goal","proof_auto","goal_check")}}
    path = folder / "manifest.json"
    path.write_text(json.dumps(manifest))
    case["vc"] = dict(manifest, manifest=str(path))

class AnnotationAdapterTests(unittest.TestCase):
    apply = AutoBackendTests.apply

    def test_array_split_annotation_passes(self):
        case, root = self.apply(*annotation_sample())
        assert_unproved(self, case, "PASS")
        self.assertEqual(case["phases"]["annotations"], "PASS")
        self.assertTrue(case["auto_route"]["parent_coverage"])
        evidence = json.loads((root / "vc-0000.json").read_text())
        self.assertEqual(evidence["input"]["check_mode"], "exact")
        self.assertEqual(evidence["certificate"], "NOT_CHECKED")

    def test_wrong_array_value_is_rejected(self):
        case, _ = self.apply(*annotation_sample(value=8))
        assert_unproved(self, case, "FAIL")
        self.assertEqual(case["phases"]["annotations"], "FAIL")

    def test_dropped_local_scope_countermodel_keeps_parent_unknown(self):
        case, raw = annotation_sample(value=8)
        goal = case["vc_results"][0]["goal"].replace("; Temp slot slot_addr", "")
        case["vc_results"][0]["goal"] = raw["spec_test"]["vc_results"][0]["goal"] = goal
        case, root = self.apply(case, raw)
        self.assertEqual(case["status"], "UNKNOWN")
        self.assertEqual(case["auto_route"]["attempted"], 1)
        self.assertTrue(case["auto_route"]["itp_required"])
        decision = json.loads((root / "vc-0000.json").read_text())
        self.assertEqual(decision["solver_status"], "INVALID")
        self.assertIn("countermodel", decision)
        self.assertEqual(decision["reason"],
                         "local_stack_frame_requires_original_obligation_check")

    def test_complete_inline_calls_are_allowed(self):
        case, raw = annotation_sample()
        events = [{"kind":"inline-call","function":"helper","count":2},
                  {"kind":"contract-check","function":"helper","count":2}]
        case["abstraction_events"].extend(events)
        raw["spec_test"]["abstraction_events"] = deepcopy(case["abstraction_events"])
        case, _ = self.apply(case, raw)
        assert_unproved(self, case, "PASS")

    def test_unknown_event_and_unpaired_contract_stay_unknown(self):
        for event in [{"kind":"havoc","function":"helper","count":1},
                      {"kind":"contract-check","function":"helper","count":1},
                      {"kind":"annotation-check","function":"callee","count":1}]:
            with self.subTest(event=event):
                case, raw = annotation_sample()
                case["abstraction_events"].append(event)
                raw["spec_test"]["abstraction_events"] = deepcopy(case["abstraction_events"])
                with patch("spectest.auto_route._solve_record", return_value={"status":"VALID", "reason":"fixture_valid"}) as solve:
                    case, _ = self.apply(case, raw)
                    solve.assert_not_called()
                self.assertEqual(case["status"], "UNKNOWN")

    def test_ambiguous_annotation_inventory_keeps_itp(self):
        for change in ["branch_root", "extra_root", "missing_wrapper", "duplicate_vc",
                       "wrong_annotation_policy", "wrong_completed"]:
            with self.subTest(change=change):
                case, raw = annotation_sample()
                if change == "branch_root":
                    case["residual_vcs"][0] += "_1"
                elif change == "extra_root":
                    case["residual_vcs"].append("proof_of_inspect_entail_wit_2")
                elif change == "missing_wrapper":
                    case["residual_vcs"] = case["residual_vcs"][1:]
                elif change == "duplicate_vc":
                    case["vc_results"].insert(0, deepcopy(case["vc_results"][0]))
                    raw["spec_test"]["vc_results"] = deepcopy(case["vc_results"])
                elif change == "wrong_annotation_policy":
                    raw["spec_test"]["annotation_policy"] = "assume"
                elif change == "wrong_completed":
                    raw["spec_test"]["completed"] = False
                case, _ = self.apply(case, raw)
                self.assertEqual(case["status"], "UNKNOWN")
                self.assertTrue(case["auto_route"]["itp_required"])

    def test_artifact_and_source_mismatches_keep_itp(self):
        def corrupt(kind):
            def change(case, raw):
                vc = case["vc"]
                if kind == "source":
                    Path(case["generated_source"]).write_text("changed")
                elif kind == "layout":
                    raw["spec_test"]["target_layout"]["architecture_bits"] = 64
                elif kind == "case_id":
                    vc["case_id"] = "other"
                elif kind == "goal_hash":
                    goal = Path(vc["files"]["goal"])
                    goal.write_text(goal.read_text() + "\n(* changed *)\n")
                elif kind == "manual_target":
                    p = Path(vc["files"]["proof_manual"])
                    p.write_text(p.read_text().replace(": inspect_entail_wit_1.", ": inspect_return_wit_1."))
                elif kind == "uncovered_root":
                    p = Path(vc["files"]["goal"])
                    text = p.read_text().replace("Module Type VC_Correct.", "Definition extra_goal := True.\nModule Type VC_Correct.\nAxiom proof_of_extra_goal : extra_goal.")
                    p.write_text(text)
                    vc["immutable_sha256"]["goal"] = hashlib.sha256(p.read_bytes()).hexdigest()
                    Path(vc["manifest"]).write_text(json.dumps({k:v for k,v in vc.items() if k != "manifest"}))
            return change
        for kind in ("source", "layout", "case_id", "goal_hash", "manual_target", "uncovered_root"):
            with self.subTest(kind=kind):
                case, raw = annotation_sample()
                case, _ = self.apply(case, raw, mutate=corrupt(kind))
                self.assertEqual(case["status"], "UNKNOWN")
                self.assertTrue(case["auto_route"]["itp_required"])
                self.assertIn("error", case["auto_route"])

    def test_mixed_return_and_annotation_group(self):
        case, raw = annotation_sample()
        returned = case["vc_results"][1]
        returned.update(status="UNKNOWN", path=PRE, goal=PRE)
        case["phases"]["postcondition"] = "UNKNOWN"
        case["residual_vcs"].append("proof_of_inspect_return_wit_1")
        raw["spec_test"]["vc_results"] = deepcopy(case["vc_results"])
        pending_case, pending_raw = deepcopy(case), deepcopy(raw)
        case, _ = self.apply(case, raw)
        assert_unproved(self, case, "PASS")
        pending_case["vc_results"][1]["goal"] = "PROP[]\nLOCAL[]\nSEP[opaque(4096)]\n"
        pending_raw["spec_test"]["vc_results"] = deepcopy(pending_case["vc_results"])
        pending_case, _ = self.apply(pending_case, pending_raw)
        self.assertEqual(pending_case["status"], "UNKNOWN")
        self.assertEqual(pending_case["phases"]["annotations"], "PASS")
        self.assertEqual(pending_case["phases"]["postcondition"], "UNKNOWN")
        self.assertTrue(pending_case["auto_route"]["itp_required"])

class BackendInterfaceTests(unittest.TestCase):
    def test_auto_is_default_and_legacy_flags_are_rejected(self):
        self.assertEqual(_check_parser().parse_args(["job.json"]).backend, "auto")
        for parser in (_check_parser(), _run_parser()):
            for old in ("--spatial-smt", "--no-spatial-smt", "--spatial-smt-timeout-ms"):
                with self.subTest(old=old), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    parser.parse_args(["job.json", old])
            self.assertNotIn("spatial-smt", parser.format_help())
        self.assertIsNone(importlib.util.find_spec("spectest.spatial_smt"))

    def test_retired_job_keys_are_not_ignored(self):
        root = Path.cwd()
        for key in ("spatial_smt", "spatial_smt_timeout_ms"):
            with self.assertRaisesRegex(JobError, "was removed"):
                _parse_qcp_config({"qcp": {key: False}}, root, root)

    def test_only_native_accepts_no_timeouts_and_removed_python_switches_fail(self):
        from spectest.core import run_job

        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp) / "input.json"
            job.write_text("{}")
            for name in ("smt_timeout_ms", "rocq_timeout_ms"):
                with self.assertRaisesRegex(JobError, "require the Auto backend"):
                    run_job(job, backend="native", **{name: 20})
                for value in (0, True, 1.2, 60001):
                    with self.assertRaisesRegex(JobError, "timeout"):
                        run_job(job, **{name: value})
            with self.assertRaises(TypeError):
                run_job(job, spatial_smt=False)

    def test_cannot_refine_auto_output_or_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            native = {"schema": "qcp-spectest-report/v1", "function": "f",
                      "results": [{"id": "x", "status": "PASS"}]}
            result = run_auto(native, Path(tmp) / "first")
            with self.assertRaises(JobError):
                run_auto(result, Path(tmp) / "second")
            with self.assertRaises(JobError):
                run_auto(native | {"results": native["results"] * 2}, Path(tmp) / "duplicate")


@unittest.skipUnless(
    (Path(__file__).resolve().parents[1] / "bin/tespec-symexec").is_file(),
    "requires the bundled native executor",
)
class NativeSpatialIntegrationTests(unittest.TestCase):
    def run_modes(self, spec, values, declaration=""):
        from spectest.core import run_job

        root = Path(__file__).resolve().parents[1]
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        source = folder / "sample.c"
        source.write_text(
            '#include "verification_stdlib.h"\n'
            + declaration
            + "int read(int *p) /*@ "
            + spec
            + " */ { return *p; }\n"
        )
        job = folder / "job.json"
        job.write_text(
            json.dumps(
                {
                    "source": str(source),
                    "function": "read",
                    "binds": [{"id": "cell", "args": {"p": 4096}, "values": values}],
                    "qcp": {
                        "include_dirs": [
                            str(root / "runtime/qcip/QCP_examples/QCP_demos_human")
                        ]
                    },
                }
            )
        )
        off = run_job(job, folder / "off", backend="native")
        on = run_job(job, folder / "on")
        self.assertNotIn("spatial_smt", off["results"][0])
        return off, on, job, folder

    def test_auto_and_independent_replay_share_the_same_evidence(self):
        from spectest.core import run_job

        _, direct, job, folder = self.run_modes(
            "With v Require data_at(p,int,v) Ensure emp", {"v": 7}
        )
        native_path = Path(direct["native_report"])
        original = native_path.read_bytes()
        replay = run_auto(json.loads(original), folder / "replay")
        self.assertEqual(original, native_path.read_bytes())
        for report in (direct, replay):
            self.assertNotIn("spatial_smt", report["vc_policy"])
            case = report["results"][0]
            self.assertEqual(case["status"], "FAIL")
            self.assertEqual(case["auto_route"]["native_status"], "UNKNOWN")
            self.assertEqual(case["auto_route"]["attempted"], 1)
            self.assertFalse(report["itp_vcs"])
            item, = case["auto_route"]["results"]
            decision = Path(item["artifact"]).read_bytes()
            self.assertEqual(hashlib.sha256(decision).hexdigest(), item["sha256"])
            self.assertEqual(case["vc_results"][item["vc_index"]]["auto_decision"], item)
            self.assertEqual(json.loads(decision)["solver_result"], "sat")
        retry = run_job(job, folder / "on", smt_timeout_ms=1300, rocq_timeout_ms=3500)
        self.assertEqual(retry["vc_policy"]["smt_timeout_ms"], 1300)
        self.assertEqual(retry["vc_policy"]["rocq_timeout_ms"], 3500)
        self.assertEqual(retry["results"][0]["status"], "FAIL")

    def test_missing_post_and_native_baseline(self):
        from spectest.core import run_job

        off, on, job, folder = self.run_modes(
            "With v Require data_at(p,int,v) Ensure emp", {"v": 7}
        )
        self.assertEqual(off["results"][0]["status"], "UNKNOWN")
        self.assertEqual(on["results"][0]["status"], "FAIL")
        self.assertEqual(len(off["itp_vcs"]), 1)
        self.assertEqual(on["itp_vcs"], [])
        native = json.loads(Path(on["native_report"]).read_bytes())
        self.assertEqual(native["results"][0]["status"], "UNKNOWN")
        self.assertEqual(on["vc_policy"]["backend"], "auto")
        saved = job.read_bytes()
        disabled = run_job(job, folder / "disabled", backend="native")
        self.assertEqual(job.read_bytes(), saved)
        self.assertEqual(disabled["results"][0]["status"], "UNKNOWN")
        self.assertNotIn("spatial_smt", disabled["results"][0])
        for key in ("goal", "proof_auto", "proof_manual", "goal_check"):
            expected = Path(off["results"][0]["vc"]["files"][key]).read_bytes()
            for result in (on, disabled):
                self.assertEqual(
                    Path(result["results"][0]["vc"]["files"][key]).read_bytes(),
                    expected,
                )

    def test_correct_case_unchanged(self):
        off, on, _, _ = self.run_modes(
            "With v Require data_at(p,int,v) Ensure data_at(p,int,v) && __return == v",
            {"v": 7},
        )
        self.assertEqual(
            [r["results"][0]["status"] for r in (off, on)], ["PASS", "PASS"]
        )

    def test_unowned_read_is_a_target_crash_in_both_modes(self):
        off, on, _, _ = self.run_modes("Require emp Ensure emp", {})
        for report in (off, on):
            case = report["results"][0]
            self.assertEqual((case["status"], case["reason"]), ("CRASH", "missing_read_permission"))
            self.assertEqual(case["precondition_result"], "SAT")

    def test_opaque_goal_preserves_itp(self):
        off, on, _, _ = self.run_modes(
            "With v Require data_at(p,int,v) Ensure mystery(__return) && data_at(p,int,v)",
            {"v": 7},
            "/*@ Extern Coq (mystery : Z -> Prop) */\n",
        )
        self.assertEqual(
            [r["results"][0]["status"] for r in (off, on)], ["UNKNOWN", "UNKNOWN"]
        )
        self.assertEqual(len(on["itp_vcs"]), 1)
        from spectest.run_certificates import prepare_run_certificates

        prepared = prepare_run_certificates(
            Path(on["report"]), Path(on["report"]).parent / "certificate-tasks"
        )
        self.assertTrue(prepared)


@unittest.skipUnless(
    (Path(__file__).resolve().parents[1] / "bin/tespec-symexec").is_file(),
    "requires the bundled native executor",
)
class NativeAnnotationIntegrationTests(unittest.TestCase):
    def run_array(self, values, index, defect=None):
        from spectest.core import run_job
        root = Path(__file__).resolve().parents[1]
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        sequence = "nil"
        for value in reversed(values):
            sequence = f"cons({value},{sequence})"
        n = len(values)
        stored = values[index] + (1 if defect == "wrong_value" else 0)
        cell = f"data_at(slot,int,{stored})"
        rest = f"IntArray::missing_i(buffer,{index},0,{n},{sequence})"
        if defect == "duplicate_ownership":
            rest = f"IntArray::full(buffer,{n},{sequence})"
        assertion = rest if defect == "missing_cell" else cell if defect == "missing_rest" else cell + " * " + rest
        source = folder / "finite_client.c"
        source.write_text(
            '#include "verification_stdlib.h"\n#include "int_array_def.h"\n'
            'int inspect_array(void) /*@ Require emp Ensure __return == 0 && emp */ {\n'
            + f'int buffer[{n}] = {{' + ','.join(map(str, values)) + '};\n'
            + f'int *slot = buffer + {index};\n'
            + '/*@ Assert ' + assertion + ' */\nreturn 0;\n}\n'
        )
        job = folder / "job.json"
        job.write_text(json.dumps({"source":str(source),"function":"inspect_array",
            "binds":[{"id":"finite","args":{},"values":{}}],
            "qcp":{"execution_mode":"all-boundaries","include_dirs":[str(root / "runtime/qcip/QCP_examples/QCP_demos_human")]}}))
        off = run_job(job, folder / "off", backend="native")
        on = run_job(job, folder / "on")
        for key in ("goal","proof_auto","proof_manual","goal_check"):
            self.assertEqual(Path(off["results"][0]["vc"]["files"][key]).read_bytes(),
                             Path(on["results"][0]["vc"]["files"][key]).read_bytes())
        return off, on

    def test_different_arrays_and_indices_pass(self):
        for values, index in [([5, -4],0), ([5,-4],1), ([8,-3,17,6,2],2), ([8,-3,17,6,2],4)]:
            with self.subTest(values=values,index=index):
                off, on = self.run_array(values,index)
                self.assertIn(off["results"][0]["status"], ("UNKNOWN", "PASS"))
                result = on["results"][0]
                self.assertEqual(result["reconstruction"]["proposed_status"], "PASS")
                self.assertEqual(result["status"], "UNKNOWN")
                self.assertEqual(bool(on["itp_vcs"]), bool(result["residual_vcs"]))
                self.assertEqual(result["reconstruction"]["status"], "UNKNOWN")
                pending = sum(vc["status"] == "UNKNOWN" for vc in off["results"][0]["vc_results"])
                self.assertEqual(on["results"][0]["auto_route"]["attempted"], pending)

    def test_wrong_values_and_ownership_are_rejected(self):
        for defect in ("wrong_value","duplicate_ownership"):
            with self.subTest(defect=defect):
                off, on = self.run_array([13,-9,4,26],1,defect)
                self.assertIn(off["results"][0]["status"], ["UNKNOWN","FAIL"])
                self.assertEqual(on["results"][0]["reconstruction"]["proposed_status"], "FAIL")
                self.assertEqual(on["results"][0]["status"], "UNKNOWN")
                self.assertTrue(on["itp_vcs"])


    def test_missing_resources_with_dropped_stack_scope_need_parent_check(self):
        for defect in ("missing_cell", "missing_rest"):
            with self.subTest(defect=defect):
                off, on = self.run_array([13,-9,4,26],1,defect)
                self.assertEqual(off["results"][0]["status"], "UNKNOWN")
                result = on["results"][0]
                self.assertEqual(result["status"], "UNKNOWN")
                self.assertEqual(result["auto_route"]["attempted"], 1)
                self.assertTrue(any(item["reason"] ==
                    "local_stack_frame_requires_original_obligation_check"
                    for item in result["auto_route"]["results"]))
                self.assertTrue(on["itp_vcs"])


if __name__ == "__main__":
    unittest.main()


def contract_sample(strategy="inline", mode="entry-exit", goal=PRE):
    case, raw = sample(goal)
    semantics = "inline-preserve/v1" if strategy == "inline" else "modular-sampled/v1"
    shared = {
        "execution_strategy": strategy,
        "execution_semantics": semantics,
        "result_scope": "contract-and-invariant-model",
        "declaration_call_policy": "contract-sample/v1",
        "annotation_policy": "ignore" if mode == "entry-exit" else "check-preserve",
        "sampling_events": [
            {
                "kind": kind, "status": "SAMPLED", "attempt": 1,
                "policy": "deterministic-bounds-v1",
                "constraint_state": PRE, "selected_state": PRE,
            } for kind in ("contract-prestate", "contract")
        ],
        "abstraction_events": [
            {"kind": "contract-sample", "function": "external", "count": 1},
            {"kind": "contract_state_sampled", "function": "contract-prestate", "count": 1},
            {"kind": "contract_state_sampled", "function": "contract", "count": 1},
        ],
    }
    case.update(deepcopy(shared), mode=mode)
    case["phases"]["annotations"] = "NOT_RUN" if mode == "entry-exit" else "PASS"
    raw["spec_test"].update(
        deepcopy(shared), completed=True, scope="execution",
        mode="expand" if mode == "entry-exit" else "no-expand",
    )
    return case, raw


class ContractSampleAutoBackendTests(unittest.TestCase):
    apply = AutoBackendTests.apply

    def test_checked_inline_samples_refine_return_vcs(self):
        for strategy in ("inline",):
            for mode in ("entry-exit", "all-boundaries"):
                with self.subTest(strategy=strategy, mode=mode):
                    case, raw = contract_sample(strategy, mode)
                    case, _ = self.apply(case, raw)
                    assert_unproved(self, case, "PASS")
                    self.assertEqual(case["result_scope"], "contract-and-invariant-model")
                    self.assertEqual(case["auto_route"]["result_scope"],
                                     "contract-and-invariant-model")
                    self.assertIn("executor_sha256", case["auto_route"])

    def test_invalid_sampled_return_remains_a_model_counterexample(self):
        case, raw = contract_sample("inline", goal=EMPTY)
        case, _ = self.apply(case, raw)
        assert_unproved(self, case, "FAIL")
        self.assertEqual(case["result_scope"], "contract-and-invariant-model")
        self.assertEqual(case["reconstruction"]["proposed_reason"], "auto_spatial_invalid_parent")

    def test_incomplete_or_mismatched_sample_evidence_preserves_aggregate(self):
        mutations = [
            lambda c, n: n["sampling_events"][0].update(status="UNKNOWN"),
            lambda c, n: n["sampling_events"][0].update(selected_state=""),
            lambda c, n: n["sampling_events"][0].update(policy="unvalidated"),
            lambda c, n: n["sampling_events"][0].update(attempt=0),
            lambda c, n: n["sampling_events"][0].update(kind="loop-preservation-input"),
            lambda c, n: n["abstraction_events"][0].update(count=2),
            lambda c, n: n["abstraction_events"].append(
                {"kind": "modular-assertion", "function": "read", "count": 1}),
            lambda c, n: n.update(declaration_call_policy=None),
            lambda c, n: n.update(result_scope="concrete-execution"),
            lambda c, n: n.update(completed=False),
            lambda c, n: n.update(execution_strategy="modular"),
        ]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                case, raw = contract_sample("inline", goal=EMPTY)
                mutation(case, raw["spec_test"])
                # Align both copies so eligibility must inspect semantics,
                # not just reject unequal JSON mirrors.
                for field in ("sampling_events", "abstraction_events",
                              "declaration_call_policy", "result_scope",
                              "execution_strategy"):
                    case[field] = deepcopy(raw["spec_test"][field])
                case, _ = self.apply(case, raw)
                self.assertEqual(case["status"], "UNKNOWN", case)
                self.assertEqual(case["auto_route"]["attempted"], 0)

        case, raw = contract_sample()
        case["sampling_events"][0]["selected_state"] = EMPTY
        case, _ = self.apply(case, raw)
        self.assertEqual(case["status"], "UNKNOWN")
        self.assertEqual(case["auto_route"]["attempted"], 0)

    def test_old_modular_sample_semantics_are_not_admitted(self):
        case, raw = contract_sample("modular", goal=EMPTY)
        for obj in (case, raw["spec_test"]):
            obj["sampling_events"] = []
            obj["abstraction_events"] = []
        case, _ = self.apply(case, raw)
        self.assertEqual(case["status"], "UNKNOWN")
        self.assertEqual(case["auto_route"]["attempted"], 0)

    def test_proved_infeasible_incoming_call_does_not_count_as_a_sample(self):
        case, raw = contract_sample("inline", goal=PRE)
        event = {"kind": "infeasible-call-input", "function": "external", "count": 1}
        case["abstraction_events"].append(deepcopy(event))
        raw["spec_test"]["abstraction_events"].append(deepcopy(event))
        case, _ = self.apply(case, raw)
        assert_unproved(self, case, "PASS")
        self.assertEqual(case["result_scope"], "contract-and-invariant-model")


class ContractSymbolicAutoBackendTests(unittest.TestCase):
    apply = AutoBackendTests.apply

    def symbolic(self, strategy="inline", mode="entry-exit", goal=PRE):
        case, raw = contract_sample(strategy, mode, goal)
        fields = {
            "execution_semantics": "inline-preserve/v1" if strategy == "inline" else "modular-symbolic/v1",
            "result_scope": "inline-with-symbolic-contracts" if strategy == "inline" else "contract-and-invariant-symbolic",
            "declaration_call_policy": "contract-symbolic/v1",
            "sampling_events": [],
            "abstraction_events": [
                {"kind": "contract-use", "function": "external", "count": 1},
                {"kind": "contract_state_symbolic", "function": "contract", "count": 1},
            ],
        }
        case.update(deepcopy(fields)); raw["spec_test"].update(deepcopy(fields))
        return case, raw

    def test_symbolic_contracts_refine_existing_finite_heap_vcs(self):
        for strategy in ("inline", "modular"):
            for mode in ("entry-exit", "all-boundaries"):
                with self.subTest(strategy=strategy, mode=mode):
                    case, raw = self.symbolic(strategy, mode)
                    case, _ = self.apply(case, raw)
                    assert_unproved(self, case, "PASS")
                    self.assertEqual(case["sampling_events"], [])

    def test_symbolic_inline_admission_rejects_bad_or_sampled_metadata(self):
        mutations = [
            {"execution_strategy": []},
            {"declaration_call_policy": "contract-sample/v1"},
            {"sampling_events": [{"status": "SAMPLED"}]},
            {"abstraction_events": []},
            {"execution_semantics": "modular-symbolic/v1"},
            {"abstraction_events": [{"kind": "contract-use", "function": "external", "count": 2},
                                    {"kind": "contract_state_symbolic", "function": "contract", "count": 1}]},
            {"abstraction_events": [{"kind": "contract-use", "function": "external", "count": 1},
                                    {"kind": "contract_state_symbolic", "function": "contract", "count": 1},
                                    {"kind": "inline-call", "function": "helper", "count": 1}]},
        ]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                case, raw = self.symbolic()
                case.update(deepcopy(mutation)); raw["spec_test"].update(deepcopy(mutation))
                case, _ = self.apply(case, raw)
                self.assertEqual(case["status"], "UNKNOWN", case)

    def test_symbolic_call_does_not_admit_opaque_heap_predicates(self):
        case, raw = self.symbolic(goal="PROP[]\nLOCAL[]\nSEP[opaque(4096)]\n")
        case, _ = self.apply(case, raw)
        self.assertEqual(case["status"], "UNKNOWN", case)
        self.assertTrue(case["auto_route"]["itp_required"], case)
