"""Portable structural and transcript audits for conditional diagnostics."""

import unittest

from tools.benchmark import resource_law_study as study
from tools.benchmark.statement_preflight import checksum, df


def sample():
    root = "read_precondition_wit_1"
    names = ["Pool", "Rest", "split"]
    identity = df.BEGIN + df.MARK + "0\nAxioms:\nPool : Z -> Assertion\n"
    identity += "".join(df.LOCATE + n + "\n" for n in sorted(study.law.ad._ASSUMPTIONS))
    lookup = "split: forall k, Pool k |-- Rest k ** Pool k\n"
    lookup += "".join(f"{study.NAME}{n}\nConstant Sample.{n}\n" for n in names)
    proof = ("TESPEC_CONDITIONAL_INSTANCE\nAxioms:\nPool : Z -> Assertion\n"
             "Rest : Z -> Assertion\nsplit : Prop\n" + df.BEGIN + df.MARK +
             "0\nClosed under the global context\n")
    params = ["Rest", "Pool"]
    law = dict(schema="tespec-resource-law/v1", conclusion="incompatible_under_imported_law",
               parameters=params, rule="split", universal_assumptions=[], specialized_assumptions=names,
               program_sha256=checksum(study.law.program(root, "split", params)), audit_sha256=checksum(proof))
    probe = dict(cost_ms=250, limit_ms=3000, audit_sha256=checksum(identity),
                 program_sha256=checksum(df.program([root], {})))
    attempt = dict(candidate=0, outside=["Pool"], reason=study.pre.OUTSIDE, root=root,
                   compiler_sha256=checksum("compiler"), goal_sha256=checksum("goal"),
                   resource_law=law, preflight=probe)
    target = {k: checksum(k) for k in ("goal", "generated", "dependencies", "body", "proposal")}
    row = dict(attempt=attempt, target=dict(target, roots=[root]), key=["fe", "job", "x", "inline"],
               outcome=["UNKNOWN"] * 3, heads=["Pool"], lookup=checksum(lookup),
               executor_sha256=checksum("raw"), manifest_sha256=checksum("manifest"))
    logs = {checksum(log): log for log in (identity, lookup, proof)}
    return dict(schema=study.SCHEMA, arm_reports=2, records=[row], transcripts=logs)


class LawStudyTests(unittest.TestCase):
    def test_conditional_scope_and_qualified_name(self):
        data = sample()
        result = study.audit(data)
        self.assertEqual(result["rules"], {"Sample.split": 1})
        self.assertEqual((result["inputs"], result["both_arms"]), (1, 0))
        data["transcripts"] = None
        data["records"][0].pop("lookup")
        self.assertFalse(study.audit(data)["transcripts_checked"])

    def test_no_admission_wrong_goal_or_untracked_dependencies(self):
        for patch in (
            lambda r: r["outcome"].__setitem__(0, "MATCHED"),
            lambda r: r["target"].update(goal=checksum("other")),
            lambda r: r["attempt"].update(candidate=2),
            lambda r: r["attempt"].update(outside=["Another"]),
            lambda r: r["attempt"]["resource_law"].update(universal_assumptions=["Sample.split"]),
            lambda r: r["attempt"]["resource_law"].update(specialized_assumptions=["Pool"]),
            lambda r: r["attempt"]["resource_law"].update(program_sha256=checksum("stale")),
        ):
            data = sample()
            patch(data["records"][0])
            with self.subTest(change=patch), self.assertRaises(ValueError):
                study.audit(data)

    def test_shadowing_and_stale_transcript(self):
        data = sample()
        row = data["records"][0]
        log = data["transcripts"][row["lookup"]]
        for changed in (log + "Constant Shadow.split\n", log.replace("split: forall", "other: forall")):
            with self.assertRaises(ValueError):
                study.qualify(row, changed)
        data["transcripts"][row["lookup"]] += "\n"
        with self.assertRaisesRegex(ValueError, "integrity"):
            study.audit(data)
