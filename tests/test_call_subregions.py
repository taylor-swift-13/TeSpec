"""Check the observed byte offsets and preservation of the rest of a region."""

import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from spectest.c_driver import capture
from spectest.core import run_job

ROOT = Path(__file__).resolve().parents[1]
SOURCE = """#include "verification_stdlib.h"
#include "verification_list.h"
#include "int_array_def.h"
int *acquire(int n)
/*@ Require n > 0 && n < INT_MAX && emp
    Ensure __return != 0 && IntArray::undef_full(__return, n) */;
void put(int *p)
/*@ Require IntArray::undef_full(p, 1)
    Ensure IntArray::full(p, 1, cons(77,nil)) */;
int *example(int v)
/*@ Require v == 9 && emp
    Ensure __return != 0 &&
           IntArray::full(__return,4,cons(77,cons(9,cons(77,cons(9,nil))))) */
{
    int *p = acquire(4);
    put(p);
    put(p + OFFSET);
    p[1] = v;
    p[3] = v;
    return p;
}
"""


@unittest.skipUnless(os.getenv("TESPEC_COQ_INTEGRATION"), "requires QCP runtime")
class SubregionTests(unittest.TestCase):
    def test_two_disjoint_writes_and_controls(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            main = root / "main.c"
            main.write_text(
                "int *example(int); int main(void){ example(9); return 0; }"
            )
            config = {
                "execution": "both",
                "include_dirs": ["QCP_examples/QCP_demos_human"],
                "qcip_root": str(ROOT / "runtime/qcip"),
            }
            if binary := os.getenv("TESPEC_TEST_EXECUTOR"):
                config["binary"] = binary
            source = root / "target.c"
            job = root / "job.json"
            # A repeated write leaves a hole. A one-past pointer has no writable cell.
            for offset, expected in [(2, "PASS"), (0, "UNKNOWN"), (4, "UNKNOWN")]:
                with self.subTest(offset=offset):
                    source.write_text(SOURCE.replace("OFFSET", str(offset)))
                    job.write_text(
                        json.dumps(
                            {
                                "source": source.name,
                                "function": "example",
                                "binds": [capture(source, "example", main)],
                                "qcp": config,
                            }
                        )
                    )
                    report = run_job(job, root / str(offset))
                    [row] = report["results"]
                    self.assertEqual(row["status"], expected, row["reason"])
                    path = Path(report["branches"]["inline"]["report"])
                    [case] = json.loads(path.read_bytes())["results"]
                    memory = (case.get("instance") or {}).get("final_memory")
                    if offset == 2:
                        cells = {cell["address"]: cell["value"] for cell in memory}
                        base = case["instance"]["return_value"]
                        self.assertEqual(
                            cells, {base: 77, base + 4: 9, base + 8: 77, base + 12: 9}
                        )
                    elif offset == 4:
                        self.assertIsNone(memory)
                    else:
                        self.assertTrue(any(cell["value"] is None for cell in memory))
