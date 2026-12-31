"""Reference identity across omitted declarations and fresh lexical numbering."""

import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from spectest import core, goal_module
from tests.test_goal_module import FLAT
from tools.benchmark import projection_origins as origins

RAW = b"p a x r_wit_2 x x x z = 0 VC_Correct proof_of_r_wit_2 r_wit_2"
FULL = b"""DIGEST 0
FSubject
R0:0 P <> <> lib
binder 4:4 <> x:1
def 6:12 <> r_wit_2
binder 14:14 <> x:2
binder 16:16 <> x:3
R18:18 Subject <> x:3 var
R20:20 Imported <> z def
R22:22 Logic <> equality not
modtype 26:35 <> VC_Correct
ax 37:52 VC_Correct proof_of_r_wit_2
R54:60 Subject <> r_wit_2 def
"""
SLICE = b"""DIGEST 1
FSubject
R0:0 P <> <> lib
def 2:8 <> r_wit_2
binder 10:10 <> x:1
binder 12:12 <> x:2
R14:14 Subject <> x:2 var
R16:16 Imported <> z def
R18:18 Logic <> equality not
modtype 22:31 <> VC_Correct
ax 33:48 VC_Correct proof_of_r_wit_2
R50:56 Subject <> r_wit_2 def
"""


class OriginTests(unittest.TestCase):
    def compare(self, full=FULL, sliced=SLICE):
        with TemporaryDirectory() as tmp:
            left, right = Path(tmp, "full"), Path(tmp, "sliced")
            left.write_bytes(full)
            right.write_bytes(sliced)
            projection = goal_module.Projection(
                RAW[:2] + RAW[6:], ((0, 2), (6, len(RAW))), frozenset({"r_wit_2"}))
            return origins.compare(left, right, RAW, "Subject", projection)

    def test_renumbered_shadowing_preserves_binding_by_position(self):
        receipt = self.compare()
        self.assertEqual(receipt["references"], 5)
        self.assertEqual(receipt["binder"], 2)
        self.assertEqual(receipt["local_uses"], 1)
        self.assertEqual(receipt["notations"], 1)
        self.assertEqual(receipt["ax"], 1)

    def test_changed_binding_qualification_notation_or_coordinate_is_rejected(self):
        for old, new in (
            (b"x:2 var", b"x:1 var"),
            (b"Imported", b"Other"),
            (b"equality not", b"another not"),
            (b"R16:16", b"R17:17"),
            (b"R0:0 P <> <> lib\n", b""),
            (b"FSubject", b"FOther"),
            (b"R50:56 Subject", b"R50:56 Other"),
        ):
            with self.assertRaises(ValueError):
                self.compare(sliced=SLICE.replace(old, new))
        with self.assertRaises(ValueError):
            self.compare(full=FULL.replace(b"x:3 var", b"x:1 var"))
        with self.assertRaises(ValueError):
            self.compare(full=FULL.replace(b"R0:0", b"R0:7"))

    def test_an_unfinished_scan_or_a_changed_wrapper_cannot_count_as_final(self):
        row = {
            **self.compare(), "arm": ["fe", "task", "input", "inline"],
            "recorded_objects": ["obj"], "proof_programs": ["p"], "proved_roots": 1,
            "goal_sha256": "g", "original_definitions": 2,
            "full_bytes": len(RAW), "projected_bytes": len(RAW) - 4,
            "full": {"wrapper_sha256": "w"},
            "projected": {"wrapper_sha256": "w", "object_sha256": "obj"},
        }
        group = {"rows": [row], "summary": origins.summarize([row])}
        data = {"study": group, "final": group, "partial": True, "timeout_seconds": 30}
        data["payload_sha256"] = origins.digest(data)
        with self.assertRaises(ValueError):
            origins.audit(data)
        with self.assertRaises(ValueError):
            origins.summarize([row, row])
        with self.assertRaises(ValueError):
            origins.summarize([dict(row, full={"wrapper_sha256": "different"})])

        group["binary_sha256"] = "original"
        supplemental = dict(row, arm=["fe", "other", "input", "inline"],
                            recorded_objects=[], proof_programs=[], proved_roots=0)
        extra = {"binary_sha256": "original", "rows": [supplemental],
                 "summary": origins.summarize([supplemental])}
        data = {"study": group, "final": group, "reconstructed": extra,
                "partial": False, "timeout_seconds": 30}
        data["payload_sha256"] = origins.digest(data)
        self.assertEqual(origins.audit(data)["reconstructed"]["proved_roots"], 0)
        supplemental["arm"] = row["arm"]
        del data["payload_sha256"]
        data["payload_sha256"] = origins.digest(data)
        with self.assertRaises(ValueError):
            origins.audit(data)

    def test_reconstruction_requires_eligible_deferred_inputs(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp, "Subject.v")
            case = {"vc": {"files": {"goal": str(path)}, "coq_dependencies": [],
                           "generated_coq_dependencies": []}}
            records = [{"check_mode": "exact", "vc": {
                "kind": "return", "proof_roots": ["call_wit_5"]}}]
            path.write_bytes(FLAT)
            self.assertIsNone(origins._candidate(case, records))
            path.write_bytes(FLAT.replace(b"0 = 0", b"0 = 0" + b" " * (1 << 20)))
            self.assertEqual(origins._candidate(case, records).names, {"call_wit_5"})
            self.assertIsNone(origins._candidate(case, []))
            self.assertIsNone(origins._candidate(dict(case, auto_guard_recheck=True), records))

    @unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION") == "1", "requires QCP runtime")
    def test_complete_file_must_elaborate_even_when_omitted_fact_is_ill_typed(self):
        raw = FLAT.replace(b"0 = 0", b"0 = Prop")
        module = goal_module.eligible(raw, "Subject", ["call_wit_5"])
        projection = goal_module.project(raw, module.roots, [])
        qcip = core.bundled_qcip_root().resolve()
        vc = {"files": {"goal": "Subject.v"}, "qcip_root": str(qcip), "coq_dependencies": [],
              "generated_coq_dependencies": [], "runtime_dependencies": []}
        with TemporaryDirectory() as tmp:
            expected = origins.arm._decision_compiler(monotonic() + 30, tmp, os.environ)
            expected["qcp_prelude_object_sha256"] = origins.arm._check_runtime_prelude(qcip)
            origins.compile_module(Path(tmp, "slice"), vc, raw, module, projection, expected, 30)
            with self.assertRaises(subprocess.CalledProcessError):
                origins.compile_module(Path(tmp, "full"), vc, raw, module, None, expected, 30)
            self.assertFalse(Path(tmp, "full", "build.json").exists())
