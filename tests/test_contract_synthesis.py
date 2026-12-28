"""Exit covers must be adequate for the original, unspecialized clauses."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from spectest.contract_synthesis import synthesize
from spectest.contract_terms import Terms
from spectest.core import bundled_qcip_root
from spectest.finite_qcp_terms import prelude_terms
from tests.test_contract_order import DIRECT, FOLD, HEADER

INT = {"kind": "basic", "name": "int"}


def arm(facts="", spatial="", **binders):
    prefix = ("EX " + " ".join(binders) + "\n") if binders else ""
    return {
        "text": prefix + f"PROP[{facts}]\nLOCAL[]\nSEP[{spatial}]",
        "exists": [{"symbol": k, "type": ty} for k, ty in binders.items()],
    }


class SynthesisTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.contract = {
            "type_parameters": [],
            "globals": [],
            "return_layout": INT,
            "args": [
                {"symbol": x, "type": "Z", "layout": INT} for x in ("i", "j", "n")
            ],
            "with": [{"symbol": "xs", "type": "list(Z )"}],
        }

    def cover(self, entries, exits, library=None, *, void=False):
        if library:
            (self.folder / "Fresh.v").write_text(library)
        rules = Terms(
            {"architecture_bits": 32},
            ["Fresh"] if library else [],
            self.folder / "f.c",
            SimpleNamespace(qcip_root=bundled_qcip_root(), include_dirs=[self.folder]),
            {},
        )
        c = dict(
            self.contract,
            require=entries,
            ensure=exits,
            result=None if void else "r",
            return_type="void" if void else "int32",
            return_binder=None if void else {"symbol": "r", "type": "Z"},
        )
        token = prelude_terms.set(not library)
        try:
            return synthesize(c, rules)
        finally:
            prelude_terms.reset(token)

    def test_opaque_choices_need_joint_coverage(self):
        p = arm("test(i); r == 0")
        q = arm("!test(i); r == 1")
        result = self.cover([arm()], [p, q])
        self.assertEqual(len(result[0]["alternatives"]), 2)
        for other in [
            arm("!test(j); r == 1"),
            arm("!test(i); r == 2147483648"),
            arm("!test(i); r == r + 1"),
        ]:
            self.assertIsNone(self.cover([arm()], [p, other]))

    def test_never_forget_an_entry_or_a_post_guard(self):
        post = arm("r == (n + 1); n >= 0")
        ok = arm("n < INT_MAX; 0 <= n")
        self.assertTrue(self.cover([ok], [post]))
        for bad in [arm("n < INT_MAX"), arm("n == INT_MAX")]:
            self.assertIsNone(self.cover([ok, bad], [post]))

    def test_separating_slots_and_width(self):
        pre = arm("0 <= i; i < 256", "has_permission(j, unsigned char)")
        post = arm("r == i", "store(j, i, unsigned char)")
        self.assertTrue(self.cover([pre], [post]))
        self.assertIsNone(
            self.cover([arm("i == 256", "has_permission(j, unsigned char)")], [post])
        )
        self.assertIsNone(
            self.cover([pre], [arm("r == i", "store(j, i, signed char)")])
        )
        self.assertIsNone(
            self.cover(
                [pre],
                [
                    arm(
                        "r == i",
                        "store(j, i, unsigned char); store(j, i, unsigned char)",
                    )
                ],
            )
        )

    def test_aliases_cannot_capture_a_preexisting_name(self):
        pre = arm("", "zero(z); one(i)")
        self.assertIsNone(
            self.cover([pre], [arm("", "zero(z); one(z)", z="Z")], void=True)
        )
        ok = arm("", "zero(i); one(j)")
        self.assertTrue(
            self.cover([ok], [arm("", "zero(v); one(w)", v="Z", w="Z")], void=True)
        )
        self.assertIsNone(
            self.cover([ok], [arm("", "zero(v); one(v)", v="Z")], void=True)
        )

    def test_read_and_write_need_valid_indices(self):
        pre = arm("0 <= i; i < n; 0 <= j; j < n", "IntArray.full (a, n, xs)")
        out = arm("", "IntArray.full (a, n, replace_Znth{Z}(i, Znth{Z}(j, xs, 0), xs))")
        self.assertTrue(self.cover([pre], [out], void=True))
        self.assertIsNone(
            self.cover(
                [arm("0 <= i; i < n; j == n", "IntArray.full (a, n, xs)")],
                [out],
                void=True,
            )
        )

    def test_permutation_needs_total_preorder_and_valid_span(self):
        pre = arm("0 <= i; j < n", "IntArray.full (a, n, xs)")
        out = arm(
            "Permutation(xs, ys); stable(xs, ys, i, j); sorted(ys, i, j)",
            "IntArray.full (a, n, ys)",
            ys="list(Z )",
        )
        for body in (DIRECT, FOLD.replace("k < Znth", "k <= Znth")):
            self.assertTrue(self.cover([pre], [out], HEADER + body, void=True))
        for body in (
            DIRECT.replace("0 <= Znth", "0 < Znth"),
            FOLD,
            FOLD.replace("k < Znth", "k <= Znth").replace(
                "| base : a >= b -> sorted u a b", ""
            ),
        ):
            self.assertIsNone(self.cover([pre], [out], HEADER + body, void=True))
        self.assertIsNone(
            self.cover(
                [arm("i == -1", "IntArray.full (a, n, xs)")],
                [out],
                HEADER + DIRECT,
                void=True,
            )
        )
