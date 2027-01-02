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
    def test_frame_requires_a_typed_value_preserving_partition(self):
        from spectest.concrete_memory import Memory

        src = [cell(128, 4), cell(132, 5)]
        heap = Memory.from_binding(32, src)
        self.assertEqual(heap.caller_frame([]), src)
        self.assertEqual(heap.caller_frame(src[:1]), src[1:])
        for bad in (
            [cell(128, 99)],
            [cell(128, 4, "unsigned int")],
            [cell(136, 4)],
            [src[0], src[0]],
            None,
        ):
            self.assertIsNone(heap.caller_frame(bad))

    @unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires QCP")
    def test_callers_storage_is_not_read_permission(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "read.c"
            source.write_text(
                "int f(int *p) /*@ Require emp Ensure emp */ { return *p; }"
            )
            job = {
                "function": "f",
                "source": str(source),
                "qcp": {
                    "execution": "both",
                    "binary": os.environ["SAC_SYMEXEC"],
                    "memory_scope": "caller",
                },
                "binds": [{"id": "x", "args": {"p": 128}, "memory": [cell(128, 4)]}],
            }
            path = root / "job.json"
            path.write_text(json.dumps(job))
            report = core.run_job(path, root / "out")
            for mode in ("inline", "modular"):
                arm = json.loads(Path(report["branches"][mode]["report"]).read_text())
                [case] = arm["results"]
                self.assertEqual(case["status"], "CRASH", case["reason"])
                self.assertEqual(case["instance"]["initial_memory"], [])
                self.assertEqual(case["memory_search"]["caller_frame"], [cell(128, 4)])

    @unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires QCP")
    def test_only_owned_cell_is_changed_and_output_covers_the_caller(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "write.c"
            source.write_text(
                "void update(int *p) /*@ Require data_at(p,int,7) "
                "Ensure data_at(p,int,8) */ { *p = 8; }"
            )
            before = [cell(128, 2), cell(132, 7), cell(136, 3)]
            after = [before[0], cell(132, 8), before[2]]
            job = {
                "function": "update",
                "source": str(source),
                "qcp": {
                    "execution": "both",
                    "binary": os.environ["SAC_SYMEXEC"],
                    "memory_scope": "caller",
                },
                "binds": [{"id": "x", "args": {"p": 132}, "memory": before}],
            }
            path = root / "job.json"
            path.write_text(json.dumps(job))
            report = core.run_job(path, root / "out")
            [case] = report["results"]
            self.assertEqual(case["status"], "PASS", case["reason"])
            self.assertEqual(case["instance"]["caller_frame"], before[::2])
            self.assertEqual(case["instance"]["initial_memory"], before)
            self.assertEqual(case["instance"]["final_memory"], after)
            [execution] = json.loads(Path(report["executions"]).read_bytes())
            self.assertEqual(execution["memory"], before)
            self.assertEqual(execution["outcome"]["memory"], after)

    def test_caller_frame_cannot_overlap_even_temporarily(self):
        from spectest.concrete_memory import Memory

        a, b = cell(128, 1), cell(132, 2)
        heap = Memory.from_binding(32, [a, b])
        for tail in ({"final_memory": [b]}, {"external_calls": [{"created": 1}]}):
            with self.assertRaises(core.JobError):
                heap.check_frame({"initial_memory": [a], **tail})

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

    def test_fixed_global_pins_long_list_before_solving_dependent_inputs(self):
        src = """static short readings[73];
          int f(void)
          /*@ With (xs: list Z) (last: Z)
              Require ShortArray::full(readings, 73, xs) && last == Znth(72, xs, 0)
              Ensure emp */ { return 0; }"""
        base = 0x50090000
        values = [i - 83 for i in range(73)]
        cells = [cell(base + 2 * i, v, "short") for i, v in enumerate(values)]
        cells.reverse()
        cells.append(cell(124, 7))
        case, generated, heap = read(src, {}, cells)
        self.assertCountEqual(generated, ["xs", "last"])
        self.assertEqual(case.values, {"xs": values, "last": values[-1]})
        self.assertEqual(heap.sources, {"xs": list(range(base, base + 146, 2))})
        self.assertTrue(heap.matches(cells))
        # An explicit binding is still checked by Require, even if different.
        case, generated, heap = read(src, {}, cells, values={"xs": [12] * 73})
        self.assertEqual(case.values, {"xs": [12] * 73, "last": 12})
        self.assertEqual(generated, ["last"])
        self.assertFalse(heap.global_arrays)

    def test_no_global_view_from_ambiguous_or_incomplete_storage(self):
        src = """int buffer[2];
          int f(void) /*@ With (xs: list Z)
              Require IntArray::full(buffer, 2, xs) Ensure emp */ { return 0; }"""
        base = 0x500A0000
        cells = [cell(base, 9), cell(base + 4, 14)]
        for bad in (
            cells[:1],
            [cells[0], cell(base + 8, 14)],
            [cells[0], cell(base + 4, None)],
            [cells[0], cell(base + 4, 14, "unsigned int")],
            [cell(128, 9), cell(132, 14)],
            [*cells, cell(base + 65536, 8), cell(base + 65540, -1)],
        ):
            with self.subTest(bad=bad):
                _, _, heap = read(src, {}, bad)
                self.assertFalse(heap.global_arrays)
                self.assertNotIn("xs", heap.sources)
        for decl in ("int buffer[4];", "/* int buffer[2]; */",
                     "struct rec {\n int buffer[2];\n};"):
            _, _, heap = read(src.replace("int buffer[2];", decl), {}, cells)
            self.assertFalse(heap.global_arrays)
        case, _, heap = read(src.replace("f(void)", "f(int *buffer)"), {"buffer": 128},
                             [*cells, cell(128, -7), cell(132, 11)])
        self.assertEqual(case.values["xs"], [-7, 11])
        self.assertFalse(heap.global_arrays)

    def test_global_readback_requires_the_same_frozen_entry_symbol_and_heap(self):
        from hashlib import sha256

        src = """int slots[2];
          int f(void) /*@ With (xs: list Z)
              Require IntArray::full(slots, 2, xs) Ensure emp */ { return 0; }"""
        base = 0x50030000
        owned = [cell(base, 9), cell(base + 4, 14)]
        _, _, heap = read(src, {}, [*owned, cell(120, -2)])
        self.assertEqual(heap.bindings, {"xs": [9, 14]})
        with tempfile.TemporaryDirectory() as tmp:
            goal = Path(tmp) / "goal.v"
            pre = [{"goal": "f_precondition_wit_1", "status": "SAT"}]
            symbol = '&("slots_spec_4")'

            def witness(root, payload="2 xs"):
                goal.write_text(
                    f"Definition f_return_wit_1 := {symbol}.\n"
                    f"Definition f_precondition_wit_1 := IntArray.full ({root}) {payload}.\n"
                )
                return {"files": {"goal": str(goal)},
                        "immutable_sha256": {"goal": sha256(goal.read_bytes()).hexdigest()}}

            vc = witness(symbol)
            self.assertTrue(heap.verified_global_arrays(vc, pre, owned))
            goal.write_text(goal.read_text() + "(* changed *)\n")
            self.assertFalse(heap.verified_global_arrays(vc, pre, owned))
            vc = witness(symbol)
            for bad in (None, owned[:1], [owned[0], cell(base + 4, 13)],
                        [*owned, owned[0]], [owned[0], cell(base + 4, 14, "unsigned int")]):
                self.assertFalse(heap.verified_global_arrays(vc, pre, bad))
            for bad in ('&("slots_spec_5")', '&("other_spec_4")', f"(* {symbol} *) 0",
                        f'{symbol} + &("slots_spec_9")'):
                self.assertFalse(heap.verified_global_arrays(witness(bad), pre, owned))
            for payload in ("2 other", "3 xs"):
                self.assertFalse(heap.verified_global_arrays(witness(symbol, payload), pre, owned))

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
