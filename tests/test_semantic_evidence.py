"""The diagnostic table covers both verdict-neutral interpretation tests."""

import json
import unittest
from copy import deepcopy
from hashlib import sha256

from tests.test_resource_law_study import sample
from tools.benchmark import semantic_evidence as se


class PairTable(unittest.TestCase):
    def setUp(self):
        self.signatures = {"u": "Z -> Z"}
        self.row = {"inline_vc_roots": '{"4":["rootA"]}', "inline_pending_roots": "1",
                    "inline_signatures": json.dumps(self.signatures)}
        self.pair = dict(schema="tespec-interpretation-pairs/v1", owners={"rootA": 4},
                         alternatives={"rootA": dict(change={"u": 6}, instances=[{"x": 3}])},
                         constant_results={"u": 2}, disjoint_stack_words={"slot": 4},
                         proof=dict(goal_sha256="h", assumptions=[se.PARAMETER]),
                         context=dict(signatures=self.signatures, prefix_sha256="h"))

    def test_owner_context_and_nonempty_change(self):
        se.check_pair(self.pair, self.row, "inline")
        for key, value in [("owners", {"rootA": 5}), ("disjoint_stack_words", {}),
                           ("constant_results", {"u": 6}), ("alternatives", {})]:
            ev = deepcopy(self.pair)
            ev[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                se.check_pair(ev, self.row, "inline")

    def test_projection_has_no_library_model_by_default(self):
        args = ("entry", "split_law", "residual", "abstract_resource", "index")
        core, n = se.projection(*args, False)
        self.assertEqual(n, 5)
        self.assertIn("checked_4 abstract_resource residual index split_law", core)
        self.assertNotIn("GlobalStrings", core)
        extended, n = se.projection(*args, True)
        self.assertEqual(n, 8)
        self.assertIn("Lemma checked_7", extended)
        with self.assertRaises(ValueError):
            se.projection("entry. Axiom claim", *args[1:], False)

    def test_only_transfer_unambiguous_law_in_same_job(self):
        donor = dict(suite="s", task="t", input="a", inline="UNKNOWN", modular="PASS",
                     inline_reason="concrete_entry_unavailable", inline_resource_law="rule",
                     inline_outside="resources", inline_signatures="", modular_resource_law="")
        needy = dict(donor, input="b", inline_resource_law="")
        other = dict(needy, task="other")
        rows = dict(se.subjects([needy, other, donor]))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows["s", "t", "b", "inline"], (needy, donor))
        conflict = dict(donor, input="c", inline_resource_law="another")
        ambiguous = dict(se.subjects([needy, donor, conflict]))
        self.assertNotIn(("s", "t", "b", "inline"), ambiguous)


class EntryEvidence(unittest.TestCase):
    def setUp(self):
        subject, = sample()["records"]
        attempt = subject["attempt"]
        attempt["outside"] = subject["heads"] = ["Key", "Pool"]
        law = attempt["resource_law"]
        law["parameters"] = ["Rest", *subject["heads"]]
        script = se.law.program(attempt["root"], law["rule"], law["parameters"])
        law["program_sha256"] = sha256(script.encode()).hexdigest()
        summary = {k: law[k] for k in ("rule", "conclusion", "specialized_assumptions")}
        project, n = se.projection(attempt["root"], law["rule"], "Rest", "Pool", "Key", False)
        details = dict(root=attempt["root"], goal_sha256=attempt["goal_sha256"],
                       compiler_sha256=attempt["compiler_sha256"], rule=law["rule"],
                       residual="Rest", resource="Pool", index="Key", statements=n,
                       specialized_assumptions=law["specialized_assumptions"], universal_assumptions=[],
                       program_sha256=sha256(project.encode()).hexdigest())
        paired = se.entry_fields(attempt)
        self.call = dict(id="x", inline=dict(entry_evidence=deepcopy(paired)))
        self.case = dict(id="x", entry_match=dict(attempts=[attempt]))
        entry = dict(subject=subject, paired_sha256=se.digest(paired))
        first = dict(key=list(subject["key"]), proposal_input="x", obstruction=details, entry=entry)
        sibling = dict(first, key=["fe", "job", "y", "inline"], entry=None)
        self.data = dict(schema=se.PAIRED, batches=[first, sibling], literal_models=False)
        direct = dict(suite="fe", task="job", input="x", inline="UNKNOWN", modular="PASS",
                      inline_reason="concrete_entry_unavailable", inline_outside="Key Pool",
                      inline_resource_law=json.dumps(summary), modular_resource_law="", inline_signatures="")
        self.rows = [direct, dict(direct, input="y", inline_resource_law="")]

    def test_posthoc_projection_is_not_a_paired_diagnosis(self):
        summary = se.audit(self.data, self.rows)
        self.assertEqual((summary["direct_law_arms"], summary["posthoc_law_arms"],
                          summary["direct_law_pairs"]), (1, 1, 0))
        self.data["batches"][1]["entry"] = self.data["batches"][0]["entry"]
        with self.assertRaisesRegex(ValueError, "extra paired entry"):
            se.audit(self.data, self.rows)
        self.data["schema"] = se.LEGACY
        for batch in self.data["batches"]:
            del batch["entry"]
        self.assertEqual(se.audit(self.data, self.rows), dict(borrowed_proposals=1, inputs=2, law_arms=2))

    def test_correspondence_of_paired_receipt_to_its_own_attempt_and_projection(self):
        for change in (lambda b: b.update(entry=None),
                       lambda b: b["entry"].update(paired_sha256="a" * 64),
                       lambda b: b["entry"]["subject"]["key"].__setitem__(2, "y"),
                       lambda b: b["obstruction"].update(goal_sha256="b" * 64),
                       lambda b: b["obstruction"].update(compiler_sha256="c" * 64)):
            data = deepcopy(self.data)
            change(data["batches"][0])
            with self.subTest(change=change), self.assertRaises(ValueError):
                se.audit(data, self.rows)
        self.call["inline"]["entry_evidence"]["goal_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "paired entry differs"):
            se.entry_receipt({}, self.case, {}, self.call, self.data["batches"][0]["key"], True)

    def test_pair_requires_both_arms_on_the_same_input(self):
        modular = deepcopy(self.data["batches"][0])
        modular["key"][-1] = modular["entry"]["subject"]["key"][-1] = "modular"
        self.data["batches"].append(modular)
        row = self.rows[0]
        row.update(modular="UNKNOWN", **{k.replace("inline_", "modular_"): v
                                        for k, v in row.items() if k.startswith("inline_")})
        summary = se.audit(self.data, self.rows)
        self.assertEqual((summary["direct_law_arms"], summary["direct_law_pairs"]), (2, 1))
