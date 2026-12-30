"""A declaration can return another predicate on the same observed cells."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from spectest.core import run_job


class BorrowedFootprintTests(unittest.TestCase):
    def execute(self, *, pre="seed(p,7)", post="view(p,7)", guard="", kind="I32", call_vc=True):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "view.h").write_text(
                "/*@ Extern Coq (seed : Z -> Z -> Assertion) (view : Z -> Z -> Assertion) */\n"
            )
            (root / "view.strategies").write_text(f"""#include "view.h"
id : 45
priority : core(2)
right : seed(?p, ?n) at 0
action : right_erase(0); right_add(store(p,I32,n));
id : 46
priority : core(2)
right : view(?p, ?n) at 0
action : right_erase(0); right_add(store(p,{kind},n)); {guard}
""")
            # The two values coincide, so a successful check must still
            # distinguish the borrowed address from the caller's frame.
            source = root / "sample.c"
            source.write_text(f"""#include "view.h"
/*@ include strategies "view.strategies" */
void recast(int *p, int *q)
/*@ Require {pre} Ensure {post} */;
int read_two(int *p, int *q)
/*@ Require data_at(p,int,7) * data_at(q,int,7)
    Ensure __return == 14 && data_at(p,int,7) * data_at(q,int,7) */
{{ recast(p,q); return *p + *q; }}
""")
            config = {"execution": "inline", "call_vc": call_vc}
            binary = os.environ.get("TESPEC_TEST_EXECUTOR") or os.environ.get("SAC_SYMEXEC")
            if binary:
                config["binary"] = binary
            job = root / "job.json"
            job.write_text(json.dumps({
                "source": str(source),
                "function": "read_two",
                "binds": [{"args": {"p": 4096, "q": 8192}}],
                "qcp": config,
            }))
            return run_job(job, root / "out", backend="native")["results"][0]

    def test_recheck_both_views_and_continue_on_the_real_cells(self):
        row = self.execute()
        self.assertEqual(row["status"], "PASS", row["reason"])
        instance = row["instance"]
        self.assertTrue(instance["complete"])
        self.assertEqual(instance["return_value"], 14)
        self.assertCountEqual(instance["final_memory"], instance["initial_memory"])
        [call] = instance["external_calls"]
        self.assertEqual(call["validation"], "local")
        self.assertEqual((call["consumed"], call["returned"], call["created"]), (1, 1, 0))

    def test_unchecked_or_inexact_views_cannot_supply_a_concrete_effect(self):
        for changes in (
            {"post": "view(q,7)"},  # touches the frame
            {"post": "view(p,8)"},
            {"post": "view(p,7) * view(p,7)"},
            {"pre": "seed(p,7) * data_at(q,int,7)"},  # one cell left over
            {"kind": "U32"},
            {"guard": "right_add(n == 8);"},
            {"call_vc": False},
        ):
            with self.subTest(**changes):
                row = self.execute(**changes)
                self.assertEqual(row["status"], "UNKNOWN", row["reason"])
                self.assertFalse(row["instance"]["complete"])
                self.assertFalse(row["instance"].get("external_calls"))

    def test_a_pending_requirement_still_needs_its_own_vc(self):
        row = self.execute(pre="seed(p,8)")
        self.assertEqual(row["status"], "UNKNOWN")
        self.assertFalse(row["instance"]["complete"])
        [call] = row["instance"]["external_calls"]
        self.assertEqual(call["validation"], "borrow")
        guard = row["vc_results"][call["guard_vc"]]
        self.assertEqual((guard["kind"], guard["status"]), ("partial_solve", "INVALID"))
