"""Offline audit of C captures, goal syntax and the group membership of receipts."""

import copy
import csv
import unittest
from unittest.mock import patch

from tools.benchmark import realization_evidence as review
from tools.benchmark import runtime_prefix


class Records(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        evidence = review.ROOT / "paper/evidence"
        cls.records = review.read(evidence / "realizations-realized.json")["records"]
        cls.diag = review.read(evidence / "realizations-denials.json")["receipts"]
        with (review.ROOT / "benchmark/comparison/realizations/legacy.csv").open() as f:
            cls.rows = list(csv.DictReader(f))

    def test_offline_original_program(self):
        with patch(
            "subprocess.Popen", side_effect=AssertionError("compiler outside replay")
        ):
            summary = review.audit(self.rows, self.diag, self.records)
            self.assertEqual(summary["inputs"], len(self.diag))
            self.assertEqual(
                summary["pairs"], sum(r["latest_paired"] == "CRASH" for r in self.rows)
            )

    def test_forged_capture_ownership_and_arithmetic(self):
        a = next(k for k in self.records if self.records[k]["goal"])
        b = next(
            k for k in self.records if self.records[k]["receipt"]["replay"]["frame"]
        )
        for key, path, value in (
            (a, ["goal"], "Goal True."),
            (a, ["receipt", "replay", "operation", "operands"], [0]),
            (a, ["receipt", "assumptions"], []),
            (b, ["capture"], "{}"),
            (b, ["receipt", "batch"], [b, b]),
            (b, ["receipt", "replay", "frame"], []),
            (b, ["receipt", "compiler_sha256"], "0" * 64),
        ):
            records = copy.deepcopy(self.records)
            obj = records[key]
            for name in path[:-1]:
                obj = obj[name]
            obj[path[-1]] = value
            with self.subTest(field=path), self.assertRaises(ValueError):
                review.audit(self.rows, self.diag, records)

    def test_no_archived_rocq_commands(self):
        malformed = "Definition entry := True.\nGoal True. Proof. exact I. Qed."
        with self.assertRaises(ValueError):
            with patch.object(
                review, "root_bodies", return_value={"p_precondition_wit_1": malformed}
            ):
                review.arithmetic_goal("", "p_safety_wit_1", "p_precondition_wit_1")


class PrefixControls(unittest.TestCase):
    def test_warm_object_requires_predecessor_and_same_imports(self):
        def arm(on):
            return [
                dict(
                    key=k,
                    local=k,
                    compiler="c",
                    runtime=r,
                    request=k,
                    prefix_hit=hit if on else None,
                    elapsed_ms=100,
                )
                for k, r, hit in [
                    ("a", "1", False),
                    ("b", "1", True),
                    ("c", "2", False),
                ]
            ]

        rows = [arm(on) for on in (False, True, True, False)]
        self.assertEqual(runtime_prefix.summarize(rows)["enabled"]["prefix_hits"], 1)
        for i, field, bad in [
            (0, "prefix_hit", True),
            (2, "prefix_hit", True),
            (0, "request", "b"),
            (1, "compiler", "different"),
        ]:
            altered = copy.deepcopy(rows)
            altered[1][i][field] = bad
            with self.subTest(change=field), self.assertRaises(ValueError):
                runtime_prefix.summarize(altered)
