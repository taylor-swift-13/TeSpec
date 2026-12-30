"""Concrete callers depend on typed examples, never on predicted answers."""

import json
import tempfile
import unittest
from pathlib import Path

from tools.benchmark import formaleval_main as fe
from tools.benchmark.formaleval_sources import MANIFEST


class FormalEvalMainTests(unittest.TestCase):
    def test_nested_storage_and_uninitialized_capacity(self):
        row = {
            "qcp": {
                "signature": "void f ( const char * * names , int n , double * out )",
                "function": "f",
            },
        }
        point = {
            "args": {"n": 2, "out": {"capacity": 3}, "names": ["a", ""]},
            "expected": [999],
            "bind": {"args": {"n": -300}, "memory": []},
        }
        self.assertEqual(
            fe.driver(row, point),
            """int main(void) {
    char buf0[2] = {97, 0};
    char buf1[1] = {0};
    const char * buf2[2] = {buf0, buf1};
    double buf3[3];
    f(buf2, 2, buf3);
    return 0;
}
""",
        )

    def test_floating_arrays_can_be_called_without_a_memory_binding(self):
        row = {"qcp": {"signature": "int f ( double * x )", "function": "f"}}
        point = {"args": {"x": [1.5, -2.75]}, "blocked": "typed memory unsupported"}
        self.assertIn("double buf0[2] = {1.5, -2.75};", fe.driver(row, point))

    def test_unmodified_source_and_standalone_prototype(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for directory in (
                "input/humaneval",
                "raw/humaneval",
                "QualifiedCProgramming/QCP_examples/QCP_demos_LLM",
                "QualifiedCProgramming/QCP_examples/QCP_demos_human",
                "QualifiedCProgramming/QCP_examples/stdlib",
                MANIFEST.parent,
            ):
                (root / directory).mkdir(parents=True)
            (root / MANIFEST).write_text('{"backend":"cn","cases":[]}')
            (root / "raw/humaneval/p978_sample.md").write_text(
                "## Problem (HumanEval 978)\n>>> sample(3)\n9167\n"
                "## Reference Implementation\n>>> sample(200)\n"
            )
            source = root / "input/humaneval/p978_sample.c"
            header = source.with_name("base.h")
            header.write_text("/* external declarations */\n")
            source.write_text(
                '#include "../../base.h"\n'
                "typedef struct { int x; int y; } Pair;\n"
                "static int helper(void) { typedef int Local; return 1; }\n"
                "Pair *sample(int n) /*@ Require emp Ensure emp */ { return 0; }\n"
            )
            raw = source.read_bytes()
            [case] = fe.prepare(root, root / "out", root / "binary", root / "runtime")
            self.assertEqual(source.read_bytes(), raw)
            self.assertTrue((root / "out/base.h").samefile(header))
            standalone = Path(case["main"]).read_text()
            self.assertIn("typedef struct { int x; int y; } Pair;", standalone)
            self.assertIn("Pair * sample ( int n );", standalone)
            self.assertNotIn("helper", standalone)
            self.assertNotIn("Local", standalone)
            self.assertNotIn("9167", standalone)
            self.assertIn("sample(3);", standalone)
            call = standalone[standalone.index("int main(") :]
            self.assertEqual(
                Path(case["program"]).read_bytes(), raw + b"\n\n" + call.encode()
            )
            metadata = json.loads(Path(case["job"]).read_text())
            self.assertEqual(set(metadata), {"function", "id", "main", "qcp", "source"})
            self.assertEqual(metadata["main"], case["main"])
            self.assertEqual(metadata["source"], str(source))


if __name__ == "__main__":
    unittest.main()
