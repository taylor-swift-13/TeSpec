"""Check imported mathematical call witnesses against the original QCP term."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from spectest.core import run_job
from spectest.effect_words import _observed_words, _requests

ROOT = Path(__file__).resolve().parents[1]


class ComputedWordTests(unittest.TestCase):
    def test_observed_subobjects_precede_nested_prefixes(self):
        words = _observed_words([[[1, 2, 3], [4, 5], [[6]]], [7, 8], True, [False], [4, 5]])
        self.assertEqual(
            list(words), [(7, 8), (4, 5), (1, 2, 3), (6,), (1, 2), (4,), (), (1,)]
        )
        self.assertEqual(list(_observed_words([[1, 2]])), [(1, 2)])
        self.assertEqual(_observed_words([[1] * 129, [[True, 4]]]), {})
        self.assertLessEqual(len(_observed_words([[[i, i + 1] for i in range(128)]])), 128)

    def test_bounded_first_order_terms_only(self):
        term = "outer(inner((- 3), cons{Z_1}(1, nil{Z_1})), false)"
        requests = _requests(
            "\n".join(
                [
                    f"TESPEC_WORD 2 {term}",
                    f"TESPEC_WORD 2 {term}",
                    "TESPEC_WORD 1 already(1)",
                    "TESPEC_WORD 129 too_many(1)",
                    "TESPEC_WORD 3 f(1). Abort.",
                    "TESPEC_WORD 2 f(x y)",
                    "TESPEC_WORD 2 " + "f(" * 17 + "0" + ")" * 17,
                    "TESPEC_WORD 1 x=3",
                    "not a request",
                ]
            ),
            {"already(1)": "2"},
        )
        self.assertEqual(
            requests,
            {
                term: (2, "(outer (inner (-3 : Z) ([1] : list Z)) false)"),
            },
        )

    @unittest.skipUnless(os.getenv("TESPEC_COQ_INTEGRATION"), "requires QCP runtime")
    def test_success_replays_and_an_incorrect_proposal_proves_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Closed.v").write_text("""From Coq Require Import ZArith List.
Import ListNotations.
Local Open Scope Z_scope.
Definition shape (x : Z) := [x;-x].
""")
            (root / "demo.c").write_text("""#include "verification_stdlib.h"
#include "verification_list.h"
#include "int_array_def.h"
/*@ Extern Coq (shape: Z -> list Z) */
/*@ Import Coq Require Import Closed */
int *update(int x)
  /*@ Require emp Ensure __return != 0 && IntArray::full(__return,2,shape(x)) */;
int *f(int x)
  /*@ Require x == 9 && emp
      Ensure __return != 0 && IntArray::full(__return,2,cons(9,cons(-9,nil))) */
{ return update(x); }
""")
            config = {
                "execution": "inline",
                "call_vc": True,
                "include_dirs": ["QCP_examples/QCP_demos_human", str(root)],
                "qcip_root": str(ROOT / "runtime/qcip"),
            }
            if binary := os.getenv("TESPEC_TEST_EXECUTOR"):
                config["binary"] = binary
            job = root / "job.json"
            job.write_text(
                json.dumps(
                    {
                        "source": str(root / "demo.c"),
                        "function": "f",
                        "binds": [{"args": {"x": 9}}],
                        "qcp": config,
                    }
                )
            )
            good_report = run_job(job, root / "valid")
            self.assertEqual(good_report["summary"]["concrete_executions"], 1)
            [good] = good_report["results"]
            self.assertEqual(good["status"], "PASS", good["reason"])
            [query] = good["effect_queries"]
            self.assertEqual(query["proposals"], {"shape(9)": "9,-9"})
            self.assertNotEqual(query["manifest"], good["vc"]["manifest"])
            self.assertTrue(Path(query["manifest"]).is_file())
            self.assertTrue(good["instance"]["complete"])
            guard = good["instance"]["external_calls"][0]["guard_vc"]
            self.assertEqual(good["vc_results"][guard]["status"], "VALID")

            for bad in ("9,-8", "9", "9,0,0", "9,18446744073709551616"):
                with (
                    self.subTest(bad=bad),
                    patch(
                        "spectest.effect_words.propose", return_value={"shape(9)": bad}
                    ),
                ):
                    bad_report = run_job(job, root / "invalid")
                    self.assertEqual(bad_report["summary"]["concrete_executions"], 0)
                    [row] = bad_report["results"]
                    self.assertEqual(row["status"], "UNKNOWN", row["reason"])
                    self.assertFalse(row["instance"]["complete"])
                    if bad == "9,-8":
                        [i] = row["instance"]["pending_effect_vcs"]
                        self.assertEqual(row["vc_results"][i]["kind"], "partial_solve")
                        self.assertIn("shape", row["vc_results"][i]["goal"])
                        self.assertNotIn("shape", row["vc_results"][i]["path"])
                    else:
                        self.assertFalse(row["instance"].get("external_calls"))
