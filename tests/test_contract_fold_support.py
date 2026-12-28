"""A witnessed relation implies a representable result through fold induction."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from spectest.contract_fold_support import cover
from spectest.contract_terms import Terms

SOURCE = """
Require Import Coq.ZArith.ZArith.
Require Import Coq.Lists.List.
Import ListNotations.
Local Open Scope Z_scope.
Fixpoint score (data : list Z) (wanted : Z) : Z :=
  match data with
  | [] => 3
  | head :: rest => (if Z.eq_dec wanted head then 7 else 0) + score rest wanted
  end.
Definition accepted (target : Z) (row : list Z) : Prop :=
    score row target > 3 + Z.of_nat (length row).
"""


class FoldSupportTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)
        layout = {"kind": "basic", "name": "int"}
        self.pre = {
            "exists": [{"symbol": "w", "type": "Z"}],
            "text": "EX w\nPROP[accepted(w, xs); n > 0]\nLOCAL[]\nSEP[IntArray.full (p, n, xs)]",
        }
        self.post = {
            "exists": [],
            "text": "PROP[accepted(r, xs)]\nLOCAL[]\nSEP[IntArray.full (p, n, xs)]",
        }
        self.contract = {
            "args": [{"symbol": x, "type": "Z"} for x in ("n", "p")],
            "with": [{"symbol": "xs", "type": "list(Z )"}],
            "return_binder": {"symbol": "r", "type": "Z"},
            "result": "r",
            "return_layout": layout,
            "require": [self.pre],
            "ensure": [self.post],
        }

    def check(self, source=SOURCE):
        (self.folder / "LocalFacts.v").write_text(source)
        rules = Terms(
            {"architecture_bits": 32},
            ["LocalFacts"],
            self.folder / "main.c",
            SimpleNamespace(qcip_root=self.folder, include_dirs=()),
            {},
        )
        return cover(self.contract, rules)

    def test_renamed_predicate_and_reordered_fold_arguments(self):
        proof = self.check()
        self.assertEqual(proof["rule"], "stationary_fold")
        self.assertEqual(proof["witness"], "w")
        self.assertIn("LocalFacts", proof["definitions"])
        self.assertIsNotNone(self.check(SOURCE.replace("score", "rank")))

    def test_uses_both_intervals(self):
        self.contract["return_layout"]["name"] = "short"
        self.assertIsNone(self.check())
        for side in (self.pre, self.post):
            side["text"] = side["text"].replace("IntArray", "CharArray")
        self.assertIsNotNone(self.check())
        self.contract["return_layout"]["name"] = "unsigned_short"
        self.assertIsNone(self.check())

    def test_induction_and_refutation_are_both_required(self):
        for a, b in (
            ("else 0", "else 4"),
            ("=> 3", "=> 13"),
            (" > 3 +", " > 3 -"),
            ("score rest wanted", "score rest head"),
            ("score row target", "score row 0"),
            ("wanted head", "wanted (head + 1)"),
            ("length row", "length (target :: row)"),
            ("score row target", "let target := 0 in score row target"),
        ):
            with self.subTest(edit=b):
                self.assertIsNone(self.check(SOURCE.replace(a, b)))

    def test_contract_scope_and_exact_frame(self):
        for side, a, b in (
            (self.pre, "accepted(w", "accepted(p"),
            (self.post, "accepted(r", "accepted(n"),
            (self.post, "n, xs", "n, ys"),
            (self.post, "r, xs)", "r, xs); r > 0"),
        ):
            with self.subTest(edit=b):
                old = side["text"]
                side["text"] = old.replace(a, b)
                self.assertIsNone(self.check())
                side["text"] = old
        self.contract["require"].append(self.pre)
        self.assertIsNone(self.check())

    def test_shadowing(self):
        self.assertIsNone(self.check(SOURCE.replace("head", "wanted")))
        self.assertIsNone(self.check("Definition length := 0.\n" + SOURCE))
        self.contract["with"].append({"symbol": "accepted", "type": "Z"})
        self.assertIsNone(self.check())
