"""The same exit code alone cannot establish agreement on a failed access."""

import unittest
from unittest.mock import patch

from tools.benchmark import access_agreement as aa


class AccessAgreementTests(unittest.TestCase):
    def test_ownership_requires_the_operation_depth_and_full_site(self):
        trial = dict(status="FAIL", reason="check_c_access", stage="execute",
                     returncode="5", failed_function="probe", failed_line="41")
        prefix = "*** Failed at ***\nfunction probe, file out/case.exec.c, line 41\n"
        frame = ("Store failed.\n  ==> 0x28[0] (0x28) not owned at expected function call "
                 "stack depth 1\n  ==> (owned at stack depth: 0)")
        self.assertEqual(aa.access_event(trial, prefix + frame), "frame_write")
        self.assertEqual(aa.access_event(trial, prefix + "Load failed.\n  ==> 0[0] (0) not owned"),
                         "null_read")
        for bad in (frame.replace(": 0", ": 1"), frame.replace("(0x28)", "(0x29)"),
                    frame.replace("0x28", "0x0"), frame + "\n" + frame):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                aa.access_event(trial, prefix + bad)
        with self.assertRaises(ValueError):
            aa.access_event(dict(trial, failed_line="42"), prefix + frame)

    def test_different_call_site_or_operation_cannot_match(self):
        row = dict(latest_inline="CRASH", latest_modular="CRASH", cn_function="probe")
        arm = dict(failed_function="probe", failed_line="9", harness_sha256="A", unit_sha256="B")
        trial = {p + "_" + k: v for p in aa.cn.PROFILES for k, v in arm.items()}
        both = dict(original="frame_read", compat="frame_read")
        self.assertTrue(aa.same_event(row, trial, both, "frame_read"))
        for field in arm:
            changed = dict(trial, **{"original_" + field: "different"})
            self.assertFalse(aa.same_event(row, changed, both, "frame_read"))
        for other in ("frame_write", "null_read", None):
            self.assertFalse(aa.same_event(row, trial, dict(both, compat=other), "frame_read"))

    def test_arithmetic_requires_matching_independent_diagnostic(self):
        row = dict(latest_paired="CRASH", latest_inline_reason="invalid_safety_vc",
                   latest_modular_reason="invalid_safety_vc", qcp_input_id="a")
        trial = dict(original_harness_sha256="main", clang_sha256="tool")
        control = dict(harness_sha256="main", clang_sha256="tool", qcp_input_id="a",
                       ubsan_exit=1, runtime_errors="case.c:1:4: runtime error: load of null pointer")
        for evidence in (None, control):
            self.assertEqual(aa.classification(row, None, evidence, trial), "other_safety_vc")
        with self.assertRaises(ValueError):
            aa.classification(row, None, dict(control, harness_sha256="changed"), trial)

    def test_archive_join_preserves_crashes_without_running_programs(self):
        with patch("subprocess.Popen", side_effect=AssertionError("unexpected subprocess")):
            result = aa.audit(aa.ROOT / "benchmark/comparison/recovery", details=True,
                              safety=aa.ROOT / "paper/evidence/recovery-safety.json")
        expected = dict(frame_read=14, frame_write=2, null_read=1)
        self.assertEqual(result["paired"], dict(CRASH=29, PASS=1086, FAIL=390))
        self.assertEqual(result["matching_first_access_both_profiles"], expected)
        self.assertEqual(result["access_logs"], dict(original=expected, compat=expected))
        self.assertEqual(result["diagnostics"], dict(expected, arithmetic_vc=9, uninitialized_read=3))
        self.assertEqual(result["cn_reasons_on_crashes"]["arithmetic_vc"]["compat"],
                         dict(completed=4, check_post=5))
        self.assertEqual(sum(r["matching_access"] for r in result["rows"]), 17)
        self.assertEqual(result["safety_receipts"]["explained_inputs"], 29)
