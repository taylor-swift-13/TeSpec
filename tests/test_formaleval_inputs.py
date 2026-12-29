"""Check literal extraction, provenance, and alignment without a C implementation."""

import hashlib
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import formaleval_inputs as inputs
from tools.benchmark.formaleval_sources import (
    DEFAULT_ROOT,
    MANIFEST,
    build_index,
    read_problem,
)


class ExampleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.doc = self.root / "task.md"
        self.meta = self.root / "meta.json"
        self.meta.write_text("{}")
        replace = patch.object(inputs, "SUPPLEMENT", self.meta)
        replace.start()
        self.addCleanup(replace.stop)

    def row(self, params, text, **metadata):
        task = "p912_sample"
        signature = f"int sample ( {params} )"
        source = "## Problem (HumanEval 912)\n" + text + "\n"
        self.doc.write_text(
            source + "## Reference Implementation\n>>> sample(47)\n999\n"
        )
        digest = hashlib.sha256(source.encode()).hexdigest()
        if metadata:
            meta = {
                "sha256": digest,
                "signature": signature,
                "note": "Explicit test mapping.",
                **metadata,
            }
            self.meta.write_text(json.dumps({task: meta}))
        return {
            "task": task,
            "problem": {"path": self.doc.name, "sha256": digest},
            "qcp": {"signature": signature, "function": "sample"},
        }

    def read(self, *args, **kwargs):
        return inputs.examples(self.root, self.row(*args, **kwargs))

    def test_strings_order_and_multiplicity(self):
        [e] = self.read(
            "char * * names , int names_size",
            """\
>>> sample({"}(", "cat", "cat", "[]", '()'})
-4""",
        )
        self.assertEqual(
            e["args"], {"names": ["}(", "cat", "cat", "[]", "()"], "names_size": 5}
        )
        self.assertEqual(e["line"], 2)
        self.assertEqual(e["expected"], -4)
        self.assertEqual(e["basis"], "statement")

    def test_prioritize_explicit_examples_and_bound_count(self):
        xs = self.read(
            "int n",
            "sample(0) = 57\nExamples:\n"
            + "\n".join(f"sample({i}) => true" for i in [2, 2, 3, 4, 5, 6]),
        )
        self.assertEqual([x["args"]["n"] for x in xs], [2, 3, 4, 5])
        self.assertTrue(all(x["expected"] is True for x in xs))
        self.assertEqual(self.read("int n", "No input supplied."), [])

    def test_wrong_types_and_arithmetic_are_rejected(self):
        for literal in (
            "true",
            "2**9",
            "foo(2)",
            '__import__("os")',
            "2147483648",
            "2.5",
            '"}"',
        ):
            with self.subTest(literal=literal):
                self.assertEqual(self.read("int n", f">>> sample({literal})"), [])
        self.assertEqual(self.read("char * s", r'>>> sample("a\u0000b")'), [])
        self.assertEqual(
            self.read("long long y", ">>> sample(-9223372036854775809)"), []
        )

    def test_ordered_positional_vectors(self):
        [s] = self.read(
            "long long * a , int a_size , long long * b , int b_size",
            "sample({-9223372036854775808, 1, 1}, {8, 3}) == false",
        )
        self.assertEqual(
            s["args"],
            {"a": [-9223372036854775808, 1, 1], "a_size": 3, "b": [8, 3], "b_size": 2},
        )
        self.assertFalse(s["expected"])

    def test_named_matrix_and_ragged_lengths(self):
        sig = "int * * arr , int arr_rows , int arr_cols , int count"
        [s] = self.read(
            sig, "Input:\n point_count: 5\n arr: {{4,2,3},{2,9,1}}\nOutput: -2"
        )
        self.assertEqual(
            s["args"],
            {"arr": [[4, 2, 3], [2, 9, 1]], "arr_rows": 2, "arr_cols": 3, "count": 5},
        )
        self.assertEqual(s["expected"], -2)
        ragged = "Input: arr={{3,9},{2}}, count=7\nOutput: 4"
        self.assertEqual(self.read(sig, ragged), [])
        [s] = self.read("int * * arr , int * row_sizes , int rows , int count", ragged)
        self.assertEqual(s["args"]["row_sizes"], [2, 1])
        self.assertEqual(s["args"]["rows"], 2)

    def test_buffer_extent_is_independent_of_stated_answer(self):
        sig = "const int * a , int a_size , int * out , int out_size"
        call = "sample({2,3,7})"
        self.assertEqual(self.read(sig, call), [])
        for answer in (" {2,3}", " false", " 100"):
            [s] = self.read(
                sig, call + " =>" + answer, extent={"of": "a", "scale": 2, "extra": -1}
            )
            self.assertEqual(s["args"]["out"], {"capacity": 5})
            self.assertEqual(s["args"]["out_size"], 5)
            self.assertEqual(s["basis"], "reviewed")

    def test_tagged_projection_distinguishes_float_and_integer(self):
        [s] = self.read(
            "int * tags , int * payload , int n",
            "sample([3,3.0,True,'x',-7]) == 4",
            encoding="tag_columns",
        )
        self.assertEqual(
            s["args"], {"tags": [1, 0, 0, 0, 1], "payload": [3, 0, 0, 0, -7], "n": 5}
        )

    def test_statement_and_signature_are_pinned(self):
        row = self.row("int a", "example_name(42) == true", aliases=["example_name"])
        [sample] = inputs.examples(self.root, row)
        self.assertEqual(sample["args"], {"a": 42})
        row["qcp"]["signature"] = "int sample ( int b )"
        with self.assertRaisesRegex(ValueError, "source changed"):
            inputs.examples(self.root, row)
        self.doc.write_text(self.doc.read_text().replace("42", "0"))
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            inputs.examples(self.root, row)

    def test_manual_values_have_no_oracle_and_must_fit(self):
        sample = {"line": 2, "basis": "manual", "values": [42]}
        [s] = self.read("int n", "Positive value.", samples=[sample])
        self.assertEqual(s["basis"], "manual")
        self.assertNotIn("expected", s)
        for bad in ({"expected": 1}, {"values": [True]}, {"line": 20}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.read("int n", "Positive value.", samples=[sample | bad])


@unittest.skipUnless(
    (DEFAULT_ROOT / MANIFEST).is_file(), "external FormalEval not installed"
)
class InputSnapshotTests(unittest.TestCase):
    def test_every_task_has_distinct_c_inputs(self):
        rows = build_index()
        counts = Counter()
        manual_only = 0
        for row in rows:
            with self.subTest(task=row["task"]):
                points = inputs.examples(DEFAULT_ROOT, row)
                self.assertTrue(1 <= len(points) <= 4)
                self.assertEqual(len(points), len({p["id"] for p in points}))
                self.assertEqual(
                    len(points), len({json.dumps(p["args"]) for p in points})
                )
                counts.update(p["basis"] for p in points)
                manual_only += all(p["basis"] == "manual" for p in points)
                lines = read_problem(DEFAULT_ROOT / row["problem"]["path"]).splitlines()
                parameters = inputs._parameters(row["qcp"]["signature"])
                for p in points:
                    self.assertTrue(lines[p["line"] - 1].strip())
                    self.assertEqual(list(p["args"]), list(parameters))
                    if p["basis"] != "statement":
                        self.assertTrue(p["assumptions"])
                    if p["basis"] == "manual":
                        self.assertNotIn("expected", p)
                    if row["cn"]:
                        self.assertEqual(
                            parameters, inputs._parameters(row["cn"]["signature"])
                        )
        self.assertEqual(manual_only, 4)
        self.assertEqual(counts, {"manual": 6, "statement": 310, "reviewed": 51})
