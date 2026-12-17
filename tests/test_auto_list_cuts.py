"""Check finite append decompositions through the public Auto route."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from spectest.auto_route import run_auto
from spectest.core import run_job


REPO = Path(__file__).resolve().parents[1]


class AutoListCutTests(unittest.TestCase):
    def test_all_prefixes_and_exhaustive_failure_in_imported_post(self):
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
            library = root / "dependencies/coq/CutProperty.v"
            library.parent.mkdir(parents=True)
            library.write_text(
                "From Coq Require Import List ZArith.\n"
                "Definition admits_prefix (xs : list Z) (n : Z) : Prop :=\n"
                "  exists l r, app l r = xs /\\ Z.of_nat (List.length l) = n.\n"
            )
            source = root / "cut.c"
            source.write_text(
                '#include "verification_stdlib.h"\n'
                "/*@ Import Coq Require Import CutProperty */\n"
                "/*@ Extern Coq (admits_prefix : list Z -> Z -> Prop) */\n"
                "int cut(int n) /*@ With (xs: list Z) Require emp\n"
                "                   Ensure admits_prefix(xs, __return) && emp */ { return n; }\n"
            )
            samples = [
                ("middle", [5, -2, 5], 2, "PASS"),
                ("last", [5, -2, 5], 3, "PASS"),
                ("too_long", [5, -2, 5], 4, "FAIL"),
                ("empty", [], 0, "PASS"),
                ("empty_failure", [], 1, "FAIL"),
            ]
            job = root / "job.json"
            job.write_text(
                json.dumps(
                    {
                        "function": "cut",
                        "source": str(source),
                        "binds": [
                            {"id": case_id, "args": {"n": n}, "values": {"xs": xs}}
                            for case_id, xs, n, _ in samples
                        ],
                        "qcp": {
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
                [case["status"] for case in native["results"]],
                ["UNKNOWN"] * len(samples),
            )
            auto = run_auto(native, root / "auto", timeout_ms=10000)
            for case, (case_id, _, _, expected) in zip(auto["results"], samples):
                with self.subTest(case=case_id):
                    self.assertEqual(case["id"], case_id)
                    self.assertEqual(case["status"], expected, case["auto_route"])
                    (item,) = case["auto_route"]["results"]
                    self.assertEqual(item["certificate"], "KERNEL_CHECKED")
                    evidence = json.loads(Path(item["artifact"]).read_text())
                    self.assertEqual(
                        evidence["goal_sha256"], case["vc"]["immutable_sha256"]["goal"]
                    )
                    self.assertEqual(
                        evidence["proof_program_sha256"],
                        hashlib.sha256(evidence["proof_program"].encode()).hexdigest(),
                    )
                    self.assertEqual(evidence["assumptions"], [])

            # Reverse the equality and add an offset. For the same native C call
            # and empty input, the only decomposition is (nil, nil).
            library.write_text(
                library.read_text()
                .replace("app l r = xs", "xs = app l r")
                .replace(
                    "Z.of_nat (List.length l) = n",
                    "(Z.of_nat (List.length l) + 1 = n)%Z",
                )
            )
            mutated_job = json.loads(job.read_text())
            mutated_job["binds"] = [
                row for row in mutated_job["binds"] if row["id"] == "empty"
            ]
            job.write_text(json.dumps(mutated_job))
            mutated_native = run_job(job, root / "mutant-native", backend="native")
            (case,) = run_auto(mutated_native, root / "mutant-auto", timeout_ms=10000)[
                "results"
            ]
            self.assertEqual(case["status"], "FAIL", case["auto_route"])
            (result,) = case["auto_route"]["results"]
            self.assertEqual(result["certificate"], "KERNEL_CHECKED")
            self.assertEqual(result["reason"], "original_refutation_kernel_checked")


if __name__ == "__main__":
    unittest.main()
