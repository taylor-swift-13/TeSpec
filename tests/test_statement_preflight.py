"""Receipt, timing and transcript checks for the fixed C-main probe census."""
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tests.test_declaration_footprint import transcript
from tools.benchmark import statement_preflight as sf


def example():
    log = transcript("Axioms:\nLibrary.pending : Prop\n")
    audit = sf.checksum(log)
    target = dict(roots=["p"], body="a" * 64, goal="b" * 64, generated="c" * 64,
                  dependencies="d" * 64, proposal="e" * 64)
    probe = dict(program_sha256=sf.checksum(sf.df.program(["p"], {})), audit_sha256=audit,
                 limit_ms=3000, cost_ms=17)
    receipt = dict(root="p", outside=["Library.pending"], goal_sha256=target["goal"],
                   compiler_sha256="1" * 64, preflight=probe)
    names = ["first", "second"]
    rows = [dict(input=name, phase="entry", index=0, path=[0], target=target,
                 changed_from={}, receipt=deepcopy(receipt)) for name in names]
    old = dict(arm_us=85000, entry_us=55000, outcomes=dict.fromkeys(names, "UNKNOWN"),
               ledger=dict(limit_ms=20000, events=[], balance_ms=0))
    current = deepcopy(old)
    current.update(arm_us=60000, entry_us=40000)
    current["ledger"]["events"] = [
        dict(id=n, phase="entry", groups=1, cost_ms=18, saved_ms=0, balance_ms=0) for n in names]
    group = dict(key=["suite", "task", "inline"], probes=rows, previous=old, current=current,
                 drivers=dict.fromkeys(names, "2" * 64), report_sha256=["3" * 64, "4" * 64])
    return dict(schema=sf.SCHEMA, calls=2, arms=[group], report_pairs=2, audits={audit: log},
                archives=[dict(manifest_sha256=k * 64) for k in "56"])


class StatementPreflightTests(unittest.TestCase):
    def test_partial_root_change_and_distinct_timing_units(self):
        data = example()
        data["arms"][0]["probes"][0]["changed_from"] = dict(body="9" * 64, dependencies="0" * 64)
        result = sf.summarize(data)
        self.assertEqual(result["changes"], dict(body=1, dependencies=1, changed_root=1))
        self.assertEqual(result["probe_ms"], dict(entry=34))
        times = result["affected_arm_totals"]["current"]
        self.assertEqual(times, dict(arm_us=60000, entry_match_us=40000, entry_charged_ms=36))

    def test_malformed_or_unpaid_receipts(self):
        for problem in ("program", "transcript", "credit", "root", "duplicate", "path", "deadline"):
            data = example()
            rows = data["arms"][0]["probes"]
            r = rows[0]["receipt"]
            if problem == "program":
                r["preflight"]["program_sha256"] = "f" * 64
            elif problem == "transcript":
                data["audits"][r["preflight"]["audit_sha256"]] += "extra"
            elif problem == "credit":
                r["preflight"]["cost_ms"] = 19
            elif problem == "root":
                r["root"] = "other"
            elif problem == "duplicate":
                rows.append(deepcopy(rows[0]))
            elif problem == "deadline":
                r["preflight"]["limit_ms"] = 3001
            else:
                data["name"] = "/tmp/unpublished"
            with self.subTest(problem=problem), self.assertRaises(ValueError):
                sf.summarize(data)

    def test_nested_positive_and_legacy_retry_are_distinct(self):
        receipt = example()["arms"][0]["probes"][0]["receipt"]
        proof = dict(reason=sf.OUTSIDE, **receipt)
        obj = dict(original_decision=dict(proof=dict(slack_attempt=proof)))
        self.assertEqual(list(sf.probes(obj)), [(("original_decision", "proof", "slack_attempt"), receipt)])
        legacy = dict(reason=sf.OUTSIDE)
        self.assertEqual(list(sf.probes(dict(credit_attempt=legacy))), [])
        with self.assertRaisesRegex(ValueError, "missing"):
            list(sf.probes(dict(proof=legacy)))

    def test_audit_recovery_by_digest_is_independent_of_root_identity(self):
        data = example()
        receipt = data["arms"][0]["probes"][0]["receipt"]
        known = {}
        log, = data["audits"].values()
        report = dict(status="compiled", compiler=receipt["compiler_sha256"], log=log)
        with TemporaryDirectory() as tmp, patch.object(sf.df, "compile_group", return_value=report) as compiler:
            goal = Path(tmp) / "goal.v"
            goal.write_text("Definition p := True.")
            receipt["goal_sha256"] = sf.sha(goal)
            case = dict(vc=dict(files=dict(goal=str(goal))))
            self.assertEqual(sf.transcript(case, receipt, known), log)
            self.assertEqual(sf.transcript(case, receipt, known), log)
            compiler.assert_called_once()
            goal.write_text("Definition p := False.")
            with self.assertRaisesRegex(ValueError, "changed probe input"):
                sf.transcript(case, receipt, {})

    def test_positive_probe_uses_positive_charge_only(self):
        data = example()
        group = data["arms"][0]
        group["probes"][1].update(phase="positive", index=7, path=["original_decision", "proof"])
        ledger = group["current"]["ledger"]
        with self.assertRaisesRegex(ValueError, "unpaid"):
            sf.summarize(data)
        ledger["events"][1]["phase"] = "positive"
        summary = sf.summarize(data)
        self.assertEqual(summary["probes"], dict(entry=1, positive=1))
        self.assertEqual(summary["affected_arm_totals"]["current"]["positive_charged_ms"], 18)


if __name__ == "__main__":
    unittest.main()
