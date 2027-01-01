"""The binary interface must emit the same concrete parameters as it checks."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from spectest.auto_root_witnesses import root_bodies

EXECUTOR = Path(os.getenv("TESPEC_TEST_EXECUTOR") or os.getenv("SAC_SYMEXEC")
                or Path(__file__).resolve().parents[1] / "bin/tespec-symexec").resolve()
SOURCE = """/*@ Extern Coq (slice : Z -> Z -> Assertion) */
int target(int *p, int x)
  /*@ Require x == 37 && p == 4096 && data_at(p,int,7)
      Ensure __return == 39 && data_at(p,int,7) */
{
  int i = 0;
  /*@ Assert x == x@pre && p == p@pre && i == 0 && slice(p,0) * slice(p,1) */
  /*@ Inv Assert x == x@pre && p == p@pre && 0 <= i && i <= 2 && slice(p,0) * slice(p,1) */
  while (i < 2) { i++; }
  return x + i;
}
"""


class SnapshotVCs(unittest.TestCase):
    def goals(self, source):
        with tempfile.TemporaryDirectory() as temp:
            Path(temp, "input.c").write_text(source)
            reply = subprocess.run([
                str(EXECUTOR), "--arch=32", "--input-file=input.c", "--full-auto",
                "--Json-output", "--emit-residual-vc", "--no-strategy-gen",
                "--coq-output-dir", "vc", "--no-logic-path", "--disable-solver-info",
                "--no-exec-info", "--function", "target", "--concrete-bindings",
                "--execution-strategy", "modular", "--call-vc", "--assertion-vc",
                "--invariant-vc", "--concrete-entry", "--entry-cells", "4096:I32:7",
            ], cwd=temp, capture_output=True, timeout=12, check=True)
            case = json.loads(reply.stdout)["spec_test"]
            self.assertEqual(case["precondition_result"], "SAT")
            # A preserved opaque predicate still needs proof at the first cut.
            self.assertEqual(case["overall"], "UNKNOWN")
            raw = Path(temp, "vc", "input_goal.v").read_bytes()
            selected = [vc for vc in case["vc_results"] if vc["kind"] == "entailment"]
            names = [root for vc in selected for root in vc["proof_roots"]]
            bodies = root_bodies(raw, names)
            self.assertEqual(bodies.keys(), set(names))
            return [(v["status"], bodies[n]) for v in selected for n in v["proof_roots"]]

    def test_entry_only_and_induction_variable(self):
        for n in (37, 141):
            source = SOURCE.replace("37", str(n)).replace("39", str(n + 2))
            first, entry, back = self.goals(source)
            self.assertEqual(first[0], "UNKNOWN")
            self.assertEqual((entry[0], back[0]), ("VALID", "VALID"))
            self.assertNotIn("(p: Z)", entry[1])
            self.assertNotIn("(x: Z)", entry[1])
            self.assertIn(f"({n} = {n})", entry[1])
            self.assertIn("(4096 = 4096)", entry[1])
            self.assertIn("(i: Z)", back[1])
            self.assertIn("(i + 1", back[1])
            self.assertIn(f"(x = {n})", back[1].split("|--")[0])

    def test_false_guard_remains_a_goal(self):
        _, entry = self.goals(SOURCE.replace("Inv Assert x", "Inv Assert x@pre == 38 && x"))
        self.assertNotEqual(entry[0], "VALID")
        self.assertNotIn("(x: Z)", entry[1])
        self.assertIn("(37 = 38)", entry[1])
        self.assertIn("(slice 4096 1", entry[1])
