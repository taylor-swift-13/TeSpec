"""The goal microbenchmark must preserve submitted groups and path checks."""

import json
import tempfile
import unittest
from pathlib import Path

from spectest.heap_encoding import Unsupported

from tools.benchmark.goal_reuse import audit, measure, sha, summarize


class GoalReuseTests(unittest.TestCase):
    def test_interleaving_and_changed_queries(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "goal.v"
            path.write_text("Definition first := True.\nDefinition last := False.\n")
            manifest = path.with_suffix(".json")
            vc = {
                "manifest": str(manifest),
                "files": {"goal": str(path)},
                "immutable_sha256": {"goal": sha(path)},
                "target_layout": {},
                "coq_dependencies": [],
                "runtime_dependencies": [],
            }
            manifest.write_text(json.dumps(vc))
            sources = [path.read_bytes()]
            groups = {0: ["first"], 4: ["last"]}
            work = [("arm", vc, sources, groups)]
            samples = [measure(work, flag) for flag in (False, True, True, False)]
            names = ("goal_module.py", "auto_original_arm.py", "auto_definitions.py")
            source = dict.fromkeys(names, "source")
            version = dict(
                binary_sha256="binary",
                frontend_sha256={"spectest/" + k: v for k, v in source.items()},
            )
            study = dict(versions=[{}, version], run={"manifest_sha256": "archive"})
            result = dict(
                schema="tespec-goal-reuse/v1",
                binary_sha256="binary",
                sources=source,
                manifest_sha256="archive",
                arm_inputs=1,
                samples=samples,
                summary=summarize(samples),
            )
            audit(study, result)
            with self.assertRaisesRegex(ValueError, "different source"):
                audit(study, dict(result, manifest_sha256="other"))
            with self.assertRaisesRegex(ValueError, "inconsistent workload"):
                audit(study, dict(result, arm_inputs=2))
            for name in ("wall_seconds", "cpu_seconds"):
                original = samples[0][name]["total"]
                samples[0][name]["total"] = original + 1
                with self.assertRaisesRegex(ValueError, "inconsistent timing"):
                    audit(study, result)
                samples[0][name]["total"] = original
            self.assertEqual(samples[0]["counts"]["found"], 2)
            self.assertEqual(samples[0]["caches"]["_recent"]["hits"], 0)
            self.assertEqual(samples[1]["caches"]["_recent"]["hits"], 2)
            self.assertEqual(samples[1]["caches"]["_library_paths"]["hits"], 1)
            groups[4] = ["first"]
            samples[1] = measure(work, True)
            with self.assertRaisesRegex(ValueError, "changed query results"):
                summarize(samples)
            sources.append(b'Load "hidden.v".')
            for flag in (False, True):
                with self.assertRaisesRegex(
                    Unsupported, "modified_checker_environment"
                ):
                    measure(work, flag)
