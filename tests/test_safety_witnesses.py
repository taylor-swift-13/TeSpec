"""A diagnostic must account for the full path, layout and original parent."""

import csv
import os
import shutil
import subprocess
import unittest
from pathlib import Path

from spectest.core import bundled_qcip_root
from tools.benchmark import safety_witnesses as sw

ROOT = "probe_safety_wit_7"
PATH = """PROP[] LOCAL[Temp v v_10_addr; Temp p p_2_addr]
SEP[store(v_10_addr, -2, signed int);store(p_2_addr, 8, PTR);
    store(8, 12, unsigned int)]"""
ARGS = {"v": -2, "p": 8}
MEMORY = [{"address": 8, "type": "unsigned int", "value": 12}]


class SafetyWitnessTests(unittest.TestCase):
    def test_only_first_bad_vc_with_valid_prefix(self):
        bad = {"kind": "safety", "status": "INVALID", "proof_roots": [ROOT]}
        self.assertEqual(sw.first_failure([{"status": "VALID"}, bad]), (1, ROOT))
        for records in (
            [{"status": "UNKNOWN"}, bad],
            [dict(bad, kind="return"), bad],
            [dict(bad, proof_roots=[ROOT + "_split_goal_1"])],
            [dict(bad, proof_roots=[ROOT, ROOT])],
            [{"status": "VALID"}],
        ):
            with self.subTest(records=records), self.assertRaises(ValueError):
                sw.first_failure(records)

    def test_layout_does_not_overlap_owned_word(self):
        cells = sw.footprint(PATH, ARGS, MEMORY)
        _, layout = sw.proof(ROOT, cells)
        self.assertEqual(layout, {"v_spec_10": 4, "p_spec_2": 12})
        for path, args, initial in (
            (PATH, dict(ARGS, v=2), MEMORY),
            (PATH, ARGS, []),
            (PATH, ARGS, [dict(MEMORY[0], type="signed int")]),
            (PATH, ARGS, [*MEMORY, dict(MEMORY[0], address=16)]),
            (PATH.replace("PROP[]", "PROP[prop_false]"), ARGS, MEMORY),
        ):
            with (
                self.subTest(path=path, args=args, memory=initial),
                self.assertRaises(ValueError),
            ):
                sw.footprint(path, args, initial)
        for extra in (
            [8, "i32", 1],
            [6, "i32", 1],
            ["x_spec_3", "i32", 2**31],
            cells[0],
        ):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                sw.proof(ROOT, [*cells, extra])

    def test_no_changed_input_or_arm_is_counted(self):
        row = {
            "pair_id": "p",
            "case_id": "c",
            "qcp_input_id": "call",
            "latest_inline_reason": sw.FAULT,
            "latest_modular_reason": sw.FAULT,
            "latest_same_entry": "True",
            "main_sha256": "m",
            "body_sha256": "b",
            "entry_sha256": "e",
            **{"latest_" + m: "CRASH" for m in sw.MODES},
        }
        duplicate = dict(row, pair_id="q")
        self.assertEqual(list(sw.selected([row, duplicate])), ["entry_call"])
        for other in (
            row,
            dict(duplicate, latest_modular_reason="other"),
            dict(duplicate, entry_sha256="changed"),
            dict(duplicate, latest_inline="PASS"),
        ):
            with self.subTest(other=other), self.assertRaises(ValueError):
                sw.selected([row, other])

    def test_repeated_diagnostics_and_incomplete_evidence(self):
        row = dict(qcp_input_id="x", latest_paired="CRASH", main_sha256="h",
                   entry_sha256="e", adapted="PASS")
        base = dict(panel_sha256="p", binary_sha256="b", witnesses={})
        access = dict(base, read_obstructions={"entry_x": dict(row, read_obstruction="absent")})
        rows = [row, dict(row, adapted="FAIL"), dict(row, qcp_input_id="y")]
        counts = sw.diagnostic_partition(rows, access, base)
        self.assertEqual(counts["categories"], {"absent": 2, "unexplained": 1})
        self.assertEqual(counts["explained_inputs"], 1)
        for bad in (dict(base, panel_sha256="other"),
                    dict(base, witnesses={"entry_x": row}),
                    dict(base, witnesses={"entry_y": dict(row, entry_sha256="changed")})):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                sw.diagnostic_partition(rows, access, bad)

    def test_release_inventory_and_syntax(self):
        panel = sw.ROOT / "benchmark/comparison/contexts/legacy.csv"
        report = sw.read(sw.ROOT / "paper/evidence/contexts-safety.json")
        with panel.open() as stream:
            rows = list(csv.DictReader(stream))
        witnesses = report["witnesses"]
        self.assertEqual(sw.evidence(panel, rows, witnesses), report)
        key = next(iter(witnesses))
        with self.assertRaises(ValueError):
            sw.evidence(panel, rows, {**witnesses, key: dict(witnesses[key], body="False")})
        for name, body in (
            (ROOT, "False. Axiom fake : False"),
            (ROOT, "(* False *)"),
            ("n.", "False"),
        ):
            with self.subTest(name=name, body=body), self.assertRaises(ValueError):
                sw.root_unit(name, body)

    def test_kernel_rejects_a_true_sibling_and_mismatched_heap(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires QCP and Coq 8.20.1")
        runtime = Path(os.environ.get("TESPEC_TEST_RUNTIME", bundled_qcip_root()))
        branch = '((&("z_spec_8")) # Int |-> (-1) |-- “ False ”)'
        witness = {
            "root": ROOT,
            "body": branch + r" \/ " + branch,
            "cells": [["z_spec_8", "i32", -1]],
        }
        sw.replay(runtime, witness)
        for altered in (
            dict(witness, body=branch + r" \/ ( “ False ” |-- “ False ” )"),
            dict(witness, cells=[["z_spec_8", "i32", 1]]),
        ):
            with (
                self.subTest(altered=altered),
                self.assertRaises(subprocess.CalledProcessError),
            ):
                sw.replay(runtime, altered)
