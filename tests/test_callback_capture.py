"""A callable symbol can be captured without asserting its logical contract."""

import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path

from spectest.c_driver import capture
from spectest.errors import JobError


@unittest.skipUnless(
    (shutil.which("zig") or importlib.util.find_spec("ziglang"))
    and importlib.util.find_spec("wasmtime"),
    "requires the driver extra",
)
class CallbackCaptureTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.src = Path(td.name) / "dispatch.c"
        self.main = Path(td.name) / "main.c"

    def dispatch(self, declaration, definition, argument="step", registration="f step"):
        self.src.write_text(
            "typedef void (*action)(int *);\n"
            "void dispatch(" + declaration + ", int *p)\n"
            "/*@ Require emp Ensure emp */ {f(p);}\n"
        )
        self.main.write_text(
            "#pragma tespec callback " + registration + "\n" + definition
            + "\nint main(void) { int x = 13; dispatch(" + argument + ", &x); return 0; }\n"
        )
        return capture(self.src, "dispatch", self.main)

    def test_identity_is_recorded_separately_from_the_heap(self):
        for decl, arg in (("void (*f)(int *)", "step"), ("action f", "&step")):
            with self.subTest(decl=decl):
                entry = self.dispatch(decl, "static void step(int *q) { ++*q; }", arg)
                self.assertGreater(entry["args"]["f"], 0)
                self.assertEqual(entry["args"]["p"], 4096)
                self.assertEqual(entry["memory"], [{"address": 4096, "type": "int", "value": 13}])
                self.assertEqual(set(entry), {"args", "memory"})

    def test_requires_an_unambiguous_symbol_and_matching_type(self):
        for defn, arg, reg in (
            ("void step(int *p){} void run(int *p){}", "run", "f step"),
            ("void step(int *p){}", "0", "f step"),
            ("int step(int *p){return 0;}", "step", "f step"),
            ("static action step;", "step", "f step"),
            ("void step(int *p){}", "step", "x step"),
            ("void step(int *p){}", "step", "f step\n#pragma tespec callback f step"),
        ):
            with self.subTest(defn=defn, arg=arg, registration=reg), self.assertRaises(JobError):
                self.dispatch("action f", defn, arg, reg)
