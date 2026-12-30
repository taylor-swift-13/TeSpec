"""Execution strategy selects state transitions independently of VC generation."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from spectest.cli import _run_parser, _run_source
from spectest.core import JobError, _parse_qcp_config, _qcp_command, run_job
from spectest.modes import EXECUTION_SEMANTICS
from spectest.verdict import _executor_result

ROOT = Path(__file__).resolve().parents[1]
VC = {"status": "generated", "residual_goals": [], "manifest": "manifest.json"}


def native_result(strategy="inline", mode="entry-exit"):
    payload = {
        "spec_test": {
            "schema": "sac-spec-test/v1",
            "mode": mode,
            "execution_strategy": strategy,
            "execution_semantics": EXECUTION_SEMANTICS[strategy],
            "declaration_call_policy": "contract-symbolic/v1",
            "result_scope": "inline-with-symbolic-contracts",
            "sampling_events": [],
            "abstraction_events": [{"kind": "contract-use", "function": "external"}],
            "scope": "execution",
            "completed": True,
            "overall": "PASS",
            "certificate": "NOT_CHECKED",
            "vc_semantics": "path-vc/v1",
            "result_semantics": "three-valued-conjunction/v1",
            "precondition_result": "SAT",
            "test_result": "PASS",
            "annotation_policy": "ignore" if mode == "entry-exit" else "qcp",
            "phases": {
                "precondition": "SAT", "safety": "PASS", "postcondition": "PASS",
                "annotations": "NOT_RUN" if mode == "entry-exit" else "PASS",
            },
            "vc_results": [],
        },
    }

    if strategy == "modular":
        payload["spec_test"].update(
            declaration_call_policy="contract-symbolic/v1",
            result_scope="contract-and-invariant-symbolic", sampling_events=[],
            abstraction_events=[{"kind": "contract-use", "function": "external"}],
        )
    return payload


class ExecutionStrategyTests(unittest.TestCase):
    def test_modular_command_enables_both_boundary_checks(self):
        config = _parse_qcp_config({"qcp":{"execution":"modular"}}, ROOT, ROOT)
        command = _qcp_command(config, ROOT / "input.c", "sample", None, ROOT / "vc")
        self.assertIn("--call-vc",command)
        self.assertIn("--assertion-vc",command)
        self.assertIn("--invariant-vc",command)
        self.assertEqual(command[command.index("--execution-strategy") + 1], "modular")

    def test_default_inline_preserves_legacy_command_and_invalid_values_fail(self):
        default = _parse_qcp_config({}, ROOT, ROOT)
        explicit = _parse_qcp_config({"qcp": {"execution_strategy": "inline"}}, ROOT, ROOT)
        self.assertEqual(default.execution_strategy, "inline")
        self.assertEqual(
            _qcp_command(default, ROOT / "i.c", "sample", None, ROOT / "vc"),
            _qcp_command(explicit, ROOT / "i.c", "sample", None, ROOT / "vc"),
        )
        for value in (None, [], "all-boundaries", "unknown", False):
            with self.subTest(value=value), self.assertRaises(JobError):
                _parse_qcp_config({"qcp": {"execution_strategy": value}}, ROOT, ROOT)

    def test_old_and_new_job_keys_must_agree(self):
        for new, legacy, value, other in (
            ("execution", "execution_strategy", "inline", "modular"),
        ):
            job = {"qcp": {new: value, legacy: value}}
            _parse_qcp_config(job, ROOT, ROOT)
            job["qcp"][legacy] = other
            with self.assertRaisesRegex(JobError, "conflicting"):
                _parse_qcp_config(job, ROOT, ROOT)

    def test_cli_persists_all_boundary_flags(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, binds = root / "input.c", root / "binds.json"
            source.write_text("int sample(void) { return 0; }")
            binds.write_text('[{"id":"one","values":{}}]')
            for strategy in ("inline", "modular"):
                for mode in ("entry-exit", "all-boundaries"):
                    output = root / (strategy + "-" + mode)
                    def check_job(path, override, **options):
                        self.assertEqual(options["backend"], "auto")
                        job = json.loads(path.read_text())
                        self.assertEqual(job["qcp"]["execution"], strategy)
                        self.assertEqual(job["qcp"]["call_vc"], strategy == "modular" or mode == "all-boundaries")
                        self.assertEqual(job["qcp"]["assertion_vc"], job["qcp"]["call_vc"])
                        self.assertTrue(job["qcp"]["invariant_vc"])
                        self.assertEqual(override, output.resolve())
                        return {"summary": {"PASS": 1, "total": 1}}
                    with self.subTest(strategy=strategy, mode=mode),                          patch("spectest.cli.run_job", side_effect=check_job),                          patch("sys.stdout", new_callable=io.StringIO):
                        code = _run_source([
                            str(source), "--function", "sample", "--binds", str(binds),
                            "--output-dir", str(output), *(["--call-vc", "--assertion-vc"] if mode=="all-boundaries" else []),
                            "--execution", strategy,
                        ])
                        self.assertEqual(code, 0)

    def test_symbolic_contract_metadata_is_preserved_in_both_strategies(self):
        for strategy in ("inline", "modular"):
            for mode in ("entry-exit", "all-boundaries"):
                payload = native_result(strategy, mode)
                result = _executor_result(json.dumps(payload), 0, VC,
                                          expected_strategy=strategy)
                with self.subTest(strategy=strategy, mode=mode):
                    self.assertEqual(result["status"], "PASS")
                    self.assertEqual(result["execution_strategy"], strategy)
                    self.assertEqual(result["execution_semantics"], EXECUTION_SEMANTICS[strategy])
                    self.assertEqual(result["declaration_call_policy"], "contract-symbolic/v1")
                    self.assertEqual(result["result_scope"], "contract-and-invariant-symbolic" if strategy == "modular" else "inline-with-symbolic-contracts")
                    self.assertEqual(result["sampling_events"],
                                     payload["spec_test"]["sampling_events"])
                    self.assertEqual(result["abstraction_events"],
                                     payload["spec_test"]["abstraction_events"])

    def test_strategy_mismatch_cannot_be_accepted_as_success(self):
        payloads = [
            (native_result("inline"), "modular"),
            (native_result("modular"), "inline"),
        ]
        invalid = native_result("modular")
        invalid["spec_test"]["execution_semantics"] = "inline-preserve/v1"
        payloads.append((invalid, "modular"))
        for payload, expected in payloads:
            result = _executor_result(json.dumps(payload), 0, VC, expected_strategy=expected)
            self.assertEqual(result["status"], "ERROR")
            self.assertEqual(result["reason"], "executor_execution_strategy_mismatch")

    def test_symbolic_request_rejects_legacy_sampled_modular_semantics(self):
        payload = native_result("modular")
        result = _executor_result(json.dumps(payload), 0, VC,
            expected_strategy="modular")
        self.assertEqual(result["status"], "PASS")
        self.assertNotIn("modular_instantiation", result)
        for fields in (
            {"modular_instantiation": "on", "execution_semantics": "modular-hybrid/v2"},
            {"sampling_events": [{"status": "SAMPLED"}]},
            {"declaration_call_policy": "contract-sample-or-symbolic/v2"},
        ):
            bad = native_result("modular")
            bad["spec_test"].update(fields)
            self.assertEqual(_executor_result(json.dumps(bad), 0, VC,
                expected_strategy="modular")["status"], "ERROR")

    def test_removed_modular_configuration_is_rejected(self):
        for value in ("on", "off"):
            with self.subTest(value=value), self.assertRaisesRegex(JobError, "was removed"):
                _parse_qcp_config({"qcp": {"execution_strategy": "modular",
                                          "modular_instantiation": value}}, ROOT, ROOT)
        args = _run_parser().parse_args(["input.c", "--function", "sample", "--binds", "binds.json",
                                        "--execution-strategy", "modular"])
        self.assertFalse(hasattr(args, "modular_instantiation"))
        self.assertNotIn("--modular-instantiation", _run_parser().format_help())

    def test_legacy_inline_response_is_usable_but_not_for_modular(self):
        payload = native_result("inline")
        for field in ("execution_strategy", "declaration_call_policy", "sampling_events", "result_scope"):
            payload["spec_test"].pop(field)
        self.assertEqual(
            _executor_result(json.dumps(payload), 0, VC, expected_strategy="inline")["status"],
            "PASS",
        )
        self.assertEqual(
            _executor_result(json.dumps(payload), 0, VC, expected_strategy="modular")["status"],
            "ERROR",
        )

    def test_sampled_invalid_vc_keeps_failure_and_its_origin(self):
        payload = native_result("modular")
        payload["spec_test"].update({
            "overall": "FAIL", "test_result": "FAIL",
            "vc_results": [{"kind": "assertion", "status": "INVALID"}],
        })
        result = _executor_result(json.dumps(payload), 0, VC, expected_strategy="modular")
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["sampling_events"], payload["spec_test"]["sampling_events"])
        self.assertEqual(result["execution_semantics"], EXECUTION_SEMANTICS["modular"])

    def test_executor_cannot_drop_a_requested_boundary(self):
        payload = native_result()
        payload["spec_test"].update(call_vc=False, assertion_vc=False)
        for flags in ({}, {"invariant_vc": False}, {"invariant_vc": 1}):
            payload["spec_test"].update(flags)
            result = _executor_result(json.dumps(payload), 0, VC, expected_vcs=(False, False, True))
            self.assertEqual(result["reason"], "executor_vc_policy_mismatch")
        payload["spec_test"]["invariant_vc"] = True
        result = _executor_result(json.dumps(payload), 0, VC, expected_vcs=(True, False, True))
        self.assertEqual(result["reason"], "executor_vc_policy_mismatch")

CANDIDATE = os.environ.get("SAC_SYMEXEC")


@unittest.skipUnless(CANDIDATE, "set SAC_SYMEXEC to exercise strategy-aware native execution")
class NativeExecutionStrategyTests(unittest.TestCase):
    """Semantic checks use a selected candidate, never the legacy bundled binary."""

    def run_source(self, source, strategy, mode, **options):
        if strategy == "modular":
            mode = "all-boundaries"
        arguments = options.pop("arguments", {})
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "input.c"
            path.write_text(source)
            job = root / "job.json"
            job.write_text(json.dumps({
                "source": str(path), "function": "sample",
                "binds": [{"id": "one", "values": {}, "args": arguments}],
                "qcp": {
                    "binary": str(Path(CANDIDATE).resolve()),
                    "execution_strategy": strategy,
                    "call_vc": mode == "all-boundaries", "assertion_vc": mode == "all-boundaries", "instance_trace": True,
                    **options,
                },
            }))
            report = run_job(job, root / "out", backend="native")
            case = report["results"][0]
            self.assertIn("stdout", case, case)
            raw = json.loads(Path(case["stdout"]).read_text())
            self.assertEqual(case["execution_strategy"], strategy, case)
            self.assertEqual(case["mode"], mode, case)
            return case, raw

    def assert_boundary_policy(self, case, kind):
        scope = ("contract-and-invariant-symbolic" if case["execution_strategy"] == "modular"
                 else "inline-with-symbolic-contracts")
        self.assertEqual(case["result_scope"], scope, case)
        self.assertEqual(case["declaration_call_policy"], "contract-symbolic/v1", case)
        self.assertEqual(case["sampling_events"], [], case)
        kind = "contract-use" if kind == "contract-sample" else kind
        self.assertTrue(any(event.get("kind") == kind for event in case["abstraction_events"]), case)

    def test_late_entry_into_a_nested_loop_preserves_the_continuation(self):
        # The first iteration skips the branch containing the inner loop.
        # Its successor must still execute exactly once on the second visit.
        for strategy in ("inline", "modular"):
            for limit in (0, 1, 3):
                for expected in (limit + 10, limit):
                    source = f"""int sample(void)
                        /*@ Require emp Ensure __return == {expected} && emp */
                    {{
                        int i, j, result = 0;
                        for (i = 0; i < 2; i++)
                            if (i == 1) {{
                                for (j = 0; j < {limit}; j++) result++;
                                result += 10;
                            }}
                        return result;
                    }}"""
                    with self.subTest(strategy=strategy, limit=limit, expected=expected):
                        case, _ = self.run_source(source, strategy, "all-boundaries")
                        self.assertTrue(case["execution_completed"])
                        self.assertEqual(case["status"], "FAIL" if expected == limit else "PASS")
                        if strategy == "inline":
                            self.assertEqual(case["instance"]["return_value"], limit + 10)

    def test_compact_boolean_product_still_checks_each_input(self):
        names = [f"flag{i}" for i in range(7)]
        declarations = ", ".join("int " + k for k in names)
        guards = " && ".join(f"({k} == 0 || {k} == 2)" for k in names)
        source = (
            f"int sample({declarations})\n"
            f"/*@ Require {guards} && emp Ensure __return == flag0 && emp */\n"
            "{ return flag0; }"
        )
        for value, expected, entry in ((2, "PASS", "SAT"), (1, "INVALID", "UNSAT")):
            args = dict.fromkeys(names, 2)
            args[names[-1]] = value
            case, _ = self.run_source(source, "inline", "all-boundaries", arguments=args)
            self.assertEqual((case["status"], case["precondition_result"]), (expected, entry))

    def test_distinct_owned_cells_and_aliased_call_are_distinguished(self):
        source = """
void verify_pair(int *p, int *q)
/*@ Require data_at(p,int,3) * data_at(q,int,3)
    Ensure data_at(p,int,3) * data_at(q,int,3) */;
int sample(void)
/*@ Require emp Ensure __return == 0 && emp */
{
    int x = 3;
    int y = 3;
    verify_pair(&x, ARG);
    return 0;
}"""
        for strategy in ("inline", "modular"):
            for arg, expected in (("&y", "PASS"), ("&x", "FAIL")):
                with self.subTest(strategy=strategy, arg=arg):
                    case, _ = self.run_source(
                        source.replace("ARG", arg), strategy, "all-boundaries"
                    )
                    self.assertEqual(case["status"], expected)
                    if strategy == "inline" and arg == "&y":
                        [effect] = case["instance"]["external_calls"]
                        self.assertEqual((effect["consumed"], effect["returned"]), (2, 2))
                    if arg == "&x":
                        self.assertFalse(case["instance"]["complete"])
                    invalid = [v["kind"] for v in case["vc_results"] if v["status"] == "INVALID"]
                    self.assertEqual(invalid, ["callee-require"] if arg == "&x" else [])

    def test_symbolic_modular_keeps_range_and_all_original_obligations(self):
        source = (
            "int external(void) /*@ Require emp Ensure "
            "0 <= __return && __return <= 1 && emp */;\n"
            "int sample(void) /*@ Require emp Ensure __return == 0 && emp */ "
            "{ return external(); }"
        )
        for mode in ("entry-exit", "all-boundaries"):
            with self.subTest(mode=mode):
                case, raw = self.run_source(source, "modular", mode)
                self.assertTrue(case["execution_completed"], case)
                self.assertEqual(case["execution_semantics"], "modular-symbolic/v1")
                self.assertEqual(case["declaration_call_policy"], "contract-symbolic/v1")
                self.assertEqual(case["sampling_events"], [])
                # A range permitting 1 cannot silently become the passing sample 0.
                self.assertNotEqual(case["status"], "PASS", case)
                self.assertTrue(case["vc_results"], case)
                self.assertTrue(any(e["kind"] == "contract_state_symbolic"
                                    for e in case["abstraction_events"]), raw)

    def test_opaque_symbolic_contract_preserves_execution_and_vcs(self):
        prefix = (
            "/*@ Extern Coq (opaque : Z -> Assertion) */\n"
            "void external(void) /*@ Require emp Ensure opaque(7) */;\n"
        )
        for mode in ("entry-exit", "all-boundaries"):
            with self.subTest(mode=mode):
                source = prefix + (
                    "int sample(void) /*@ Require emp Ensure __return == 0 && opaque(7) */ "
                    "{ external(); return 0; }"
                )
                case, raw = self.run_source(source, "modular", mode)
                self.assertEqual(case["status"], "PASS", case)
                self.assertTrue(case["execution_completed"], case)
                self.assertTrue(case["vc_results"], case)
                self.assertEqual(case["sampling_events"], [])
        # The same unsupported predicate in an unproved assertion remains an
        # original obligation; falling back must not manufacture a PASS.
        source = "/*@ Extern Coq (opaque : Z -> Assertion) */\n" + (
            "int sample(void) /*@ Require emp Ensure __return == 0 && opaque(7) */ "
            "{ /*@ Assert opaque(7) */ return 0; }"
        )
        case, _ = self.run_source(source, "modular", "all-boundaries")
        self.assertNotEqual(case["status"], "PASS", case)
        self.assertTrue(any(v["kind"] == "entailment" and v["status"] != "VALID"
                            for v in case["vc_results"]), case)

    def test_inconsistent_modular_contract_is_not_a_successful_fallback(self):
        source = (
            "int external(void) /*@ Require emp Ensure __return < 0 && __return >= 0 && emp */;\n"
            "int sample(void) /*@ Require emp Ensure __return == 0 && emp */ { external(); return 0; }"
        )
        with self.subTest(strategy="modular"):
            case, raw = self.run_source(source, "modular", "all-boundaries")
            self.assertEqual(case["status"], "UNKNOWN", case)
            self.assertNotEqual(case["reason"], "qcp_full_auto_passed", raw)
            self.assertEqual(case["resource_transfers"][0]["surviving"], 0)

    def test_defined_weak_contract_uses_body_only_in_inline(self):
        source = (
            "int helper(void) /*@ Require emp Ensure "
            "0 <= __return && __return <= 1 && emp */ { return 1; }\n"
            "int sample(void) /*@ Require emp Ensure "
            "0 <= __return && __return <= 1 && emp */ { return helper(); }"
        )
        for mode in ("entry-exit", "all-boundaries"):
            for strategy in ("inline", "modular"):
                with self.subTest(mode=mode, strategy=strategy):
                    case, _ = self.run_source(source, strategy, mode)
                    self.assertEqual(case["status"], "PASS", case)
                    if strategy == "modular":
                        self.assert_boundary_policy(case, "contract-sample")
                    else:
                        self.assertEqual(case["result_scope"], "concrete-execution", case)
                        self.assertFalse(any(event.get("kind") == "contract-sample"
                                             for event in case["abstraction_events"]), case)

    def test_bodyless_range_is_realized_only_for_the_inline_path(self):
        source = (
            "int external(int x) /*@ Require x == 5 && emp Ensure "
            "x <= __return && __return <= x + 2 && emp */;\n"
            "int sample(void) /*@ Require emp Ensure "
            "5 <= __return && __return <= 7 && emp */ "
            "{ int r = external(5); return r; }"
        )
        for mode in ("entry-exit", "all-boundaries"):
            for strategy in ("inline", "modular"):
                with self.subTest(mode=mode, strategy=strategy):
                    case, _ = self.run_source(source, strategy, mode)
                    self.assertEqual(case["status"], "PASS", case["reason"])
                    if strategy == "modular":
                        self.assertFalse(case["instance"]["complete"])
                        self.assert_boundary_policy(case, "contract-use")
                    else:
                        self.assertTrue(case["instance"]["complete"])
                        self.assertIn(case["instance"]["return_value"], (5, 6, 7))
                        self.assertEqual(case["declaration_call_policy"], "checked-effects/v2")
                        [event] = case["instance"]["external_calls"]
                        self.assertEqual(event["validation"], "local")

        # A path with an accepted value does not prove a property of all choices.
        tight = source.replace(
            "5 <= __return && __return <= 7",
            f"__return == {event['result']}",
        )
        path, _ = self.run_source(tight, "inline", "all-boundaries")
        universal, _ = self.run_source(tight, "modular", "all-boundaries")
        self.assertEqual(path["status"], "PASS")
        self.assertNotEqual(universal["status"], "PASS")

    def test_assertion_vc_policy_stays_independent_of_state_strategy(self):
        source = (
            "int sample(void) /*@ Require emp Ensure __return == 0 && emp */ "
            "{ int x = 5; /*@ Assert x == 9 && emp */ return 0; }"
        )
        for strategy in ("inline", "modular"):
            for mode in ("entry-exit", "all-boundaries"):
                with self.subTest(mode=mode, strategy=strategy):
                    case, _ = self.run_source(source, strategy, mode)
                    enabled = strategy == "modular" or mode == "all-boundaries"
                    self.assertEqual(case["status"], "FAIL" if enabled else "PASS", case)
                    if enabled:
                        self.assertTrue(any(vc["status"] == "INVALID"
                                            for vc in case["vc_results"]), case)

    def test_finite_head_images_and_cutoffs(self):
        for loop in (
            "while (i < 3) { i++; }",
            "for (; i < 3; i++) { if (i == 1) continue; }",
            "do { i++; } while (i < 3);",
            "while (i < 8) { i++; if (i == 3) break; }",
        ):
            src = (
                "int sample(void) /*@ Require emp Ensure __return == 3 && emp */ "
                "{ int i=0; " + loop + " return i; }"
            )
            for bound, expected in ((3, "PASS"), (2, "UNKNOWN")):
                with self.subTest(loop=loop, bound=bound):
                    case, _ = self.run_source(src, "modular", "all-boundaries",
                                              loop_unroll_limit=bound)
                    self.assertEqual(case["status"], expected, case["reason"])
                    self.assertEqual(case["execution_completed"], bound == 3)
                    self.assert_boundary_policy(case, "modular-loop-frontier")
                    if bound == 2:
                        self.assertEqual(case["reason"], "loop_unroll_limit")

    def test_finite_images_retain_call_and_assertion_obligations(self):
        src = (
            "int choose(void) /*@ Require emp Ensure (__return == 0 || __return == 1) && emp */; "
            "int sample(void) /*@ Require emp Ensure __return == 2 && emp */ "
            "{ int i=0; while (i<2) { int x=choose(); if (x==0) break; i++; } return i; }"
        )
        case, _ = self.run_source(src, "modular", "all-boundaries", loop_unroll_limit=1)
        self.assertEqual(case["status"], "UNKNOWN", case["reason"])
        self.assertFalse(case["execution_completed"])
        self.assert_boundary_policy(case, "contract-use")
        self.assert_boundary_policy(case, "modular-loop-frontier")
        bad = (
            "int sample(void) /*@ Require emp Ensure __return == 1 && emp */ "
            "{ int i=0; while(i<1) { /*@ Assert i == 1 && emp */ i++; } return i; }"
        )
        case, _ = self.run_source(bad, "modular", "all-boundaries", loop_unroll_limit=2)
        self.assertEqual(case["status"], "FAIL", case["reason"])
        self.assertTrue(any(v["status"] == "INVALID" for v in case["vc_results"]))

    def test_modular_loop_summary_does_not_consume_inline_iteration_budget(self):
        source = (
            "int sample(void) /*@ Require emp Ensure __return == 3 && emp */ "
            "{ int n = 3; int i = 0; /*@ Inv 0 <= i && i <= n && n == 3 && emp */ "
            "while (i < n) { i++; } return i; }"
        )
        for mode in ("entry-exit", "all-boundaries"):
            with self.subTest(mode=mode):
                inline, _ = self.run_source(source, "inline", mode, loop_unroll_limit=1)
                self.assertEqual(inline["status"], "UNKNOWN", inline)
                self.assertFalse(inline["execution_completed"], inline)
                modular, _ = self.run_source(source, "modular", mode, loop_unroll_limit=1)
                self.assertEqual(modular["status"], "PASS", modular)
                self.assertTrue(modular["execution_completed"], modular)
                self.assert_boundary_policy(modular, "modular-loop-invariant")
                self.assertEqual(modular["sampling_events"], [])

    def test_modular_assertion_poststate_controls_continuation_only(self):
        source = (
            "int sample(void) /*@ Require emp Ensure __return == 9 && emp */ "
            "{ int x = 5; /*@ Assert x == 9 && emp */ return x; }"
        )
        inline, _ = self.run_source(source, "inline", "entry-exit")
        modular, _ = self.run_source(source, "modular", "entry-exit")
        self.assertEqual(inline["status"], "FAIL", inline)
        self.assertEqual(modular["status"], "FAIL", modular)
        self.assertTrue(any(vc["status"] == "INVALID" and vc["kind"] == "entailment"
                            for vc in modular["vc_results"]))
        self.assertEqual(modular["sampling_events"], [])
        self.assertTrue(any(event.get("kind") == "modular-assertion"
                            for event in modular["abstraction_events"]), modular)

    def test_modular_loop_keeps_entry_binding_and_unmodified_frame(self):
        source = (
            "int sample(int n) /*@ Require n == 3 && emp "
            "Ensure __return == 45 && emp */ "
            "{ int y = 42; int i = 0; /*@ Inv 0 <= i && i <= n && emp */ "
            "while (i < n) { i++; } return y + i; }"
        )
        for mode in ("entry-exit", "all-boundaries"):
            with self.subTest(mode=mode):
                case, _ = self.run_source(source, "modular", mode, loop_unroll_limit=1,
                                          arguments={"n": 3})
                self.assertEqual(case["status"], "PASS", case)
                self.assert_boundary_policy(case, "modular-loop-invariant")

    def test_pure_modular_assertion_preserves_unmentioned_heap(self):
        source = (
            "int sample(int *p) /*@ Require data_at(p,int,7) "
            "Ensure __return == 7 && data_at(p@pre,int,7) */ "
            "{ int x = 0; /*@ Assert x >= 0 */ return *p; }"
        )
        for mode in ("entry-exit", "all-boundaries"):
            with self.subTest(mode=mode):
                case, _ = self.run_source(source, "modular", mode)
                self.assertEqual(case["status"], "PASS", case)
                self.assert_boundary_policy(case, "modular-assertion")

    def test_modular_loop_initialization_failure_is_retained(self):
        source = (
            "int sample(void) /*@ Require emp Ensure __return == 3 && emp */ "
            "{ int i = 0; /*@ Inv 1 <= i && i <= 3 && emp */ "
            "while (i < 3) { i++; } return i; }"
        )
        case, _ = self.run_source(source, "modular", "all-boundaries")
        self.assertEqual(case["status"], "FAIL", case)
        self.assertTrue(any(vc["status"] == "INVALID" for vc in case["vc_results"]), case)

    def test_modular_loop_preservation_failure_is_retained(self):
        source = (
            "int sample(void) /*@ Require emp Ensure __return == 3 && emp */ "
            "{ int i = 0; /*@ Inv 0 <= i && i <= 3 && emp */ "
            "while (i < 3) { i = 4; } return i; }"
        )
        case, _ = self.run_source(source, "modular", "all-boundaries")
        self.assertEqual(case["status"], "FAIL", case)
        self.assertTrue(any(vc["status"] == "INVALID" for vc in case["vc_results"]), case)

    def test_loop_modified_parameter_is_not_frozen_to_entry_value(self):
        for body in ("n--;", "*p = 0;"):
            source = (
                "int sample(int n) /*@ Require n == 3 && emp "
                "Ensure __return == 0 && emp */ "
                "{ int *p = &n; /*@ Inv 0 <= n && n <= 3 && emp */ "
                "while (n > 0) { " + body + " } return n; }"
            )
            for mode in ("entry-exit", "all-boundaries"):
                with self.subTest(body=body, mode=mode):
                    case, _ = self.run_source(source, "modular", mode,
                                              arguments={"n": 3}, loop_unroll_limit=1)
                    self.assertEqual(case["status"], "PASS", case)
                    self.assert_boundary_policy(case, "modular-loop-invariant")
