"""A declaration can leave body-only With parameters implicit at a call."""

import json
import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from spectest.auto_root_witnesses import root_bodies

BINARY = Path(
    os.getenv("TESPEC_TEST_EXECUTOR")
    or os.getenv("SAC_SYMEXEC")
    or Path(__file__).resolve().parents[1] / "bin/tespec-symexec"
).resolve()

# hi precedes lo, so a single left-to-right substitution cannot fill it.
SOURCE = """int echo(int n)
  /*@ public <= private
      Require n >= 0 && emp
      Ensure __return == n && emp */
;
int echo(int n)
  /*@ private
      With (hi:Z) (lo:Z)
      Require hi == lo + 1 && lo == n && hi > n && emp
      Ensure __return == lo && emp */
{
  int i = 0;
  /*@ Inv i >= 0 && i < hi && emp */
  while (i < n) { i++; }
  return i;
}
int target(void)
  /*@ Require data_at(8192,int,42) Ensure __return == 5 && data_at(8192,int,42) */
{
  int x = echo(2) /*@ where(public) */;
  return x + echo(3) /*@ where(public) */;
}
"""


class ScopedCalls(unittest.TestCase):
    def execute(self, source):
        with TemporaryDirectory() as tmp:
            Path(tmp, "input.c").write_text(source)
            cmd = [
                str(BINARY), "--arch=32", "--input-file=input.c", "--full-auto",
                "--Json-output", "--no-strategy-gen", "--coq-output-dir", "vc",
                "--no-logic-path", "--disable-solver-info", "--no-exec-info",
                "--function", "target", "--concrete-bindings", "--execution-strategy",
                "inline", "--call-vc", "--invariant-vc", "--concrete-instance",
                "--emit-residual-vc", "--entry-cells", "8192:I32:42",
            ]
            reply = subprocess.run(cmd, cwd=tmp, capture_output=True, timeout=12)
            self.assertEqual(reply.returncode, 0, (reply.stdout[:300], reply.stderr))
            case = json.loads(reply.stdout)["spec_test"]
            self.assertEqual(case["instance"]["return_value"], "5")
            self.assertEqual(case["overall"], "UNKNOWN")
            guards = [v for v in case["vc_results"] if v.get("binding_guard")]
            self.assertEqual(case["instance"].get("binding_proposals", 0), len(guards))
            raw = Path(tmp, "vc", "input_goal.v").read_bytes()
            names = [name for g in guards for name in g["proof_roots"]]
            self.assertEqual(len(set(names)), len(guards))
            self.assertEqual(set(root_bodies(raw, names)), set(names))
            return case, guards

    def test_fixed_point_is_local_to_each_activation(self):
        case, guards = self.execute(SOURCE)
        self.assertIsNone(case.get("limit_reason"))
        self.assertEqual(len(guards), 2)
        for n, guard in enumerate(guards, 2):
            self.assertIn(f"({n} + 1) > {n}", guard["goal"])
            self.assertEqual(guard["status"], "UNKNOWN")
            for side in ("path", "goal"):
                self.assertEqual(guard[side].count("store(8192, 42,"), 1)

    def test_false_requirement_survives_successful_return(self):
        _, guards = self.execute(SOURCE.replace("hi > n", "hi <= n"))
        self.assertEqual(len(guards), 2)
        for n, guard in enumerate(guards, 2):
            self.assertIn(f"({n} + 1) <= {n}", guard["goal"])
            self.assertEqual(guard["status"], "UNKNOWN")

    def test_unfounded_cycle_provides_no_binding(self):
        case, guards = self.execute(SOURCE.replace("lo == n", "lo == hi"))
        self.assertEqual(case["limit_reason"], "inline_unbound_annotation")
        self.assertFalse(guards)
