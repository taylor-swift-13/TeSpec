"""Independent model controls: selection, source edit and exported equation."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.contract_model_controls import (
    confirm,
    edit,
    recover,
    reflection,
    select,
    transformed,
)


def example(facts="r == arbitrary(q)", resource="cell (x, q)"):
    return {
        "return_type": "int16",
        "result": "r",
        "require": [{"text": "PROP[]\nLOCAL[]\nSEP[ cell (x, q) ]\n", "exists": []}],
        "ensure": [
            {"text": f"PROP[ {facts} ]\nLOCAL[]\nSEP[ {resource} ]\n", "exists": []}
        ],
    }


class ModelControlTests(unittest.TestCase):
    def test_bijection_whole_integer_interval(self):
        for ctype, lo, hi in (("int8", -128, 127), ("uint8", 0, 255)):
            center = reflection(ctype)
            xs = range(lo, hi + 1)
            self.assertEqual([center - x for x in xs], list(reversed(xs)))
            self.assertTrue(all(center - x != x for x in xs))
        with self.assertRaises(ValueError):
            reflection("ptr")

    def test_annotation_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "test.c"
            text = "int calculate(int x) /*@ Require x > 0 Ensure __return == F(x) && alive(x) */;\n"
            other = text.replace("calculate", "other")
            src.write_text(other + text)
            job = {"source": str(src), "function": "calculate"}
            self.assertEqual(
                edit(job, -1, 2),
                other + text.replace("F(x)", "((-1) - (((-1) - (F(x)))))"),
            )
            src.write_text(text.replace("alive(x)", "alive(__return)"))
            with self.assertRaises(ValueError):
                edit(job, -1, 1)

    def test_all_remaining_constraints_unchanged(self):
        before = example("r == arbitrary(q); q > 0")
        expected = example("r == ((- 1) - arbitrary(q)); q > 0")
        self.assertEqual(transformed(before, 1), expected)
        self.assertEqual(transformed(before, 0), before)
        for bad in (
            example("r == h(r)"),
            example("r == h(x); r < 12"),
            example(resource="cell (x, r)"),
            before | {"ensure": before["ensure"] * 2},
        ):
            with self.assertRaises(ValueError):
                transformed(bad, 1)

    def test_strict_model_selection(self):
        records = {"a": {"single": "1", "models": "1"}}
        claim = {
            "kind": "model",
            "decision": "agrees",
            "observed": {"return": 2},
            "dependency_check": "disjoint",
            "id": "a",
            "line": 2,
            "index": 0,
            "name": "reference",
            "sha256": "digest",
        }
        self.assertEqual(list(select(records, [claim])), [("a", [claim])])
        for change in (
            {"decision": "forbidden"},
            {"observed": {"return": False}},
            {"observed": {"bytes": [[0, 1]]}},
        ):
            self.assertFalse(list(select(records, [claim | change])))
        with self.assertRaises(ValueError):
            list(select(records, [claim, claim]))
        with self.assertRaises(ValueError):
            list(select(records, [claim | {"dependency_check": "shared_definition"}]))

    def test_recovery_hides_exit_and_rejects_missing_models(self):
        witness = {
            "args": {"x": 2},
            "initial_bytes": [],
            "require_branch": 2,
            "return_value": 9,
            "final_bytes": [],
        }
        with patch("tools.contract_model_controls.extract", return_value=[]) as extract:
            with self.assertRaises(ValueError):
                recover({}, {}, {"bind": {}, "index": 1}, witness)
            trial = extract.call_args.args[3][0]
            self.assertEqual(
                trial["input"],
                {"args": {"x": 2}, "initial_bytes": [], "require_branch": 2},
            )

    def test_vacuity_is_never_an_agreement(self):
        row = {"id": "test", "status": "PASS", "reason": "vacuous", "entry": "UNSAT"}
        with self.assertRaises(ValueError):
            confirm(row, Path("."))

    def test_unknown_is_never_a_detection(self):
        row = {"id": "test", "status": "UNKNOWN", "reason": "solver_timeout"}
        with self.assertRaises(ValueError):
            confirm(row, Path("."), "FAIL", "forbidden_observation")


if __name__ == "__main__":
    unittest.main()
