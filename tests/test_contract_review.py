"""Integrity of frozen witness replay, independent of the declaration solver."""

import unittest

from tools.contract_review import binding, difference, number

EMPTY = {
    "args": {},
    "values": {},
    "require_branch": 0,
    "initial_bytes": [],
    "final_bytes": [],
    "return_value": None,
}


class ReplayTests(unittest.TestCase):
    def test_entry_cannot_change(self):
        for field, value in [
            ("args", {"x": 2}),
            ("values", {"l": [1]}),
            ("globals", {"g": 0}),
            ("require_branch", 1),
            ("initial_bytes", [[0, None]]),
        ]:
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(ValueError, "different entries"),
            ):
                difference(EMPTY, EMPTY | {field: value, "return_value": 1})

    def test_signed_zero(self):
        decl = {"type": "fp32"}
        self.assertEqual(number(-0.0, decl), "fp32:0x80000000")
        self.assertEqual(number(0.0, decl), "fp32:0x00000000")
        self.assertEqual(
            difference(EMPTY | {"return_value": -0.0}, EMPTY | {"return_value": 0.0}),
            "return",
        )
        with self.assertRaisesRegex(ValueError, "different entries"):
            difference(
                EMPTY | {"args": {"x": -0.0}},
                EMPTY | {"args": {"x": 0.0}, "return_value": 1},
            )

    def test_observations_are_byte_maps(self):
        a = EMPTY | {"final_bytes": [[8, None], [9, 1]]}
        b = EMPTY | {"final_bytes": [[9, 2], [10, None], [8, 0]]}
        self.assertEqual(difference(a, b), "domain+initialization+value")
        with self.assertRaisesRegex(ValueError, "identical observations"):
            difference(
                a, a | {"final_bytes": a["final_bytes"][::-1], "ensure_branch": 2}
            )
        for rows in ([[1, 0], [1, 1]], [[1, 256]], [[-1, 1]]):
            with self.assertRaisesRegex(ValueError, "invalid byte graph"):
                difference(a, b | {"final_bytes": rows})

    def test_global_and_exact_empty_exit(self):
        decl = {
            "args": [],
            "with": [],
            "return_binder": None,
            "globals": [
                {"name": "g", "layout": {"kind": "basic", "name": "int"}, "size": 4}
            ],
        }
        w = EMPTY | {
            "globals": {"g": 4},
            "initial_bytes": [[j, 255] for j in (4, 5, 6, 7)] + [[8, None]],
        }
        b = binding(w, decl)
        self.assertEqual(
            b["memory"],
            [
                {"address": 4, "type": "int", "value": -1, "lvalue": "g"},
                {"address": 8, "type": "unsigned char", "value": None},
            ],
        )
        self.assertEqual(b["outcome"], {"return": None, "memory": []})
        with self.assertRaisesRegex(ValueError, "incomplete model"):
            binding(w, decl | {"with": [{"name": "missing"}]})
