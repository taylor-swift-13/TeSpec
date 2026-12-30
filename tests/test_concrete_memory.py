"""C input construction and observation independent of benchmark names."""

import unittest
from types import SimpleNamespace

from spectest import core
from spectest.concrete_memory import Memory, Unrepresentable, _fold_tree, plan
from spectest.concrete_search import _c_body, project_entry


def aggregate(pointers):
    fields = [
        {"offset": 0, "type": {"kind": "basic", "name": "int"}, "name": "payload"}
    ]
    fields.extend(
        {"offset": 4 * (i + 1), "type": {"kind": "pointer"}, "name": "link" + str(i)}
        for i in range(pointers)
    )
    return {
        "kind": "struct",
        "defined": True,
        "name": "edge",
        "fields": fields,
        "size": 4 * len(fields),
    }


class ReadBackTests(unittest.TestCase):
    def test_project_typed_fields_only_after_admission(self):
        layout, memory = self._replay_heap()
        source = """struct edge { int payload; struct edge *link0; };
        int inspect(struct edge *p) /*@ Require emp Ensure __return == 8 && emp */
        { return p->payload; }"""
        spec = core._find_function_spec(source, "inspect", None)
        case = core.BindCase("one", {"p": 128}, {}, {}, None, memory.snapshot())
        args = source, spec, "inspect", case, source, memory, []
        raw, _ = project_entry(*args)
        projected, _ = project_entry(*args, replay_layout=layout)
        self.assertNotIn("field_addr", raw)
        self.assertIn("data_at(field_addr(128,edge,payload),int,8)", projected)
        self.assertIn("data_at(field_addr(256,edge,link0),void*,128)", projected)
        self.assertIn("data_at(384,int,11)", projected)
        self.assertEqual(projected.count("field_addr("), 4)
        self.assertEqual(memory.snapshot(), case.memory)

    def _replay_heap(self):
        desc = dict(aggregate(1), id=1, alignment=4)
        for i, f in enumerate(desc["fields"]):
            f.update(id=2 + i, size=4, alignment=4, computational=True)
        desc["fields"][1]["type"]["target"] = {"kind": "struct", "id": 1}
        layout = {
            "schema": "sac-target-layout/v1",
            "architecture_bits": 32,
            "pointer_size": 4,
            "aliases": [],
            "aggregates": [desc],
        }
        memory = Memory(32)
        for base, link in ((128, 256), (256, 128)):
            memory.put(base, "int", 8)
            memory.put(base + 4, "void*", link)
        memory.put(384, "int", 11)
        return layout, memory

    def test_projection_declines_incomplete_mistyped_or_ambiguous_records(self):
        params = [core.CParameter("p", "struct edge *p", True)]
        for problem in ("missing", "type", "ambiguous", "unsupported"):
            layout, memory = self._replay_heap()
            if problem == "missing":
                del memory.cells[132]
            elif problem == "type":
                memory.cells[132] = ("int", 256)
            elif problem == "ambiguous":
                layout["aliases"] = [
                    {"id": 4, "name": "edge", "type": {"kind": "basic", "name": "int"}}
                ]
            else:
                layout["aggregates"][0]["fields"][1]["computational"] = False
            with self.subTest(problem=problem):
                self.assertEqual(memory.field_addresses(layout, params, {"p": 128}), {})

    def test_tree_backlink_is_checked_and_not_visited_as_a_child(self):
        desc = aggregate(3)
        sig = SimpleNamespace(
            producers={"Shape": [("nilnode", ()), ("branch", ("Shape", "Z", "Shape"))]}
        )
        mem = Memory(32)
        for root, parent, left in [(128, 64, 256), (256, 128, 0)]:
            mem.put(root, "int", 5)
            mem.put(root + 4, "void*", parent)
            mem.put(root + 8, "void*", left)
            mem.put(root + 12, "void*", 0)
        tree = _fold_tree(mem, 128, desc, "Shape", sig, 64)
        self.assertEqual(tree["args"][0]["ctor"], "branch")
        self.assertEqual(tree["args"][2]["ctor"], "nilnode")
        mem.cells[260] = ("void*", 512)
        with self.assertRaisesRegex(Unrepresentable, "back link"):
            _fold_tree(mem, 128, desc, "Shape", sig, 64)

    def test_scalar_storage_bounds_and_overlap(self):
        h = Memory(32)
        h.put(128, "int", -2)
        for x in [
            (130, "short", 1),
            (1, "int", 1),
            (0, "char", 1),
            (256, "unsigned char", -1),
            (256, "void*", 2**32),
            (256, "int", True),
            (2**32, "char", 0),
        ]:
            with self.assertRaises(Unrepresentable):
                h.put(*x)
        h.put(132, "int", None)
        with self.assertRaises(Unrepresentable):
            h.read(132)
        self.assertIn("undef_data_at(132,int)", h.assertion())

    def test_follow_recursive_links_check_aliases_and_payload(self):
        h = plan(
            "relation(root, xs)",
            {
                "root": SimpleNamespace(
                    pointer_like=True, declaration="struct edge *root"
                )
            },
            {"root": 128},
            {"xs": "list Z"},
            SimpleNamespace(producers={}),
            {"aggregates": [aggregate(1)]},
            {},
            {"xs": 2},
            None,
            {"xs"},
            32,
        )
        self.assertEqual(h.bindings, {"xs": [1, 2]})
        seen = [
            {"address": 128, "type": "signed int", "value": 1},
            {"address": 132, "type": "PTR", "value": 4096},
            {"address": 4096, "type": "signed int", "value": 2},
            {"address": 4100, "type": "PTR", "value": 0},
        ]
        self.assertFalse(h.matches(seen))
        self.assertEqual(h.readback(seen, [128]), {"xs": [128, 132, 4096, 4100]})
        for index, value in [(2, 42), (1, 128), (3, 4096)]:
            variant = [dict(x) for x in seen]
            variant[index]["value"] = value
            self.assertIsNone(h.readback(variant, [128]))
        self.assertIsNone(h.readback(seen, []))

    def test_binary_tree_folds_actual_children_and_rejects_sharing(self):
        shapes = SimpleNamespace(
            producers={"Shape": [("tip", ()), ("node", ("Shape", "Z", "Shape"))]}
        )
        h = Memory(32)
        for addr, value, left, right in [
            (96, 8, 128, 160),
            (128, 5, 0, 0),
            (160, 17, 0, 0),
        ]:
            h.put(addr, "int", value)
            h.put(addr + 4, "void*", left)
            h.put(addr + 8, "void*", right)
        tree = _fold_tree(h, 96, aggregate(2), "Shape", shapes)
        left, root, right = tree["args"]
        self.assertEqual((left["args"][1], root, right["args"][1]), (5, 8, 17))
        for target in (96, 128):
            h.cells[104] = ("void*", target)
            with self.assertRaises(Unrepresentable):
                _fold_tree(h, 96, aggregate(2), "Shape", shapes)

    def test_compound_extent_and_explicit_bindings(self):
        args = (
            "SomeArray::seg(data,1,1+count,seq)",
            {"data": SimpleNamespace(pointer_like=True, declaration="int *data")},
            {"data": 128, "count": 2},
            {"seq": "list Z"},
            None,
            None,
            {},
            {"seq": 2},
            lambda _, i: 8 - i,
        )
        h = plan(*args, {"seq"}, 32)
        self.assertEqual(h.sources["seq"], [132, 136])
        self.assertEqual(h.bindings["seq"], [8, 7])
        self.assertEqual(plan(*args, set(), 32).bindings, {})

    def test_derived_records_read_the_same_cells_and_respect_explicit_inputs(self):
        args = (
            "reshape(raw, rows) && VectorArray::full(p, 4, raw)",
            {"p": SimpleNamespace(pointer_like=True, declaration="int *p")},
            {"p": 128},
            {"raw": "list Z", "rows": "list Record"},
            SimpleNamespace(producers={"Record": [("make", ("Z", "Z"))]}),
            None,
            {},
            {"raw": 4, "rows": 2},
            lambda _, i: 10 - i,
        )
        h = plan(*args, {"raw", "rows"}, 32)
        self.assertEqual(h.sources["rows"], h.sources["raw"])
        self.assertEqual([r["args"] for r in h.bindings["rows"]], [[10, 9], [8, 7]])
        self.assertNotIn("rows", plan(*args, {"raw"}, 32).bindings)
        args[4].producers["Record"].append(("another", ("Z", "Z")))
        self.assertNotIn("rows", plan(*args, {"raw", "rows"}, 32).bindings)

    def test_two_endpoint_header_and_recursive_payload_are_distinct(self):
        node = aggregate(2)
        node["id"] = 1
        for field in node["fields"][1:]:
            field["type"]["target"] = {"kind": "struct", "id": 1}
        header = dict(
            node,
            id=2,
            name="ends",
            size=8,
            fields=[dict(f, offset=f["offset"] - 4) for f in node["fields"][1:]],
        )
        h = plan(
            "rep(p, cons(v, rest))",
            {"p": SimpleNamespace(pointer_like=True, declaration="struct ends *p")},
            {"p": 128},
            {"v": "Z", "rest": "list Z"},
            SimpleNamespace(producers={}),
            {"aggregates": [header, node]},
            {},
            {"rest": 2},
            None,
            {"v", "rest"},
            32,
        )
        first, last = h.read(128), h.read(132)
        middle = h.read(first + 4)
        self.assertEqual((h.read(middle + 4), h.read(last + 8)), (last, middle))
        self.assertEqual((h.read(first + 8), h.read(last + 4)), (0, 0))
        self.assertEqual(h.bindings, {"v": 1, "rest": [2, 3]})

    def test_independent_headers_and_sentinel_read_back_only_payload(self):
        node = dict(aggregate(1), id=3)
        link = node["fields"][1]
        link["type"]["target"] = {"kind": "struct", "id": 3}
        header = dict(
            node,
            id=4,
            name="roots",
            fields=[dict(link, offset=0), dict(link, name="end", offset=4)],
        )
        for shape in ("split", "sentinel"):
            with self.subTest(shape=shape):
                heap = plan(
                    "view(ptr, seq)",
                    {
                        "ptr": SimpleNamespace(
                            pointer_like=True, declaration="struct roots *ptr"
                        )
                    },
                    {"ptr": 128},
                    {"seq": "list Z"},
                    SimpleNamespace(producers={}),
                    {"aggregates": [node, header]},
                    {},
                    {"seq": 1},
                    None,
                    {"seq"},
                    32,
                    header_shape=shape,
                )
                self.assertFalse(heap.skipped)
                self.assertEqual(heap.bindings["seq"], [1])
                first, last = heap.read(128), heap.read(132)
                self.assertEqual(heap.read(first + 4), last)
                if shape == "split":
                    self.assertEqual(last, 0)
                else:
                    self.assertNotEqual(last, 0)
                    self.assertEqual(heap.read(last + 4), 0)
                    self.assertNotIn(last, heap.sources["seq"])

    def test_c_only_projection_is_local(self):
        source = 'int f() /*@ Require emp Ensure emp */ { char *s="/*@ } */"; /*@ Inv X */ return 1; } int g() { /*@ Inv Y */ return 0; }'
        self.assertEqual(_c_body(source, "f"), source.replace("/*@ Inv X", "/*  Inv X"))


if __name__ == "__main__":
    unittest.main()
