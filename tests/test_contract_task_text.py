"""Check independent extraction on fresh task texts and renamed signatures."""

import hashlib
import tempfile
import unittest
from pathlib import Path

from spectest.contract_law import Law
from spectest.contract_task_text import (
    bind_examples,
    extract,
    inspect,
    resolve_references,
)


def signature(*args, slots=()):
    return {
        "return_type": "int32",
        "args": [{"name": name, "ctype": t} for name, t in args],
        "with": [{"name": name, "type": t} for name, t in slots],
        "require": [{"text": "candidate <= 8"}],
    }


class TaskText(unittest.TestCase):
    def test_associate_sources_without_reading_implementation_or_assertions(self):
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "api.c"
            prose = "\nInput: t=1\nOutput: 7\n"
            source.write_text("\n/*" + prose + "*/\nint f(int t);")
            problem = source.with_name("problem.txt")
            problem.write_text("Return t + 6.")
            before = inspect(source)
            source.write_bytes(
                source.read_bytes() + b"\n/* Input: t=3\nOutput: 6 */\n\xff"
            )
            self.assertEqual(before, inspect(source))
            self.assertEqual(before[0]["source"], "problem.txt")
            self.assertEqual(
                before[1]["sha256"], hashlib.sha256(prose.encode()).hexdigest()
            )
            self.assertEqual(before[1]["examples"][0]["line"], 3)
            problem.unlink()
            source.write_text("/*@" + prose + "*/\nint f(int t);")
            self.assertEqual(inspect(source), [])

    def test_arithmetic_command_free_variables_and_closed_grammar(self):
        signature_xy = signature(("x", "int32"), ("y", "int32"))
        doc = extract(
            "Return the product of y and x.\nReturn x * (3 - y).\nReturn y + z."
        )
        tests = list(bind_examples(doc, signature_xy))
        self.assertEqual(
            [t["predicate"] for t in tests],
            ["result == (arg.y * arg.x)", "result == (arg.x * (3 - arg.y))"],
        )
        for t in tests:
            self.assertEqual(t["basis"], "conditional")
            Law({"all": t["predicate"]}).validate(signature_xy)
        for expr in [
            "x // 2",
            "x ** 2",
            "x # discarded",
            "__import__('os')",
            "(lambda: y)()",
            "y.attr",
        ]:
            with self.subTest(expr=expr):
                self.assertEqual(extract("Return " + expr + ".")["commands"], [])

    def test_scalar_examples_do_not_consume_duplicate_variables(self):
        doc = extract("Input:\nx: 7\nx: 2\nOutput: 5\nInput: x=2\nOutput: -1")
        self.assertEqual(len(doc["examples"]), 1)
        (ex,) = bind_examples(doc, signature(("x", "int32")))
        self.assertEqual(ex["bind"]["args"], {"x": 2})
        self.assertEqual(ex["predicate"], "result == -1")

    def test_alternatives_are_not_universal_laws(self):
        doc = extract(
            "Input: value=4\nOutput: 7\nExplanation: 8 is also a valid answer."
        )
        self.assertEqual(doc["examples"][0]["alternatives"], [8])
        self.assertEqual(list(bind_examples(doc, signature(("value", "int32")))), [])

    def test_string_literals_are_not_delimiters(self):
        d = extract('foo({"{","}"}) should return true.')
        c = signature(
            ("p", "int8 **"), ("count", "int32"), slots=(("x", "list(list(Z))"),)
        )
        (ex,) = bind_examples(d, c)
        self.assertEqual(ex["basis"], "conditional")
        self.assertEqual(ex["bind"]["values"], {"x": [[123, 0], [125, 0]]})

    def test_matrix_alignment_and_ragged_rejection(self):
        doc = extract("Input:\nbase : {{2,3},{4,5}}\nextra_q: 8\nOutput: 9")
        for ctype in ("int32 *", "int32 **"):
            args = (
                ("base", ctype),
                ("count_rows", "int32"),
                ("count_cols", "int32"),
                ("q", "int32"),
            )
            slots = (("things", "list(list(Z) )"),)
            c = signature(*args, slots=slots)
            (row,) = bind_examples(doc, c)
            self.assertEqual(
                row["bind"]["args"],
                {"base": 4096, "count_rows": 2, "count_cols": 2, "q": 8},
            )
            self.assertEqual(row["bind"]["values"], {"things": [[2, 3], [4, 5]]})
            other = signature(*args, slots=slots + (("more", "list(list(Z))"),))
            self.assertEqual(list(bind_examples(doc, other)), [])
        doc["examples"][0]["inputs"]["base"] = [[1, 2], [9]]
        self.assertEqual(list(bind_examples(doc, c)), [])

    def test_follow_one_explicit_reference_and_reject_conflict(self):
        sources = {}
        with tempfile.TemporaryDirectory() as d:
            for name, text in (
                ("x", "Alternate version of fun."),
                ("y", "Input: v=7\nOutput: 12"),
                ("z", "Input: v=7\nOutput: 10"),
            ):
                f = Path(d) / (name + ".c")
                f.write_text("/*" + text + "*/")
                sources[name] = inspect(f)
        result = resolve_references(sources, {"x": "new", "y": "fun", "z": "other"})
        imported = result["x"][1]
        self.assertEqual(imported["via"]["target"], "fun")
        (test,) = bind_examples(imported, signature(("v", "int32")))
        self.assertEqual(test["basis"], "conditional")
        conflict = resolve_references(sources, {"x": "new", "y": "fun", "z": "fun"})
        self.assertEqual(conflict["x"], sources["x"])

    def test_affine_search_is_not_the_result_oracle(self):
        doc = extract(
            "- 1 <= samples.length < 7\n- -2 <= samples[i] < 5\n- 1 <= weight <= samples.length"
        )
        self.assertEqual(
            [(b["low"], b["high"]) for b in doc["bounds"]],
            [(1, 6), (-2, 4), (1, "samples.length")],
        )
        c = signature(
            ("xs", "int32 *"),
            ("n", "int32"),
            ("u", "int32"),
            slots=(("data", "list(Z)"),),
        )
        rows = list(bind_examples(doc, c))
        self.assertTrue(
            all(t["predicate"] is None and t["basis"] == "conditional" for t in rows)
        )
        self.assertIn([4, 4, 1], [t["bind"]["values"]["data"] for t in rows])
        self.assertEqual(
            rows, list(bind_examples(doc, c | {"ensure": [{"text": "answer == -7"}]}))
        )
        broken = extract("1 <= x.length <= 8\n2 <= y[j] <= 4")
        self.assertEqual(list(bind_examples(broken, c)), [])

    def test_malformed_and_non_literal_examples_are_skipped(self):
        for example in (
            "Input: x=foo()\nOutput: 1",
            "Input: x=[]\nOutput: x",
            "foo(1,2) should return true or false.",
            "foo({-1,0]) should return 1.",
            "bar(4294967296) should return true.",
        ):
            self.assertEqual(extract(example)["examples"], [])
