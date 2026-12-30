"""The statement is a separate specification. Only checked implications count."""

import os
import unittest

from spectest.contract_intent import (
    extract,
    evaluate,
    from_statement,
    graph_environment,
)
from spectest.errors import JobError
from tests import test_contract_domain as domains


def ask(text, **more):
    return dict(id="task", check="refines", statement=text) | more


SERIES = """Compute the value.
q(0) = 1
q(1) = 3
q(k) = q(k-1) + q(k-2)."""


class InterpretationTests(unittest.TestCase):
    def test_source_boundary(self):
        for suffix in ["## Reference Implementation\n", ">>> ", "```c\n", "Examples\n"]:
            self.assertIsNone(extract("Task\n" + suffix + "result = k * k.", ["k"])[0])
        self.assertIsNone(extract("Output = y * k.", ["k"])[0])
        self.assertIsNone(extract("Output = f(k).", ["k"])[0])
        self.assertIsNone(extract("Output = 1.5.", ["k"])[0])
        self.assertIsNone(extract("Output = 1. Otherwise output = 2.", ["k"])[0])
        self.assertIsNone(extract(SERIES + "\nq(k) = q(k-2).", ["k"])[0])
        self.assertIsNone(extract("Return a sum of arbitrary integers.", ["k"])[0])

    def test_complete_seeds_and_distinct_names(self):
        model, conflicts = extract(SERIES, ["k"])
        self.assertEqual(evaluate(model.formula, {"k": 4}), 11)
        self.assertFalse(conflicts)
        for invalid in ("q(0) = 2.7", "q(0) = -1", "q(2) = 1"):
            self.assertIsNone(extract(SERIES.replace("q(0) = 1", invalid), ["k"])[0])
        for s in [
            SERIES.replace("q(1) = 3", ""),
            SERIES.replace("k-2", "k-0"),
            SERIES.replace("k-1", "k-3"),
        ]:
            self.assertIsNone(extract(s, ["k"])[0])

    def test_full_answer_can_veto_a_passing_range(self):
        args = [dict(name="k", ctype="int32")]
        ex = dict(args={"k": 4}, result=10)
        with self.assertRaisesRegex(JobError, "contradicts"):
            from_statement(ask(SERIES, examples=[ex]), args)
        with self.assertRaises(JobError):
            from_statement(
                ask("Return the number of items.", model="result == 0"), args
            )
        with self.assertRaises(JobError):
            from_statement(
                ask(
                    "Return the number of items.",
                    examples=[dict(args={"m": 2}, result=2)],
                ),
                args,
            )

    def test_sum_only_with_identified_extent(self):
        text = "Return the sum of all elements."
        self.assertIsNone(extract(text, ["k_size"])[0])
        law, _ = extract(text, ["k_size"], ["k_size"])
        self.assertEqual(law.model, "arg.k_size != 0 or result == 0")
        self.assertEqual(law.kind, "necessary")

    def test_ordered_index_selection(self):
        text = (
            "Cube each value if its index is a multiple of 2. "
            "Square each element if its index is a multiple of 5 and not a multiple of 2. "
            "Leave the remaining entries unchanged. Return the sum of all elements."
        )
        law, _ = extract(text, ["xs_size"], ["xs_size"])
        data = {"xs": [-2, 1, -3, 1, 1, -3], "xs_size": 6}
        self.assertEqual(evaluate(law.formula, data), -8 + 1 - 27 + 1 + 1 + 9)
        vague = text.replace(" and not a multiple of 2", "")
        self.assertFalse(extract(vague, ["xs_size"], ["xs_size"])[0].formula)
        self.assertIsNone(evaluate(law.formula, data | dict(xs_size=7)))

    def test_same_contents_in_every_branch(self):
        def branch(s):
            return dict(
                exists=[], text=f"PROP[] LOCAL[] SEP[ IntArray.full (addr, len, {s}) ]"
            )

        c = dict(
            args=[dict(name="buf", symbol="addr"), dict(name="buf_size", symbol="len")],
            require=[branch("xs"), branch("xs")],
        )
        c["with"] = [dict(symbol=s, type="list(Z )") for s in ("xs", "ys")]
        formula = ("indexed sum", "buf", "buf_size", ((2, 2),))
        env = dict(addr="a", len="n", xs="input", ys="alt")
        self.assertEqual(graph_environment(formula, c, env)["buf"], "input")
        c["require"][1] = branch("ys")
        with self.assertRaises(ValueError):
            graph_environment(formula, c, env)

    def test_ordered_factors(self):
        for word, value in [("least", 3), ("greatest", 11)]:
            law, _ = extract(f"Compute the {word} prime divisor of size.", ["size"])
            self.assertEqual(evaluate(law.formula, {"size": 99}), value)

    def test_residue_and_selection(self):
        mod, _ = extract("Return 7^j modulo d.", ["j", "d"])
        self.assertEqual(evaluate(mod.formula, dict(j=3, d=11)), 2)
        self.assertIsNone(evaluate(mod.formula, dict(j=3, d=0)))
        choose, _ = extract(
            "Find the smallest odd integer in the interval [a,b]. Otherwise return -7.",
            ["a", "b"],
        )
        self.assertEqual(evaluate(choose.formula, dict(a=4, b=5)), 5)
        self.assertEqual(evaluate(choose.formula, dict(a=4, b=4)), -7)


@unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires declaration export")
class PublicModel(unittest.TestCase):
    setUp = domains.DeclarationTests.setUp
    run_checks = domains.DeclarationTests.run_checks

    def test_unique_wrong_result_without_a_body(self):
        src = """int f(int x) /*@ Require 1 <= x && x <= 2 && emp
            Ensure __return == x && emp */;"""
        task = ask("The answer = x * x.", examples=[dict(args=dict(x=1), result=1)])
        unique, answer = self.run_checks(
            src, dict(id="only", check="unique_return"), task
        )
        self.assertEqual((unique["status"], answer["status"]), ("PASS", "FAIL"))
        self.assertEqual(answer["bind"], task)
        self.assertEqual(answer["interpretation"]["kind"], "exact")
        self.assertEqual(answer["witness"]["args"], dict(x=2))
        self.assertEqual(answer["witness"]["return_value"], 2)

    def test_law_holds_but_sequence_answer_is_wrong(self):
        src = (
            """int f(int k) /*@ Require k >= 0 && emp Ensure __return == 1 && emp */;"""
        )
        (r,) = self.run_checks(src, ask(SERIES))
        self.assertEqual(r["necessary"]["status"], "PASS")
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(r["witness"]["return_value"], 1)
        self.assertNotEqual(r["graph"]["expected"], 1)

    @unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION"), "requires Rocq")
    def test_nonnegative_does_not_imply_correct_recurrence(self):
        src = """/*@ Extern Coq (value : Z -> Z -> Prop) */
            /*@ Import Coq Require Import Series */
            int f(int k) /*@ Require k >= 0 && emp Ensure value(k, __return) && emp */;"""
        (self.root / "Series.v").write_text("""
        From Coq Require Import ZArith. Local Open Scope Z_scope.
        Fixpoint step (d:nat) (x:Z) : Z :=
          match d with O => 1 | S r =>
          if Z.eqb x 0 then 1 else if Z.eqb x 1 then 3
          else step r (x-1) + step r (x-2) end.
        Definition seq (x:Z) := step (Z.to_nat x) x.
        Definition value (x y:Z) := y = seq x.
        """)
        a, b = self.run_checks(
            src, ask(SERIES), ask(SERIES.replace("= 3", "= 4"), id="other")
        )
        self.assertEqual([q["necessary"]["status"] for q in [a, b]], ["PASS", "PASS"])
        self.assertNotEqual(b["status"], "PASS")
        self.assertEqual([q["graph"]["status"] for q in [a, b]], ["PASS", "UNKNOWN"])
        self.assertIn("fix tespec_series", a["graph"]["domain_evidence"]["claim"])
