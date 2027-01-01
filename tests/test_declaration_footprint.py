"""Check the statement-only audit without assuming the statement itself."""
from copy import deepcopy
import unittest

from tools.benchmark import declaration_footprint as df


CLOSED = "Closed under the global context\n"


def transcript(*reports, wrong_name=None):
    text = df.BEGIN
    for i, report in enumerate(reports):
        text += df.MARK + str(i) + "\n" + report
    for name, identity in sorted(df.ad._ASSUMPTIONS.items()):
        resolved = "Other.fake" if wrong_name == name else identity
        text += df.LOCATE + name + "\nConstant " + resolved + "\n"
    return text


def example():
    row = dict(suite="qcp", task="a", input="c", arm="inline", index=1, roots="p q", kind="return",
               original_goal_sha256="goal", result="UNKNOWN", before_identity="x", after_identity="x")
    sibling = dict(row, arm="modular", roots="q", result="VALID", before_identity="y")
    credits = dict(previous_open=[row], current_only=[sibling], pending=[row])
    roots = ["p", "q"]
    m = dict(goal="goal", keys=[list(df.key(r)) for r in [row, sibling]],
             roots=roots, sizes={}, program=df.digest(df.program(roots, {})))
    r = dict(status="compiled", compiler="c" * 64, log=transcript("Axioms:\nextra : Prop\n", CLOSED))
    data = dict(schema=df.SCHEMA, limit_seconds=df.LIMIT, reference=df.digest(credits),
                plan={"module": m}, reports={"module": r})
    return data, credits


class DeclarationFootprintTest(unittest.TestCase):
    def test_program_only_checks_identity(self):
        source = df.program(["example_goal"], {})
        self.assertIn("Definition checked_0 : (example_goal -> example_goal) := fun h => h.", source)
        self.assertIn("Print Assumptions checked_0.", source)
        for roots in (["x", "x"], ["x. Admitted."], []):
            with self.assertRaises(ValueError):
                df.program(roots, {})

    def test_declaration_local_assumption_check(self):
        rows = df.inspect(transcript(CLOSED, "Axioms:\nother : nat\n", "Axioms:\nclassic : Prop\n"),
                          ["p", "q", "r"], {})
        self.assertEqual(rows["p"]["identities"], [])
        self.assertEqual(rows["q"]["outside"], ["other"])
        self.assertEqual(rows["r"]["identities"], ["Coq.Logic.Classical_Prop.classic"])
        self.assertEqual(rows["r"]["status"], "allowed")

    def test_shadowing_flags_and_broken_reports(self):
        rows = df.inspect(transcript("Axioms:\nclassic : Prop\n", "Theory:\nType-in-Type\n",
                                     wrong_name="classic"), ["x", "y"], {})
        self.assertEqual(rows["x"]["status"], "audit_rejected")
        self.assertEqual(rows["y"]["status"], "audit_rejected")
        good = transcript(CLOSED)
        for log in [good + good, good.replace("ROOT 0", "ROOT 1"), good.split(df.LOCATE)[0]]:
            with self.assertRaises(ValueError):
                df.inspect(log, ["x"], {})

    def test_multiple_roots_diagnostic_sibling_and_reopened_query(self):
        data, credits = example()
        table = []
        summary = df.summarize(data, credits, table=table)
        self.assertEqual([r["outside"] for r in table], ["extra", ""])
        self.assertEqual([r["pending"] for r in table], [True, False])
        self.assertEqual(summary["pending"], {"outside_policy": 1})
        self.assertEqual(summary["diagnostic"], {"allowed": 1})
        self.assertEqual(summary["distinct_roots"], {"allowed": 1, "outside_policy": 1})
        self.assertEqual(summary["open_inputs"], {"outside_policy": 1})

    def test_compile_errors_do_not_become_policy_failures(self):
        data, credits = example()
        for status in ("compile_failed", "timeout"):
            data["reports"]["module"] = dict(status=status, reason="error", message_digest="1" * 64)
            summary = df.summarize(data, credits)
            self.assertEqual(summary["submitted"], {status: 2})
            self.assertFalse(summary["outside_names"])

    def test_reject_incomplete_or_reassigned_root_inventory(self):
        data, credits = example()
        for field, value in (("keys", []), ("roots", ["q"]), ("program", "-"), ("goal", "different")):
            bad = deepcopy(data)
            bad["plan"]["module"][field] = value
            with self.assertRaises(ValueError):
                df.summarize(bad, credits)
        credits["previous_open"][0]["after_identity"] = "another"
        with self.assertRaises(ValueError):
            df.cohort(credits)
