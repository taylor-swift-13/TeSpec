"""Archive-independent tests of the binder screen. Never execute a compiler."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from tools.benchmark import binder_audit as ba


def arm(goal="“ (x = 17) ” && emp", pre="emp", guard=""):
    return f"(forall (x: Z) {guard}, {pre} |-- {goal})"


def fixture():
    raw = f"""Definition parent :=
{arm()}
.
Definition parent_split_goal_2 :=
forall (x: Z) (PreH1 : (1 <= 2)), (x = 17)
.
Definition parent_split_goal_3 :=
forall (x: Z) (y: Z), (x = 17)
.
Definition parent_split_goal_4 :=
forall (x: Z), (x = 18)
.
Definition sibling :=
{arm()}
.
"""
    row = dict(suite="qcp", task="a", input="i", arm="modular", index=1, roots="parent",
               before_identity="p", after_identity="p", result="UNKNOWN")
    credits = dict(previous_open=[row], current_only=[])
    m = dict(roots=["parent"], sizes={}, keys=[list(ba.df.key(row))])
    compiler = "c" * 64
    declarations = dict(plan={"g": m}, reports={"g": dict(compiler=compiler)})
    plan = {"g": ba.screen(raw.encode(), m)}
    log = ba.df.BEGIN + ba.df.MARK + "0\nClosed under the global context\n"
    for name, identity in sorted(ba.ad._ASSUMPTIONS.items()):
        log += ba.df.LOCATE + name + "\nConstant " + identity + "\n"
    report = dict(status="compiled", compiler=compiler, log=log)
    data = dict(schema=ba.SCHEMA, reference=ba.digest(declarations),
                plan=plan, reports={"g/parent_split_goal_2": report})
    return data, declarations, credits


class BinderAuditTest(unittest.TestCase):
    def test_all_alternatives_require_the_same_fact(self):
        wanted = {("x", "Z", 17)}
        same = arm("EX (y: Z), “ (x = 17) ” && emp")
        self.assertEqual(ba.unbound(arm() + r" \/ " + same), wanted)
        self.assertFalse(ba.unbound(arm() + r" \/ " + arm("“ (x = 2) ” && emp")))
        self.assertFalse(ba.unbound(arm("(“ (x = 17) ” && emp) || emp")))
        self.assertEqual(ba.unbound(arm("“ (x = 17) ” && emp || “ (x = 17) ” && TT")), wanted)

    def test_premises_nested_facts_and_shadowing_are_excluded(self):
        for text in (
            arm(pre="(P x)"), arm(guard="(PreH : x <> 1)"), arm(guard="(x : Z)"),
            arm("EX (y: Z) (x: Z), “ (x = 17) ” && emp"),
            arm("“ forall (x: Z), (x = 17) ” && emp"),
            arm("“ ((x = 17) -> False) ” && emp"), arm("“ (x = f 1) ” && emp"),
            arm("“ (x = 2 + 3) ” && emp"), arm("“ (x = y) ” && emp"),
            arm("“ (x = 3) ” && emp", guard="(y: Q x)"),
            "forall x: Z, emp |-- “ (x = 17) ”",
        ):
            with self.subTest(text=text):
                self.assertFalse(ba.unbound(text))

    def test_list_literals_and_original_leaf_only(self):
        leaf = "forall (xs: (@list Z)), (xs = ((@cons Z) (1) ((@nil Z))))"
        self.assertEqual(ba.unbound(leaf, pure=True), {("xs", "list Z", (1,))})
        self.assertFalse(ba.unbound(leaf.replace("(1)", "(y)"), pure=True))
        self.assertFalse(ba.unbound(leaf.replace("(xs:", "(cons: Z) (xs:"), pure=True))
        source = ba.program("parent_split_goal_1", ("xs", "list Z", (1,)), {})
        self.assertIn("Lemma checked_0 : ~ parent_split_goal_1.", source)
        self.assertIn("Print Assumptions checked_0.", source)
        with self.assertRaises(ValueError):
            ba.program("parent", ("x", "Z", 0), {})

    def test_counts_assumptions_and_unverified_attempts(self):
        data, declarations, credits = fixture()
        with patch.object(ba.df, "_compile_original", side_effect=AssertionError):
            stats = ba.summarize(data, declarations, credits)
            self.assertEqual(stats["flagged"], dict(inputs=1, queries=1, roots=1))
            self.assertEqual(stats["leaves"], {"verified": 1})
            report = next(iter(data["reports"].values()))
            report["log"] = report["log"].replace("Closed under the global context",
                                                  "Axioms:\nunknown : Prop")
            self.assertEqual(ba.summarize(data, declarations, credits)["leaves"],
                             {"outside_policy": 1})
            report.update(status="unverified", reason="TimeoutExpired")
            self.assertEqual(ba.summarize(data, declarations, credits)["leaves"],
                             {"unverified": 1})

    def test_reject_changed_population_transcript_and_program(self):
        data, declarations, credits = fixture()
        for key in ("plan", "reports"):
            with self.assertRaises(ValueError):
                ba.summarize(dict(data, **{key: {}}), declarations, credits)
        bad = deepcopy(data)
        bad["plan"]["g"]["parent"]["leaves"]["parent_split_goal_2"]["program"] = "-"
        with self.assertRaises(ValueError):
            ba.summarize(bad, declarations, credits)
        for key in ("compiler", "log"):
            bad = deepcopy(data)
            bad["reports"]["g/parent_split_goal_2"][key] = "-"
            with self.assertRaises(ValueError):
                ba.summarize(bad, declarations, credits)
