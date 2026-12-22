"""Modular frame completion preserves callers' locals without freezing loop values."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from spectest.core import run_job
from spectest.auto_route import run_auto


class ModularFrameTransferTests(unittest.TestCase):
    def run_case(self, source, function, bindings):
        repo = Path(__file__).resolve().parents[1]
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        unit = root / "loop.c"
        unit.write_text(source)
        job = root / "job.json"
        job.write_text(json.dumps({
            "source": str(unit), "function": function, "binds": bindings,
            "qcp": {"binary": os.environ.get("TESPEC_TEST_BINARY", str(repo / "bin/tespec-symexec")),
                    "qcip_root": str(repo / "runtime/qcip"), "architecture_bits": 32,
                    "execution": "modular", "call_vc": True, "assertion_vc": True,
                    "include_dirs": [str(repo / "runtime/qcip/QCP_examples/QCP_demos_human"),
                                     str(repo / "arxiv/benchmark-support/selection/qcp-migration/simple")]}}))
        native = run_job(job, root / "native", backend="native")
        return native, run_auto(native, root / "auto")

    def test_loop_preserves_unmentioned_parameter_cells(self):
        source = (
            '#include "verification_stdlib.h"\n#include "char_array_def.h"\n'
            'void color(char *base, unsigned int count) '
            '/*@ With (items:list Z) Require 0<=count && count<=4 && '
            'CharArray::full(base,count,items) '
            'Ensure exists (after:list Z), CharArray::full(base,count,after) */ {'
            'unsigned int k=0; '
            '/*@ Inv exists (items:list Z), 0<=k && k<=count@pre && '
            'CharArray::full(base@pre,count@pre,items) */ '
            'while(k<count){base[k]=7;k++;}}\n')
        native, final = self.run_case(source, "color", [
            {"id": f"n{n}", "args": {"base": 4096, "count": n},
             "values": {"items": [5] * n}} for n in (0, 1, 4)])
        self.assertTrue(all(c["execution_completed"] for c in native["results"]), native)
        self.assertEqual([c["status"] for c in final["results"]], ["PASS"] * 3)
        self.assertFalse(final["itp_vcs"])

    def test_changed_parameter_stays_symbolic_across_the_loop(self):
        source = (
            '#include "verification_stdlib.h"\n'
            'int drain(int count) /*@ Require 0<=count && count<=4 && emp '
            'Ensure __return==0 && emp */ {'
            '/*@ Inv 0<=count && count<=count@pre && emp */ '
            'while(count>0){count--;}return count;}\n')
        native, final = self.run_case(source, "drain", [
            {"id": f"n{n}", "args": {"count": n}, "values": {}} for n in (0, 1, 4)])
        self.assertTrue(all(c["execution_completed"] for c in native["results"]), native)
        self.assertEqual([c["status"] for c in final["results"]], ["PASS"] * 3)
        # A wrong postcondition must not pass by freezing count to its entry value.
        source = source.replace("Ensure __return==0", "Ensure __return==count@pre")
        _, wrong = self.run_case(source, "drain", [
            {"id": "nonzero", "args": {"count": 4}, "values": {}}])
        self.assertEqual(wrong["results"][0]["status"], "FAIL", wrong)


if __name__ == "__main__":
    unittest.main()
