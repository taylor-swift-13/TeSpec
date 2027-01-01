"""Conditional replay never mixes observations or proofs from different calls."""
import unittest

from tools.benchmark.completion_study import reason, summarize


class CompletionPolicy(unittest.TestCase):
    def setUp(self):
        self.base = dict(paired="UNKNOWN", inline="PASS", modular="UNKNOWN",
                         complete=True, same_entry=True, outcome_sha256="heap")
        self.request = dict(suite="s", task="t", input="i", cause="one_remaining",
                            arm="modular", index=3, identity="root")
        self.new = dict(self.base, paired="PASS", modular="PASS")
        self.evidence = dict(identity="root", status="VALID", certificate="KERNEL_CHECKED", proof="digest")

    def test_decisions_are_final_and_partial_arms_are_not_candidates(self):
        for verdict in ("PASS", "FAIL", "INVALID"):
            self.assertIsNone(reason(dict(self.base, paired=verdict), [3], True))
        for change in ({"inline": "UNKNOWN"}, {"complete": False}, {"same_entry": False}):
            self.assertIsNone(reason(dict(self.base, **change), [3], False))
        for pending in ([], [1, 2]):
            self.assertIsNone(reason(self.base, pending, False))
        self.assertEqual(reason(self.base, [4], False), "one_remaining")
        self.assertEqual(reason(dict(self.base, complete=False), [], True), "entry_timeout")

    def summary(self, *, facts="input", values=None, vc=None):
        k = ("s", "t", "i")
        return summarize({k: ("input", self.base)}, {k: (facts, values or self.new)}, [self.request],
                         {(*k, "modular", 3): self.evidence if vc is None else vc})

    def test_one_remaining_must_recheck_the_same_heap_and_root(self):
        self.assertEqual(self.summary()[0]["proof_sha256"], "digest")
        with self.assertRaises(ValueError):
            self.summary(facts="changed")
        for change in ({"outcome_sha256": "other"}, {"modular": "UNKNOWN"}, {"same_entry": False},
                       {"complete": False}):
            with self.assertRaises(ValueError):
                self.summary(values=dict(self.new, **change))
        for change in ({"identity": "different"}, {"proof": ""}, {"certificate": "NATIVE"},
                       {"status": "UNKNOWN"}):
            with self.assertRaises(ValueError):
                self.summary(vc=dict(self.evidence, **change))

    def test_no_verdict_from_one_proof(self):
        self.assertEqual(self.summary(values=self.base)[0]["paired"], "UNKNOWN")
