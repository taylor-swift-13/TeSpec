"""Replay one visible transition against every legal logical input."""

import os
import unittest

from spectest.errors import JobError
from tests import test_contract_domain as domains


def trace(name, result, *, args=None, before=(), after=()):
    return {
        "id": name,
        "check": "execution",
        "args": args or {},
        "memory": list(before),
        "outcome": {"return": result, "memory": list(after)},
    }


@unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires QCP contract export")
class ExecutionTests(unittest.TestCase):
    setUp = domains.DeclarationTests.setUp
    run_checks = domains.DeclarationTests.run_checks

    def test_a_convenient_binding_does_not_certify_the_execution(self):
        code = """int f(int x) /*@ With v Require x <= v && v <= x+1 && emp
          Ensure __return == v && emp */;"""
        point = trace("observed", 4, args={"x": 4})
        member = dict(point, id="member")
        del member["check"]
        a, b = self.run_checks(code, member, point)
        self.assertEqual([a["status"], b["status"]], ["PASS", "FAIL"])
        self.assertEqual(b["witness"]["values"], {"v": 5})

    def test_each_binding_gets_its_own_output_witness(self):
        code = """int f(int x) /*@ With v Require x <= v && v <= x+1 && emp
          Ensure exists k, k == v && __return == k-v && emp */;"""
        a, b = self.run_checks(
            code, trace("yes", 0, args={"x": 1}), trace("no", 2, args={"x": 1})
        )
        self.assertEqual([a["status"], b["status"]], ["PASS", "FAIL"])

    def test_exact_heaps_and_pointer_identity(self):
        code = """int *f(int *p) /*@ With v Require data_at(p,v)
          Ensure __return == p && data_at(__return,v+1) */;"""
        cell = {"address": 4096, "type": "int", "value": 9}
        post = dict(cell, value=10)
        args = {"args": {"p": 4096}, "before": [cell]}
        cases = self.run_checks(
            code,
            trace("ok", 4096, after=[post], **args),
            trace("stale", 4096, after=[cell], **args),
            trace("alias", 4100, after=[dict(post, address=4100)], **args),
            trace("missing", 4096, after=[], **args),
            trace("illegal", 4096, args=args["args"], after=[post]),
        )
        self.assertEqual(
            [r["status"] for r in cases],
            ["PASS", "FAIL", "FAIL", "FAIL", "INVALID_INPUT"],
        )

    def test_no_partial_transition_or_pinned_ghost(self):
        code = "void f(int x) /*@ With v Require v == x && emp Ensure emp */;"
        good = trace("void", None, args={"x": 2})
        for row in [
            dict(good, args={}),
            dict(good, values={"v": 2}),
            dict(good, outcome={"return": None}),
            dict(good, outcome={"memory": []}),
            {k: v for k, v in good.items() if k != "memory"},
        ]:
            with self.subTest(row=row), self.assertRaises(JobError):
                self.run_checks(code, row)
        self.assertEqual(self.run_checks(code, good)[0]["status"], "PASS")

    @unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION"), "requires Rocq")
    def test_readback_before_imported_relation(self):
        (self.root / "Graph.v").write_text("""
        From Coq Require Import ZArith List. Local Open Scope Z_scope.
        Definition graph (xs:list Z) (r:Z) := hd 0 xs + 2 = r.
        """)
        src = """/*@ Extern Coq (graph : list Z -> Z -> Prop) */
          /*@ Import Coq Require Import Graph */
          int f(int *p, int n)
          /*@ With xs Require n > 0 && IntArray::full(p,n,xs)
             Ensure graph(xs, __return) && IntArray::full(p,n,xs) */;"""
        cells = [
            {"address": 4100, "type": "int", "value": 7},
            {"address": 4096, "type": "int", "value": 4},
        ]
        state = {"args": {"p": 4096, "n": 2}, "before": cells, "after": cells}
        a, b = self.run_checks(src, trace("ok", 6, **state), trace("wrong", 9, **state))
        self.assertEqual(a.get("readback"), {"xs": [4, 7]}, str(a)[:600])
        self.assertEqual([a["status"], b["status"]], ["PASS", "FAIL"], str(a)[:600])
        self.assertEqual(b["witness"]["values"], a["readback"])

    def test_weakened_entry_does_not_choose_an_arbitrary_ghost(self):
        (self.root / "Graph.v").write_text("""
        From Coq Require Import ZArith.
        Definition graph (x r:Z) := r = x.
        """)
        src = """/*@ Extern Coq (graph : Z -> Z -> Prop) */
          /*@ Import Coq Require Import Graph */
          int f(int x)
          /*@ With v Require x <= v && emp Ensure graph(v, __return) && emp */;"""
        (r,) = self.run_checks(src, trace("open", 1, args={"x": 1}))
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertEqual(r["ground_attempt"], "nonfunctional_readback")
        self.assertNotIn("readback", r)

    def test_conflicting_readback_from_distinct_entry_branches(self):
        (self.root / "Graph.v").write_text("""
        From Coq Require Import ZArith.
        Definition graph (x r:Z) := r = x.
        """)
        src = """/*@ Extern Coq (graph : Z -> Z -> Prop) */
          /*@ Import Coq Require Import Graph */
          int f(int *p, int *q)
          /*@ With u v
              Require (data_at(p,u) * data_at(q,v)) || (data_at(p,v) * data_at(q,u))
              Ensure graph(u,__return) && emp */;"""
        cells = [
            {"address": 4100, "type": "int", "value": 7},
            {"address": 4096, "type": "int", "value": 4},
        ]
        (r,) = self.run_checks(
            src, trace("both", 4, args={"p": 4096, "q": 4100}, before=cells)
        )
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertEqual(r.get("ground_attempt"), "nonfunctional_readback")
        self.assertNotIn("readback", r)


class ExtractionTests(unittest.TestCase):
    def test_require_a_whole_observation_and_drop_logical_choices(self):
        from spectest.instance import NoInstance, execution_bind

        record = {
            "id": "observed",
            "architecture_bits": 32,
            "execution_strategy": "inline",
            "execution_completed": True,
            "arguments": {"x": 3},
            "bindings": {"v": 1},
            "instance": {
                "schema": "sac-concrete-instance/v1",
                "complete": True,
                "return_count": 1,
                "return_value": 0,
                "initial_memory": [{"address": 4, "type": "PTR", "value": 0}],
                "final_memory": [],
            },
        }
        self.assertEqual(
            execution_bind(record),
            trace(
                "observed",
                0,
                args={"x": 3},
                before=[{"address": 4, "type": "void*", "value": 0}],
            ),
        )
        for changed in [
            {"entry_only": True},
            {"complete": False},
            {"final_memory": None},
            {"return_count": 2},
        ]:
            with self.assertRaises(NoInstance):
                execution_bind(dict(record, instance=record["instance"] | changed))
