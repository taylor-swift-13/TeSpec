"""Infer With domains from direct argument positions, including nested terms."""

import unittest

from spectest.core import (
    BindCase,
    _extern_logic_signatures,
    _with_analysis,
    specialize_source,
)
from spectest.instance import propose


class LogicArgumentTypes(unittest.TestCase):
    def test_constructor_head_is_not_list_operand_of_outer_call(self):
        for term in (
            "app(xs, cons((v), nil))",
            "rev(app(cons(v, nil), xs))",
            "app((xs), (cons(v, nil)))",
        ):
            with self.subTest(term=term):
                text = f"With v xs Require 1 == 1 Ensure Permutation({term}, xs)"
                self.assertEqual(
                    _with_analysis(text).values, {"v": "Z", "xs": "list Z"}
                )

    def test_untyped_nested_argument_has_no_enclosing_hint(self):
        text = (
            "With x y zs Require emp Ensure increasing(app(cons(other(x, y), nil), zs))"
        )
        self.assertEqual(
            _with_analysis(text).values, {"x": None, "y": None, "zs": "list Z"}
        )

    def test_declared_domain_wins_over_monomorphic_defaults(self):
        sig = _extern_logic_signatures(
            "/*@ Extern Coq (Use : list (list Z) -> Prop) */"
        )
        text = "With xs Require Use(xs) Ensure rev(xs) == xs"
        self.assertEqual(_with_analysis(text, sig).values["xs"], "list (list Z)")

    def test_inferred_integer_survives_specialization(self):
        source = """
        void sample(int arg)
        /*@ With value (before: list Z)
            Require arg == value && emp
            Ensure app(before, cons(value, nil)) == before && emp */
        {}
        """
        case = BindCase("probe", {"arg": -17}, {"before": [3]}, {}, None, memory=[])
        bound, generated = propose(
            source, _extern_logic_signatures(source), "sample", case, 32
        )
        self.assertEqual(generated, ["value"])
        self.assertEqual(bound.values, {"value": -17, "before": [3]})
        text = specialize_source(source, "sample", bound.values)
        self.assertIn("value == (-17)", text)
