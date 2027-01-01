"""The observed heap proposes witnesses; QCP checks them on both paths."""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from spectest.cli import _run_source
from spectest.concrete_memory import Memory, plan
from spectest.errors import JobError


def cell(address, kind, value):
    return {"address": address, "type": kind, "value": value}


def infer(decl, predicate, cells, types, scalars=None):
    return plan(
        predicate,
        {"p": SimpleNamespace(pointer_like=True, declaration=decl)},
        {"p": 128},
        types,
        None,
        None,
        scalars or {},
        {name: 3 for name in types},
        lambda *_: 42,
        set(types) | set(scalars or {}),
        32,
        memory=Memory.from_binding(32, cells),
    )


class DriverBindingTests(unittest.TestCase):
    @unittest.skipUnless(
        (shutil.which("zig") or importlib.util.find_spec("ziglang"))
        and importlib.util.find_spec("wasmtime"),
        "requires the driver extra",
    )
    def test_only_partial_loop_observations_can_hide_a_frame(self):
        from spectest.c_driver import capture
        from spectest.core import run_job

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, main, job = (root / name for name in ("input.c", "main.c", "job.json"))
            main.write_text("int main(void) { int x=2, y=3; sample(&x, &y); return 0; }")
            for label, annotation in (("partial", "Inv"), ("full", "Inv Assert")):
                with self.subTest(annotation=annotation):
                    source.write_text("""
/*@ Extern Coq (portion: Z -> Assertion) */
int sample(int *p, int *r)
/*@ Require data_at(p, int, 2) * data_at(r, int, 3)
    Ensure __return == 5 && data_at(p, int, 2) * data_at(r, int, 3) */ {
    int i = 0;
    /*@ ANNOTATION portion(p) */
    while (i < 1) { i++; }
    return *p + *r;
}
""".replace("ANNOTATION", annotation))
                    entry = capture(source, "sample", main)
                    job.write_text(json.dumps({
                        "source": str(source), "function": "sample",
                        "qcp": {"execution": "inline", "memory_scope": "caller"},
                        "binds": [{k: entry[k] for k in ("args", "memory")}],
                    }))
                    (case,) = run_job(job, root / label, backend="native")["results"]
                    # Opaque assertions require proof on both visits. Neither
                    # observation can consume a cell read after the loop.
                    self.assertEqual(case["status"], "UNKNOWN")
                    self.assertEqual(case["instance"]["return_value"], 5)
                    self.assertEqual(case["abstraction_events"], [
                        {"kind": "loop-invariant", "function": "sample", "count": 2}
                    ])
                    goals = [vc["goal"] for vc in case["vc_results"] if vc["kind"] == "entailment"]
                    self.assertTrue(goals)
                    for goal in goals:
                        self.assertIn("portion", goal)
                        self.assertEqual("naive_C_Rules.truep" in goal, label == "partial")

    @unittest.skipUnless(
        (shutil.which("zig") or importlib.util.find_spec("ziglang"))
        and importlib.util.find_spec("wasmtime"),
        "requires the driver extra",
    )
    def test_same_file_target_after_main(self):
        from spectest.c_driver import capture

        signature = "int f(int *p, unsigned int n)"
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "example.c"
            program = (
                signature + ";\n"
                "int main(void) { int x=7; /* } */ char ch='}'; "
                "f(&x, (unsigned int)x); return 0; }\n"
                + signature
                + " /*@ Require emp Ensure emp */ { return *p == n; }\n"
            )
            source.write_text(program)
            observed = capture(source, "f", source)
            self.assertEqual(observed["args"], {"p": 4096, "n": 7})
            self.assertEqual(observed["memory"], [cell(4096, "int", 7)])
            source.write_text(program.replace("(unsigned int)x", "(unsigned int)&x"))
            with self.assertRaisesRegex(JobError, "pointer-to-number"):
                capture(source, "f", source)

    def test_observed_extent_beats_sample_length(self):
        for data in ([], [8, 0, 23, 5]):
            h = infer(
                "int *p",
                "T::full(p,n+1,app(xs,cons(0,nil)))",
                [cell(128 + 4 * i, "int", x) for i, x in enumerate([*data, 0])],
                {"xs": "list Z"},
                {"n": 3},
            )
            self.assertEqual(h.bindings["xs"], data)
            self.assertEqual(h.sources["xs"][-1], 128 + 4 * len(data))

    def test_follow_each_dereference_and_record_the_entire_path(self):
        cells = [cell(128, "void*", 160), cell(160, "void*", 200), cell(200, "int", 7)]
        for predicate in ("* * * p == v", "v == ***p"):
            h = infer("int ***p", predicate, cells, {}, {"v": 1})
            self.assertEqual(h.bindings, {"v": 7})
            self.assertEqual(h.sources["v"], [128, 160, 200])
        for broken in (cells[:1], [cell(128, "int", 160), *cells[1:]]):
            h = infer("int ***p", "***p == v", broken, {}, {"v": 1})
            self.assertNotIn("v", h.bindings)

    def test_same_heap_two_projections_alias_and_jagged_rows(self):
        cells = [cell(128 + 4 * i, "void*", a) for i, a in enumerate([208, 300, 208])]
        cells.extend([cell(208, "char", 2), cell(209, "char", 0), cell(300, "char", 7)])
        h = infer(
            "char **p",
            "rel(p, rows, ptrs)",
            cells,
            {"rows": "list (list Z)", "ptrs": "list Z"},
        )
        self.assertEqual(
            h.bindings, {"rows": [[2, 0], [7], [2, 0]], "ptrs": [208, 300, 208]}
        )
        self.assertEqual(h.sources["rows"], [128, 132, 136, 208, 209, 300])
        cells[-1]["value"] = None
        bad = infer("char **p", "rel(p, rows)", cells, {"rows": "list (list Z)"})
        self.assertNotIn("rows", bad.bindings)

    def test_machine_precision_and_wide_uninitialized_storage(self):
        h = Memory.from_binding(32, [cell(32, "double", -0.0), cell(64, "U128", None)])
        observed = [
            cell(32, "double", "fp64:0x8000000000000000"),
            cell(64, "U128", None),
        ]
        self.assertTrue(h.matches(observed))
        self.assertEqual(h.snapshot(), observed)
        self.assertIn("unsigned _BitInt(128)", h.assertion())
        observed[0]["value"] = "fp64:0x0000000000000000"
        self.assertFalse(h.matches(observed))
        for c in [
            cell(32, "float", 0.1),
            cell(32, "double", float("nan")),
            cell(64, "U128", 2),
        ]:
            with self.assertRaises(JobError):
                Memory.from_binding(32, [c])

    @unittest.skipUnless(
        (shutil.which("zig") or importlib.util.find_spec("ziglang"))
        and importlib.util.find_spec("wasmtime"),
        "requires the driver extra",
    )
    def test_cli_replays_exported_entry_without_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "next.c"
            source.write_text(
                "int next(int x) /*@ With z Require x == z && z < 40 Ensure __return == z+1 */ {return x+1;}"
            )
            main = root / "main.c"
            main.write_text("int main(void){int n=2; n*=3; next(n+1); return 93;}")
            output = root / "report"
            args = [str(source), "--function", "next", "--output-dir", str(output)]
            if os.environ.get("TESPEC_TEST_EXECUTOR"):
                args.extend(["--qcp-binary", os.environ["TESPEC_TEST_EXECUTOR"]])
            for _ in range(2):
                with contextlib.redirect_stdout(io.StringIO()) as stdout:
                    self.assertEqual(_run_source([*args, "--main", str(main)]), 0)
                result = json.loads(stdout.getvalue())["results"][0]
                self.assertTrue(result["same_entry"])
                self.assertEqual(result["bindings"], {"z": 7})
                self.assertEqual(result["instance"]["return_value"], 8)
                self.assertEqual(result["driver"]["status"], "EXPORTED")
                main = Path(result["driver"]["path"])
                self.assertIn("next(7);", main.read_text())
            main = root / "bad.c"
            main.write_text("int main(void){ return 0; }")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(_run_source([*args, "--main", str(main)]), 2)
            self.assertFalse((output / "report.json").exists())
