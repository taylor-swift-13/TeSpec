"""The replay uses C calls, counts stage outcomes, and excludes proof hints."""

import importlib.util
import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.benchmark import effects_comparison as study
from tools.benchmark import effects_main as entry
from tools.benchmark import effects_safety as safety


class EntryTests(unittest.TestCase):
    def test_keep_c_arguments_without_oracle(self):
        source = "int old(int x) {return x;}"
        target = "int new(int y) /*@ Require emp Ensure emp */ {return y;}"
        body = "int x = 5; int r = old(-x); int oracle = r == 777;"
        main = entry.driver(source, "new", "old", body, target, {})
        self.assertIn("int x = 5;", main)
        self.assertIn("new(-x);", main)
        self.assertIn("int new ( int y );", main)
        self.assertNotIn("777", main)
        self.assertNotIn("oracle", main)
        with self.assertRaises(ValueError):
            entry.driver(source, "new", "old", "if (0) old(1);", target, {})

    def test_native_selection_is_independent_of_result(self):
        call = {"stage": "execute", "instrumented": True, "direct_call": True}
        for status in ("PASS", "FAIL", "RUNTIME_FAILURE"):
            self.assertTrue(entry.native_call(dict(call, status=status)))
        self.assertFalse(entry.native_call(dict(call, stage="compile")))
        self.assertFalse(entry.native_call(dict(call, instrumented=False)))

    def test_recursive_layout_and_fresh_blocks(self):
        source = "struct T {int x; struct T *n;}; void f(struct T *p){}"
        target = (
            "struct U {int y; struct U *m;}; "
            "void g(struct U *q) /*@ Require emp Ensure emp */ {}"
        )
        body = "struct T *p=cn_malloc(sizeof(struct T));p->x=3;p->n=p;f(p);"
        defs = entry.records(target)
        main = entry.driver(source, "g", "f", body, target, defs)
        self.assertIn("p->n = p;", main)
        self.assertIn("g((struct U *)(p));", main)
        self.assertEqual(main.count("TESPEC_CELL"), 2)
        self.assertIn('"void*"', main)
        for denied in [
            body.replace("cn_malloc", "unmodeled"),
            body.replace("p->x=3;", ""),
            body.replace("sizeof(struct T)", "sizeof(int)"),
        ]:
            with self.assertRaises(ValueError):
                entry.driver(source, "g", "f", denied, target, defs)
        wrong = entry.records(target.replace("int y", "unsigned int y"))
        with self.assertRaises(ValueError):
            entry.driver(source, "g", "f", body, target, wrong)

    @unittest.skipUnless(
        (shutil.which("zig") or importlib.util.find_spec("ziglang"))
        and importlib.util.find_spec("wasmtime"),
        "requires zig cc and wasmtime",
    )
    def test_capture_allocated_cycle_and_aliased_arguments(self):
        from spectest.c_driver import capture

        source = "struct A {int x; struct A *y;}; void f(struct A *p,struct A *q){}"
        target = (
            "struct B {int z; struct B *t;}; "
            "void g(struct B *x, struct B *y) /*@ Require emp Ensure emp */ {}"
        )
        body = "struct A *p=cn_malloc(sizeof(struct A));p->x=2*7;p->y=p;f(p,p);"
        with TemporaryDirectory() as tmp:
            qc = Path(tmp) / "target.c"
            qc.write_text(target)
            main = Path(tmp) / "main.c"
            main.write_text(
                entry.driver(source, "g", "f", body, target, entry.records(target))
            )
            snapshot = capture(qc, "g", main)
        self.assertEqual(snapshot["args"], {"x": 4096, "y": 4096})
        self.assertEqual([cell["value"] for cell in snapshot["memory"]], [14, 4096])

    def test_declaration_contract_required_for_allocation(self):
        expr = (
            entry.parser()
            .parse("void f(){ p = make(); }")
            .ext[0]
            .body.block_items[0]
            .rvalue
        )
        contract = """/*@ spec make(); requires true;
            ensures take b = Block<struct T>(return); !ptr_eq(return,NULL); @*/"""
        self.assertTrue(entry.allocator(expr, "struct T", contract))
        self.assertFalse(entry.allocator(expr, "int", contract))
        self.assertFalse(
            entry.allocator(expr, "struct T", contract.replace("true", "false"))
        )


class CountingTests(unittest.TestCase):
    def test_refusals_do_not_count_as_unknown_or_counterexamples(self):
        build = {"stage": "compile", "status": "UNKNOWN", "reason": "compile_failed"}
        self.assertEqual(study.cn_outcome(build), "compile_failed")
        self.assertEqual(
            study.cn_outcome(
                {"stage": "execute", "status": "RUNTIME_FAILURE", "reason": "signal"}
            ),
            "signal",
        )
        with self.assertRaises(ValueError):
            study.cn_outcome({**build, "status": "FAIL"})

        def point(task, cn, same):
            return {
                "task": task,
                "cn": cn,
                "same_code": same,
                "latest_inline": "PASS",
                "latest_modular": "UNKNOWN",
                "latest_paired": "UNKNOWN",
                "latest_complete": True,
            }

        xs = [
            point("a", "PASS", True),
            point("a", "compile_failed", True),
            point("b", "signal", True),
            point("c", "PASS", False),
            point("d", "no_cn", ""),
        ]
        table = study.summary(xs, ["latest"])
        for label, n in [
            ("all", 5),
            ("aligned", 4),
            ("same_code", 3),
            ("same_code_cn_started", 2),
            ("same_code_cn_decided", 1),
        ]:
            self.assertEqual(table[label]["inputs"], n)
        self.assertEqual(table["same_code"]["targets"], 2)
        self.assertEqual(table["same_code"]["cn_fully_decided_targets"], 0)
        self.assertEqual(
            table["same_code"]["latest"]["inline"]["fully_decided_targets"], 2
        )
        self.assertEqual(
            table["same_code"]["latest"]["paired"]["outcomes"], {"UNKNOWN": 3}
        )

    def test_supplementary_selection_never_retries_a_verdict(self):
        key = ("x", "a")
        table = {
            (*key, "cn"): {"reason": "compile_failed"},
            (*key, "repaired"): {"reason": "completed"},
        }
        self.assertEqual(study.diagnostic(table, key)["reason"], "completed")
        table[(*key, "ghost_native")] = {"reason": "check_pre"}
        self.assertEqual(study.diagnostic(table, key)["reason"], "check_pre")
        table[(*key, "ghost_native")] = {"reason": "signal"}
        self.assertEqual(study.diagnostic(table, key)["reason"], "signal")

    def test_legacy_native_subset_is_explicit(self):
        xs = [
            {
                "group": "demo",
                "scope": "source_reviewed",
                "cn_function": "f",
                "same_code": True,
                "origin": "original_cn",
                "cn": state,
                "adapted": "PASS",
            }
            for state in ("PASS", "compile_failed")
        ]
        xs[0]["entry_sha256"] = "fixed"
        for version, outcome in (
            ("control", "UNKNOWN"),
            ("ablation", "UNKNOWN"),
            ("latest", "PASS"),
        ):
            xs[0][version + "_complete"] = outcome == "PASS"
            for mode in study.MODES:
                xs[0][version + "_" + mode] = outcome
        result = study.summary(xs, ["control", "ablation", "latest"], legacy=True)
        self.assertEqual(result["aligned"]["inputs"], 2)
        self.assertEqual(result["aligned"]["qcp_rows"], 1)
        self.assertEqual(
            result["aligned"]["ablation_to_latest"]["inline"], {"UNKNOWN->PASS": 1}
        )
        self.assertEqual(
            result["aligned"]["latest"]["inline"]["joint"], {"PASS/PASS": 1}
        )

    def test_check_every_native_completion_with_a_fault(self):
        pair = {"cn": "PASS", "latest_paired": "CRASH"}
        self.assertTrue(safety.selected(pair))
        self.assertFalse(safety.selected({**pair, "cn": "signal"}))
        self.assertFalse(safety.selected({**pair, "latest_paired": "ERROR"}))
        message = "case.c:7:4: warning: invalid value"
        self.assertEqual(
            safety.diagnostics(
                message + "\n    7 | *p;\ncase.c:2:2: note: here", "warning"
            ),
            message,
        )
        self.assertEqual(safety.diagnostics(message, "runtime error"), "")

    def test_reject_different_captures(self):
        a = {"main_sha256": "main", "entry_sha256": "entry"}
        with self.assertRaises(ValueError):
            study.with_results(
                {}, {"control": a, "latest": {**a, "entry_sha256": "changed"}}
            )

    def test_auto_excludes_replayed_proof_and_rejects_manual_bindings(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = root / "task"
            folder = run / "inputs/x"
            folder.mkdir(parents=True)

            def save(path, data):
                path.write_text(json.dumps(data))
                return study.sha(path)

            src = run / "source.c"
            src.write_text("void f(void){}")
            main = folder / "main.c"
            main.write_text("int main(void){ f(); return 0; }")
            initial = {"args": {}, "memory": []}
            entry_hash = save(folder / "entry.json", initial)
            point = {
                "id": "x",
                "source_sha256": study.sha(src),
                "capture": "ok",
                "entry_sha256": entry_hash,
                "main_sha256": study.sha(main),
            }
            job = {
                "source": str(src),
                "qcp": {"execution": "both"},
                "binds": [dict(initial, id="x")],
            }

            def install():
                h = save(run / "job.json", job)
                save(
                    run / "drivers.json",
                    {"inputs": [point], "paired": {"job_sha256": h}},
                )
                arm = {"status": "PASS", "auto_status": "UNKNOWN", "reason": "open"}
                result = {
                    "id": "x",
                    "replay": "CAPTURE",
                    "same_entry": True,
                    "instance": {"complete": True},
                    "inline": arm,
                    "modular": arm,
                    "status": "PASS",
                }
                save(
                    run / "auto.json",
                    {
                        "provenance": {"binary_sha256": "bin"},
                        "results": [
                            {
                                "id": "x",
                                "status": "UNKNOWN",
                                "reason": "open",
                                "instance": {
                                    "complete": False,
                                    "pending_effect_vcs": True,
                                    "external_calls": [
                                        {"function": "old"},
                                        {
                                            "function": "new",
                                            "validation": "local",
                                            "consumed": 1,
                                            "returned": 0,
                                            "created": 0,
                                        },
                                    ],
                                },
                            }
                        ],
                    },
                )
                save(
                    run / "report.json",
                    {
                        "provenance": {
                            "binary_sha256": "bin",
                            "source_sha256": study.sha(src),
                            "job_sha256": h,
                        },
                        "results": [result],
                        "branches": {
                            m: {
                                "itp": {"model_calls": 0},
                                "report": str(run / "auto.json"),
                            }
                            for m in ("inline", "modular")
                        },
                        "summary": {"duration_seconds": 1},
                    },
                )

            install()
            report, _ = study.qcp_data(root, "bin")
            self.assertEqual(report[0]["paired"], "UNKNOWN")
            self.assertFalse(report[0]["complete"])
            self.assertTrue(report[0]["pending_effect_vcs"])
            self.assertEqual(report[0]["effects"], 2)
            job["qcp"]["memory_scope"] = "caller"
            install()
            _, cost = study.qcp_data(root, "bin")
            self.assertEqual(cost["memory_scope"], "caller")
            self.assertEqual(
                cost["external_effects"]["by_validation"],
                {"not_recorded": 1, "local": 1},
            )
            self.assertEqual(cost["external_effects"]["consumed"], 1)
            job["binds"][0]["values"] = {"ghost": 1}
            install()
            with self.assertRaises(ValueError):
                study.qcp_data(root, "bin")


if __name__ == "__main__":
    unittest.main()
