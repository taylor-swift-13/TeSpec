import unittest

from tools.benchmark.binding_evidence import summarize


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.key = ("qcp", "example", "one")
        self.calls = {
            self.key: {
                "entry": "C",
                "after_inline": "PASS",
                "after_modular": "PASS",
                "before_paired": "UNKNOWN",
                "after_paired": "PASS",
                "before_complete": 0,
                "after_complete": 1,
                "after_inline_kernel_vcs": 1,
                "after_modular_kernel_vcs": 1,
            }
        }
        self.proof = "1" * 64
        self.receipt = {
            "key": (*self.key, "inline"),
            "status": "PASS",
            "image": {},
            "indices": [8],
            "pending": [],
            "guards": {
                "8": {
                    "kind": "partial_solve",
                    "roots": "guard",
                    "goal": self.proof,
                    "identity": self.proof,
                    "status": "VALID",
                    "proof": self.proof,
                    "certificate": "KERNEL_CHECKED",
                }
            },
        }

    def test_unique_guard(self):
        self.assertEqual(
            summarize([self.receipt], self.calls)["guarded"]["new_exits"], 1
        )
        for indices in ([], [8, 8], [7]):
            with self.assertRaises(ValueError):
                summarize([dict(self.receipt, indices=indices)], self.calls)
        with self.assertRaises(ValueError):
            summarize([dict(self.receipt, pending=[8])], self.calls)
        self.receipt["guards"]["8"]["proof"] = ""
        with self.assertRaises(ValueError):
            summarize([self.receipt], self.calls)

    def test_a_stop_before_submission_is_not_a_proof(self):
        call = self.calls[self.key]
        call.update(after_inline="UNKNOWN", after_inline_reason="blocked",
                    after_inline_kernel_vcs=0, after_paired="UNKNOWN", after_complete=0)
        self.receipt["status"] = "UNKNOWN"
        guard = self.receipt["guards"]["8"]
        guard.update(status="UNSUBMITTED", certificate="NOT_CHECKED", proof="", reason="blocked")
        result = summarize([self.receipt], self.calls)
        self.assertEqual(result["checks"], {"inline_UNSUBMITTED": 1})
        for field, value in (("reason", "other"), ("proof", self.proof),
                             ("certificate", "KERNEL_CHECKED")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                bad = dict(self.receipt, guards={"8": dict(guard, **{field: value})})
                summarize([bad], self.calls)

    def test_shared_proof_is_one_input(self):
        image = {
            "terms": {"k": "value"},
            "roots": ["require"],
            "proof": self.proof,
            "original_goal": self.proof,
            "source": self.proof,
            "context": self.proof,
        }
        one = dict(self.receipt, image=image)
        two = dict(one, key=(*self.key, "modular"))
        two["image"] = dict(image, source="2" * 64)
        self.assertEqual(summarize([one, two], self.calls)["images"]["inputs"], 1)
        two["image"] = dict(image, context="2" * 64)
        with self.assertRaises(ValueError):
            summarize([one, two], self.calls)
        two["image"] = dict(image, terms={"k": "other"})
        with self.assertRaises(ValueError):
            summarize([one, two], self.calls)
