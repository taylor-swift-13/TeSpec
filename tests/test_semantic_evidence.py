"""The diagnostic table covers both verdict-neutral interpretation tests."""

import json
import unittest
from copy import deepcopy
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
