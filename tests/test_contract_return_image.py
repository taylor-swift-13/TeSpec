"""A return is observable independently of exit permissions or local witnesses."""

import os
import unittest

from spectest.contract_return_image import (
    anchor_request,
    projection,
    same_entry,
    _search,
)
from spectest.errors import JobError
from tests import test_contract_domain as domains


def request(name="check", answer=1, observe="integer", **kwargs):
    return (
        dict(
            id=name,
            check="unique_return",
            observe=observe,
            memory=[],
            outcome={"return": answer},
        )
        | kwargs
    )


class ProjectionTests(unittest.TestCase):
    def test_weakening_keeps_every_alternative(self):
        def arm(fact):
            return dict(text=f"PROP[{fact}] LOCAL[] SEP[]", exists=[])

        c = {
            "result": "r",
            "args": [],
            "with": [],
            "ensure": [arm("r == 4"), arm("r == 7")],
        }
        b = dict(args={}, values={})
        rel = projection(c, b, {})
        self.assertIn(r"\/", rel)
        self.assertIn("= 7", rel)
        c["ensure"].append(arm("opaque(r)"))
        with self.assertRaisesRegex(ValueError, "unconstrained"):
            projection(c, b, {})

    def test_no_restrictions_on_the_exit(self):
        for bad in (
            dict(expect="reject"),
            dict(outcome={"return": 1, "memory": []}),
            dict(observe="guess"),
            dict(outcome={"return": True}),
        ):
            with self.assertRaises(JobError):
                anchor_request(request() | bad)

    def test_no_exclusion_by_failed_search_or_different_snapshot(self):
        w = dict(return_value=1, args={}, values={}, initial_bytes=[[1, 2]])
        rec = dict(bind=request(), id="check", image={"integer": "UNKNOWN"}, witness=w)

        def replay(binds, stage):
            for b in binds:
                if stage == "bounds":
                    yield dict(status="UNKNOWN")
                else:
                    yield dict(
                        status="PASS",
                        relation="ADMITTED",
                        witness=w
                        | dict(
                            initial_bytes=[[1, 3]], return_value=b["outcome"]["return"]
                        ),
                    )

        _search([rec], replay)
        self.assertEqual(rec["image"], {"integer": "UNKNOWN"})
        self.assertNotIn("alternative", rec)
        self.assertFalse(same_entry(w, w | dict(values={"x": 2})))


@unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires QCP contract export")
class ReturnTests(unittest.TestCase):
    setUp = domains.DeclarationTests.setUp
    run_checks = domains.DeclarationTests.run_checks

    def test_unbounded_distance_and_second_branch(self):
        code = """int f(void) /*@ Require emp Ensure (__return == 1 && emp) || (__return == 54321 && emp) */;"""
        raw, truth, invalid, ordinary = self.run_checks(
            code,
            request(),
            request("client", observe="truth"),
            request("invalid", 0),
            dict(id="plain", outcome={"return": 1}),
        )
        self.assertEqual(
            [r["status"] for r in (raw, truth, invalid, ordinary)],
            ["FAIL", "PASS", "INVALID_INPUT", "PASS"],
        )
        for r in raw, truth:
            self.assertEqual(r["alternative"]["return_value"], 54321)
            self.assertEqual(r["image"]["integer"], "MULTIPLE")
        self.assertEqual(truth["image"]["truth"], "UNIQUE")
        self.assertNotIn("image", ordinary)

    def test_arbitrary_final_cells_and_locals(self):
        code = """int f(int *p) /*@ Require *p == 2 Ensure exists n, __return == 1 && data_at(p, int, n) */;"""
        fixed = request(
            args={"p": 4096}, memory=[{"type": "int", "address": 4096, "value": 2}]
        )
        partial = request("open", args={"p": 4096})
        del partial["memory"]
        yes, no = self.run_checks(code, fixed, partial)
        self.assertEqual(yes["image"], {"integer": "UNIQUE"})
        self.assertEqual(no["status"], "UNKNOWN")

    def test_truth_collision_is_not_hidden_by_another_integer(self):
        code = """int f(void) /*@ Require emp Ensure 0 <= __return && __return <= 30 && emp */;"""
        [r] = self.run_checks(code, request(observe="truth"))
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(r["alternative"]["return_value"], 0)

    @unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION"), "requires Rocq")
    def test_closed_image_and_replayed_witness(self):
        (self.root / "Guard.v").write_text(r"""
        From Coq Require Import ZArith.
        Local Open Scope Z_scope.
        Definition view (n z : Z) := z <> 0 <-> exists j : Z, n = j * j.
        """)
        code = """/*@ Extern Coq (view : Z -> Z -> Prop) */
          /*@ Import Coq Require Import Guard */
          int f(int n) /*@ Require emp Ensure view(n, __return) && emp */;"""
        [r] = self.run_checks(code, request(observe="truth", args={"n": 16}))
        self.assertEqual(r["image"], {"integer": "MULTIPLE", "truth": "UNIQUE"})
        self.assertEqual(r["image_evidence"]["claims"][0]["observe"], "truth")
        self.assertTrue(same_entry(r["alternative"], r["witness"]))
        self.assertNotEqual(r["alternative"]["return_value"], 1)
