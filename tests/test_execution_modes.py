"""The inline call, assertion and invariant switches check different obligations."""

import contextlib
import io
import itertools
import json
import tempfile
import unittest
from pathlib import Path

from spectest.cli import _run_parser, _run_source
from spectest.core import (
    JobError,
    _job_bind_cases,
    _parse_qcp_config,
    _qcp_command,
    run_job,
)
from spectest.native_obligations import _checked_events

ROOT = Path(__file__).resolve().parents[1]


class ExecutionModeTests(unittest.TestCase):
    def test_independent_boundary_flags(self):
        for calls, assertions, invariants in itertools.product((False, True), repeat=3):
            cfg = _parse_qcp_config(
                {
                    "qcp": {
                        "call_vc": calls,
                        "assertion_vc": assertions,
                        "invariant_vc": invariants,
                    }
                },
                ROOT,
                ROOT,
            )
            cmd = _qcp_command(cfg, ROOT / "input.c", "sample", None, ROOT / "vc")
            self.assertEqual("--invariant-vc" in cmd, invariants)
            flags = [
                arg
                for arg in cmd
                if arg in ("--call-vc", "--assertion-vc", "--invariant-vc")
            ]
            if not invariants:
                flags.append("--no-invariant-vc")
            args = _run_parser().parse_args(["input.c", "--function", "sample", *flags])
            self.assertEqual(
                (args.call_vc, args.assertion_vc, args.invariant_vc),
                (calls, assertions, invariants),
            )
        for strategy in ("inline", "modular"):
            cfg = _parse_qcp_config({"qcp": {"execution": strategy}}, ROOT, ROOT)
            self.assertTrue(cfg.invariant_vc)
            self.assertEqual(
                (cfg.call_vc, cfg.assertion_vc), (strategy == "modular",) * 2
            )

    def test_removed_or_invalid_settings_rejected(self):
        for key in ("vc_scope", "execution_mode", "annotation_policy", "auto_bind"):
            with self.assertRaisesRegex(JobError, "removed"):
                _parse_qcp_config({"qcp": {key: "entry-exit"}}, ROOT, ROOT)
        for key in ("call_vc", "assertion_vc", "invariant_vc"):
            for bad in (0, None, "false", []):
                with self.assertRaises(JobError):
                    _parse_qcp_config({"qcp": {key: bad}}, ROOT, ROOT)
            with self.assertRaises(JobError):
                _parse_qcp_config(
                    {"qcp": {"execution": "modular", key: False}}, ROOT, ROOT
                )
        for job in (
            {"auto_bind": True},
            {"binds": []},
            {"binds": [{"arg": {}}]},
            {"bind": {}},
        ):
            with self.assertRaises(JobError):
                _job_bind_cases(job)

    def test_binds_file_is_just_the_array(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "binds.json"
            path.write_text(json.dumps({"binds": [{}]}))
            with contextlib.redirect_stderr(io.StringIO()) as errors:
                code = _run_source(
                    [
                        "input.c",
                        "--function",
                        "f",
                        "--binds",
                        str(path),
                        "--output-dir",
                        directory,
                    ]
                )
            self.assertEqual(code, 2)
            self.assertIn("JSON array", json.loads(errors.getvalue())["error"])

    def test_checking_call_and_assertion_are_independent(self):
        template = """
int callee(int x) /*@ Require emp Ensure __return == RET && emp */ { return x; }
int sample(int x) /*@ Require x == 2 && emp Ensure __return == 2 && emp */
{ int y = callee(x); /*@ Assert y == VAL && emp */ return y; }
"""
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root = Path(directory)
            for calls, assertions, bad_call in itertools.product(
                (False, True), repeat=3
            ):
                with self.subTest(
                    calls=calls, assertions=assertions, bad_call=bad_call
                ):
                    (root / "input.c").write_text(
                        template.replace("RET", "3" if bad_call else "2").replace(
                            "VAL", "2" if bad_call else "3"
                        )
                    )
                    job = root / "job.json"
                    job.write_text(
                        json.dumps(
                            {
                                "source": "input.c",
                                "function": "sample",
                                "qcp": {"call_vc": calls, "assertion_vc": assertions},
                            }
                        )
                    )
                    (case,) = run_job(job, root / f"{calls}-{assertions}-{bad_call}")[
                        "results"
                    ]
                    events = {e["kind"] for e in case["abstraction_events"]}
                    self.assertEqual("contract-check" in events, calls)
                    self.assertEqual("annotation-check" in events, assertions)
                    self.assertEqual(case["instance"]["return_value"], 2)
                    self.assertEqual(
                        case["status"],
                        "FAIL" if (calls if bad_call else assertions) else "PASS",
                        case["reason"],
                    )

    def test_invariant_event_requires_a_checked_reachable_function(self):
        events = [
            {"kind": "inline-call", "function": "step", "count": 1},
            {"kind": "loop-invariant", "function": "step", "count": 3},
        ]
        case = {
            "call_vc": False,
            "assertion_vc": False,
            "invariant_vc": True,
            "mode": "entry-exit",
            "execution_strategy": "inline",
            "execution_semantics": "inline-preserve/v1",
            "annotation_policy": "ignore",
            "result_scope": "concrete-execution",
            "completed": True,
            "scope": "execution",
            "abstraction_events": events,
        }
        self.assertTrue(_checked_events(case, case, "caller"))
        self.assertFalse(
            _checked_events(dict(case, invariant_vc=False), case, "caller")
        )
        disabled = dict(case, invariant_vc=False)
        self.assertFalse(_checked_events(disabled, disabled, "caller"))
        events[1]["kind"] = "annotation-check"
        self.assertFalse(_checked_events(case, case, "caller"))
        events[1].update(kind="loop-invariant", function="unreached")
        self.assertFalse(_checked_events(case, case, "caller"))

    def test_inline_invariant_counts_only_reached_control_points(self):
        cases = (
            ("if (i!=0) { INV while(i<2) {i++;} }", 0, 0),
            ("INV while(i<0) {i++;}", 1, 0),
            ("INV while(i<3) {i++; if(i==2) break;}", 2, 2),
            ("INV for(;i<3;i++) {if(i==1) continue;}", 4, 3),
            ("do {i++;} INV while(i<3);", 3, 3),
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            job = root / "job.json"
            job.write_text(
                json.dumps(
                    {
                        "source": "input.c",
                        "function": "sample",
                        "qcp": {"execution": "inline"},
                        "binds": [{"args": {}, "memory": []}],
                    }
                )
            )
            for idx, (body, visits, value) in enumerate(cases):
                with self.subTest(body=body):
                    loop = body.replace("INV", "/*@ Inv 0<=i && i<=3 && emp */")
                    (root / "input.c").write_text(
                        "int sample(void) /*@ Require emp Ensure emp */ "
                        "{ int i=0; " + loop + " return i; }"
                    )
                    (case,) = run_job(job, root / str(idx), backend="native")["results"]
                    self.assertEqual(case["status"], "PASS", case["reason"])
                    self.assertEqual(case["instance"]["return_value"], value)
                    self.assertEqual(
                        case["abstraction_events"],
                        []
                        if not visits
                        else [
                            {
                                "kind": "loop-invariant",
                                "function": "sample",
                                "count": visits,
                            }
                        ],
                    )

    def test_invariant_case_applies_only_on_its_branch(self):
        # The uncovered branch may exit the loop. On a true guard it
        # remains unverified. The guard's side effect occurs exactly once.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            job = root / "job.json"
            job.write_text(json.dumps({
                "source": "input.c", "function": "sample",
                "qcp": {"execution": "inline"},
                "binds": [{"args": {"x": n}, "memory": []} for n in (0, 1, 2)],
            }))
            (root / "input.c").write_text("""
                int sample(int x) /*@ Require 0 <= x && x <= 2 && emp
                                        Ensure emp */ {
                    /*@ Branch name small: x == 0; other: x > 0 */
                    /*@ Inv small: x == 0 */
                    while (x++ < 2) { break; }
                    return x;
                }
            """)
            cases = run_job(job, root / "out", backend="native")["results"]
            active, missing, skipped = cases
            self.assertEqual(active["status"], "PASS")
            self.assertEqual(active["abstraction_events"][0]["count"], 1)
            self.assertEqual(missing["status"], "UNKNOWN")
            self.assertEqual(missing["reason"], "inline_invariant_coverage_unknown")
            self.assertEqual(skipped["status"], "PASS")
            self.assertFalse(skipped["abstraction_events"])
            self.assertEqual([c["instance"]["return_value"] for c in cases], [1, 2, 3])

    def test_inline_callee_snapshot_keeps_entry_values_and_contract_scope(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            job = root / "job.json"
            job.write_text(
                json.dumps(
                    {
                        "source": "input.c",
                        "function": "caller",
                        "qcp": {"call_vc": True, "assertion_vc": True},
                    }
                )
            )

            def check(source, label):
                (root / "input.c").write_text(source)
                (case,) = run_job(job, root / label, backend="native")["results"]
                self.assertFalse(case.get("executor_error"))
                self.assertEqual(case["instance"]["return_value"], 8)
                return case

            plain = """
            int step(int n) /*@ Require n == 7 && emp Ensure __return == 8 && emp */
            { n++; /*@ Assert n == n@pre + 1 && emp */ return n; }
            int caller(int a) /*@ Require a == 7 && emp Ensure __return == 8 && emp */
            { return step(a); }
            """
            self.assertEqual(check(plain, "correct")["status"], "PASS")
            wrong = plain.replace("n@pre + 1", "n@pre + 2")
            self.assertEqual(check(wrong, "wrong")["status"], "FAIL")
            global_input = """
            int g;
            int step(void) /*@ Require 0 < g && g < 30 && emp
                Ensure __return == g@pre + 1 && g == __return && emp */
            { g++; /*@ Assert g == g@pre + 1 && emp */ return g; }
            int caller(void) /*@ Require g == 7 && emp
                Ensure __return == 8 && g == 8 && emp */
            { return step(); }
            """
            self.assertEqual(check(global_input, "global")["status"], "PASS")
            wrong = global_input.replace(
                "Assert g == g@pre + 1", "Assert g == g@pre + 2"
            )
            self.assertEqual(check(wrong, "wrong_global")["status"], "FAIL")
            alternate = """
            int step(int n) /*@ general With z Require n == z && n == 7 && emp
                Ensure __return == z + 1 && emp */;
            int step(int n) /*@ fixed <= general Require n == 7 && emp
                Ensure __return == 8 && emp */;
            int step(int n) /*@ general */
            { n++; /*@ Assert n == n@pre + 1 && n == z + 1 && emp */ return n; }
            int caller(int a) /*@ Require a == 7 && emp Ensure __return == 8 && emp */
            { return step(a) /*@ where (fixed) */; }
            """
            unresolved = check(alternate, "unbound")
            self.assertEqual(unresolved["status"], "UNKNOWN")
            self.assertEqual(unresolved["reason"], "inline_unbound_annotation")
            self.assertEqual(unresolved["phases"]["annotations"], "UNKNOWN")

    def test_template_partial_binds_and_exact_replay(self):
        from spectest.core import analyze_source

        source = """int add_one(int x)
        /*@ With (v: Z) Require x == v && v < 2147483647 && emp
            Ensure __return == v + 1 && emp */
        { return x + 1; }"""
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root = Path(directory)
            (root / "input.c").write_text(source)
            path = root / "job.json"
            job = {"source": "input.c", "function": "add_one"}
            path.write_text(json.dumps(job))
            generated = run_job(path, root / "default")["results"][0]
            self.assertEqual(set(generated["generated_inputs"]), {"x", "v"})
            (template,) = analyze_source(source, "add_one")["binds_template"]
            self.assertFalse(template["args"] or template["values"])
            job["binds"] = [
                {"id": "given_arg", "args": {"x": 7}},
                {"id": "given_with", "values": {"v": -5}},
                {"id": "inconsistent", "args": {"x": 1}, "values": {"v": 2}},
            ]
            path.write_text(json.dumps(job))
            original = run_job(path, root / "original")
            a, b, bad = original["results"]
            self.assertEqual((a["generated_inputs"], a["bindings"]), (["v"], {"v": 7}))
            self.assertEqual(
                (b["generated_inputs"], b["arguments"]), (["x"], {"x": -5})
            )
            self.assertEqual(
                [a["instance"]["return_value"], b["instance"]["return_value"]], [8, -4]
            )
            self.assertEqual(bad["status"], "INVALID")
            self.assertFalse(bad["instance"]["complete"])
            job["binds"] = json.loads(Path(original["resolved_binds"]).read_text())
            for strategy in ("inline", "modular"):
                job["qcp"] = {"execution": strategy}
                path.write_text(json.dumps(job))
                report = run_job(path, root / strategy)
                for before, after in zip(
                    original["results"], report["results"], strict=True
                ):
                    self.assertEqual(after["generated_inputs"], [])
                    for field in (
                        "status",
                        "arguments",
                        "bindings",
                        "type_bindings",
                        "id",
                    ):
                        self.assertEqual(before[field], after[field])
                    self.assertEqual(
                        before["instance"]["initial_memory"],
                        after["instance"]["initial_memory"],
                    )
                    if strategy == "inline":
                        self.assertEqual(before["instance"], after["instance"])
                    else:
                        self.assertTrue(after["instance"]["entry_only"])
                        self.assertIsNone(after["instance"]["final_memory"])

    def test_safety_failure_before_concrete_return_is_a_crash(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root = Path(directory)
            (root / "input.c").write_text(
                "int unsafe(void) /*@ Require emp Ensure emp */ {int d = 0; return 3 / d;}"
            )
            path = root / "job.json"
            path.write_text(json.dumps({"source": "input.c", "function": "unsafe"}))
            (result,) = run_job(path, root / "out")["results"]
            self.assertEqual(
                (result["status"], result["inline"]["reason"]), ("CRASH", "invalid_safety_vc")
            )
            self.assertEqual(result["modular"]["status"], "CRASH")
            self.assertTrue(result["same_entry"])
            self.assertFalse(result["instance"]["complete"])
            self.assertEqual(result["instance"]["return_count"], 0)
