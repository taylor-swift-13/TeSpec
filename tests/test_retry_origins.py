"""Exercise the retry census without invoking a Rocq compiler."""
import json
import unittest
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.benchmark import retry_origins as replay


class RetryOriginTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "suite/task/retry-1"
        self.folder.mkdir(parents=True)

        def write(name, value):
            path = self.folder / name
            path.write_text(json.dumps(value))
            return str(path)

        h = self.h = "a" * 64
        self.fixed = dict(binary_sha256=h)
        self.header = dict(self.fixed, schema=replay.SCHEMA, first_sha256=h, resumed_sha256=h)
        write("job.json", dict(qcp={}))
        manifest = write("manifest.json", {})
        self.module = dict(module="Goal", goal_sha256=h, compiler_sha256=h, projected_sha256=h,
                           manifest_sha256=replay.sha(Path(manifest)))
        self.program = replay.sha256(b"proof").hexdigest()
        original = dict(kind="return", proof_roots=["goal"], status="UNKNOWN")
        verdict = dict(status="VALID", reason="original_decide_kernel_checked", vc_index=0,
                       certificate="KERNEL_CHECKED")
        proof = dict(verdict, input=replay.path_record({}, original), proof_roots=["goal"],
                     proof_program="proof", proof_program_sha256=self.program,
                     compiler=dict(sha256=h, declarations=dict(module="Goal", object_sha256=h,
                                   projection=dict(source_sha256=h))))
        self.artifact = Path(write("proof.json", proof))
        receipt = dict(verdict, artifact=str(self.artifact), sha256=replay.sha(self.artifact))
        inline = dict(id="one", target_layout={}, vc=dict(manifest=manifest),
                      vc_results=[dict(original, status="VALID", original_status="UNKNOWN", auto_decision=receipt)],
                      auto_route=dict(results=[receipt]))
        branches, self.costs = {}, {"one": {}}
        for arm, case in (("inline", inline), ("modular", dict(id="one"))):
            path = write(arm + ".json", dict(provenance={}, results=[case]))
            branches[arm] = dict(report=path)
            self.costs["one"][arm] = dict(report_sha256=replay.sha(Path(path)))
        report = write("report.json", dict(branches=branches, provenance=self.fixed))
        self.jobs = {"suite/task/retry-1": (replay.sha(Path(report)), self.costs)}
        part = dict(glob_sha256=h, wrapper_sha256=h, object_sha256=h, seconds=1.0)
        self.row = dict(self.module, arm=["suite", "task", "one", "inline"], context_sha256=h,
                        resolution_sha256=h, checks_sha256=h, full=part, projected=part.copy(),
                        full_bytes=100, projected_bytes=50, original_definitions=2, ax=1, modtype=1,
                        references=2, recorded_objects=[h], proof_programs=[self.program],
                        proved_roots=1, **{"def": 1})
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(replay.study, "receipts", return_value=self.costs))
        stack.enter_context(patch.object(replay.origins, "context", return_value=(h, h)))
        self.grammar = stack.enter_context(patch.object(replay, "application_count", return_value=1))
        self.verify = stack.enter_context(patch.object(replay.origins, "verify_case", return_value=self.row))

    def test_complete_census_and_offline_checks(self):
        inv, rows = replay.collect(self.root, self.fixed, self.jobs, build=self.root / "build")
        self.verify.assert_called_once()
        again, empty = replay.collect(self.root, self.fixed, self.jobs)
        self.assertEqual((again, empty), (inv, []))
        self.verify.assert_called_once()
        summary = replay.summarize(self.jobs, inv, rows)
        self.assertEqual((summary["retry_arms"], summary["arms"], summary["proof_receipts"]), (2, 1, 1))
        payload = dict(self.header, inventory=inv, rows=rows, timeout_seconds=30, summary=summary)
        replay.audit(dict(payload, payload_sha256=replay.digest(payload)), self.header, self.jobs)
        with self.assertRaisesRegex(ValueError, "identity"):
            replay.audit(dict(payload, payload_sha256=self.h), self.header, self.jobs)
        for edit in (lambda d: d["rows"].clear(), lambda d: d["inventory"].pop(),
                     lambda d: d["inventory"][0].update(report_sha256="b" * 64),
                     lambda d: d["rows"][0]["projected"].update(glob_sha256="bad"),
                     lambda d: d["rows"][0].update(proof_programs=["f" * 64]),
                     lambda d: d["summary"].update(references=3)):
            changed = deepcopy(payload)
            edit(changed)
            with self.assertRaises(ValueError):
                replay.audit(dict(changed, payload_sha256=replay.digest(changed)), self.header, self.jobs)

    def test_prior_grammar_is_inventoried_but_not_sent_to_the_kernel(self):
        self.grammar.return_value = 0
        inv, rows = replay.collect(self.root, self.fixed, self.jobs, build=self.root / "build")
        self.verify.assert_not_called()
        summary = replay.summarize(self.jobs, inv, rows)
        self.assertEqual((summary["projected_arms"], summary["proof_receipts"], rows), (1, 1, []))
        inv[0]["applications"] = 1
        with self.assertRaisesRegex(ValueError, "grammar selection"):
            replay.summarize(self.jobs, inv, rows)

    def test_changed_report_or_proof_stops_before_compilation(self):
        for path in (self.artifact, self.folder / "report.json", self.folder / "inline.json"):
            original = path.read_bytes()
            path.write_text("{}")
            with self.assertRaises(ValueError):
                replay.collect(self.root, self.fixed, self.jobs, build=self.root / "build")
            path.write_bytes(original)
        self.verify.assert_not_called()
