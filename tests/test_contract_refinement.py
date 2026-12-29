"""A universal safety query is independent of an anchor, totality and determinism."""

import ast
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from spectest.contract_refinement import request, replay_candidates, model_term
from spectest.errors import JobError
from tests import test_contract_domain as domains


def intent(expression):
    return dict(id="intent", check="refines", model=expression)


unique = dict(id="distinct", check="unique_return")
truth = unique | dict(id="bit", observe="truth")


class DomainScope(unittest.TestCase):
    def test_prevent_accidental_sampling(self):
        for b in [
            unique | dict(args={}),
            intent("result == 0") | dict(memory=[]),
            intent("result == other.result"),
            intent("result == before(0)"),
        ]:
            with self.assertRaises(JobError):
                request(b)

    def test_boolean_model_uses_equivalence(self):
        pair = ast.parse("(arg.x >= 0) != (result < 0)", mode="eval").body
        self.assertIn("~ (((", model_term(pair, {"x": "v"}, "r"))
        self.assertIn("<->", model_term(pair, {"x": "v"}, "r"))

    def test_partial_replay_cannot_refute(self):
        r = dict(bind=unique, domain="all_logical_entries", spec=None, status="UNKNOWN")
        trial = ({}, {}, [], [0, 1])
        with (
            patch("spectest.contract_refinement.proposals", return_value=[trial]),
            patch(
                "spectest.contract_query.run",
                side_effect=[
                    dict(results=[dict(status="PASS", relation="ADMITTED")]),
                    dict(results=[dict(status="UNKNOWN")]),
                ],
            ),
        ):
            replay_candidates(
                {}, None, Path("."), {None: {"contract": {}}}, [r], 10, 10
            )
        self.assertEqual(r["status"], "UNKNOWN")


@unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires QCP contract export")
class DomainRefinement(unittest.TestCase):
    setUp = domains.DeclarationTests.setUp
    run_checks = domains.DeclarationTests.run_checks

    def test_unique_but_wrong_only_at_remote_input(self):
        code = """int f(int x) /*@ Require 0 <= x && x <= 900001 && emp
          Ensure (x != 900001 && __return == x && emp) ||
                 (x == 900001 && __return == 0 && emp) */;"""
        a, b = self.run_checks(code, unique, intent("result == arg.x"))
        self.assertEqual((a["status"], b["status"]), ("PASS", "FAIL"))
        self.assertEqual(b["witness"]["args"], {"x": 900001})
        self.assertEqual(b["witness"]["return_value"], 0)

    def test_integer_and_observation_are_different(self):
        code = """int f(int x) /*@ Require emp Ensure
           (__return == 7 && emp) || (__return == -4 && emp) */;"""
        a, b, c = self.run_checks(code, unique, truth, intent("result != 0"))
        self.assertEqual([r["status"] for r in (a, b, c)], ["FAIL", "PASS", "PASS"])

    def test_fresh_exit_locals_and_anchor_can_coexist(self):
        code = """int f(int x) /*@ Require 0 <= x && x < 20 && emp
          Ensure exists k, k >= 0 && k <= x && __return == k && emp */;"""
        fixed = unique | dict(
            id="fixed", args={"x": 0}, values={}, memory=[], outcome={"return": 0}
        )
        a, b, c = self.run_checks(code, unique, fixed, intent("0 <= result <= arg.x"))
        self.assertEqual([r["status"] for r in (a, b, c)], ["FAIL", "PASS", "PASS"])
        self.assertGreater(a["witness"]["args"]["x"], 0)

    @unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION"), "requires Rocq")
    def test_parametric_image_and_independent_bad_exit(self):
        (self.root / "Relation.v").write_text(r"""
        From Coq Require Import ZArith. Local Open Scope Z_scope.
        Definition graph (x r:Z) := r = x*x.
        """)
        src = """/*@ Extern Coq (graph : Z -> Z -> Prop) */
          /*@ Import Coq Require Import Relation */
          int f(int x) /*@ Require x >= 0 && emp Ensure graph(x, __return) && emp */;"""
        a, b, c = self.run_checks(
            src, unique, intent("result >= 0"), intent("result > 0") | dict(id="bad")
        )
        self.assertEqual([r["status"] for r in (a, b, c)], ["PASS", "PASS", "FAIL"])
        self.assertIn("forall", b["domain_evidence"]["claim"])
        self.assertEqual(c["witness"]["args"], {"x": 0})
