"""Explicit call arguments refer to the current invocation's logical values."""

import json
import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

EXECUTOR = os.environ.get("SAC_SYMEXEC")

SWAP = """
int exact(int x)
/*@ With (n : Z) Require x == n && emp Ensure __return == n && emp */
{
  return x;
}

int swap(int x, int y)
/*@ With (a : Z) (b : Z) Require x == a && y == b && emp Ensure __return == a && emp */
{
  if (x == 1) {
    int other = swap(y, x) /*@ where a = b, b = a */;
    int left = exact(x) /*@ where n = a */;
    return left;
  }
  return exact(x) /*@ where n = a + 0 */;
}

int check(void)
/*@ With (a : Z) (b : Z) Require a == 1 && b == 2 && emp Ensure __return == a && emp */
{
  return swap(1, 2) /*@ where a = a, b = b */;
}
"""
ALIASED = """
int consume(int x)
/*@ With (a : Z) Require x == a && emp Ensure __return == a && emp */
{
  return x;
}
int check(int x)
/*@ declared With (a : Z) Require x == a && emp Ensure __return == a && emp */;
int check(int x)
/*@ body With (a : Z) Require x == 1 && a == 1 && emp Ensure __return == a && emp */
{
  if (x == 1) {
    int other = check(2) /*@ where (declared) a = 2 */;
    return consume(x) /*@ where a = a */;
  }
  return consume(x) /*@ where a = a */;
}
"""
MISSING = """
int consume(int x)
/*@ With (a : Z) Require x == a && emp Ensure __return == a && emp */
{
  return x;
}
int check(int x)
/*@ declared With (p : Z) Require x == p && emp Ensure __return == 1 && emp */;
int check(int x)
/*@ body With (a : Z) Require x == a && a == 1 && emp Ensure __return == a && emp */
{
  if (x == 1) {
    int other = check(2) /*@ where (declared) p = 2 */;
    return consume(1) /*@ where a = a */;
  }
  return consume(1) /*@ where a = a */;
}
"""


@unittest.skipUnless(EXECUTOR, "set SAC_SYMEXEC to run the paired native executor")
class CallScopeTests(unittest.TestCase):
    def run_call(self, source, *, invalid_call=False):
        with TemporaryDirectory() as directory:
            path = Path(directory, "entry.c")
            path.write_text(source)
            result = subprocess.run([
                EXECUTOR, f"--input-file={path}", "--function", "check",
                "--concrete-bindings", "--execution-strategy", "inline", "--call-vc",
                "--full-auto", "--Json-output", "--spec-test", "--no-coq-gen", "--no-exec-info",
            ], cwd=directory, capture_output=True, check=False, timeout=15)
            self.assertEqual(result.returncode, int(invalid_call), result.stderr)
            data = json.loads(result.stdout)["spec_test"]
            self.assertEqual(data["completed"], not invalid_call)
            self.assertEqual(data["phases"]["precondition"], "SAT")
            return data

    def test_recursion_swaps_then_restores_explicit_values(self):
        self.assertEqual(self.run_call(SWAP)["overall"], "PASS")
        wrong = self.run_call(SWAP.replace("n = a + 0", "n = a + 1"), invalid_call=True)
        self.assertTrue(any(v["kind"] == "callee-require" and v["status"] == "INVALID"
                            for v in wrong["vc_results"]))

    def test_each_named_template_uses_the_current_frame(self):
        self.assertEqual(self.run_call(ALIASED)["overall"], "PASS")

    def test_absent_template_value_cannot_leak_from_root(self):
        data = self.run_call(MISSING)
        self.assertEqual(data["overall"], "UNKNOWN")
        self.assertEqual(data["limit_reason"], "contract_binding_unknown")
