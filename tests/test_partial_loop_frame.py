"""Frame proposals for partial invariants must survive both induction VCs."""
import json
import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

BINARY = Path(os.getenv("TESPEC_TEST_EXECUTOR") or os.getenv("SAC_SYMEXEC")
              or Path(__file__).resolve().parents[1] / "bin/tespec-symexec").resolve()
SOURCE = """/*@ Extern Coq (region : Z -> Assertion) */
struct reply {int left; int right;};
int target(struct reply *out)
  /*@ Require out == 8192 && data_at(4096,int,7) * data_at(8192,int,8) * data_at(8196,int,9)
      Ensure __return == 15 && region(4096) * data_at(8192,int,8) * data_at(8196,int,15) */
{
    int i=0;
    /*@ Inv 0 <= i && i <= 2 && region(4096) */
    while (i < 2) {i++;}
    out->right = 15;
    return out->right;
}
"""
CELLS = "4096:I32:7,8192:I32:8,8196:I32:9"


class PartialLoopFrameTests(unittest.TestCase):
    def run_case(self, source=SOURCE, cells=CELLS, blocked=False):
        with TemporaryDirectory() as tmp:
            Path(tmp, "input.c").write_text(source)
            reply = subprocess.run([
                str(BINARY), "--arch=32", "--input-file=input.c", "--full-auto",
                "--Json-output", "--emit-residual-vc", "--no-strategy-gen",
                "--coq-output-dir", "vc", "--no-logic-path", "--disable-solver-info",
                "--no-exec-info", "--function", "target", "--concrete-bindings",
                "--execution-strategy", "modular", "--call-vc", "--assertion-vc",
                "--invariant-vc", "--entry-cells", cells, "--concrete-entry",
            ], cwd=tmp, capture_output=True, timeout=12, check=False)
            data = json.loads(reply.stdout)
            result = data["spec_test"]
            self.assertEqual(result["precondition_result"], "SAT")
            self.assertEqual(result["completed"], not blocked)
            if blocked:
                self.assertIn("writable memory permission", data["errormessage"]["Main Error Message"])
                self.assertNotEqual(result["overall"], "PASS")
            else:
                self.assertEqual(reply.returncode, 0, reply.stderr)
            return result

    def test_unmatched_view_keeps_one_copy_of_each_owned_field(self):
        for source in (SOURCE, SOURCE.replace("int i=0;", "struct reply *alias=out; int i=0;")):
            with self.subTest(source=source):
                case = self.run_case(source)
                entry, back = (v for v in case["vc_results"] if v["kind"] == "entailment")
                # region is opaque. The continuation can run, but it cannot
                # establish the entry or turn the overall result into PASS.
                self.assertEqual(case["overall"], "UNKNOWN")
                self.assertEqual(entry["status"], "UNKNOWN")
                self.assertEqual(back["status"], "VALID")
                self.assertEqual(case["phases"]["postcondition"], "PASS")
                for cut in (entry, back):
                    self.assertTrue(cut["proof_roots"])
                    self.assertIn("region (4096)", cut["goal"])
                    for address, value in ((8192, 8), (8196, 9)):
                        self.assertEqual(cut["goal"].count(f"store({address}, {value},"), 1)

    def test_back_edge_cannot_restore_overwritten_field_by_assumption(self):
        case = self.run_case(SOURCE.replace("i++;", "out->right=16; i++;"))
        _, back = (v for v in case["vc_results"] if v["kind"] == "entailment")
        self.assertIn("store(8196, 16,", back["path"])
        self.assertIn("store(8196, 9,", back["goal"])
        self.assertNotEqual(back["status"], "VALID")
        self.assertTrue(back["proof_roots"])

    def test_false_entry_remains_invalid(self):
        case = self.run_case(SOURCE.replace("0 <= i", "1 <= i"))
        self.assertEqual(case["overall"], "FAIL")
        self.assertTrue(any(v["kind"] == "entailment" and v["status"] == "INVALID"
                            for v in case["vc_results"]))

    def test_no_permission_for_missing_fields_or_full_invariants(self):
        self.run_case(SOURCE.replace(" * data_at(8196,int,9)", ""),
                      CELLS.rsplit(",", 1)[0], blocked=True)
        self.run_case(SOURCE.replace("Inv ", "Inv Assert "), blocked=True)

    def test_undefined_field_is_a_permission_until_written(self):
        source = SOURCE.replace("data_at(8196,int,9)", "undef_data_at(8196,int)")
        case = self.run_case(source, CELLS.rsplit(",", 1)[0])
        entry, back = (v for v in case["vc_results"] if v["kind"] == "entailment")
        for cut in (entry, back):
            self.assertIn("has_permission(8196,", cut["goal"])
            self.assertNotIn("store(8196,", cut["goal"])
        self.assertEqual(case["phases"]["postcondition"], "PASS")

    def test_object_extent_stops_before_the_adjacent_word(self):
        source = SOURCE.replace("data_at(8196,int,9)",
                                "data_at(8196,int,9) * data_at(8200,int,41)")
        case = self.run_case(source, CELLS + ",8200:I32:41")
        entry, back = (v for v in case["vc_results"] if v["kind"] == "entailment")
        self.assertIn("store(8200, 41,", entry["path"])
        for cut in (entry, back):
            self.assertNotIn("store(8200,", cut["goal"])
            self.assertIn("store(8196, 9,", cut["goal"])
