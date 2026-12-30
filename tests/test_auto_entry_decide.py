"""Exercise entry satisfiability decisions on QCP-produced goals and real heaps."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from spectest.auto_entry_decide import decide_entry
from spectest.core import run_job


REPO = Path(__file__).resolve().parents[1]


class AutoEntryDecideTests(unittest.TestCase):
    def test_accepted_refuted_and_noncomputable_entries(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20 environment")

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, COQC=compiler),
        ):
            root = Path(tmp)
            library = root / "dependencies/coq/EntryPolicy.v"
            library.parent.mkdir(parents=True)
            library.write_text(
                "From Coq Require Import ZArith.\n"
                "Definition policy_on_all_props : Prop := forall P : Prop, P \\/ ~ P.\n"
                "Definition admitted_input (n : Z) : Prop :=\n"
                "  if Z.eqb n 0 then policy_on_all_props else Z.testbit n 1 = true.\n"
            )
            source = root / "echo.c"
            source.write_text(
                '#include "verification_stdlib.h"\n'
                "/*@ Import Coq Require Import EntryPolicy */\n"
                "/*@ Extern Coq (admitted_input : Z -> Prop) */\n"
                "int echo(int n) /*@ Require admitted_input(n) && emp\n"
                "                    Ensure __return == n && emp */ { return n; }\n"
            )
            job = root / "job.json"
            job.write_text(
                json.dumps(
                    {
                        "source": str(source),
                        "function": "echo",
                        "binds": [
                            {"id": f"n{n}", "args": {"n": n}, "values": {}}
                            for n in (2, 4, 0)
                        ],
                        "qcp": {
                            "execution": "inline",
                            "binary": str(REPO / "bin/tespec-symexec"),
                            "qcip_root": str(REPO / "runtime/qcip"),
                            "include_dirs": [
                                str(REPO / "runtime/qcip/QCP_examples/QCP_demos_human")
                            ],
                        },
                    }
                )
            )
            native = run_job(job, root / "native", backend="native")
            self.assertEqual(
                [c["precondition_result"] for c in native["results"]], ["UNKNOWN"] * 3
            )
            report = run_job(job, root / "auto", smt_timeout_ms=10000)
            cases = {c["id"]: c for c in report["results"]}
            original = {c["id"]: c for c in native["results"]}
            self.assertTrue(cases["n2"]["instance"]["complete"])
            self.assertEqual(cases["n2"]["instance"]["return_value"], 2)
            self.assertEqual(cases["n4"]["entry_match"]["status"], "REJECTED")
            for case_id, entry_status, verdict in (
                ("n2", "SAT", "PASS"),
                ("n4", "UNSAT", "INVALID"),
            ):
                with self.subTest(case_id=case_id):
                    self.assertEqual(cases[case_id]["status"], verdict)
                    self.assertEqual(cases[case_id]["precondition_result"], entry_status)
                    case = original[case_id]
                    (entry,) = case["preconditions"]
                    evidence = decide_entry(case, {"proof_of_" + entry["goal"]}, 20000)
                    self.assertEqual(evidence["certificate"], "KERNEL_CHECKED")
                    self.assertEqual(
                        evidence["reason"], "original_entry_decide_kernel_checked"
                    )
                    self.assertEqual(evidence["status"], entry_status)
                    self.assertEqual(evidence["proof_roots"], [entry["goal"]])
                    self.assertEqual(evidence["targets"], ["proof_of_" + entry["goal"]])
                    self.assertEqual(
                        evidence["goal_sha256"], case["vc"]["immutable_sha256"]["goal"]
                    )
                    self.assertEqual(
                        evidence["proof_program_sha256"],
                        hashlib.sha256(evidence["proof_program"].encode()).hexdigest(),
                    )
                    self.assertEqual(evidence["assumptions"], [])
            self.assertEqual(cases["n4"]["reason"], "bindings_violate_require")
            undecided = cases["n0"]
            self.assertEqual(undecided["status"], "UNKNOWN", undecided["auto_route"])
            self.assertEqual(undecided["precondition_result"], "UNKNOWN")
            self.assertFalse(undecided["instance"]["complete"])
            self.assertIsNone(decide_entry(original["n0"], {"proof_of_echo_precondition_wit_1"}, 20000))


if __name__ == "__main__":
    unittest.main()
