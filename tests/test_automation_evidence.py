import json
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import receipt_replay
from tools.benchmark.automation import (
    audit_entry_repeats,
    audit_recovered,
    check_repeat,
    checked_timeout,
    joint_blockers,
    reopened_targets,
    submission_stages,
    summarize,
    timeout_targets,
)
from tools.benchmark.effect_study import sha


class AutomationEvidenceTests(unittest.TestCase):
    def test_timeout_before_submission_cannot_claim_identity_or_proof(self):
        target = {"before_identity": "a" * 64}
        event = dict(result="ABSENT", identity=None, proof_sha256=None,
                     target=target["before_identity"], arm="modular",
                     verdicts={"modular": "UNKNOWN"},
                     entry_timeout=dict(proof_roots=["entry"],
                                        proof_program_sha256="b" * 64,
                                        goal_sha256="c" * 64))
        check_repeat(event, target)
        for change in ({"target": "d" * 64}, {"proof_sha256": "e" * 64},
                       {"verdicts": {"modular": "PASS"}}, {"identity": "a" * 64},
                       {"result": "VALID"}, {"result": "UNKNOWN"},
                       {"entry_timeout": dict(event["entry_timeout"], proof_roots=[])}):
            with self.assertRaises(ValueError):
                check_repeat(dict(event, **change), target)

    def test_submission_counts_only_unresolved_arms_and_no_unrelated_retry(self):
        point = dict(suite="s", task="job", input="main")
        reason = "residual_vc_requires_proof"
        driver = dict(point, driver="main", scheduled_limit="", inline="PASS",
                      modular="UNKNOWN", modular_reason="read", paired_after_schedule="UNKNOWN")
        stop = dict(point, arm="modular", cause="read", queries={}, attempted=0,
                    unfinished=dict(kinds={"cut": 2}, last="cut", at_stop=True, roots=[]))
        proof = dict(point, arm="inline", cause=reason, queries={"return": 1}, attempted=1)
        first = submission_stages([driver], [stop], [])
        self.assertEqual(first["inputs"], {"not_started": 1})
        self.assertEqual(first["unsubmitted_vcs"], {"cut": 2})
        self.assertEqual(first["last_without_roots"], {"modular/read/cut": 1})
        both = dict(driver, inline="UNKNOWN", inline_reason=reason)
        details = {}
        stages = submission_stages([both], [stop, proof], [], details=details)
        self.assertEqual(stages["inputs"], {"mixed": 1})
        self.assertEqual(details[("s", "job", "main")], ("mixed", {"return": 1}, {"cut": 2}))
        native = dict(stop, cause=reason)
        residual = dict(both, modular_reason=reason)
        self.assertEqual(submission_stages([residual], [native, proof], [])["inputs"],
                         {"mixed": 1})
        self.assertEqual(submission_stages([residual], [dict(native, attempted=1), proof], [])["inputs"],
                         {"unclassified": 1})
        retried = dict(driver, scheduled_limit="128")
        details = {}
        stages = submission_stages([retried], [], [], details=details)
        self.assertEqual(stages["inputs"], {"unclassified_retry": 1})
        self.assertEqual(details[("s", "job", "main")], ("unclassified_retry", None, None))
        self.assertFalse(submission_stages([dict(retried, paired_after_schedule="PASS")], [], [])["inputs"])
        with self.assertRaises(ValueError):
            submission_stages([driver], [dict(stop, queries={"cut": 2})], [])

    def test_replay_reconstructs_exact_roots_and_size_premises(self):
        script = "Lemma checked_0 : goal.\nPrint Assumptions checked_0.\n"
        proof = {
            "proof_program": script, "proof_roots": ["goal"],
            "certificate": "KERNEL_CHECKED", "reason": "original_decide_kernel_checked",
        }
        self.assertEqual(receipt_replay.replay_inputs(proof, {}), (["goal"], {}))
        for change in ({"proof_roots": ["wrong"]}, {"certificate": "unknown"},
                       {"proof_program": script.splitlines()[0]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                receipt_replay.replay_inputs(proof | change, {})
        sizes = {"width": ("Module.width", "Pair", 8)}
        proof.update(
            assumptions=["Module.width"],
            checked_layout_sizes=[{"identity": "Module.width", "alias": "Pair", "bytes": 8}],
        )
        with patch.object(receipt_replay, "checked_sizes", return_value=sizes):
            with self.assertRaises(ValueError):
                receipt_replay.replay_inputs(proof, {})
            proof["proof_program"] = receipt_replay.size_checks(sizes) + script
            self.assertEqual(receipt_replay.replay_inputs(proof, {}), (["goal"], sizes))
            proof["checked_layout_sizes"][0]["bytes"] = 4
            with self.assertRaises(ValueError):
                receipt_replay.replay_inputs(proof, {})

    def test_archive_replay_requires_the_same_goal_and_all_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "reverse.csv"
            ledger.write_text(
                "suite,task,input,arm,index,result,proof_sha256,original_goal_sha256,roots,before_identity\n"
                "s,t,a,inline,1,VALID,p,g,x y,c\n"
                "s,t,a,inline,3,VALID,p,g,z,d\n"
            )
            batch, = receipt_replay.plans(ledger)
            batch.update(manifest="f" * 64, batch=["x", "y", "z"], checked=["x", "z"])
            data = {"ledger": sha(ledger), "seconds_per_batch": 60, "batches": [batch]}
            self.assertEqual(receipt_replay.audit(data, ledger), 1)
            batch["checked"].append("y")
            self.assertEqual(receipt_replay.audit(data, ledger), 2)
            for change in ({"goal": "new"}, {"checked": ["foreign"]}, {"program": "q"}):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    receipt_replay.audit(dict(data, batches=[batch | change]), ledger)

    def test_pooled_time_does_not_count_two_proofs_as_two_calls(self):
        recorded = {"suite": "s", "task": "t", "input": "a", "arm": "inline",
                    "status": "VALID", "local": "VALID", "certificate": "KERNEL_CHECKED",
                    "identity": "1" * 64, "goal": "2" * 64, "proof": "3" * 64, "budget_ms": 1200}
        rows = [dict(recorded, index=0, roots="r"), dict(recorded, index=1, roots="s")]
        calls = {("s", "t", "a"): {"after_inline_kernel_vcs": 2, "after_paired": "UNKNOWN"}}
        self.assertEqual(audit_recovered(rows, calls), {
            "queries": 2, "arms": 1, "inputs": 1, "paired": {"UNKNOWN": 1}
        })
        for change in ({"status": "UNKNOWN"}, {"index": 0}, {"proof": ""}, {"budget_ms": 1400}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit_recovered([rows[0], dict(rows[1], **change)], calls)

    def test_replay_covers_reopened_checkpoints_but_not_changed_queries(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "reverse.csv"
            ledger.write_text(
                "suite,task,input,arm,index,result,proof_sha256,reason\n"
                "s,t,a,inline,1,VALID,p,timeout\n"
                "s,t,a,inline,2,VALID,q,batch_open_root\n"
                "s,t,a,inline,3,VALID,r,group_budget_exhausted_before_start\n"
                "s,t,a,inline,4,CHANGED,s,batch_open_root\n"
                "s,t,a,inline,5,VALID,,timeout\n"
            )
            self.assertEqual({k[-1] for k in reopened_targets(ledger)}, {1, 2, 3})
            self.assertEqual({k[-1] for k in timeout_targets(ledger)}, {1})

    def test_repeat_requires_entire_job_and_unchanged_c_entry(self):
        identity = {"suite": "s", "task": "t", "input": "a"}
        arms = [dict(identity, timeout_after_proof=True)]
        fields = dict.fromkeys(
            (
                "source_sha256",
                "main_sha256",
                "entry_sha256",
                "bind_sha256",
                "limits",
                "function",
                "runtime_sha256",
            ),
            "x",
        )
        calls = {
            ("s", "t", k): dict(
                fields, spec="", after_complete=1, after_outcome_sha256="original"
            )
            for k in "ab"
        }
        repeats = [
            {
                "capture": dict(fields, **identity, spec=None) | {"input": k},
                "repeat": {
                    "complete": 1,
                    "outcome_sha256": "original",
                    "paired": "PASS",
                },
            }
            for k in "ab"
        ]
        self.assertEqual(audit_entry_repeats(arms, calls, repeats), {"PASS": 1})
        with self.assertRaises(ValueError):
            audit_entry_repeats(arms, calls, repeats[:1])
        repeats[0]["capture"]["entry_sha256"] = "new"
        with self.assertRaises(ValueError):
            audit_entry_repeats(arms, calls, repeats)

    def test_last_proof_counts_across_both_arms_and_all_task_inputs(self):
        case = {
            "entry": "C",
            "external_cohort": 1,
            "after_paired": "UNKNOWN",
            "after_inline": "PASS",
            "after_inline_reason": "ok",
            "after_modular": "UNKNOWN",
            "after_modular_reason": "residual_vc_requires_proof",
        }
        cases = {
            ("s", "a", "first"): case,
            ("s", "a", "second"): dict(
                case, after_modular_reason="no_concrete_candidate"
            ),
            ("s", "b", "one"): dict(
                case,
                after_inline="UNKNOWN",
                after_inline_reason="residual_vc_requires_proof",
            ),
            ("s", "c", "missing"): case,
        }

        def row(task, uid, arm, kind, n):
            return {
                "suite": "s",
                "task": task,
                "input": uid,
                "arm": arm,
                "queries": {kind: n},
            }

        rows = [
            row("a", "first", "modular", "return", 1),
            row("b", "one", "inline", "return", 2),
            row("b", "one", "modular", "call", 8),
        ]
        result = joint_blockers(cases, rows, [])
        self.assertEqual(result["open_arms"], {"modular": 3, "inline + modular": 1})
        proof = result["proof_only"]
        self.assertEqual(
            proof["inputs_by_vc_kinds"],
            {"return": 1, "call + return": 1, "unmapped": 1},
        )
        self.assertEqual(
            proof["tasks_by_vc_kinds"], {"call + return": 1, "unmapped": 1}
        )
        self.assertEqual(proof["inputs_with_one_vc"], 1)
        self.assertEqual(proof["inputs_by_open_vc_count"], {1: 1, 10: 1})
        self.assertEqual(proof["vcs_on_fully_mapped_inputs"], 11)
        # Eight call VCs are all on the same input, which still needs
        # a return proof in its other arm. Missing VC evidence earns no credit.
        self.assertEqual(proof["frontier"], [
            {"inputs": 1, "choices": [["return"]]},
            {"inputs": 2, "choices": [["call", "return"]]},
        ])
        ledger = {
            ("s", r["task"], r["input"], r["arm"], i): {
                "reason": "timeout" if r["arm"] == "modular" else "batch_open_root"
            }
            for r in rows
            for i in range(sum(r["queries"].values()))
        }
        totals = joint_blockers(cases, rows, [], ledger=ledger)["proof_only"]
        self.assertEqual(totals["only_interrupted"], 1)
        self.assertEqual(totals["inputs_by_reasons"], {"timeout": 1, "batch_open_root + timeout": 1})
        self.assertEqual(totals["vcs_by_reason"], {"timeout": 9, "batch_open_root": 2})
        ledger.popitem()
        with self.assertRaises(ValueError):
            joint_blockers(cases, rows, [], ledger=ledger)

    def test_count_blockers_once_per_input_and_across_all_examples(self):
        call = {
            "entry": "C",
            "external_cohort": 1,
            "after_paired": "UNKNOWN",
            "after_inline": "UNKNOWN",
            "after_inline_reason": "residual_vc_requires_proof",
            "after_modular": "UNKNOWN",
            "after_modular_reason": "residual_vc_requires_proof",
        }
        cases = {
            ("a", "task", "x"): call,
            ("a", "task", "y"): dict(
                call,
                after_inline="PASS",
                after_modular_reason="concrete_entry_unavailable",
            ),
            ("a", "task", "z"): dict(call, after_paired="FAIL"),
            ("b", "cb", "x"): dict(call, entry="callback", external_cohort=0),
        }
        rows = [
            {
                "suite": "a",
                "task": "task",
                "input": "y",
                "arm": "modular",
                "timeout_after_proof": {"proof_roots": ["r"]},
            }
        ]
        cb = {
            "task": "b/cb",
            "input": "x",
            "paired": "UNKNOWN",
            "inline": {"status": "UNKNOWN", "reason": "inline_unbound_annotation"},
            "modular": {"status": "UNKNOWN", "reason": "modular_unbound_annotation"},
        }
        counts = joint_blockers(cases, rows, [cb])
        self.assertEqual(
            counts["inputs"],
            {
                "residual_vc_requires_proof": 1,
                "timeout_after_proof": 1,
                "unbound_annotation": 1,
            },
        )
        self.assertEqual(
            counts["tasks"]["a"],
            {"residual_vc_requires_proof + timeout_after_proof": 1},
        )
        self.assertEqual(sum(counts["external"].values()), 2)

    def test_timeout_needs_checked_entry_and_unchanged_proof(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            goal = folder / "goal.v"
            goal.write_text("Definition R := True.")
            manifest = folder / "manifest.json"
            manifest.write_text(json.dumps({"files": {"goal": str(goal)}}))
            proof = {
                "certificate": "KERNEL_CHECKED",
                "proof_roots": ["R"],
                "goal_sha256": sha(goal),
                "manifest_sha256": sha(manifest),
                "proof_program": "exact I.",
                "proof_program_sha256": sha256(b"exact I.").hexdigest(),
            }
            attempt = {
                "reason": "qcp_timeout",
                "execution_error": "timeout",
                "original_manifest": str(manifest),
            }
            case = {"entry_match": {"attempts": [attempt]}}
            self.assertIsNone(checked_timeout(case))
            attempt["proof"] = proof
            self.assertEqual(checked_timeout(case)["proof_roots"], ["R"])
            proof["proof_program"] = "auto."
            with self.assertRaises(ValueError):
                checked_timeout(case)
            proof["proof_program"] = "exact I."
            goal.write_text("Definition R := False.")
            with self.assertRaises(ValueError):
                checked_timeout(case)

    def test_only_one_arm_left_and_dual_failures_are_distinct(self):
        subject = {
            "after_paired": "UNKNOWN",
            "after_modular": "UNKNOWN",
            "after_inline": "PASS",
            "after_inline_reason": "open",
            "after_modular_reason": "open",
            "external_cohort": 1,
            "entry": "C",
        }
        calls = {
            ("s", "t", "1"): subject,
            ("s", "t", "2"): dict(subject, after_inline="UNKNOWN"),
            ("s", "t", "3"): dict(subject, entry="callback"),
            ("s", "t", "4"): dict(subject, after_inline="FAIL", after_paired="FAIL"),
        }
        a = {
            "suite": "s",
            "task": "t",
            "input": "1",
            "arm": "modular",
            "cause": "open",
            "queries": {"return": 2},
        }
        rows = [a, dict(a, input="2"), dict(a, input="2", arm="inline")]
        result = summarize(calls, rows)
        self.assertEqual(result["external"], result["s"])
        self.assertEqual(result["s"]["modular"]["other_passed"], {"open": 1})
        self.assertEqual(result["s"]["inline"]["other_passed"], {})
        self.assertEqual(result["s"]["modular"]["open_queries"], {"return": 4})
        for broken in (rows[1:], [*rows, a], [dict(a, cause="missing"), *rows[1:]]):
            with self.assertRaises(ValueError):
                summarize(calls, broken)
