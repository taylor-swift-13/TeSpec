"""Structural induction with arbitrary sequence lengths and renamed functions."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from spectest.contract_branch import parse_branch
from spectest.contract_fold_range import derive
from spectest.contract_terms import Terms
from spectest.finite_qcp_terms import prelude_terms

HEADER = """
Require Import Coq.ZArith.ZArith.
Require Import Coq.Lists.List.
Import ListNotations.
Local Open Scope Z_scope.
"""


def branch(facts, atoms=""):
    return parse_branch(f"PROP[{facts}]\nLOCAL[]\nSEP[{atoms}]")


def fold(name, initial, step):
    return f"""Fixpoint {name} (values : list Z) : Z :=
        match values with
        | [] => {initial}
        | key :: rest => {step}
        end."""


class FoldRangeTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)
        self.layout = {"kind": "basic", "name": "int"}
        self.contract = {
            "args": [
                {"symbol": x, "layout": self.layout, "type": "Z"} for x in ("n", "x")
            ],
            "with": [{"symbol": "xs", "type": "list(Z )"}],
            "return_binder": {"symbol": "r", "type": "Z"},
            "result": "r",
            "return_layout": self.layout,
        }
        self.pre = branch(
            "0 <= n; n < 100; forall (i : Z), ((0 <= i) && (i < n)) -> ((-10 <= xs[i]) && (xs[i] < 100))",
            "IntArray.full (x, n, xs)",
        )

    def check(self, term, library=None, pre=None):
        if library:
            (self.folder / "LogicTest.v").write_text(HEADER + library)
        rules = Terms(
            {},
            ["LogicTest"] if library else [],
            self.folder / "main.c",
            SimpleNamespace(qcip_root=self.folder, include_dirs=()),
            {},
        )
        token = prelude_terms.set(not library)
        try:
            return derive(self.contract, rules, pre or self.pre, branch("r == " + term))
        finally:
            prelude_terms.reset(token)

    def test_renamed_signed_increments_and_shifted_base(self):
        program = fold("weight", "11", "weight rest - (3 * key)")
        proof = self.check("weight(xs)", program)
        self.assertEqual(proof["induction"], "scaled_increment")
        self.assertIn("LogicTest", proof["definitions"])
        self.assertIsNone(
            self.check(
                "weight(xs)", fold("weight", "11", "weight rest + (1000000000 * key)")
            )
        )
        self.assertIsNone(
            self.check("weight(xs)", fold("weight", "2147483648", "weight rest - 20"))
        )

    def test_nonconstant_increment_and_symbolic_length(self):
        program = fold(
            "bounded", "0", "(if Z_gt_le_dec key 0 then 1 else 0) + bounded rest"
        )
        pre = branch("Zlength{Z}(xs) <= INT_MAX")
        self.assertIsNotNone(self.check("bounded(xs)", program, pre))
        self.assertIsNone(self.check("bounded(xs)", program, branch("")))

    def test_no_assumption_about_the_accumulator(self):
        program = fold("amplify", "1", "2 * amplify rest")
        self.assertIsNone(self.check("amplify(xs)", program))

    def test_library_combinator_must_be_unshadowed(self):
        program = "Definition total (s : list Z) : Z := fold_right Z.add 7 s."
        self.assertIsNotNone(self.check("total(xs)", program))
        self.assertIsNone(self.check("total(xs)", program, branch("")))
        self.assertIsNone(
            self.check("total(xs)", "Definition fold_right := 3. " + program)
        )

    def test_whole_domain_of_positions_must_be_covered(self):
        program = fold("measure", "0", "key + measure rest")
        for end in ("n - 1", "n"):
            facts = f"n == 2; forall (i : Z), ((0 <= i) && (i < {end})) -> (xs[i] == 1)"
            ans = self.check(
                "measure(xs)", program, branch(facts, "IntArray.full (x, n, xs)")
            )
            self.assertEqual(ans is not None, end == "n")
        self.assertIsNone(self.check("measure(xs)", program, branch(facts)))

    def test_unresolved_shadowed_and_wrong_argument(self):
        self.assertIsNone(self.check("phantom(xs)"))
        self.assertIsNone(self.check("f(xs)", fold("f", "0", "key + f values")))
        self.assertIsNone(
            self.check("f(xs)", fold("f", "0", "let rest := nil in f rest"))
        )
        self.assertIsNone(self.check("f(xs)", fold("f", "0", "f rest + unrelated")))

    def test_signed_magnitude_needs_boundary_exclusion(self):
        for expr in ("Zgcd(n, x)", "Z.abs(n)", "Zabs(x)"):
            self.assertIsNone(self.check(expr, pre=branch("")))
            self.assertIsNotNone(
                self.check(expr, pre=branch("INT_MIN < n; INT_MIN < x"))
            )

    def test_quotient_ranger_handles_unknown_sign_and_zero(self):
        library = """Definition ratio (a b : Z) :=
            if Z.eq_dec b 0 then 0 else let c := a ÷ b in
            if Z_lt_ge_dec c 0 then 0 else c."""
        self.assertIsNone(self.check("ratio(x, n)", library, branch("")))
        self.assertIsNotNone(self.check("ratio(x, n)", library, branch("INT_MIN < x")))

    def test_length_is_typed_and_unshadowed(self):
        length = "Zlength{Z}(xs)"
        bounded = branch(length + " < INT_MAX")
        self.assertIsNotNone(self.check(length, pre=bounded))
        self.assertIsNone(self.check("Zlength(xs)", pre=bounded))
        self.assertIsNone(self.check(length, pre=branch("Zlength(xs) < INT_MAX")))
        shadow = "Definition Zlength (x : list Z) : Z := -2147483649."
        self.assertIsNone(
            self.check("Zlength(xs)", shadow, branch("Zlength(xs) < INT_MAX"))
        )
        self.assertIsNone(self.check(length, shadow, bounded))
        self.assertIsNone(
            self.check(length, "Lemma Zlength : True. Proof. exact I. Qed.", bounded)
        )
        self.assertIsNone(self.check(length, "Axiom Zlength : list Z -> Z.", bounded))

    def test_fully_qualified_integer_bounds(self):
        self.contract["return_layout"] = {"kind": "basic", "name": "unsigned_char"}

        def probe(body):
            return self.check(
                "limit(x, n)",
                f"Definition limit (a b : Z) : Z := {body}.",
                branch(""),
            )

        self.assertIsNotNone(probe("Z.min 255 (Z.max 0 (a + b))"))
        self.assertIsNotNone(probe("Z.max (Z.min 255 (a * b)) 0"))
        for body in (
            "Z.min 256 (Z.max 0 a)",
            "Z.max (-1) (Z.min 255 b)",
            "Z.max 255 (Z.min 0 a) + 1",
            "min 255 (Z.max 0 a)",
            "Z.min 255 (Z.max 0 unknown)",
        ):
            with self.subTest(body=body):
                self.assertIsNone(probe(body))
