"""Observe C copies and their storage independently of the specification."""

import importlib.util
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from spectest import core
from spectest.c_driver import capture
from spectest.errors import JobError
from spectest.record_values import returned, validate_result

BINARY = Path(
    os.environ.get("TESPEC_TEST_EXECUTOR")
    or os.environ.get("SAC_SYMEXEC")
    or core.bundled_qcp_binary()
)
SOURCE = """struct Entry { unsigned char mark; int key; };
struct Entry change(struct Entry e)
/*@ With key0 tag0
    Require e.key == key0 && tag0 == e.mark && 0 <= key0 && key0 < 100 && emp
    Ensure __return.key == key0 + 1 && __return.mark == tag0 && emp */
{ e.key = e.key + 1; return e; }
"""
BODY = "struct Entry e = {3, 17}; e.key += 5; change(e);"


@unittest.skipUnless(
    shutil.which("zig") and importlib.util.find_spec("wasmtime"),
    "requires Zig and Wasmtime",
)
class RecordCapture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "program.c"
        self.main = self.root / "main.c"

    def observe(self, spec, body, name="change"):
        self.source.write_text(spec)
        self.main.write_text("int main(void){" + body + "return 0;}")
        return capture(self.source, name, self.main)

    def run_entry(self, entry):
        job = self.root / "job.json"
        job.write_text(
            json.dumps(
                {
                    "source": "program.c",
                    "function": "change",
                    "binds": [entry],
                    "qcp": {
                        "binary": str(BINARY.resolve()),
                        "execution": "both",
                        "memory_scope": "caller",
                    },
                }
            )
        )
        return core.run_job(job, self.root / "out")

    def test_distinct_copy_when_an_argument_aliases_the_original(self):
        entry = self.observe(
            "struct X {short key; unsigned char mark;}; void run(struct X x, short *p) /*@ Require emp Ensure emp */ {}",
            "struct X x={4,6};run(x,&x.key);",
            "run",
        )
        x, p = entry["args"]["x"], entry["args"]["p"]
        self.assertNotEqual(x, p)
        self.assertEqual(
            {c["address"]: c["value"] for c in entry["memory"]},
            {p: 4, p + 2: 6, x: 4, x + 2: 6},
        )

    def test_nested_records_array_and_pointer_are_copied_by_c(self):
        entry = self.observe(
            "struct In {int a[2];}; struct Out {int *ref; struct In s;}; void run(struct Out x) /*@ Require emp Ensure emp */ {}",
            "int p=3;struct Out x={&p,{{7,12}}}; x.s.a[0]++;run(x);",
            "run",
        )
        x = entry["args"]["x"]
        cells = {c["address"]: c["value"] for c in entry["memory"]}
        self.assertEqual([cells[cells[x]], cells[x + 4], cells[x + 8]], [3, 8, 12])

    def test_uninitialized_field_is_not_a_zero(self):
        with self.assertRaisesRegex(JobError, "uninitialized"):
            self.observe(SOURCE, "struct Entry e; e.mark=1;change(e);")

    @unittest.skipUnless(BINARY.is_file(), "requires QCP")
    def test_field_binding_padding_readback_and_independent_replay(self):
        entry = self.observe(SOURCE, BODY)
        base = entry["args"]["e"]
        report = self.run_entry(entry)
        row = report["results"][0]
        self.assertEqual(row["status"], "PASS")
        self.assertEqual(row["bindings"], {"key0": 22, "tag0": 3})
        driver = row["driver"]
        self.assertEqual(driver["status"], "EXPORTED", driver)
        self.assertEqual(capture(self.source, "change", Path(driver["path"])), entry)
        inline = json.loads(Path(report["branches"]["inline"]["report"]).read_bytes())[
            "results"
        ][0]
        self.assertEqual(
            inline["memory_search"]["observed_read_addresses"],
            {"key0": [base + 4], "tag0": [base]},
        )
        result = row["instance"]["return_value"]
        self.assertEqual(
            result,
            {
                "kind": "struct",
                "tag": "Entry",
                "fields": [
                    {"path": "mark", "type": "unsigned char", "offset": 0, "value": 3},
                    {"path": "key", "type": "int", "offset": 4, "value": 23},
                ],
            },
        )
        self.assertEqual(row["instance"]["final_memory"], [])
        entry["outcome"] = {"return": result, "memory": []}
        self.assertEqual(self.run_entry(entry)["results"][0]["replay"], "MATCHED")
        result["fields"][1]["value"] = 22
        replay = self.run_entry(entry)["results"][0]
        self.assertEqual((replay["status"], replay["replay"]), ("ERROR", "MISMATCH"))

    @unittest.skipUnless(BINARY.is_file(), "requires QCP")
    def test_false_ensure_does_not_manufacture_a_record_value(self):
        entry = self.observe(
            SOURCE.replace("__return.key == key0 + 1", "__return.key == tag0"), BODY
        )
        row = self.run_entry(entry)["results"][0]
        self.assertEqual(row["status"], "FAIL")
        self.assertEqual(row["instance"]["return_value"]["fields"][1]["value"], 23)

    def test_record_assignment_keeps_c_result_type(self):
        direct = self.observe(SOURCE, BODY)
        self.assertEqual(
            direct,
            self.observe(
                SOURCE, BODY.replace("change(e);", "struct Entry z=change(e);")
            ),
        )

    @unittest.skipUnless(BINARY.is_file(), "requires QCP")
    def test_marked_original_never_aliases_the_by_value_copy(self):
        program = """struct X {int v;};
        int change(struct X x,int *p)
        /*@ Require x.v == 3 && emp Ensure __return == EXPECTED && emp */
        { return &x.v == p; }"""
        body = 'struct X x={3}; TESPEC_CELL(4096,x.v,1,"int"); change(x,&x.v);'
        for answer, expected in (("1", "FAIL"), ("0", "PASS")):
            with self.subTest(expected=expected):
                entry = self.observe(program.replace("EXPECTED", answer), body)
                self.assertNotEqual(entry["args"]["x"], entry["args"]["p"])
                row = self.run_entry(entry)["results"][0]
                self.assertEqual(row["status"], expected)
                self.assertEqual(row["instance"]["return_value"], 0)

    @unittest.skipUnless(BINARY.is_file(), "requires QCP")
    def test_private_copy_does_not_collide_with_external_allocation(self):
        entry = self.observe(
            """struct X {int v;};
          int *get(void) /*@ Require emp Ensure data_at(__return,int,7) */;
          void done(int *p) /*@ Require data_at(p,int,7) Ensure emp */;
          int change(struct X x) /*@ Require x.v == 3 && emp Ensure __return == 0 && emp */
          {int *p = get(); int a = (p == &x.v); done(p); return a;}""",
            "struct X x={3};change(x);",
        )
        row = self.run_entry(entry)["results"][0]
        self.assertEqual(row["status"], "PASS")
        self.assertEqual(row["instance"]["return_value"], 0)

    @unittest.skipUnless(BINARY.is_file(), "requires QCP")
    def test_missing_native_observation_cannot_abort_the_batch(self):
        entry = self.observe(
            """struct S{char c;};
            int change(struct S s)
            /*@ With v Require s.c == v && emp Ensure __return == -1 && emp */
            {return s.c;}""",
            "struct S s = {-1};change(s);",
        )
        row = self.run_entry(entry)["results"][0]
        self.assertIn(row["status"], ("ERROR", "UNKNOWN", "PASS"))
        if row["status"] == "PASS":
            self.assertEqual(row["instance"]["return_value"], -1)


class RecordValidation(unittest.TestCase):
    def test_missing_duplicate_wrong_type_and_displaced_fields(self):
        layout = {
            "schema": "sac-target-layout/v1",
            "pointer_size": 4,
            "architecture_bits": 32,
            "aliases": [],
            "aggregates": [
                {
                    "kind": "struct",
                    "defined": True,
                    "id": 7,
                    "name": "Box",
                    "size": 4,
                    "alignment": 4,
                    "fields": [
                        {
                            "id": 9,
                            "computational": True,
                            "offset": 0,
                            "size": 4,
                            "name": "value",
                            "alignment": 4,
                            "type": {"kind": "basic", "name": "int"},
                        }
                    ],
                }
            ],
        }
        f = {"type": "signed int", "offset": "0", "value": "3"}

        def decode(fields):
            return returned(
                layout, {"kind": "struct", "layout_id": 7, "fields": fields}, int, int
            )

        self.assertEqual(decode([f])["fields"][0]["value"], 3)
        for fields in (
            [],
            [f, f],
            [dict(f, type="unsigned int")],
            [dict(f, offset="4")],
            [dict(f, value=str(2**40))],
        ):
            with self.subTest(fields=fields), self.assertRaises(JobError):
                decode(fields)
        layout["aggregates"][0]["fields"][0]["computational"] = False
        with self.assertRaises(JobError):
            decode([f])

    def test_replay_requires_canonical_values(self):
        for typ, val in (
            ("float", 1),
            ("int", "3"),
            ("void*", -1),
            ("unsigned char", 256),
        ):
            with self.subTest(typ=typ), self.assertRaises(JobError):
                validate_result(
                    {
                        "kind": "struct",
                        "tag": "S",
                        "fields": [
                            {"path": "a", "offset": 0, "type": typ, "value": val}
                        ],
                    },
                    32,
                )
