"""Negative checks for the quantified image rule, independent of the corpus."""

import unittest
from types import SimpleNamespace

import z3

from spectest.contract_guarded_fold import _rows, _Step
from spectest.contract_image import common
from spectest.contract_inductive import Environment
from spectest.contract_sequence_image import _fold, _fold_size
from spectest.contract_state_effect import Effects
from spectest.contract_synthesis import Arm
from spectest.heap_encoding import Unsupported


class ImageTests(unittest.TestCase):
    def test_guarded_child(self):
        def check(premises):
            e = Environment()
            for command in [
                "Inductive word : Type := | Done : Z -> word | More : word -> word",
                "Fixpoint score (w : word) : Z := match w with | Done a => a | More w0 => - (score w0) end",
                "Inductive legal : word -> Prop := | base : forall v, INT_MIN <= v -> v <= INT_MAX -> legal (Done v) | step : forall x, "
                + premises
                + "legal (More x)",
            ]:
                e.declare(command, {})
            for row in _rows(e, "word"):
                _Step(
                    e, "word", "legal", "score", {"kind": "basic", "name": "int"}
                ).check(row, [])

        check("legal x -> score x <> INT_MIN -> ")
        for missing in ["legal x -> ", "score x <> INT_MIN -> "]:
            with self.assertRaisesRegex(Unsupported, "unbounded_fold_branch"):
                check(missing)

    def test_constructor_product(self):
        e = Environment()
        e.declare("Inductive flag : Type := | One | Two | Three", {})
        e.declare(
            "Inductive data : Type := | Tip | Fork : flag -> data -> flag -> data", {}
        )
        rows = list(_rows(e, "data"))
        self.assertEqual(len(rows), 10)
        self.assertEqual(
            len(
                {
                    (r["args"][0]["ctor"], r["args"][2]["ctor"])
                    for r in rows
                    if r["args"]
                }
            ),
            9,
        )

    def test_witness_bounds_cannot_justify_their_own_domain(self):
        n = z3.Int("count")
        arm = SimpleNamespace(guards=[n >= 1])
        arm.entails = lambda *xs: Arm.entails(arm, *xs)
        with self.assertRaisesRegex(Unsupported, "empty_tail"):
            _fold_size(arm, n, None)
        self.assertEqual(len(arm.guards), 1)
        k = _fold_size(arm, n, "prefix")
        self.assertTrue(arm.entails(k >= 2, k <= n + 1))

    def test_fold_paths(self):
        def check(body):
            return _fold(
                [
                    "Fixpoint push (v : A) (s : list A) : list A := " + body,
                    "Fixpoint reduce (u : list A) : list A := match u with | h :: t => push h (reduce t) | nil => nil end",
                ],
                "reduce",
                "A",
            )

        self.assertEqual(
            check("match s with | h :: t => v :: h :: t | _ => v :: nil end")["paths"],
            2,
        )
        for invalid in (
            "v :: v :: s",  # requires two cells at each step
            "v :: nil",  # drops a nonempty prefix
            "match s with | h :: nil => v :: h :: nil | _ => v :: nil end",
            "push v s",
            "q :: s",
        ):
            with self.subTest(invalid), self.assertRaises(ValueError):
                check(invalid)

    def test_total_loop(self):
        def check(test="~ check h", update="t"):
            proc = (
                "Definition act (z : unit) : program (list A) (CntOrBrk unit unit) := "
                "xs <- get' id ;; match xs with | h :: b :: t => "
                "choice (assume!! (check h) ;; ret (by_break tt)) "
                f"(assume!! ({test}) ;; update' (fun _ => b :: {update}) ;; ret (by_continue tt)) "
                "| _ => ret (by_break tt) end"
            )
            engine = Effects({"act": proc})
            n = z3.Int("n")
            facts = [n > 0]
            _, size = engine.run(
                "repeat_break (fun _ => act z) tt", {"z": object()}, n, facts
            )
            s = z3.Solver()
            s.add(*facts, z3.Or(size < 1, size > n))
            self.assertEqual(s.check(), z3.unsat)

        check()
        with self.assertRaisesRegex(Unsupported, "unproved_descent"):
            check(update="xs")
        with self.assertRaisesRegex(Unsupported, "guards_not_complementary"):
            check(test="~ check b")

    def test_uniformity_required(self):
        image = {"uniform": False}
        choices = [{"image": image}]
        proof = {"decision": "synthesis", "cover": [{"alternatives": choices}]}
        record = {"bounds": {"relation": proof}}
        self.assertIsNone(common(record))
        image["uniform"] = True
        self.assertEqual(common(record)["image"], image)
        choices.append({"steps": ["private"]})
        self.assertIsNone(common(record))
