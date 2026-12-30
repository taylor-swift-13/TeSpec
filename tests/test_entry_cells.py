"""Typed heap observations guide existential choices at the original Require."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from spectest import core
from spectest.concrete_memory import Memory
from tests.test_execution_readback import cell, read


class EntryCellTests(unittest.TestCase):
    def test_capability_tracks_build_at_the_same_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "executor"
            binary.write_bytes(b"--concrete-entry\0")
            self.assertFalse(core._supports_entry_cells(binary, core._sha256(binary)))
            binary.write_bytes(b"--concrete-entry\0--entry-cells\0")
            self.assertTrue(core._supports_entry_cells(binary, core._sha256(binary)))

    def test_only_fixed_initialized_integral_slots_are_witnesses(self):
        cells = [
            cell(24, 2**64 - 1, "unsigned long long"),
            cell(8, 0, "void*"),
            cell(1, -128, "char"),
            cell(4, None),
            cell(12, 3.5, "float"),
            cell(2, 65535, "unsigned short"),
            cell(32, -(2**63), "long long"),
        ]
        heap = Memory.from_binding(32, cells)
        self.assertEqual(
            heap.entry_cells(),
            "1:I8:-128,2:U16:65535,8:PTR:0,24:U64:18446744073709551615,"
            "32:I64:-9223372036854775808",
        )
        heap.fixed = False
        self.assertEqual(heap.entry_cells(), "")

    def test_region_stops_before_an_independently_owned_endpoint(self):
        source = """struct part { int n; struct part *link; };
        int f(struct part *a, struct part *b)
        /*@ With (xs: list Z) (v: Z)
            Require segment(a, b, xs) * data_at(&b->n, int, v)
            Ensure emp */
        { return 0; }"""
        layout = {
            "aggregates": [
                {
                    "name": "part",
                    "kind": "struct",
                    "defined": True,
                    "size": 8,
                    "fields": [
                        {
                            "offset": 0,
                            "type": {"kind": "basic", "name": "int"},
                            "name": "n",
                        },
                        {"offset": 4, "type": {"kind": "pointer"}, "name": "link"},
                    ],
                }
            ]
        }
        cells = [cell(80, 12), cell(84, 48, "void*"), cell(48, -42)]
        for root, expected in ((80, [12]), (48, [])):
            case, _, heap = read(source, {"a": root, "b": 48}, cells, layout=layout)
            self.assertEqual(case.values, {"xs": expected, "v": -42})
            self.assertNotIn(48, heap.sources["xs"])
            self.assertTrue(heap.matches(cells))

    @unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires QCP")
    def test_nested_call_recovers_payload_but_keeps_guard_and_permissions(self):
        includes = (
            Path(__file__).resolve().parents[1]
            / "runtime/qcip/QCP_examples/QCP_demos_human"
        )
        source = """#include "sll_def.h"
        int readhead(struct list *p)
        /*@ With (xs: list Z) Require GUARD sll(p, xs) Ensure sll(p, xs) */
        { return p->data; }
        int sample(struct list *q)
        /*@ With (ys: list Z) Require q != 0 && sll(q, ys)
            Ensure __return == 20 && sll(q, ys) */
        { return readhead(q); }
        """
        for guard, expected in (
            ("", ("PASS",)),
            ("p == 0 &&", ("FAIL",)),
            ("data_at(&p->data,int,20) *", ("UNKNOWN", "FAIL")),
        ):
            with self.subTest(guard=guard), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                unit = root / "example.c"
                unit.write_text(source.replace("GUARD", guard))
                path = root / "job.json"
                path.write_text(
                    json.dumps(
                        {
                            "source": str(unit),
                            "function": "sample",
                            "qcp": {
                                "execution": "inline",
                                "call_vc": True,
                                "binary": os.environ["SAC_SYMEXEC"],
                                "include_dirs": [str(includes)],
                            },
                            "binds": [
                                {
                                    "args": {"q": 2048},
                                    "values": {"ys": [20, 7]},
                                    "memory": [
                                        cell(2048, 20),
                                        cell(2052, 1024, "void*"),
                                        cell(1024, 7),
                                        cell(1028, 0, "void*"),
                                    ],
                                }
                            ],
                        }
                    )
                )
                [case] = core.run_job(path, root / "out", backend="native")["results"]
                self.assertTrue(case["memory_search"]["exact_memory_match"])
                self.assertIn(case["status"], expected)
                if case["status"] == "PASS":
                    [goal] = [
                        v["goal"]
                        for v in case["vc_results"]
                        if v["kind"] == "entailment"
                    ]
                    self.assertIn("cons{Z}(20, cons{Z}(7, nil{Z}))", goal)
                elif guard == "p == 0 &&":
                    self.assertTrue(
                        any(
                            v["kind"] == "partial_solve" and v["status"] == "INVALID"
                            for v in case["vc_results"]
                        )
                    )

    @unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires QCP")
    def test_pointer_table_recovers_actual_row_bases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "table.c"
            source.write_text(
                """/*@ Extern (IntPtrArray2::full : Z -> Z -> list (list Z) -> Assertion) */
                int table(int **a)
                /*@ With m Require IntPtrArray2::full(a,2,m)
                    Ensure __return == 9 && IntPtrArray2::full(a,2,m) */
                { return a[1][1]; }"""
            )
            rows = [
                cell(128, 704, "void*"),
                cell(132, 1548, "void*"),
                cell(704, 7),
                cell(1548, 8),
                cell(1552, 9),
            ]
            job = {
                "source": str(source),
                "function": "table",
                "qcp": {"execution": "inline", "binary": os.environ["SAC_SYMEXEC"]},
                "binds": [
                    {"args": {"a": 128}, "memory": rows, "values": {"m": [[7], [8, 9]]}}
                ],
            }
            path = root / "job.json"
            path.write_text(json.dumps(job))
            [case] = core.run_job(path, root / "out", backend="native")["results"]
            self.assertTrue(case["memory_search"]["exact_memory_match"])
            self.assertEqual(case["instance"]["return_value"], 9)

    @unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires QCP")
    def test_entry_binders_follow_pointer_even_if_payload_binder_comes_first(self):
        binary = Path(os.environ["SAC_SYMEXEC"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "deref.c"
            source.write_text(
                """int deref(int **p)
                /*@ Require exists x q, x < 0 && data_at(p,int*,q) * data_at(q,int,x)
                    Ensure exists x q, __return == x && data_at(p,int*,q) * data_at(q,int,x) */
                { return **p; }"""
            )
            for mode in ("inline", "modular"):
                job = {
                    "source": str(source),
                    "function": "deref",
                    "qcp": {"execution": mode, "binary": str(binary)},
                    "binds": [
                        {
                            "id": name,
                            "args": {"p": 1244},
                            "memory": [cell(1244, 240, "void*"), cell(240, value)],
                        }
                        for name, value in (("valid", -123455), ("excluded", 587))
                    ],
                }
                path = root / "job.json"
                path.write_text(json.dumps(job))
                report = core.run_job(path, root / mode, backend="native")
                ok, excluded = report["results"]
                self.assertEqual(ok["status"], "PASS")
                self.assertTrue(ok["memory_search"]["exact_memory_match"])
                self.assertNotIn(excluded["status"], ("PASS", "FAIL"))
                self.assertFalse(excluded["instance"]["complete"])
                if mode == "inline":
                    self.assertEqual(ok["instance"]["return_value"], -123455)
                    cmd = ok["command"].copy()
            for bad in (
                "240:I32:2147483648",
                "1:I8:1,1:U8:2",
                "4:PTR:-1",
                "4:U64:18446744073709551616",
                "4:I32:0,",
                "123:unknown:2",
            ):
                cmd[cmd.index("--entry-cells") + 1] = bad
                output = subprocess.run(
                    cmd, check=False, cwd=root, capture_output=True, timeout=5
                )
                self.assertNotEqual(output.returncode, 0)
                self.assertIn(b"--entry-cells", output.stdout + output.stderr)


if __name__ == "__main__":
    unittest.main()
