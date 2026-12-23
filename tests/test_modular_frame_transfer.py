"""Modular frame completion preserves callers' locals without freezing loop values."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from spectest.auto_route import run_auto
from spectest.core import run_job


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

    def test_local_cut_keeps_an_unrelated_recursive_predicate_folded(self):
        source = """#include "sll_def.h"
void unchanged(struct list *head)
/*@ With (xs: list Z) Require sll(head, xs) Ensure sll(head, xs) */
{
    struct list *tmp = (void *)0;
    /*@ sll(tmp, nil) */
    /*@ Assert tmp == 0 && head == head@pre && sll(tmp, nil) * sll(head, xs) */
}
"""
        native, final = self.run_case(source, "unchanged", [
            {"id": "nodes", "args": {"head": 8192}, "values": {"xs": [7, 8]}}
        ])
        self.assertEqual(final["results"][0]["status"], "PASS")
        cuts = [
            vc for vc in native["results"][0]["vc_results"] if vc["kind"] == "entailment"
        ]
        self.assertEqual(len(cuts), 2)
        self.assertIn("sll (8192,", cuts[-1]["path"])
        self.assertEqual(cuts[-1]["status"], "VALID")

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

    def test_full_invariant_reopens_values_but_keeps_the_c_slots(self):
        source = (
            '#include "verification_stdlib.h"\n'
            'int steps(int bound) /*@ Require 0<=bound && bound<=8 && emp '
            'Ensure __return==bound && emp */ {'
            'int cursor=0; int tally=0; '
            '/*@ Inv Assert bound==bound@pre && 0<=cursor && cursor<=bound && '
            'tally==cursor && emp */ '
            'while(cursor<bound){cursor++;tally++;}return tally;}\n')
        bind = [{"id": "steps", "args": {"bound": 4}, "values": {}}]
        native, final = self.run_case(source, "steps", bind)
        case = native["results"][0]
        self.assertTrue(case["execution_completed"], case)
        self.assertTrue(any(e["kind"] == "modular-loop-invariant"
                            for e in case["abstraction_events"]))
        self.assertEqual(final["results"][0]["status"], "PASS")
        # Same concrete entry, broken inductive step.
        _, broken = self.run_case(source.replace("tally++;", "tally+=2;"), "steps", bind)
        self.assertNotEqual(broken["results"][0]["status"], "PASS")
        self.assertTrue(broken["results"][0]["instance"]["entry_confirmed"])

    def test_array_split_must_check_the_values_at_the_cut(self):
        source = (
            '#include "verification_stdlib.h"\n#include "int_array_def.h"\n'
            'int first(int *data) /*@ With (xs:list Z) '
            'Require IntArray::full(data,2,xs) '
            'Ensure __return==xs[0] && IntArray::full(data,2,xs) */ {'
            '/*@ Assert IntArray::seg(data,0,1,cons(7,nil)) * '
            'IntArray::seg(data,1,2,cons(8,nil)) */ '
            'return data[0];}\n')
        bind = [{"id": "two", "args": {"data": 8192}, "values": {"xs": [7, 8]}}]
        native, final = self.run_case(source, "first", bind)
        self.assertTrue(native["results"][0]["execution_completed"], native)
        self.assertEqual(final["results"][0]["status"], "PASS")
        _, wrong = self.run_case(source.replace("cons(8,nil)", "cons(9,nil)"), "first", bind)
        self.assertNotEqual(wrong["results"][0]["status"], "PASS")
        self.assertTrue(wrong["results"][0]["instance"]["entry_confirmed"])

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
