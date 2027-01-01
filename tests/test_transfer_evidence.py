"""Exercise the released evidence checkers without launching a prover or CN."""

import csv
import json
import unittest
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.benchmark import repeat_native


def digest(text):
    return sha256(text.encode()).hexdigest()


def proof(kind, index):
    family = "return" if kind == "return" else "partial_solve"
    return {
        "index": index,
        "roots": [f"target_{family}_wit_{index}"],
        "program_sha256": digest(f"proof {kind}"),
        "vc_sha256": digest(kind),
    }


class TransferEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The native replay checks below also run in a stdlib-only environment.
        from tools.benchmark import transfer_evidence

        cls.study = transfer_evidence

    def setUp(self):
        self.key = ("fe", "sample", "point")
        self.binary = digest("executor")
        identity = {k + "_sha256": digest(k) for k in ("source", "main", "entry")}
        call = dict(identity, before_paired="UNKNOWN", after_paired="PASS",
                    after_inline_kernel_vcs=3, after_modular_kernel_vcs=2)
        self.calls = {self.key: call}
        prior = dict(identity, task="fe/sample", id="point", status="CLOSED_PROJECTION",
                     context_sha256=digest("entry goal"),
                     candidate={"with": {"x": 5}, "exists": {"ys": [[7], []]}})
        self.archive = {"calls": [dict(prior, arm=m) for m in ("inline", "modular")]}
        self.data = {"binary": self.binary, "arms": []}
        for mode in ("inline", "modular"):
            hints = {"I:x": 5, "I:rows": [[7], []]}
            checks = {"require": proof("require", 0), "return": proof("return", 1)}
            if mode == "inline":
                hints["O:ys"] = [[7], []]
                checks["ensure"] = proof("ensure", 2)
            self.data["arms"].append({
                "key": [*self.key, mode], "entry_goal": prior["context_sha256"],
                "goal": digest(mode), "context": digest("context"), "raw": digest("raw"),
                "hints": hints, "checks": checks, "vc_count": len(checks),
            })

    def verify(self, data):
        return self.study.verify(data, self.archive, self.calls, self.binary)

    def test_two_arms_share_one_entry_and_only_inline_chooses_outputs(self):
        self.assertEqual(self.verify(self.data), {"calls": 1, "kernel_checks": 5})
        for arm, patch in (
            (0, {"O:ys": [[7]]}),
            (1, {"O:ys": [[7], []]}),
            (1, {"I:rows": [[8], []]}),
            (0, {"extra": 5}),
        ):
            data = deepcopy(self.data)
            data["arms"][arm]["hints"].update(patch)
            with self.subTest(arm=arm, patch=patch), self.assertRaises(ValueError):
                self.verify(data)
        # Agreement between the two arms cannot replace the archived binding.
        for arm in self.data["arms"]:
            arm["hints"]["I:x"] = 6
        with self.assertRaises(ValueError):
            self.verify(self.data)

    def test_transfer_needs_the_original_driver_and_distinct_proofs(self):
        for change in ({"main_sha256": digest("other")}, {"after_paired": "UNKNOWN"},
                       {"after_inline_kernel_vcs": 2}):
            calls = {self.key: self.calls[self.key] | change}
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.study.verify(self.data, self.archive, calls, self.binary)
        for change in ({"index": 0}, {"roots": ["target_return_wit_1"]},
                       {"program_sha256": ""}):
            data = deepcopy(self.data)
            data["arms"][0]["checks"]["ensure"].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.verify(data)

    def test_shortened_output_must_block_exactly_the_refuted_post_guard(self):
        from tools.benchmark import column_controls

        roots = self.data["arms"][0]["checks"]["ensure"]["roots"]
        mutation = {"column": "O:ys", "before": [[7], []], "after": [[7]]}
        control = {
            "input": "point", "mutation": mutation, "entry_goal_sha256": digest("entry goal"),
            "original_executor_sha256": digest("raw"), "original_goal_sha256": digest("inline"),
            "original_guard_sha256": digest("ensure"), "changed_guard_sha256": digest("short"),
            "binding_guard_sha256": digest("require"), "guard_vc": 0, "post_guard_vc": 2,
            "binding_roots": ["target_partial_solve_wit_0"], "negated_roots": roots,
            "blocked_vcs": [2], "valid_vcs": 2, "post_guard_pending": True,
            "pre_guard_status": "VALID", "original_status": "PASS", "complete": False,
            "overall": "UNKNOWN", "changed_guard_status": "UNKNOWN",
            "return_vcs": [{"index": 1, "roots": ["target_return_wit_1"], "status": "VALID"}],
            "certificate": "KERNEL_CHECKED", "proof_sha256": digest(column_controls.negate(roots)),
        }
        bundle = {
            "schema": "tespec-column-controls/v1", "binary_sha256": self.binary,
            "script_sha256": sha256(Path(column_controls.__file__).read_bytes()).hexdigest(),
            "controls": [control],
        }
        self.assertEqual(self.study.verify_controls(self.data, bundle), 1)
        for change in (
            {"mutation": mutation | {"column": "I:rows"}},
            {"mutation": mutation | {"after": [[]]}},
            {"changed_guard_sha256": digest("ensure")},
            {"post_guard_vc": 0}, {"blocked_vcs": [0, 2]}, {"valid_vcs": 1},
            {"post_guard_pending": False}, {"return_vcs": []}, {"complete": True},
            {"certificate": "UNCHECKED"}, {"proof_sha256": digest("unrelated")},
        ):
            altered = bundle | {"controls": [control | change]}
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.study.verify_controls(self.data, altered)


class NativeRepeatTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.table = root / "comparison/covers/formaleval.csv"
        self.path = root / "repeat.json"
        # Retain one real paired input and its recorded control location.
        _, row, ref = next(
            item for item in repeat_native.cohort(repeat_native.TABLE)
            if item[1]["same_code"] == "True" and item[1]["cn_control_detected"] == "True"
        )
        self.table.parent.mkdir(parents=True)
        with self.table.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(row))
            writer.writeheader()
            writer.writerow(row)
        runtime = root / "formaleval/runtime/runtime.jsonl"
        runtime.parent.mkdir(parents=True)
        runtime.write_text(json.dumps(ref) + "\n")
        costs = {stage: 0.001 for stage in repeat_native.STAGES}
        self.table.with_suffix(".json").write_text(json.dumps({
            "costs": {"cn_stage_seconds": costs, "cn_same_code_stage_seconds": costs}
        }))
        self.data = {"receipt_sha256": ref["receipt_sha256"], "records": []}
        for role, prefix in repeat_native.ROLES.items():
            first = {
                "report_sha256": row["cn_report_sha256"] if not prefix else digest(role),
                "evidence_sha256": repeat_native.fingerprint(ref, bool(prefix), prefix),
                "returncode": 2 if prefix else 0,
                "stage_us": dict.fromkeys(repeat_native.STAGES, 1000),
            }
            trial = first | {"report_sha256": digest("repeat " + role),
                             "stage_us": dict.fromkeys(repeat_native.STAGES, 2000)}
            self.data["records"].append({
                "task": row["task"], "id": row["id"], "same_code": True, "role": role,
                "first": first, "repeat": trial, "agree": True,
            })

    def verify(self, data):
        # Refresh the envelope so the checker must inspect the altered records.
        data["records_sha256"] = repeat_native.digest(data["records"])
        self.path.write_text(json.dumps(data))
        return repeat_native.verify(self.path, self.table)

    def test_independent_reports_may_have_different_timings(self):
        summary = self.verify(self.data)
        self.assertEqual(summary["all"], summary["same_code"])
        self.assertEqual(summary["all"]["matching_trials"], 2)
        self.assertEqual(summary["all"]["negative"]["repeat"]["execute"], 0.002)

    def test_replay_requires_a_distinct_report_and_complete_negative_control(self):
        pos, neg = self.data["records"]
        for change in ({"report_sha256": pos["first"]["report_sha256"]},
                       {"returncode": 0}, {"stage_us": {"compile": 1000}}):
            altered = neg | {"repeat": neg["repeat"] | change}
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.verify(self.data | {"records": [pos, altered]})
        with self.assertRaises(ValueError):
            self.verify(self.data | {"records": [pos]})

    def test_matching_forged_digests_cannot_replace_control_evidence(self):
        pos, neg = self.data["records"]
        for run in ("first", "repeat"):
            neg[run]["evidence_sha256"] = pos[run]["evidence_sha256"]
        with self.assertRaises(ValueError):
            self.verify(self.data)

    def test_first_run_times_must_reproduce_the_released_totals(self):
        self.data["records"][0]["first"]["stage_us"]["compile"] += 1
        with self.assertRaisesRegex(ValueError, "cn_stage_seconds"):
            self.verify(self.data)
