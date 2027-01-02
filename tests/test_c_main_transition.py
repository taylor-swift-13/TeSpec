"""The timed C protocol preserves every captured call and drops only numeric jobs."""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from tools.benchmark import automation, paired_repeat as pair


class DriverProtocol(unittest.TestCase):
    def test_only_a_verified_in_pool_run_owns_its_callbacks(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name) / "final"
            folder.mkdir()
            meta = folder / "run.json"
            old = dict(callback_fallback=True, without_hints=True)
            current = dict(old, callback_fallback=False, callback_mains=True,
                           callback_archive_sha256=pair.sha(pair.cb.ARCHIVE))
            (folder / "callbacks.json").write_text("{}")
            meta.write_text(json.dumps(old))
            self.assertEqual(pair.callback_folder(folder), folder.parent / "callbacks")
            meta.write_text(json.dumps(current))
            self.assertEqual(pair.callback_folder(folder), folder)
            for change in (dict(callback_fallback=True), dict(without_hints=False),
                           dict(callback_archive_sha256="bad"), dict(callback_mains=1)):
                meta.write_text(json.dumps(dict(current, **change)))
                with self.subTest(change=change), self.assertRaises(ValueError):
                    pair.callback_folder(folder)

    def test_job_digest_ignores_only_binary_and_runtime_locations(self):
        job = dict(qcp=dict(binary="a", qcip_root="b", timeout_seconds=2),
                   function="f", binds=[dict(id="u", args={}, memory=[])])
        other = dict(job, qcp=dict(job["qcp"], binary="x", qcip_root="y"))
        self.assertEqual(pair.job_digest(job), pair.job_digest(other))
        other["qcp"]["timeout_seconds"] += 1
        self.assertNotEqual(pair.job_digest(job), pair.job_digest(other))

    def test_callback_ledger_replaces_only_missing_supplementary_evidence(self):
        key = dict(suite="s", task="job", input="main")
        row = dict(key, driver="callback_main", paired_after_schedule="UNKNOWN",
                   inline="PASS", modular="UNKNOWN", scheduled_limit="",
                   modular_reason="residual_vc_requires_proof")
        entry = dict(key, arm="modular", cause=row["modular_reason"],
                     attempted=1, queries={"return": 1})
        callback = dict(task="s/job", input="main", modular=dict(original_vcs=1))
        for records, expected in [([], ("unclassified", None, None)),
                                  ([entry], ("proof_only", {"return": 1}, {}))]:
            details = {}
            automation.submission_stages([row], records, [callback], details=details)
            self.assertEqual(details[pair.key(row)], expected)


class TimedJobs(unittest.TestCase):
    """Use published driver identities with synthetic per-job controls."""
    def setUp(self):
        panel = pair.read(pair.ROOT / pair.panel.EVIDENCE / "trails-repeat.json")
        rows = panel["inputs"]
        names = {r["suite"] + "/" + r["task"]: r["driver"] for r in rows}
        captured = {k: pair.digest(["main", k]) for k in names}
        removed = {k: pair.digest(["numeric", k]) for k in names if names[k] == "callback_main"}
        jobs = dict(captured=captured, removed=removed)
        fixed = dict(panel["fixed"], jobs_sha256=pair.digest(sorted([*captured.values(), *removed.values()])))
        after = dict(fixed, c_main=True, jobs_sha256=pair.digest(sorted(captured.values())))
        calls = {pair.key(r): ({k: v for k, v in r.items()
                               if k not in (*pair.RUNS, "driver", "external")}, r["repeat"]) for r in rows}
        self.old = fixed, dict(_jobs=jobs), calls, {}
        self.new = (after, dict(_jobs=dict(captured=captured.copy(), removed={}),
                                c_main=pair.c_main_metadata(rows, after["jobs_sha256"])), calls, {})

    def test_legacy_and_in_pool_repeats_reconstruct_fixed_inputs(self):
        for before, after in ((self.old, self.old), (self.old, self.new), (self.new, self.new)):
            result = pair.compare(before, after, set())
            self.assertNotIn("_jobs", result["primary"])
            self.assertNotIn("_jobs", result["repeat"])
            transition = result.get("c_main_transition")
            self.assertEqual(transition is not None, before is not after)
            self.assertEqual(pair.transition_fixed(before[0], transition, result["repeat"], result["inputs"]),
                             after[0])
            self.assertEqual(len(result["inputs"]), 765)
            if transition:
                self.assertEqual(len(transition["captured"]), 545)
                self.assertEqual(len(transition["removed"]), 4)
        with self.assertRaises(ValueError):
            pair.compare(self.new, self.old, set())

    def test_no_omissions_or_changes_on_either_side(self):
        after = deepcopy(self.new)
        after[1]["_jobs"]["captured"].popitem()
        with self.assertRaisesRegex(ValueError, "different C jobs"):
            pair.compare(self.old, after, set())
        record = pair.compare(self.old, self.new, set())
        change = record["c_main_transition"]
        for mutate in (lambda x: x["removed"].popitem(), lambda x: x["captured"].popitem(),
                       lambda x: x["captured"].update(dict.fromkeys(x["removed"], "0" * 64))):
            bad = deepcopy(change)
            mutate(bad)
            with self.assertRaisesRegex(ValueError, "different C jobs"):
                pair.transition_fixed(self.old[0], bad, record["repeat"], record["inputs"])
        for field in ("main_sha256", "entry_sha256", "bind_sha256", "limits"):
            rows = list(record["inputs"])
            rows[0] = dict(rows[0], **{field: "changed"})
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "different C panel"):
                pair.transition_fixed(self.old[0], change, record["repeat"], rows)
