"""Mutate only the selected clauses and reject mismatched archived observations."""

import unittest
from copy import deepcopy

from tools.benchmark import body_controls as controls


class Interventions(unittest.TestCase):
    def test_changes_one_clause_even_when_the_name_occurs_in_c(self):
        src = """int f(int x) /*@ top <= step Require emp Ensure __return == x && emp */;
int f(int x) /*@ step With v Require x == v && emp Ensure __return == v && emp */
{ int step = x; return step; }"""
        for key, fragment in (
            ("outer", "Ensure __return == x"), ("inner", "Ensure __return == v"),
            ("entry", "Require x == v"),
        ):
            expected = src.replace(fragment, fragment.replace(" ", " (0 == 1) && ", 1))
            self.assertEqual(controls.contradict(src, "f", "top", key), expected)
        with self.assertRaises(ValueError):
            controls.contradict(src.replace("x == v", "x == v || x == 2"), "f", "top", "entry")

    def test_verdict_alone_cannot_confirm_intervention(self):
        ok = {"input": "same", "status": "PASS", "entry": "MATCHED", "witness": "x",
                  "execution": "a", "invalid": [], "goal": "initial"}
        bad = dict(ok, status="FAIL", invalid=["return"], goal="changed")
        missing = dict(ok, status="UNKNOWN", witness=None, entry="UNKNOWN")
        base = {"inline": ok, "modular": ok, "joint": "PASS"}
        row = {"baseline": base, "body_ensure": base, "selected_ensure": dict(base, inline=bad, joint="FAIL"),
                   "body_require": {"inline": missing, "modular": missing, "joint": "UNKNOWN"}}
        controls.verify_row(row)
        for key, val in (("witness", "w"), ("execution", "b"), ("input", "other"),
                         ("invalid", ["safety"]), ("goal", "initial")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                other = deepcopy(row)
                other["selected_ensure"]["inline"][key] = val
                controls.verify_row(other)
