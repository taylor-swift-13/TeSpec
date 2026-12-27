"""Evaluate fresh, anonymous-to-the-backend declarations on finite values."""

import unittest

import z3

from spectest.contract_folds import Folds, comparison_evidence
from spectest.heap_encoding import Expressions, Unsupported

TYPES = {"word": (("Blank", ()), ("Push", ("Z", "word")))}
BLANK = {"ctor": "Blank", "args": []}


def push(n, rest=BLANK):
    return {"ctor": "Push", "args": [n, rest]}


def declarations(*commands, **options):
    return Folds({cmd.split()[1]: cmd for cmd in commands}, TYPES, **options)


class FoldsTest(unittest.TestCase):
    def test_section_argument_survives_recursive_call(self):
        f = declarations(
            "Fixpoint bump (s : word) : word := match s with "
            "| Blank => Blank | Push d rest => Push (d + step) (bump rest) end",
            "Fixpoint cost (s : word) : Z := match s with "
            "| Blank => 0 | Push d rest => d + cost rest end",
            sections={"bump": ("step",)},
        )
        v = f.apply("bump", [-2, push("(8)", push("1"))])
        self.assertEqual(v, push(6, push(-1)))
        self.assertEqual(f.apply("cost", [v]), 5)

    def test_nested_match_and_lambda(self):
        f = declarations(
            "Fixpoint suffix (s : word) {struct s} : word -> word := match s with "
            "| Blank => fun (other : word) => other "
            "| Push d rest => fun other => match rest with "
            "| Blank => Push d other | Push _ _ => suffix rest other end end",
        )
        self.assertEqual(
            f.apply("suffix", [push(9, push(1)), push(2)]), push(1, push(2))
        )
        self.assertEqual(f.apply("suffix", [BLANK, BLANK]), BLANK)

    def test_verified_comparison_cases_only(self):
        cmd = (
            "Definition rank (a b : Z) : Z := match C.dec a b with "
            "| Lower => -1 | Same => 0 | Higher => 1 end"
        )
        self.assertEqual(comparison_evidence(["Module C", "End C"], None), {})
        with self.assertRaises(Unsupported):
            declarations(cmd).apply("rank", [0, 1])
        f = declarations(cmd, comparisons={"C.dec": ("Lower", "Same", "Higher")})
        for v in [-1, 0, 1]:
            self.assertEqual(f.apply("rank", [v, 0]), v)
        with self.assertRaises(Unsupported):
            f.apply("rank", ["a", "b"])

    def test_list_destruct_and_local_let(self):
        f = declarations(
            "Fixpoint combine (xs : list Z) : Z := match xs with | nil => 0 "
            "| x :: tail => let y := combine tail in "
            "if (x <? 0)%Z then y else x + y end",
            "Definition at_pos (n : Z)(xs : list Z) : Z := Znth n xs (-1)",
        )
        self.assertEqual(f.apply("combine", [[1, -2, 3]]), 4)
        self.assertEqual(f.apply("at_pos", [1, [4, 7]]), 7)
        self.assertEqual(f.apply("at_pos", [2, [4, 7]]), -1)
        with self.assertRaises(Unsupported):
            f.apply("combine", [["x"]])

    def test_inductive_rules_are_disjunctive_and_recursive(self):
        f = declarations(
            r"Inductive accepts : word -> Prop := | empty : accepts Blank "
            r"| small : forall (v: Z) (r: word), 0 <= v < 3 -> accepts r -> accepts (Push v r) "
            r"| last : forall v, 7 <= v /\ v <= 9 -> accepts (Push v Blank)"
        )
        self.assertTrue(f.has("accepts"))
        self.assertIs(f.apply("accepts", [push(1, push(8))]), True)
        self.assertIs(f.apply("accepts", [push(8, push(1))]), False)
        self.assertIs(f.apply("accepts", [push(10)]), False)
        rendered = f.apply("accepts", [push("sym")])
        expressions = Expressions()
        guard = expressions.parse(rendered)
        x = expressions.variables["sym"]
        expected = z3.Or(z3.And(0 <= x, x < 3), z3.And(7 <= x, x <= 9))
        solver = z3.Solver()
        solver.add(guard != expected)
        self.assertEqual(solver.check(), z3.unsat)

    def test_constructed_list_and_natural_length(self):
        f = declarations(
            "Fixpoint digits (s : word) : list Z := match s with "
            "| Blank => nil | Push d rest => d :: digits rest end",
            "Definition width (s : word) : Z := Z.of_nat (List.length (digits s))",
            "Definition width_after_drop (xs : list Z) : Z := "
            "Z.of_nat (List.length xs - 4 + 3)",
        )
        self.assertEqual(f.apply("digits", [push(1, push(2))]), [1, 2])
        self.assertEqual(f.apply("width", [push(1, push(2))]), 2)
        # nat subtraction saturates. It cannot be evaluated as subtraction in Z.
        with self.assertRaises(Unsupported):
            f.apply("width_after_drop", [[1]])

    def test_wrong_sort_is_not_an_unmatched_introduction_rule(self):
        cmd = "Inductive marked : word -> Prop := | base : marked Blank"
        f = Folds({"marked": cmd}, {**TYPES, "other": (("Empty", ()),)})
        with self.assertRaises(Unsupported):
            f.apply("marked", [{"ctor": "Empty", "args": []}])

    def test_truncating_integer_quotient_and_remainder(self):
        f = declarations(
            "Definition quotient (a b : Z) : Z := a ÷ b",
            "Definition remainder (a b : Z) : Z := a % b",
        )
        self.assertEqual(f.apply("quotient", [-7, 3]), -2)
        self.assertEqual(f.apply("remainder", [-7, 3]), -1)
        with self.assertRaises(Unsupported):
            f.apply("quotient", [1, 0])

    def test_open_prefix_operands_are_not_split_as_infix_terms(self):
        for ty, expr in (
            ("Prop", r"0 = 1 /\ if Z.eqb x 0 then True else False \/ True"),
            ("Z", "x * if Z.eqb x 0 then 5 else 3 + 1"),
            ("Z", "x * let y := 3 in y + 1"),
            ("Z", "x * match Blank with | Blank => 1 + 2 | Push y _ => y end"),
            ("Z", "x * -if Z.eqb x 0 then 5 else 3 + 1"),
            ("Z", "if Z.eqb x 0 then if Z.eqb x 1 then 0 else 1 else 2"),
            ("Z", "let y := let z := x in z + 1 in y * x"),
        ):
            f = declarations(f"Definition check (x : Z) : {ty} := {expr}")
            with (
                self.subTest(expr=expr),
                self.assertRaisesRegex(Unsupported, "ambiguous_fold_precedence"),
            ):
                f.apply("check", [4])

    def test_parentheses_and_leading_prefixes_have_distinct_scopes(self):
        f = declarations(
            "Definition scale (x : Z) : Z := x * (if Z.eqb x 0 then 5 else 3 + 1)",
            "Definition add (x : Z) : Z := x * (if Z.eqb x 0 then 5 else 3) + 1",
            "Definition local (x : Z) : Z := x * (let y := 3 in y + 1)",
            r"Definition both (x : Z) : Prop := 0 = 1 /\ (if Z.eqb x 0 then True else False \/ True)",
            r"Definition either (x : Z) : Prop := 0 = 1 /\ (if Z.eqb x 0 then True else False) \/ True",
            "Definition nested (x : Z) : Z := if Z.eqb x 4 then (if Z.eqb x 1 then 0 else 1) else 2",
        )
        self.assertEqual(f.apply("scale", [4]), 16)
        self.assertEqual(f.apply("add", [4]), 13)
        self.assertEqual(f.apply("local", [4]), 16)
        self.assertIs(f.apply("both", [4]), False)
        self.assertIs(f.apply("either", [4]), True)
        self.assertEqual(f.apply("nested", [4]), 1)

    def test_unknown_rules_do_not_imply_false(self):
        for rule in (
            "forall x, mystery x -> accepts Blank",
            "forall x, accepts (unresolved x)",
            "mystery -> accepts Blank",
        ):
            f = declarations(
                f"Inductive accepts : word -> Prop := | from_unknown : {rule}"
            )
            with self.subTest(rule=rule), self.assertRaises(Unsupported):
                f.apply("accepts", [BLANK])

    def test_only_selected_arm_requires_a_supported_body(self):
        f = declarations(
            "Definition front (s : word) : Z := match s with "
            "| Blank => opaque | Push d _ => d end"
        )
        self.assertEqual(f.apply("front", [push(8)]), 8)
        with self.assertRaises(Unsupported):
            f.apply("front", [BLANK])
        with self.assertRaises(Unsupported):
            f.apply("front", [{"ctor": "Push", "args": [1]}])

    def test_budget_and_shadowing_fail_closed(self):
        for cmd in (
            "Fixpoint reject (s : word) : Z := reject s",
            "Definition reject (s : word) : Z := match s with | Unknown => 1 | _ => 0 end",
            "Definition reject (s : word) : Z := match s with | Push s _ => s | _ => 0 end",
        ):
            with self.subTest(cmd=cmd), self.assertRaises(Unsupported):
                declarations(cmd).apply("reject", [push(2)])
