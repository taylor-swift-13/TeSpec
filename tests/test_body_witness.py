"""A derived entry may use one checked lexical witness for the whole call."""

import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from spectest import core
from spectest.body_witness import _scope, extend, replay
from spectest.c_driver import capture
from spectest.concrete_memory import Memory
from spectest.heap_encoding import Unsupported

SOURCE = """int count(int n)
 /*@ outer <= body Require n == 2 && emp Ensure __return == 2 && emp */ ;
int count(int n)
 /*@ body With (bound: Z) Require n == bound && emp Ensure __return == bound && emp */
{
  int i=0;
  /*@ Inv 0 <= i && i <= bound && emp */
  while(i < n) { i++; }
  return i;
}
"""


class LexicalScope(unittest.TestCase):
    case = core.BindCase("x", {"n": 2}, {}, {}, "outer", [])

    def test_no_inference_from_names_or_another_declaration(self):
        for source in (SOURCE.replace(" <= body", ""),
                       SOURCE.replace("*/\n{", "*/;\nint count(int n) {")):
            self.assertIsNone(_scope(source, "count", self.case, {}))

    def test_capture_and_type_mismatch_are_rejected(self):
        with self.assertRaisesRegex(Unsupported, "body_name_capture"):
            _scope(SOURCE.replace("return == 2", "return == bound"), "count", self.case, {})
        shared = SOURCE.replace("body Require", "body With (q: Z) Require").replace(
            "body With (bound", "body With (q: list Z) (bound")
        with self.assertRaisesRegex(Unsupported, "incompatible_body_parameters"):
            _scope(shared, "count", core.BindCase("x", {"n": 2}, {"q": 4}, {}, "outer", []), {})

    def test_change_is_local_to_the_fresh_contract(self):
        unit, entry = core.specialize_entry_source(
            SOURCE, "count", {}, "outer", argument_bindings={"n": 2}
        )
        result = extend(unit, "count", entry, ({"bound": "Z"}, {"bound": 2}), SOURCE)
        for name in ("outer", "body"):
            self.assertEqual(core._find_function_spec(result, "count", name).body,
                             core._find_function_spec(unit, "count", name).body)
        self.assertEqual(result.split("{")[-1], SOURCE.split("{")[-1])
        self.assertIn("(bound == (2))", core._find_function_spec(result, "count", entry).body)

    def test_different_heap_cannot_be_used_for_body_query(self):
        original = {"status": "UNKNOWN", "generated_source": "", "generated_source_sha256": "",
                    "vc": {"manifest": ""}, "instance": {"initial_memory": []}}
        heap = Memory.from_binding(32, [{"address": 128, "type": "int", "value": 2}])
        query = Mock()
        result = replay(original, query, Path("."), SOURCE, "count", {}, (self.case, (), heap), 5)
        self.assertEqual(result["body_entry"]["reason"], "partial_body_memory")
        query.assert_not_called()


class DriverReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output([compiler, "-v"], text=True):
            raise unittest.SkipTest("requires the QCP Coq 8.20.1 environment")
        if not shutil.which("zig") or not importlib.util.find_spec("wasmtime"):
            raise unittest.SkipTest("requires C main capture")

    def test_recheck_the_original_spec_and_all_visits(self):
        for source, expected in (
            (SOURCE, "PASS"),
            (SOURCE.replace("return == 2", "return == 1"), "FAIL"),
            (SOURCE.replace("i <= bound", "i < bound"), "FAIL"),
            (SOURCE.replace("n == bound", "n == bound && bound == 8"), "UNKNOWN"),
        ):
            with self.subTest(source=source), tempfile.TemporaryDirectory() as temp:
                unit, main, job = (Path(temp, f) for f in ("unit.c", "main.c", "job.json"))
                unit.write_text(source)
                main.write_text("int main(void) { return count(2); }")
                snapshot = capture(unit, "count", main, spec="outer")
                job.write_text(json.dumps({
                    "source": unit.name, "function": "count", "spec": "outer",
                    "binds": [{k: snapshot[k] for k in ("args", "memory")}],
                    "qcp": {"execution": "both"},
                }))
                pair = core.run_job(job, Path(temp, "run"))
                self.assertEqual(set(pair["branches"]), {"inline", "modular"})
                for branch in pair["branches"].values():
                    [row] = json.loads(Path(branch["report"]).read_bytes())["results"]
                    self.assertEqual(row["status"], expected, row.get("reason"))
                    self.assertEqual(row["spec"], "outer")
                    self.assertEqual(row["bindings"], {})
                    proof = row["body_entry"]
                    if expected == "UNKNOWN":
                        self.assertEqual(proof["status"], "UNKNOWN")
                    else:
                        self.assertEqual(proof["bindings"], {"bound": 2})
                        self.assertEqual(proof["proof"]["certificate"], "KERNEL_CHECKED")
