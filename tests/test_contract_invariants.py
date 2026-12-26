"""Check inductive transfer against concrete folds and deliberately weak relations."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import z3

from spectest.contract_quotient import Quotient
from spectest.contract_terms import Terms
from spectest.core import bundled_qcip_root
from tests.test_contract_library import CHAIN, HEADER, layout

FOLD = (
    HEADER
    + """
Fixpoint paint (a : Z) (xs : list Z) : Assertion :=
  match xs with
  | nil => a # Int |-> 1
  | v :: rest => a # Int |-> v ** paint (a + 4) rest
  end.
"""
)


class InvariantTests(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.config = SimpleNamespace(
            qcip_root=bundled_qcip_root(), include_dirs=[self.root]
        )

    def rules(self, body):
        (self.root / "Shapes.v").write_text(body)
        return Terms(layout(), ["Shapes"], self.root / "test.c", self.config, {})

    def test_fold_equation_matches_independent_expansions(self):
        for body in (FOLD, FOLD.replace("paint", "draw").replace("xs", "marks")):
            name = "draw" if "draw" in body else "paint"
            rules = self.rules(body)
            summary = rules.invariants.find(name)
            self.assertEqual(summary.affine, (4, 4))
            self.assertTrue(summary.rigid)
            red = rules.library().branch({})
            for n in range(10):
                [b] = red.apply(name, ["12", ("7",) * n], True, 0)
                self.assertEqual(
                    4 * len(b.cells), summary.affine[0] + n * summary.affine[1]
                )

    def test_independent_existential_breaks_key_but_preserves_size(self):
        summary = self.rules(CHAIN).invariants.find("chain")
        self.assertFalse(summary.rigid)
        self.assertEqual(summary.affine, (0, 8))
        x, n = z3.Ints("x n")
        formula = summary.constraints([x, z3.Int("seq")], n)
        for assumptions, result in [
            ((x == 0, n > 0), z3.unsat),
            ((n == 0, x != 0), z3.unsat),
            ((x > 0, n == 1), z3.sat),
            ((x == 0, n == 0), z3.sat),
        ]:
            solver = z3.Solver()
            solver.add(formula, *assumptions)
            self.assertEqual(solver.check(), result)

    def test_branching_recursion_uses_only_one_child_for_lower_bound(self):
        body = FOLD.replace(
            "paint (a + 4) rest", "paint (a + 4) rest ** paint (a + 32) rest"
        )
        summary = self.rules(body).invariants.find("paint")
        self.assertIsNone(summary.affine)
        self.assertEqual(summary.lower, (4, 4))
        stop = FOLD.replace("paint (a + 4) rest", "emp")
        summary = self.rules(stop).invariants.find("paint")
        self.assertIsNone(summary.affine)
        self.assertEqual(summary.lower, (4, 0))

    def test_the_recursive_argument_must_be_the_immediate_suffix(self):
        for body in (
            FOLD.replace("4) rest", "4) xs"),
            FOLD.replace("|-> v", "|-> (Zlength rest)"),
        ):
            self.assertIsNone(self.rules(body).invariants.find("paint"))

    def test_separation_sum_inversion_with_repeated_measure(self):
        rules = self.rules(FOLD)
        item = {"text": "PROP[]\nLOCAL[]\nSEP[paint(a,s); paint(b,s)]\n"}
        infer = rules.invariants.shape_from_observation
        self.assertEqual(len(infer(item, {"s": None}, [None] * 56)["s"]), 6)
        self.assertIsNone(infer(item, {"s": None}, [None] * 55))
        item["text"] = item["text"].replace("b,s", "b,t")
        self.assertEqual(
            infer(item, {"s": None, "t": None}, [None] * 56), {"s": None, "t": None}
        )

    def necessary(self, definition, atom, after=None):
        relation = Quotient({"p"}, {"s": None}, self.rules(definition))
        contract = {
            "return_type": "void",
            "return_binder": None,
            "result": None,
            "ensure": [{"exists": [], "text": f"PROP[]\nLOCAL[]\nSEP[{atom}]\n"}],
        }
        solver = z3.Solver()
        solver.add(
            relation.necessary(contract, "memory" if after is None else None, {}, after)
        )
        return solver.check()

    def test_unbounded_key_distinguishes_contents_from_cardinality(self):
        # The list is shared and has no bound. Both predicates have
        # affine sizes, but only one fixes the address at every step.
        self.assertEqual(self.necessary(FOLD, "paint(p,s)"), z3.unsat)
        self.assertEqual(self.necessary(CHAIN, "chain(p,s)"), z3.sat)
        self.assertEqual(self.necessary(FOLD, "paint(p,s); opaque(p)"), z3.sat)

    def test_unobserved_shape_excludes_impossible_size_and_uninitialized_byte(self):
        exact = dict.fromkeys(range(48), 0)
        self.assertEqual(self.necessary(CHAIN, "chain(p,s)", exact), z3.sat)
        self.assertEqual(self.necessary(CHAIN, "chain(p,s)", exact | {1: -1}), z3.unsat)
        self.assertEqual(
            self.necessary(CHAIN, "chain(p,s)", dict.fromkeys(range(44), 0)),
            z3.unsat,
        )

    def test_qualified_singletons_reject_ambiguity(self):
        (self.root / "Domain.v").write_text("Definition k : Z := 42.")
        rules = self.rules("Require Import Domain. Definition m : Z := Domain.k.")
        self.assertEqual(rules.integer("m"), 42)
        (self.root / "Other.v").write_text("Definition m : Z := 7.")
        rules = Terms(
            layout(), ["Shapes", "Other"], self.root / "test.c", self.config, {}
        )
        self.assertIsNone(rules.integer("m"))
