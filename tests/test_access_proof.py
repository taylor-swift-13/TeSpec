"""Check the boundary between a frozen first access and a program verdict."""

import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.benchmark import access_proof as ap


def observation(p, value, op="read"):
    cell = dict(address=p, type="int", value=value)
    capture = dict(args={"ptr": p}, memory=[cell] if p else [])
    return dict(cell, frame_cells=len(capture["memory"]), parameter="ptr",
                operation=op, capture=json.dumps(capture))


class AccessProofTests(unittest.TestCase):
    def test_undefined_storage_is_writable_only_with_permission(self):
        external = observation(16, None, "write")
        self.assertEqual(ap.statement(external), "replay false FET_int 16 emp (undef_store_int 16) false")
        with self.assertRaises(ValueError):
            ap.statement(dict(external, read_obstruction="unspecified"))

    def test_capture_identity_and_noninit_are_required(self):
        entry = observation(16, None)
        self.assertIn("poly_undef_store FET_int 16", ap.statement(
            dict(entry, read_obstruction="unspecified")))
        for changed in (dict(observation(16, 0), read_obstruction="unspecified"),
                        dict(entry, read_obstruction="absent"), dict(entry, address=32),
                        dict(entry, type="int. Abort."), dict(entry, architecture_bits=64)):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                ap.statement(changed)

    def test_reject_even_an_otherwise_permitted_parameter(self):
        log = ("TESPEC_DECIDE_ASSUMPTIONS\nTESPEC_DECIDE_ROOT 0\n"
               "Axioms:\neval_addr_expr : rvalue_expr -> addr\n"
               "TESPEC_LOCATE eval_addr_expr\nConstant SimpleC.SL.CNotation.eval_addr_expr\n")
        with patch.object(ap, "_compile_original", return_value=log), \
                self.assertRaisesRegex(ValueError, "proof assumptions"):
            ap._compile_statements(Path("."), [ap.statement(observation(16, 7))])

    def test_qcp_replays_the_panel_and_rejects_an_unrelated_frame(self):
        coqc = shutil.which(os.environ.get("COQC", "coqc"))
        if not coqc or "version 8.20.1" not in subprocess.check_output([coqc, "-v"], text=True):
            self.skipTest("requires QCP and Coq 8.20.1")
        runtime = Path(os.environ.get("TESPEC_TEST_RUNTIME", ap.bundled_qcip_root()))
        result = ap.replay(ap.ROOT / "benchmark/comparison/refold", runtime)
        self.assertEqual(result["assumptions"], [])
        self.assertEqual(result["categories"], dict(foreign_read=14, foreign_write=2,
                                                   unspecified=3, absent=1))
        self.assertEqual(len(result["subjects"]), 20)
        self.assertEqual(len(set(result["subjects"].values())), result["distinct_statements"])
        with self.assertRaises(subprocess.CalledProcessError):
            ap._compile_statements(runtime, ["replay true FET_int 16 emp (store_int 20 5) false"])
