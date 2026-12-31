"""The replay unit is a fixed parent VC, with all of its proof roots."""

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import checkpoint_study as study


def sample():
    row = {
        "arm": ["fe", "task", "input", "inline"],
        "kind": "return",
        "mode": "exact",
        "indices": [1, 3, 4],
        "roots": [["p", "q"], ["q"], ["r"]],
        "root_sha256": {r: "e" * 64 for r in "pqr"},
        "identities": ["a" * 64, "b" * 64, "c" * 64],
        "manifest_sha256": "d" * 64,
        "goal_sha256": "f" * 64,
        "runs": [],
    }
    for enabled, successes in zip(study.ORDER, [(0,), (1, 2), (1,), (0,)], strict=True):
        row["runs"].append(
            {
                "enabled": enabled,
                "seconds": 8 if enabled else 20,
                "reasons": [None if i in successes else "timeout" for i in range(3)],
                "checked": [
                    {
                        "index": row["indices"][i],
                        "identity": row["identities"][i],
                        "roots": row["roots"][i],
                        "certificate": "KERNEL_CHECKED",
                        "program_sha256": "d" * 64,
                    }
                    for i in successes
                ],
            }
        )
    return row


class CheckpointStudy(unittest.TestCase):
    def test_distinguish_robust_changes_and_unstable_decisions(self):
        results = study.summarize([sample()])
        self.assertEqual(results["queries"], 3)
        self.assertEqual(results["roots"], 3)
        self.assertEqual(results["gains"], 1)
        self.assertEqual(results["losses"], 1)
        self.assertEqual(results["unstable"], 1)
        self.assertEqual(results["on_complete_both"], 0)
        self.assertEqual(results["on_interrupted_with_proofs"], 2)
        self.assertEqual(results["on_seconds"], 8)
        self.assertEqual(results["off_seconds"], 20)

    def test_reject_partial_proof_changed_order_and_repeated_decision(self):
        for field, value in (
            ("roots", ["p"]),
            ("identity", "b" * 64),
            ("index", 4),
            ("certificate", "NOT_CHECKED"),
            ("program_sha256", ""),
        ):
            row = sample()
            row["runs"][0]["checked"][0][field] = value
            with self.assertRaises(ValueError):
                study.summarize([row])
        row = sample()
        with self.assertRaises(ValueError):
            study.summarize([row, row])
        row["runs"][0]["enabled"] = True
        with self.assertRaises(ValueError):
            study.summarize([row])

    def test_paired_control_uses_one_cold_deadline_per_batch(self):
        row = sample()
        observations = []
        answer = {
            "status": "VALID",
            "certificate": "KERNEL_CHECKED",
            "goal_sha256": row["goal_sha256"],
            "manifest_sha256": row["manifest_sha256"],
            "proof_roots": ["p", "q"],
            "proof_program": "proof",
            "proof_program_sha256": hashlib.sha256(b"proof").hexdigest(),
        }

        def replay(case, queries, ms, *, diagnostics):
            observations.append(
                (
                    ms,
                    study.coq_objects.enabled.get(),
                    study.auto_decide.fair_search("s", ["p", "q"], 20),
                    study.auto_decide.checkpoint_width(ms),
                )
            )
            diagnostics[1]["reason"] = "batch_open_root"
            diagnostics[2]["reason"] = "timeout"
            return [answer, None, None]

        with (
            study.coq_objects.entry_dependency_cache(),
            patch.object(study.auto_decide, "prove_original_batch", replay),
        ):
            for enabled in [False, True]:
                rc = study.run({}, range(3), row, enabled)
                self.assertEqual(rc["checked"][0]["index"], 1)
                self.assertTrue(study.coq_objects.enabled.get())
            self.assertEqual(
                observations,
                [(20000, False, "s", None), (20000, False, "timeout 6 (s)", 16)],
            )
            answer["proof_roots"] = ["p"]
            with self.assertRaises(ValueError):
                study.run({}, range(3), row, True)

    def test_match_every_timeout_group_in_the_prior_ledger(self):
        row = sample()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "run.json").write_text('{"binary_sha256": "old"}')
            header = "suite,task,input,arm,kind,index,reason,original_goal_sha256,before_identity,roots\n"
            ledger = path / "reverse.csv"
            ledger.write_text(
                header
                + "".join(
                    f"fe,task,input,inline,return,{idx},timeout,{row['goal_sha256']},"
                    f"{identity},{' '.join(roots)}\n"
                    for idx, identity, roots in zip(
                        row["indices"], row["identities"], row["roots"], strict=True
                    )
                )
                + "fe,task,input,modular,return,4,timeout,G,H,r\n"
                + "fe,task,input,inline,return,7,batch_open_root,G,H,r\n"
            )
            evidence = study.report(path, ledger, [row])
            self.assertEqual(study.audit(evidence, ledger, "old")["queries"], 3)
            with self.assertRaises(ValueError):
                study.report(path, ledger, [])
            row["arm"][1] = "other"
            with self.assertRaises(ValueError):
                study.report(path, ledger, [row])
