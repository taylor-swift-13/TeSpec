"""Only syntax can be shared between exact, symbolic and projected checks."""

import unittest
from dataclasses import FrozenInstanceError
from unittest.mock import patch

from spectest import qcp_import as qcp
from spectest.contract_branch import checked_branch, parse_branch
from spectest.contract_terms import _shape_equalities
from spectest.heap_encoding import Unsupported

TEXT = "  EX a b\nEX c\nPROP[f(a, g(b, c)); c == xs[a]]  LOCAL[ ] SEP[p(a, g(b, c)); q(c)]\n"


def item(text, *names):
    return {"text": text, "exists": [{"symbol": x, "type": "Z"} for x in names]}


class BranchTests(unittest.TestCase):
    def test_spans_and_order(self):
        branch = checked_branch(item(TEXT, "a", "b", "c"))
        self.assertEqual(branch.match[0], TEXT)
        self.assertEqual(branch.names, ("a", "b", "c"))
        lo, hi = branch.match.span("pure")
        self.assertEqual(TEXT[lo:hi], "; ".join(branch.facts))
        self.assertEqual(
            tuple(branch.calls()),
            (
                ("p(a, g(b, c))", "p", ("a", "g(b, c)")),
                ("q(c)", "q", ("c",)),
            ),
        )
        with self.assertRaises(FrozenInstanceError):
            branch.names = ()

    def test_cached_syntax_still_rechecks_metadata(self):
        text = "EX x y\nPROP[x == y] LOCAL[] SEP[test(y, x)]"
        first = checked_branch(item(text, "x", "y"))
        self.assertEqual(first.facts, ("x == y",))
        self.assertEqual(next(first.calls())[2], ("y", "x"))
        with (
            patch.object(qcp, "assertion_parts", wraps=qcp.assertion_parts) as parser,
            patch.object(qcp, "split_top", wraps=qcp.split_top) as split,
        ):
            branch = checked_branch(item(text, "x", "y"))
            self.assertIs(branch, first)
            self.assertEqual(branch.facts, first.facts)
            self.assertEqual(tuple(branch.calls()), tuple(first.calls()))
            parser.assert_not_called()
            split.assert_not_called()
        with self.assertRaisesRegex(Unsupported, "unmatched_existential_symbols"):
            checked_branch(item(text, "y", "x"))
        with self.assertRaisesRegex(Unsupported, "bad_metadata"):
            checked_branch(item(text, "x"), "open", "bad_metadata")

    def test_opaque_field_does_not_poison_independent_projection(self):
        text = "PROP[x > 1] LOCAL[Temp p x] SEP[wrong(]"
        p = parse_branch(text, closed=False)
        self.assertEqual(p.facts, ("x > 1",))
        with self.assertRaisesRegex(Unsupported, "nonclosed_contract_assertion"):
            parse_branch(text)
        with self.assertRaisesRegex(Unsupported, "unbalanced_parentheses"):
            list(p.calls())

    def test_dnf_and_trailing_fragments(self):
        with self.assertRaisesRegex(Unsupported, "multi"):
            parse_branch(TEXT + TEXT, "multi")
        with self.assertRaisesRegex(Unsupported, "unsupported_assertion_format"):
            parse_branch(TEXT + "extra")
        with self.assertRaisesRegex(Unsupported, "missing_assertion"):
            parse_branch([])
        with self.assertRaisesRegex(Unsupported, "trailing_separator"):
            _ = parse_branch("PROP[x;] LOCAL[] SEP[]").facts

    def test_specialization_cannot_mutate_the_cache(self):
        text = "EX k\nPROP[] LOCAL[] SEP[IntArray.full(buf, k, xs)]"
        branch = parse_branch(text)
        for n in (2, 0, 4):
            output = _shape_equalities(text, branch, item(text, "k"), {"xs": ["0"] * n})
            self.assertEqual(parse_branch(output).facts, (f"k == {n}",))
            self.assertEqual(branch.atoms, ("IntArray.full(buf, k, xs)",))
