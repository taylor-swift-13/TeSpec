"""The benchmark may vary the parser cache, never the environment."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.benchmark.definition_reuse import measure, summarize


class DefinitionReplayTests(unittest.TestCase):
    def test_equal_environments_are_required_in_all_arms(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            goal = root / "goal.v"
            goal.write_text("Require Import Aux.\nDefinition check := True.\n")
            source = root / "Aux.v"
            source.write_text("Definition twice (x : Z) : Z := x + x.\n")
            manifest = root / "manifest.json"
            vc = {
                "files": {"goal": str(goal)},
                "immutable_sha256": {
                    "goal": hashlib.sha256(goal.read_bytes()).hexdigest()
                },
                "target_layout": {},
                "coq_dependencies": [
                    {
                        "module": "Aux",
                        "staged": str(source),
                        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                    }
                ],
                "runtime_dependencies": [],
            }
            manifest.write_text(json.dumps(vc))
            vc["manifest"] = str(manifest)
            workload = [(arm, vc) for arm in ("inline", "modular")]
            samples = [measure(workload, flag) for flag in (False, True, True, False)]
            stats = summarize(samples)
            self.assertEqual(samples[0]["loads"], {"resolved": 2})
            self.assertEqual(stats["disabled"]["parses"], 2)
            self.assertEqual(stats["enabled"]["parses"], 1)
            samples[2]["contexts_sha256"] = "0" * 64
            with self.assertRaisesRegex(ValueError, "changed definitions"):
                summarize(samples)
