"""Resource effects of renamed positive relation terms."""

import unittest

from spectest.contract_relational_image import Relations


class ImageTests(unittest.TestCase):
    def test_loop_uses_decreasing_columns_and_checks_multiplicity(self):
        defs = [
            "Definition stage : list Z * list Z -> MONAD (CntOrBrk (list Z * list Z) (list Z)) := fun '(xs,acc) => match xs with | nil => return (by_break acc) | h :: t => return (by_continue (t, h :: acc)) end",
            "Definition step xs := repeat_break stage (xs,nil)",
        ]
        self.assertEqual(
            Relations(defs).prove("step", 1, 1)["ranks"], {"stage": [1, 0]}
        )
        for src, dst in [
            ("t, h :: acc", "xs, acc"),
            ("h :: acc", "acc"),
            ("h :: acc", "h :: h :: acc"),
            ("nil => return (by_break acc) | ", ""),
        ]:
            with self.assertRaises((ValueError, StopIteration)):
                Relations([s.replace(src, dst) for s in defs]).prove("step", 1, 1)

    def test_guarded_choices_must_cover_the_domain(self):
        branch = "Definition choose x y := match x, y with | nil, _ => return y | _, nil => return x | a :: l, b :: r => choice (test' (a <= b);; return (x ++ y)) (test' (b <= a);; return (y ++ x)) end"
        Relations([branch]).prove("choose", 2, 1)
        for bad in [
            branch.replace("b <= a", "a <= b"),
            branch.replace("y ++ x", "x ++ x"),
        ]:
            with self.assertRaises(ValueError):
                Relations([bad]).prove("choose", 2, 1)

    def test_loop_control_is_observed_only_at_the_end_of_a_step(self):
        stage = "Definition stage : list Z -> MONAD (CntOrBrk (list Z) (list Z)) := fun xs => "
        step = "Definition step xs := repeat_break stage xs"
        Relations([stage + "tmp <- return xs ;; return (by_break tmp)", step]).prove(
            "step", 1, 1
        )
        for bad in [
            "tmp <- return (by_break xs) ;; return (by_break tmp)",
            "tmp <- return xs ;; return tmp",
            "tmp <- return xs ;; untagged tmp",
        ]:
            with self.assertRaises(ValueError):
                Relations(
                    ["Definition untagged xs := return xs", stage + bad, step]
                ).prove("step", 1, 1)

    def test_loop_rejects_shadowing_of_helper_and_primitives(self):
        stage = "Definition stage : list Z -> MONAD (CntOrBrk (list Z) (list Z)) := fun xs => return (by_break xs)"
        step = "Definition step xs := repeat_break stage xs"
        for defs in [
            [stage, step.replace("xs", "stage")],
            [stage.replace("xs", "by_break"), step],
            [
                "Definition step xs := match xs with | nil => return nil | return :: t => return (return :: t) end"
            ],
        ]:
            with self.assertRaises(ValueError):
                Relations(defs).prove("step", 1, 1)

    def test_structural_equation_and_inductive_balance(self):
        defs = [
            "Definition rotate : list Z * list Z -> MONAD (list Z * list Z) := fun '(u,v) => return (v,u)",
            "Definition F (k : list Z -> MONAD (list Z * list Z)) : list Z -> MONAD (list Z * list Z) := fun s => match s with | nil => return (nil,nil) | a :: b => '(x,y) <- k b ;; rotate (x, a :: y) end",
            "Definition cut := Lfix F",
            "Lemma unfold: cut == F cut",
            "Proof",
            "Qed",
        ]
        self.assertEqual(Relations(defs).prove("cut", 1, 2)["balances"], {"cut": [0]})
        for src, dst in [("k b", "k s"), ("Qed", "Admitted"), ("v,u", "u,u")]:
            with self.assertRaises((ValueError, StopIteration)):
                Relations([s.replace(src, dst) for s in defs]).prove("cut", 1, 2)

    def test_an_empty_relation_is_not_a_total_witness(self):
        with self.assertRaises(ValueError):
            Relations(["Definition impossible xs := fun _ _ _ => False"]).prove(
                "impossible", 1, 1
            )
