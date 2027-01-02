"""The inspection control changes neither the task order nor conditional proof reuse."""

import json
import unittest
from copy import deepcopy
from hashlib import sha256
from unittest.mock import patch

from tools.benchmark import inspection_replay as study


class InspectionReplay(unittest.TestCase):
    def setUp(self):
        self.bundle = study.read(study.ROOT / "paper/evidence/guarded-inspections.json")

    def test_complete_crossover_and_frozen_cold_run(self):
        result = study.summary(self.bundle)
        self.assertEqual(result, self.bundle["summary"])
        self.assertEqual(result["arms"], 16)
        self.assertEqual([r["compilations"] for r in result["runs"]], [40, 24, 24, 40])
        self.bundle["cold_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "cold transcript"):
            study.summary(self.bundle)

    def test_incomplete_or_confounded_trials_even_with_recomputed_hash(self):
        def duplicate_owner(trials):
            calls = trials[1]["calls"]
            calls[0][1] = calls[1][1]

        def change_proof_request(trials):
            for call in trials[1]["calls"][4:6]:
                call[2] = "0" * 64

        for edit in (
            lambda t: t.pop(),
            lambda t: t[0].update(mode=True),
            lambda t: t[2]["results"].pop(0),
            lambda t: t[0].update(cpu=-1),
            lambda t: t[3]["calls"][0].__setitem__(1, True),
            duplicate_owner, change_proof_request,
            lambda t: t[1]["calls"][2].__setitem__(2, t[1]["calls"][0][2]),
            lambda t: t[1]["calls"].reverse(),
            lambda t: t[1]["calls"].pop(),
            lambda t: t[0]["requests"].update(identity=8),
        ):
            with self.subTest(change=edit):
                data = deepcopy(self.bundle)
                edit(data["trials"])
                encoded = json.dumps(data["trials"], indent=2).encode()
                data["trials_sha256"] = sha256(encoded).hexdigest()
                with self.assertRaises(ValueError):
                    study.summary(data)

    def test_recompiled_lookup_must_match_the_cold_archive(self):
        cold = study.reference()
        cold.pop("summary")
        with patch.object(study.laws, "collect", return_value=cold) as compile_all:
            study.verify(None, cold=True)
            compile_all.assert_called_once_with(None, replay=True)
            cold["records"][0]["manifest_sha256"] = "0" * 64
            with self.assertRaisesRegex(ValueError, "cold replay"):
                study.verify(None, cold=True)
