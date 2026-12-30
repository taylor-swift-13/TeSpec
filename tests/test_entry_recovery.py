"""Entry attribution needs both the original capture and the completed outcome."""

import unittest

from tools.benchmark.entry_recovery import classify, summarize


class EntryRecovery(unittest.TestCase):
    def test_missing_or_repeated_exit_is_rejected(self):
        k = ("qcp", "example", "call")
        calls = {k: {"entry": "C", "before_complete": 0, "after_complete": 1,
                     "entry_sha256": "a", "after_outcome_sha256": "b", "after_paired": "UNKNOWN"}}
        row = {"key": k, "entry_sha256": "a", "outcome": "b", "native": "0" * 64,
               "category": "other", "roots": [], "original_goal": "", "proof": ""}
        self.assertEqual(summarize(calls, [row])["joint"], {"UNKNOWN": 1})
        for invalid in ([], [row, row], [dict(row, outcome="c")], [dict(row, roots=["missing"])]):
            with self.assertRaises(ValueError):
                summarize(calls, invalid)

    def test_scope_recovery_cannot_change_goal_or_bindings(self):
        before = {"bindings": {"n": 0}, "generated_source_sha256": "s",
                  "vc": {"immutable_sha256": {"goal": "g"}}}
        after = {"bindings": {"n": 0}, "generated_inputs": ["n"], "arguments": {},
                 "type_bindings": {}, "memory_search": {"fixed": True, "exact_memory_match": True}}
        proof = {"entry_scope": {"P": ["A", "B"]}, "goal_sha256": "g",
                 "compiler": {"resolved_symbols": {"P": ["B"]}}}
        attempt = {"original_source_sha256": "s"}
        self.assertEqual(classify(before, after, proof, attempt), "same_goal_scope")
        with self.assertRaises(ValueError):
            classify(before, after, dict(proof, goal_sha256="different"), attempt)
        with self.assertRaises(ValueError):
            classify(before, dict(after, bindings={"n": 1}), proof, attempt)
