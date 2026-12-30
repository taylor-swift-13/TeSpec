"""Archived input conversion must preserve aliases and initializedness."""

import unittest

from spectest.core import CParameter
from tools.benchmark.qcp_main import Driver, Unsupported


def cell(addr, value, ty="signed int"):
    return {"address": addr, "type": ty, "value": value}


def pointer(name, decl):
    return CParameter(name=name, declaration=decl, pointer_like=True)


class QCPMainTests(unittest.TestCase):
    def setUp(self):
        self.layout = {"pointer_size": 4, "aggregates": []}

    def test_cycle_with_aliased_root_and_undefined_payload(self):
        ref = {"kind": "struct", "id": 71}
        data = {"kind": "basic", "name": "int"}
        link = {"kind": "pointer", "target": ref}
        self.layout["aggregates"].append(
            dict(
                ref,
                name="item",
                size=8,
                fields=[
                    {"name": "data", "offset": 0, "type": data},
                    {"name": "link", "offset": 4, "type": link},
                ],
            )
        )
        raw = [
            cell(120, None),
            cell(124, 240, "PTR"),
            cell(240, 5),
            cell(244, 120, "PTR"),
        ]
        params = [pointer(n, "struct item *" + n) for n in ("a", "b")]
        main = Driver("", self.layout, raw).emit("check", params, {"a": 120, "b": 120})
        self.assertIn("check(&test_obj_0[0], &test_obj_0[0]);", main)
        self.assertIn("test_obj_0[0].link = &test_obj_1[0];", main)
        self.assertIn("test_obj_1[0].link = &test_obj_0[0];", main)
        self.assertNotIn("test_obj_0[0].data =", main)
        self.assertIn('TESPEC_CELL(120, test_obj_0[0].data, 0, "int");', main)
        self.assertLess(
            main.index("test_obj_1[0].link ="), main.index("TESPEC_CELL(120,")
        )
        self.assertLess(main.index("TESPEC_CELL(244,"), main.index("check("))

    def test_global_pointer_to_array(self):
        addr = 0x40000000 + 16 * 9
        driver = Driver(
            "int count, *xs;",
            self.layout,
            [cell(addr, 12, "PTR"), cell(12, 1), cell(16, 2)],
        )
        main = driver.emit("check", [], {}, '"xs_spec_10"')
        self.assertIn("int test_obj_0[2];", main)
        self.assertIn("xs = &test_obj_0[0];", main)
        self.assertIn("test_obj_0[1] = 2;", main)

    def test_pointer_table_preserves_const_elements(self):
        driver = Driver(
            "",
            self.layout,
            [cell(40, 16, "PTR"), cell(16, 65, "char"), cell(17, 0, "char")],
        )
        main = driver.emit("check", [pointer("p", "const char **p")], {"p": 40})
        self.assertIn("const char * test_obj_0[1];", main)
        self.assertIn("char test_obj_1[2];", main)
        self.assertIn("test_obj_0[0] = &test_obj_1[0];", main)

    def test_matrix_and_empty_nonnull_object(self):
        driver = Driver("", self.layout, [cell(32 + 4 * i, i) for i in range(6)])
        main = driver.emit(
            "check",
            [pointer("a", "int a[][3]"), pointer("p", "int *p")],
            {"a": 32, "p": 200},
        )
        self.assertIn("int test_obj_0[2][3];", main)
        self.assertIn("test_obj_0[1][2] = 5;", main)
        self.assertIn("TESPEC_REGION(200, &test_obj_1[0], sizeof(test_obj_1));", main)
        self.assertIn("no cells at nonnull argument", driver.assumptions)

    def test_unrepresentable_inputs_refuse_explicitly(self):
        for declaration, raw, problem in [
            ("void (*p)(int)", [], "callback symbol absent"),
            ("int *p", [cell(120, 1, "PTR")], "expected int"),
            ("int **p", [cell(120, 160, "PTR")], "pointer target missing"),
            ("int *p", [cell(120, 1), cell(160, 1)], "unreachable"),
            ("int *p", [cell(120, 1), cell(120, 1)], "duplicate"),
        ]:
            with (
                self.subTest(declaration=declaration, raw=raw),
                self.assertRaisesRegex(Unsupported, problem),
            ):
                Driver("", self.layout, raw).emit(
                    "check", [pointer("p", declaration)], {"p": 120}
                )
