"""Check the dependency audit independently of the original Require verdict."""
import unittest
from copy import deepcopy

from tools.benchmark import entry_dependencies as audit


def sample(name="a"):
    row = dict(suite="fe", task="example", input=name, driver="main", selected="False",
               main_sha256="m", entry_sha256="e", source_sha256="s")
    for prefix in ("first_", "joint_"):
        row[prefix + "paired"] = "UNKNOWN"
        for arm in audit.ARMS:
            row[prefix + arm] = "UNKNOWN"
            row[prefix + arm + "_reason"] = audit.BLOCK
    old = dict(task="example", input=name, main_sha256="m", entry_sha256="e",
               decision="UNKNOWN", root="p", goal_sha256="g", context_sha256="c",
               binding_sha256="b", generated_source_sha256="f")
    return row, old


def compiled(body):
    df = audit.df
    log = df.BEGIN + df.MARK + "0\n" + body
    for name, identity in sorted(df.ad._ASSUMPTIONS.items()):
        log += df.LOCATE + name + "\nConstant " + identity + "\n"
    return dict(status="compiled", compiler="0" * 64, log=log)


class EntryDependenciesTest(unittest.TestCase):
    def test_requires_same_capture_both_arms_and_original_first_attempt(self):
        row, old = sample()
        for key, value in (("selected", "True"), ("joint_paired", "PASS"),
                           ("first_inline", "FAIL"), ("joint_modular_reason", "other"),
                           ("entry_sha256", "changed"), ("main_sha256", "changed")):
            with self.subTest(field=key), self.assertRaises(ValueError):
                audit.cohort([dict(row, **{key: value})], [old])
        for rows, ledger in (([row], []), ([row, row], [old]), ([row], [old, old]),
                             ([row], [dict(old, decision="INPUT_UNSAT")])):
            with self.assertRaises(ValueError):
                audit.cohort(rows, ledger)

    def test_same_declaration_shared_only_in_matching_context(self):
        rows, prior = zip(sample(), sample("b"))
        plan = audit.cohort(rows, prior)
        self.assertEqual(len(plan), 1)
        reports = {next(iter(plan)): compiled("Axioms:\nabstract_resource : Prop\n")}
        counts = audit.summarize(plan, reports)
        self.assertEqual(counts["arms"], 4)
        self.assertEqual(counts["compilations"], 1)
        self.assertEqual(counts["inputs"], {"outside_policy": 2})
        self.assertEqual(counts["outside_names"], {"abstract_resource": 2})
        for field in ("context_sha256", "goal_sha256", "root"):
            other = dict(prior[1], **{field: "different"})
            self.assertEqual(len(audit.cohort(rows, [prior[0], other])), 2)

    def test_incomplete_or_unsafe_transcript_never_counts_as_a_dependency(self):
        row, old = sample()
        plan = audit.cohort([row], [old])
        key = next(iter(plan))
        for reports in ({}, {key: {"status": "timeout"}},
                        {key: compiled("Theory:\nType-in-Type\n")},
                        {key: compiled("Axioms:\nunknown : Prop\nTheory:\nType-in-Type\n")}):
            with self.assertRaises(ValueError):
                audit.summarize(plan, reports)
        good = {key: compiled("Closed under the global context\n")}
        self.assertEqual(audit.summarize(plan, good)["inputs"], {"allowed": 1})
        bad = deepcopy(good)
        bad[key]["log"] = bad[key]["log"].split(audit.df.LOCATE)[0]
        with self.assertRaises(ValueError):
            audit.summarize(plan, bad)

    def test_published_inventory_and_transcripts(self):
        data, _ = audit.published()
        saved = audit.read(audit.DATA / "entry-dependencies.json")
        self.assertEqual(data["verdict_changes"], 0)
        self.assertEqual({k: saved[k] for k in data}, data)
        self.assertEqual(audit.summarize(data["plan"], saved["reports"]), saved["summary"])
