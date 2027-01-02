"""A missing permission and an owned uninitialized byte are distinct failures."""
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from spectest import auto_safety as safety
from spectest.core import bundled_qcip_root, run_job


def slot(start, size, initialized=True):
    return dict(address=str(start), width=size, initialized=initialized)


def claim(reason="missing_read_permission", owned=(), start=16, width=4):
    return dict(fault=reason, address=str(start), width=width, private_slots=0, owned=list(owned))


class ByteDeficits(unittest.TestCase):
    def test_gap_amid_owned_cells(self):
        for reason in ("missing_read_permission", "missing_write_permission", "missing_call_permission"):
            request = claim(reason, [slot(19, 2), slot(14, 3), slot(17, 1)])
            receipt = safety.denied(request, reason, 32)
            self.assertEqual(receipt["byte"], 18)
            self.assertEqual(receipt["read"], reason == "missing_read_permission")
            self.assertFalse(receipt["raw"])
            self.assertEqual(safety.denied(claim(reason, start=0), reason, 32)["byte"], 0)

    def test_noninit_is_owned(self):
        reason = "uninitialized_read"
        raw = [slot(16, 4, False)]
        self.assertTrue(safety.denied(claim(reason, raw), reason, 32)["raw"])
        for request in (claim(owned=raw), claim("missing_write_permission", raw), claim(reason),
                        claim(reason, [slot(16, 4)]), claim(reason, [slot(16, 2, False)])):
            with self.subTest(request=request), self.assertRaises(ValueError):
                safety.denied(request, request["fault"], 32)

    def test_no_malformed_interval_or_ambiguous_overlap(self):
        for request in (
            claim(start=2**32-3), claim(width=0), claim(width=True),
            claim(owned=[slot(1, 4), slot(4, 4)]), claim(owned=[slot(0, 1)]),
            claim(owned=[slot(16, 4, 1)]), claim(owned=[slot(16, 1), slot(17, 3)]),
            dict(claim(), private_slots=-1), dict(claim(), address="0x14"),
            claim("missing_call_permission"), claim("other"),
        ):
            with self.subTest(request=request), self.assertRaises(ValueError):
                safety.denied(request, "missing_read_permission", 32)

    def test_no_status_changes_on_timeout(self):
        rows = [dict(status=s) for s in ("UNKNOWN", "FAIL", "CRASH")]
        report = dict(results=rows, function="target")
        before = json.dumps(report)
        with patch.object(safety, "checked_diagnostic",
                          side_effect=subprocess.TimeoutExpired("coqc", 1)) as prove:
            safety.audit_stops(report, 1000)
            prove.assert_called_once()
        self.assertEqual(json.dumps(report), before)


@unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION"), "requires QCP and Coq")
class CheckedStops(unittest.TestCase):
    def test_kernel_rejects_claim_of_missing_owned_byte(self):
        vc = dict(files={"goal": "Denial.v"},
                  qcip_root=os.getenv("TESPEC_TEST_RUNTIME", bundled_qcip_root()),
                  coq_dependencies=[], generated_coq_dependencies=[], runtime_dependencies=[])
        q = claim(owned=[slot(16, 2)])
        w = safety.denied(q, q["fault"], 32)
        for byte in (16, w["end"]):
            with self.subTest(byte=byte), self.assertRaises(subprocess.CalledProcessError):
                safety._compile_original(vc, None, safety.HEADER.encode(),
                                         safety.access_program(dict(w, byte=byte)),
                                         time.monotonic() + 12)

    def test_caller_storage_is_not_permission(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            src = p / "read.c"
            src.write_text("int fetch(int *p) /*@ Require emp Ensure emp */ { return *p; }\n")
            qcp = dict(qcip_root=os.environ["TESPEC_TEST_RUNTIME"], architecture_bits=32,
                       execution="both", memory_scope="caller")
            if os.getenv("TESPEC_TEST_EXECUTOR"):
                qcp["binary"] = os.environ["TESPEC_TEST_EXECUTOR"]
            job = dict(source=str(src), function="fetch", qcp=qcp, binds=[
                dict(id="read", args={"p": 8192}, memory=[dict(address=8192, type="int", value=17)])
            ])
            (p / "job.json").write_text(json.dumps(job))
            report = run_job(p / "job.json", p / "work")
            result, = report["results"]
            self.assertEqual(result["status"], "CRASH")
            self.assertEqual(result["prefix_safety"]["status"], "REFUTED")
            self.assertEqual(result["prefix_safety"]["claim"], "denied_local_access")
            receipts = []
            for arm in ("inline", "modular"):
                case, = json.loads(Path(report["branches"][arm]["report"]).read_bytes())["results"]
                self.assertEqual(result[arm]["safety_check"], case["safety_check"])
                self.assertEqual(case["safety_check"]["assumptions"], [])
                r = result[arm]["safety_evidence"]
                self.assertEqual(r, case["safety_evidence"])
                self.assertEqual((r["kind"], r["witness"]["byte"]), ("denied_access", 8192))
                self.assertEqual((r["witness"]["spans"], r["assumptions"]), ([], []))
                replay = result[arm]["safety_realization"]
                self.assertEqual(replay, case["safety_realization"])
                self.assertEqual(replay["diagnostic_sha256"], r["program_sha256"])
                self.assertEqual(replay["replay"]["operation"]["kind"], "Foreign")
                self.assertEqual(replay["assumptions"], [])
                receipts.append(r)
                altered = dict(case, generated_source_sha256="0"*64)
                with self.assertRaises(ValueError):
                    safety.checked_diagnostic(altered, "fetch", time.monotonic() + 10)
            self.assertEqual(*receipts)
