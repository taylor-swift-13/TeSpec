"""A proof of branch agreement leaves the returned address symbolic."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from spectest.c_driver import capture
from spectest.core import run_job

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.getenv("TESPEC_COQ_INTEGRATION"), "requires QCP runtime")
class ZeroProjection(unittest.TestCase):
    def execute(self, relation, expected, *, distinguish=False, proposed=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "Fence.v").write_text(
            "From Coq Require Import ZArith.\nLocal Open Scope Z_scope.\n"
            "Definition eligible (x : Z) : Prop := 0 <= x.\n"
            f"Definition fence (x r : Z) : Prop := {relation}.\n"
        )
        source = root / "probe.c"
        branch = (
            "if (p == (int *)7) return 1; return 2;" if distinguish else "return 1;"
        )
        source.write_text(f"""#include "verification_stdlib.h"
/*@ Extern Coq (eligible: Z -> Prop) (fence: Z -> Z -> Prop) */
/*@ Import Coq Require Import Fence */
int *evaluate(int y) /*@ Require emp Ensure fence(y,__return) && emp */;
int target(int x)
  /*@ Require eligible(x) && emp Ensure __return == {expected} && emp */
{{ int *p = evaluate(x); if (p == 0) return 0; {branch} }}
""")
        main = root / "main.c"
        main.write_text("int target(int); int main(void){return target(5);}\n")
        config = {
            "execution": "modular",
            "include_dirs": ["QCP_examples/QCP_demos_human", str(root)],
            "qcip_root": str(ROOT / "runtime/qcip"),
        }
        if binary := os.getenv("TESPEC_TEST_EXECUTOR"):
            config["binary"] = binary
        job = root / "job.json"
        job.write_text(
            json.dumps(
                {
                    "source": source.name,
                    "function": "target",
                    "binds": [capture(source, "target", main)],
                    "qcp": config,
                }
            )
        )
        [row] = run_job(job, root / "run")["results"]
        [p] = row["instance"]["result_projections"]
        self.assertEqual(p["term"], "N:fence(5,?)")
        self.assertEqual(int(p["value"]), expected if proposed is None else proposed)
        self.assertFalse(row["instance"]["complete"])
        return row, row["vc_results"][p["guard_vc"]]

    def test_checked_zero_and_nonzero(self):
        for predicate, expected in ((r"r = 7 \/ r = 9", 1), ("r = 0", 0)):
            row, guard = self.execute(predicate, expected)
            self.assertEqual(row["status"], "PASS", row["reason"])
            self.assertEqual(guard["auto_decision"]["certificate"], "KERNEL_CHECKED")
            self.assertEqual(guard["path"], "PROP[]\nLOCAL[]\nSEP[]\n")
            self.assertEqual(sum(v["kind"] == "return" for v in row["vc_results"]), 1)

    def test_nonzero_does_not_choose_an_address(self):
        row, guard = self.execute(r"r = 7 \/ r = 9", 1, distinguish=True)
        self.assertEqual(guard["status"], "VALID")
        self.assertEqual(sum(v["kind"] == "return" for v in row["vc_results"]), 2)
        self.assertNotEqual(row["status"], "PASS")

    def test_forged_bit_cannot_prove_a_client(self):
        for bit in (False, True):
            with patch(
                "spectest.effect_queries.GroundQueries.evaluate", return_value=bit
            ):
                row, guard = self.execute(r"r = 0 \/ r = 7", int(bit))
            self.assertEqual(row["status"], "UNKNOWN")
            self.assertEqual(guard["status"], "UNKNOWN")
            self.assertTrue(row["instance"]["pending_effect_vcs"])

    def test_forged_bit_cannot_refute_a_client(self):
        for predicate, expected in (("r = 0", 0), ("r = x", 1)):
            bit = not expected
            with patch(
                "spectest.effect_queries.GroundQueries.evaluate", return_value=bit
            ):
                row, guard = self.execute(predicate, expected, proposed=bit)
            self.assertEqual(row["status"], "UNKNOWN")
            self.assertEqual(guard["status"], "UNKNOWN")
            self.assertTrue(row["instance"]["pending_effect_vcs"])
