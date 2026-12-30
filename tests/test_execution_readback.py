"""Derive logical inputs without resampling a recorded entry."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from spectest import core
from spectest.concrete_search import search
from spectest.instance import NoInstance, propose

ROOT = Path(__file__).resolve().parents[1]


def cell(address, value, ty="int", **extra):
    return dict(address=address, value=value, type=ty, **extra)


def read(source, args, memory, *, values=None, types=None, layout=None):
    trace = {}
    case = core.BindCase("one", args, values or {}, types or {}, None, memory)
    result, generated = propose(
        source,
        core._extern_logic_signatures(source),
        "f",
        case,
        32,
        trace=trace,
        layout=layout,
    )
    return result, generated, trace["memory"]


class FixedEntryTests(unittest.TestCase):
    def test_no_default_integer_for_a_hidden_untyped_result(self):
        src = """int f(int n)
          /*@ With secret Require emp Ensure __return == secret && emp */
          { return n; }"""
        with self.assertRaisesRegex(NoInstance, "absent from Require: secret"):
            read(src, {"n": 2}, [])
        case, generated, _ = read(src, {"n": 2}, [], values={"secret": 17})
        self.assertEqual(case.values["secret"], 17)
        self.assertFalse(generated)

    def test_erased_type_is_a_recorded_candidate_on_a_fixed_heap(self):
        src = """int f(int *p)
          /*@ With {A :: *} (v: A)
              Require *p == v
              Ensure emp */ { return 0; }"""
        cells = [cell(256, -12)]
        result, generated, heap = read(src, {"p": 256}, cells)
        self.assertEqual(result.types, {"A": "Z"})
        self.assertEqual(result.values, {"v": -12})
        self.assertCountEqual(generated, ["A", "v"])
        self.assertEqual(heap.snapshot(), cells)

    def test_scalar_facts_propagate_to_other_logical_inputs(self):
        src = """int f(int *p)
          /*@ With (x: Z) (y: Z)
              Require y == x + 2 && data_at(p, int, x)
              Ensure __return == 900 && emp */
          { return 999; }"""
        cells = [cell(256, -37)]
        case, generated, heap = read(src, {"p": 256}, cells)
        self.assertEqual(case.values, {"x": -37, "y": -35})
        self.assertCountEqual(generated, ["x", "y"])
        self.assertEqual(heap.sources, {"x": [256]})
        self.assertEqual(heap.snapshot(), cells)
        self.assertTrue(heap.matches(cells))

    def test_sequence_order_and_dependent_index(self):
        src = """int f(int *a, int n)
          /*@ With (items: list Z) (v: Z)
              Require Zlength(items) == n && v == Znth(1, items, 0)
                 && IntArray::seg(a, 1, n + 1, items)
              Ensure emp */ { return 0; }"""
        cells = [cell(140, -1), cell(132, 11), cell(136, 99)]
        case, _, heap = read(src, {"a": 128, "n": 3}, cells)
        self.assertEqual(case.values, {"items": [11, 99, -1], "v": 99})
        self.assertEqual(heap.sources["items"], [132, 136, 140])
        self.assertTrue(heap.matches(cells))

    def test_observed_extent_precedes_array_projection_in_either_order(self):
        src = """int f(int *a, int *size)
          /*@ With (items: list Z) (n: Z)
              Require IntArray::full(a, n, items) * data_at(size, int, n)
              Ensure emp */ { return 0; }"""
        cells = [cell(128, -7), cell(132, 21), cell(256, 2)]
        case, _, _ = read(src, {"a": 128, "size": 256}, cells)
        self.assertEqual(case.values, {"items": [-7, 21], "n": 2})

    def test_exact_links_determine_length_and_payload(self):
        src = """struct item { int payload; struct item *link; };
          int f(struct item *p)
          /*@ With (x: Z) (xs: list Z) Require relation(p, cons(x, xs))
              Ensure emp */ { return 0; }"""
        desc = dict(
            name="item",
            kind="struct",
            defined=True,
            size=8,
            fields=[
                dict(offset=0, type={"kind": "basic", "name": "int"}, name="payload"),
                dict(offset=4, type={"kind": "pointer"}, name="link"),
            ],
        )
        cells = [
            cell(8192, -7),
            cell(8196, 128, "void*"),
            cell(128, 42),
            cell(132, 0, "void*"),
        ]
        case, _, heap = read(src, {"p": 8192}, cells, layout={"aggregates": [desc]})
        self.assertEqual(case.values, {"x": -7, "xs": [42]})
        self.assertTrue(heap.matches(cells))
        self.assertFalse(
            heap.matches([*cells[:1], cell(8196, 64, "void*"), *cells[2:]])
        )

    def test_global_field_and_explicit_value_remain_pinned(self):
        src = """int f(void)
          /*@ With (k: Z) (x: Z) Require k > 0 && store(&(g.counter), x)
              Ensure emp */ { return 0; }"""
        cells = [cell(256, 17, lvalue="g.counter")]
        case, generated, heap = read(src, {}, cells, values={"k": 4})
        self.assertEqual(case.values, {"k": 4, "x": 17})
        self.assertEqual(generated, ["x"])
        self.assertEqual(heap.snapshot(), cells)
        self.assertIn("&g.counter", heap.assertion())
        # A fully specified valuation goes verbatim to the entry checker.
        case, generated, heap = read(src, {}, cells, values={"k": 4, "x": 3})
        self.assertEqual(case.values["x"], 3)
        self.assertEqual(generated, [])
        self.assertEqual(heap.snapshot(), cells)

    def test_never_fill_missing_c_arguments_and_preserve_explicit_types(self):
        src = """int f(int n)
          /*@ With {A :: *} (x: A) Require n == x && emp Ensure emp */
          { return n; }"""
        inferred, generated, _ = read(src, {"n": 7}, [])
        self.assertEqual(inferred.types, {"A": "Z"})
        self.assertEqual(inferred.values, {"x": 7})
        self.assertCountEqual(generated, ["A", "x"])
        for args in ({}, {"n": {"symbolic": True}}):
            with self.assertRaisesRegex(core.JobError, "complete args"):
                read(src, args, [], types={"A": "Z"})
        case, generated, _ = read(src, {"n": 7}, [], types={"A": "Z"})
        self.assertEqual(case.types, {"A": "Z"})
        self.assertEqual(case.values, {"x": 7})
        self.assertEqual(generated, ["x"])

    def test_fixed_entry_does_not_probe_or_invent_missing_cells(self):
        src = """int f(int *p)
          /*@ With (v: Z) Require data_at(p, int, v)
              Ensure __return == v && emp */ {return *p;}"""
        config = core._parse_qcp_config({}, ROOT, ROOT)
        for cells in ([], [cell(128, None)], [cell(128, 25)], [cell(128, 25, "short")]):
            info = {}
            case = core.BindCase("one", {"p": 128}, {}, {}, None, cells)
            with (
                self.subTest(cells=cells),
                patch("spectest.concrete_search._trial") as trial,
            ):
                _, _, mem = search(
                    src,
                    src,
                    core._extern_logic_signatures(src),
                    ROOT / "f.c",
                    "f",
                    case,
                    config,
                    ROOT,
                    info,
                )
                self.assertEqual(mem.snapshot(), cells)
                self.assertEqual(info["candidates"], [])
                self.assertEqual(
                    mem.bindings, {"v": 25} if cells == [cell(128, 25)] else {}
                )
                trial.assert_not_called()

    @unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires QCP")
    def test_original_require_and_exact_snapshot_are_both_checked(self):
        for strategy in ("inline", "modular"):
            with self.subTest(strategy=strategy), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                source = ROOT / "cases/increment_cell/increment_cell.c"
                job = {
                    "function": "increment_cell",
                    "source": str(source),
                    "qcp": {"execution": strategy, "binary": os.environ["SAC_SYMEXEC"]},
                    "binds": [
                        {"id": "ok", "args": {"p": 128}, "memory": [cell(128, -17)]},
                        {
                            "id": "extra",
                            "args": {"p": 128},
                            "memory": [cell(128, -17), cell(132, 9)],
                        },
                        {
                            "id": "overflow",
                            "args": {"p": 128},
                            "memory": [cell(128, 2147483647)],
                        },
                    ],
                }
                path = root / "job.json"
                path.write_text(json.dumps(job))
                report = core.run_job(path, root / "out", backend="native")
                ok, extra, bad = report["results"]
                self.assertEqual(ok["status"], "PASS")
                self.assertEqual(ok["bindings"], {"v": -17})
                self.assertTrue(ok["memory_search"]["exact_memory_match"])
                self.assertFalse(extra["memory_search"]["exact_memory_match"])
                self.assertNotEqual(extra["status"], "PASS")
                self.assertFalse(extra["instance"]["complete"])
                self.assertFalse(extra["instance"].get("entry_confirmed"))
                self.assertNotEqual(bad["status"], "PASS")
                self.assertEqual(bad["precondition_result"], "UNSAT")
