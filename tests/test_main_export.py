"""A replay driver materializes only the observed input of its selected case."""

import hashlib
import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path

from spectest.main_export import export_driver


class MainExportTests(unittest.TestCase):
    def test_ambiguous_global_addresses_are_not_exportable(self):
        from spectest.main_export import Unsupported, global_roots

        goal = '"items_spec_2" "items_spec_3"'
        cells = {0x50010000, 0x50020000}
        with self.assertRaisesRegex(Unsupported, "ambiguous global slot"):
            list(global_roots("int items[2];", goal, cells))
        with self.assertRaisesRegex(Unsupported, "ambiguous global slot"):
            list(global_roots("int items[2], extra[2];", '"items_spec_2" "extra_spec_2"', cells))

    @unittest.skipUnless(
        (shutil.which("zig") or importlib.util.find_spec("ziglang"))
        and importlib.util.find_spec("wasmtime"), "requires the C driver extra",
    )
    def test_marked_array_cells_are_read_from_the_file_scope_object(self):
        from spectest.c_driver import capture
        from spectest.errors import JobError

        self.source.write_text("""int items[2], other[2];
        int run(void) /*@ With (xs: list Z) Require IntArray::full(items, 2, xs)
                           Ensure emp */ { return 0; }""")
        main = self.root / "main.c"
        for extra, root, first in (("", "items", 0), ("", "other", 0),
                                   ("int items[2];", "items", 0), ("", "items", 1)):
            with self.subTest(extra=extra, root=root, first=first):
                main.write_text(f"""int main(void) {{
                    {extra}
                    TESPEC_CELL(0x50030000, {root}[{first}], 1, "int");
                    TESPEC_CELL(0x50030004, {root}[{1-first}], 1, "int");
                    {root}[0] = -5; {root}[1] = 6;
                    run(); {root}[1] = 77; return 0;
                }}""")
                if extra or root != "items" or first != 0:
                    with self.assertRaisesRegex(JobError, "global array address mismatch"):
                        capture(self.source, "run", main)
                else:
                    result = capture(self.source, "run", main)
                    self.assertEqual([c["value"] for c in result["memory"]], [-5, 6])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "target.c"
        self.source.write_text(
            "int read_at(int *a, int n) /*@ Require emp Ensure emp */ {return a[n];}"
        )
        self.job = {
            "source": str(self.source),
            "function": "read_at",
            "binds": [{"args": {"a": 4096, "n": 555}}],
        }
        self.case = {
            "id": "row",
            "arguments": {"a": 104, "n": 1},
            "instance": {
                "complete": True,
                "initial_memory": [
                    {"address": 104, "type": "int", "value": None},
                    {"address": 108, "type": "int", "value": -3},
                ],
                "return_value": 999,
                "final_memory": [{"address": 108, "type": "int", "value": 888}],
            },
            "target_layout": {"pointer_size": 4, "aggregates": []},
        }

    def export(self, case=None):
        return export_driver(
            self.root / "drivers", self.job, self.case if case is None else case
        )

    def test_reproducible_fragment_uses_only_entry_values(self):
        item = self.export()
        self.assertEqual(item["status"], "EXPORTED")
        path = Path(item["path"])
        self.assertEqual(path, self.root / "drivers/row/driver.c")
        self.assertEqual(item["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        text = path.read_text()
        self.assertIn("read_at(&test_obj_0[0], 1);", text)
        self.assertIn("test_obj_0[1] = -3;", text)
        self.assertIn('TESPEC_CELL(104, test_obj_0[0], 0, "int");', text)
        self.assertNotIn("int read_at(", text)
        self.case["instance"].update(return_value=55, final_memory=[])
        self.job.pop("binds")
        self.assertEqual(self.export(), item)

    @unittest.skipUnless(
        shutil.which("zig") and importlib.util.find_spec("wasmtime"),
        "requires zig cc and wasmtime",
    )
    def test_export_capture_and_regeneration_preserve_identity(self):
        from spectest.c_driver import capture

        first = self.export()
        sample = capture(self.source, self.job["function"], first["path"])
        self.assertEqual(sample["args"], self.case["arguments"])
        self.assertEqual(sample["memory"], self.case["instance"]["initial_memory"])
        again = self.export(
            dict(
                self.case,
                id="second",
                arguments=sample["args"],
                instance={"initial_memory": sample["memory"]},
            )
        )
        self.assertNotEqual(first["path"], again["path"])
        self.assertEqual(first["sha256"], again["sha256"])

    def test_case_selects_attached_spec(self):
        self.source.write_text("int read_at(int *a, int n) {return a[n];}")
        spec = self.root / "spec.txt"
        spec.write_text("selected Require emp Ensure emp")
        self.job.update(spec_file=str(spec), spec="other")
        self.assertEqual(
            self.export(dict(self.case, spec="selected"))["status"], "EXPORTED"
        )
        self.assertEqual(self.export()["status"], "UNSUPPORTED")

    def test_malformed_case_does_not_affect_execution(self):
        for update in (
            {"id": "../escape"},
            {"arguments": {}},
            {"target_layout": None},
            {"instance": {}},
            {"instance": {"complete": False}},
            {"target_layout": {"pointer_size": 8, "aggregates": []}},
        ):
            with self.subTest(update=update):
                result = self.export(dict(self.case, **update))
                self.assertEqual(result["status"], "UNSUPPORTED")
                self.assertTrue(result["reason"])
                self.assertNotIn("path", result)
        self.assertFalse((self.root / "escape").exists())

    def test_missing_callback_identity_does_not_generate_a_numeric_call(self):
        self.source.write_text(
            "int read_at(int (*f)(void)) /*@ Require emp Ensure emp */ {return f();}"
        )
        item = self.export(
            dict(self.case, arguments={"f": 65536}, instance={"initial_memory": []})
        )
        self.assertEqual(
            item, {"status": "UNSUPPORTED", "reason": "callback symbol absent"}
        )
