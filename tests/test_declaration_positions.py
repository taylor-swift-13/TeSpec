"""Comments preceding a declaration must not absorb it into an example call."""

import unittest

from spectest.core import JobError, _code_positions, _function_specs


class DeclarationPositions(unittest.TestCase):
    def test_prose_cannot_capture_header(self):
        real = "/*@ With x Require a == x Ensure __return == x */"
        for prefix in (
            "/* >>> next(2) returns 3 \n */",
            "// next(x) and next(y) \n",
            'const char *s = "/* next(x) */";',
            '/* next( x ; next("]") */',
            "void test(void) { if (next(1)) {} }",
        ):
            with self.subTest(prefix=prefix):
                src = (
                    prefix
                    + "\n/*@ Import Coq Require Import B */\nint next(int a)\n"
                    + real
                    + ";"
                )
                [s] = _function_specs(src, "next")
                self.assertEqual(s.parameters, "int a")
                self.assertEqual(src[s.start : s.end], real)
                self.assertEqual(len(_code_positions(src)), len(src))

    def test_nested_declarator_and_adjacent_contracts(self):
        src = """int map(int (*f)(int /* ) */), int n)
        /*@ weak Require n > 0 Ensure __return > 0 */
        // map(n) is an example
        /*@ strong <= weak Require n > 0 Ensure __return == n */
        { return f(n); }"""
        a, b = _function_specs(src, "map")
        self.assertEqual((a.name, b.name, b.derived_by), ("weak", "strong", "weak"))
        self.assertIn("(*f)(int", a.parameters)
        self.assertTrue(src[b.start : b.end].startswith("/*@ strong"))

    def test_string_comment_and_partial_marker(self):
        self.assertEqual(
            _function_specs('char *s="next(1) /*@ Require 1 Ensure 1 */;";', "next"), []
        )
        with self.assertRaisesRegex(JobError, "no Ensure"):
            _function_specs("int next(void) /*@ Require 1 */;", "next")
        with self.assertRaises(JobError):
            _function_specs("int next(void);", "next(")
