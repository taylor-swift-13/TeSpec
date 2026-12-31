"""Audit interpretation dependence separately from the execution verdict."""

import csv
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from spectest.core import bundled_qcip_root
from tools.benchmark import extern_sensitivity as study

_EVIDENCE = Path(__file__).resolve().parents[1] / "paper/evidence"


class ExternSensitivityTests(unittest.TestCase):
    def test_ledger_must_include_every_original_query_at_the_same_identity(self):
        key = ("suite", "t", "p", "inline", 7)
        query = {"status": "UNKNOWN", "roots": "x", "identity": "h",
                 "kind": "entailment", "goal": "g"}
        header = "suite,task,input,arm,index,roots,before_identity,original_goal_sha256\n"
        row = "suite,t,p,inline,7,x,h,g\n"
        with tempfile.TemporaryDirectory() as directory, patch.object(
            study, "records", return_value=[(key, query)]
        ):
            ledger = Path(directory) / "ledger.csv"
            ledger.write_text(header + row)
            self.assertEqual(study.open_roots(None, ledger)[key[:4]][0]["roots"], ["x"])
            for bad in ("", row * 2, row.replace("x", "y"), row.replace(",h,", ",j,")):
                ledger.write_text(header + bad)
                with self.subTest(row=bad), self.assertRaises(ValueError):
                    study.open_roots(None, ledger)

    def test_neither_repeated_nor_conditional_results_are_witnesses(self):
        for bad in ([], ["x", "x"], ["x. Admitted."]):
            with self.assertRaises(ValueError):
                study.program(bad)
        _, targets = study.program(["x"])
        for assumptions in (["axiom"], []):
            log = "TESPEC_BATCH 0 CHECKED\nTESPEC_BATCH 1 OPEN\n" if assumptions else (
                "TESPEC_BATCH 0 CHECKED\nTESPEC_BATCH 1 CHECKED\n"
            )
            with (
                patch.object(study, "_verified_assumptions", return_value=assumptions),
                self.assertRaises(ValueError),
            ):
                study.witnesses(log, targets)

    def test_kernel_checks_both_directions_with_unused_and_nested_functions(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires QCP Coq 8.20.1")
        raw = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
Module TeSpecAutoDecide.
Section TeSpecAbstract.
Variable score : Z -> Z.
Variable dist : Z -> Z -> Z.
Definition first_root := TT && emp |-- “ score 6 = 1 ” && emp.
Definition other := TT && emp |-- “ dist 3 9 = 0 ” && emp.
Definition both := TT && emp |-- “ dist 3 (score 6) = score 7 ” && emp.
Definition neither := TT && emp |-- “ score 6 = 2 ” && emp.
Definition undecided := TT && emp |-- “ score 6 >= 0 ” && emp.
""".encode()
        manifest = {
            "files": {"goal": "ExternProbe.v"}, "coq_dependencies": [],
            "generated_coq_dependencies": [], "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        script, targets = study.program(["first_root", "other", "both", "neither", "undecided"])
        log = study._compile_original(manifest, None, raw, script, time.monotonic() + 20)
        self.assertEqual(study.witnesses(log, targets), {
            "first_root": {"holds": 1, "refuted": 0},
            "other": {"holds": 0, "refuted": 1},
        })

    def test_published_probes_match_frozen_goals_and_scripts(self):
        report = study.read(_EVIDENCE / "sharing-extern-sensitivity.json")
        ledger = _EVIDENCE / "sharing-reverse.csv"
        self.assertEqual(report["ledger_sha256"], study.sha(ledger))
        with ledger.open() as source:
            rows = study.unique(csv.DictReader(source), lambda r: (
                r["suite"] + "/" + r["task"], r["input"], r["arm"], int(r["index"])
            ))
        self.assertEqual(report["open_queries"], len(rows))
        counts = [0, 0, 0]
        for batch in report["batches"]:
            key = batch["task"], batch["input"], batch["arm"]
            for q in batch["queries"]:
                r = rows.pop((*key, q["index"]))
                self.assertEqual(r["roots"].split(), q["roots"])
                self.assertEqual(r["before_identity"], q["identity"])
                self.assertEqual(r["original_goal_sha256"], batch["goal_sha256"])
            roots = list(dict.fromkeys(r for q in batch["queries"] for r in q["roots"]))
            script, _ = study.program(roots)
            self.assertEqual(sha256(script.encode()).hexdigest(), batch["proof_program_sha256"])
            self.assertEqual(batch["assumptions"], [])
            for root, pair in batch["witnesses"].items():
                self.assertIn(root, roots)
                self.assertEqual({pair["holds"], pair["refuted"]}, {0, 1})
            counts[0] += len(batch["queries"])
            counts[1] += len(roots)
            counts[2] += len(batch["witnesses"])
        self.assertGreater(counts[2], 0)
        self.assertEqual(counts, [report["probed_queries"], report["probed_roots"],
                                  report["sensitive_roots"]])
        self.assertNotIn("/Users/", json.dumps(report))
