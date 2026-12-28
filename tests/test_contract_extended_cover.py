"""Witnesses use a typed input view, an actual order law and a fixed exterior."""

import unittest
from pathlib import Path
from types import SimpleNamespace

from spectest.contract_extended_cover import _compare, _laws, cover, observable
from spectest.contract_terms import Terms
from spectest.core import bundled_qcip_root
from tests.test_contract_synthesis import INT, arm


class RearrangementTests(unittest.TestCase):
    def test_order_requires_more_than_a_flip(self):
        flip = (
            "Lemma turn : forall base batch x y, guard base batch -> "
            "In x batch -> In y batch -> cmp base x y > 0 -> cmp base y x < 0"
        )
        mixed = (
            "Lemma pass : forall p s a b c, guard p s -> In a s -> In b s -> "
            "In c s -> cmp p a b <= 0 -> cmp p b c < 0 -> cmp p a c <= 0"
        )
        commands = [flip, "Proof", "Qed", mixed, "Proof"]
        laws = _laws(commands + ["Admitted"])
        self.assertEqual(
            _compare(laws, None, None, ("cmp", "cmp", True), "guard"), ["turn"]
        )
        with self.assertRaises(KeyError):
            _compare(laws, None, None, ("cmp", None, True), "guard")
        laws = _laws(commands + ["Qed"])
        self.assertEqual(
            _compare(laws, None, None, ("cmp", None, True), "guard"), ["turn", "pass"]
        )
        with self.assertRaises(KeyError):
            _compare(laws, None, None, ("cmp", None, True), "other_guard")

    def setUp(self):
        self.rules = Terms(
            {"architecture_bits": 32},
            ["SimpleC.EE.LLM_bench.Algorithms.sort_point.sort_point_lib"],
            Path("unused.c"),
            SimpleNamespace(qcip_root=bundled_qcip_root(), include_dirs=[]),
            {},
        )
        self.c = {
            "type_parameters": [],
            "globals": [],
            "result": None,
            "return_type": "void",
            "return_binder": None,
            "return_layout": {"kind": "basic", "name": "void"},
            "args": [
                {
                    "name": x,
                    "symbol": x,
                    "type": "Z",
                    "layout": {"kind": "pointer", "target": INT} if x == "ptr" else INT,
                }
                for x in ("ptr", "size", "ax", "ay")
            ],
            "with": [
                {"name": x, "symbol": x, "type": f"list({sort} )"}
                for x, sort in [("words", "Z"), ("records", "point")]
            ],
            "require": [
                arm(
                    "0 <= size; Zlength{point}(records) == size; FlatPoints(words, records); PointCoordsBound(cons{point}(mk_point(ax, ay), records))",
                    "IntArray.full (ptr, (2 * size), words)",
                )
            ],
            "ensure": [
                arm(
                    "FlatPoints(new_words, target); PointCoordsBound(cons{point}(mk_point(ax, ay), target)); PointPermutation(records, target); PolarSorted(mk_point(ax, ay), target)",
                    "IntArray.full (ptr, (2 * size), new_words)",
                    new_words="list(Z )",
                    target="list(point )",
                )
            ],
        }

    def test_encoded_permutation_requires_a_functional_view(self):
        self.assertTrue(cover(self.c, self.rules))
        self.assertEqual(observable(self.c, self.rules)["determines"], "records")
        pre = self.c["require"][0]
        pre["text"] = pre["text"].replace("FlatPoints(words, records); ", "")
        self.assertIsNone(cover(self.c, self.rules))
        self.assertIsNone(observable(self.c, self.rules))

    def test_all_exit_obligations_must_hold(self):
        post = self.c["ensure"][0]
        start = post["text"]
        for pattern, replacement in [
            ("2 * size", "3 * size"),
            ("ptr,", "ax,"),
            ("PROP[", "PROP[0 == 1; "),
            ("ax, ay", "ay, ax"),
            ("new_words, target", "words, target"),
        ]:
            with self.subTest(change=replacement):
                post["text"] = start.replace(pattern, replacement)
                self.assertIsNone(cover(self.c, self.rules))


if __name__ == "__main__":
    unittest.main()
