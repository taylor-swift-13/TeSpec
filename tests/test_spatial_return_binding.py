"""Real native return VCs must stay bound to their original proof artifacts."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest

from tests.native_symbolic import symbolic_case
from spectest.auto_route import run_auto

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path(os.environ.get("SAC_SYMEXEC", ROOT / "bin/tespec-symexec"))


@unittest.skipUnless(BINARY.is_file(), "requires the native executor")
class NativeReturnArtifactBindingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        source = self.folder / "sample.c"
        source.write_text(
            '#include "verification_stdlib.h"\n#include "int_array_def.h"\n'
            'int sample(int *p) /*@ With xs Require IntArray::full(p,2,xs) '
            'Ensure data_at(p,int,7) * data_at(p+1,int,9) */ { return 0; }\n'
        )
        job = self.folder / "job.json"
        job.write_text(json.dumps({
            "source": str(source), "function": "sample",
            "binds": [{"id": "cell", "args": {"p": 4096}, "values": {"xs": [7, 9]}}],
            "qcp": {"binary": str(BINARY), "include_dirs": [
                str(ROOT / "runtime/qcip/QCP_examples/QCP_demos_human")]},
        }))
        # A concrete return can already close this VC natively. Keep the
        # symbolic witness so these tests really exercise Auto's artifact checks.
        self.case = self.symbolic_return()
        self.assertEqual(self.case["status"], "UNKNOWN")
        self.assertEqual([v["kind"] for v in self.case["vc_results"]
                          if v["status"] == "UNKNOWN"], ["return"])
        self.raw = self.folder / "run/artifacts/cell/executor.json"
        self.raw_bytes = self.raw.read_bytes()

    def symbolic_return(self):
        job = json.loads((self.folder / "job.json").read_text())
        return symbolic_case(
            Path(job["source"]), self.folder / "run/artifacts/cell", job
        )

    def refine(self, suffix):
        report = {"schema": "qcp-spectest-report/v1", "function": "sample", "results": [self.case]}
        case = run_auto(report, self.folder / suffix)["results"][0]
        self.assertEqual(self.raw.read_bytes(), self.raw_bytes)
        self.assertEqual(case["residual_vcs"], self.case["residual_vcs"])
        return case

    def test_complete_original_return_group_still_passes(self):
        files = self.case["vc"]["files"]
        before = {k: Path(p).read_bytes() for k, p in files.items()}
        case = self.refine("untouched")
        self.assertEqual(case["status"], "PASS")
        self.assertTrue(case["auto_route"]["parent_coverage"])
        self.assertFalse(case["auto_route"]["itp_required"])
        self.assertIn("original_goal_sha256", case["auto_route"])
        self.assertEqual({k: Path(p).read_bytes() for k, p in files.items()}, before)

    def test_missing_or_changed_original_files_never_clear_itp(self):
        manifest = self.case["vc"]
        paths = {**{k: Path(p) for k, p in manifest["files"].items()},
                 "manifest": Path(manifest["manifest"]),
                 "source": Path(self.case["generated_source"])}
        for name, path in paths.items():
            original = path.read_bytes()
            for action in ("missing", "changed"):
                with self.subTest(file=name, action=action):
                    try:
                        if action == "missing":
                            path.unlink()
                        elif name == "proof_manual":
                            path.write_bytes(original.replace(b"proof_of_sample_return_wit_1",
                                                              b"proof_of_unrelated_return_wit_1"))
                        elif name == "manifest":
                            saved = json.loads(original)
                            saved["case_id"] = "different-case"
                            path.write_text(json.dumps(saved))
                        else:
                            path.write_bytes(original + b"\n(* changed original bytes *)\n")
                        case = self.refine(name + "-" + action)
                        self.assertEqual(case["status"], "UNKNOWN")
                        self.assertTrue(case["auto_route"]["itp_required"])
                        self.assertEqual(case["vc_results"], self.case["vc_results"])
                        self.assertIn("error", case["auto_route"])
                    finally:
                        path.write_bytes(original)

    def test_invalid_return_cannot_overwrite_execution_after_binding_failure(self):
        source = self.folder / "sample.c"
        source.write_text(source.read_text().replace("data_at(p+1,int,9)",
                                                     "data_at(p+1,int,8)"))
        self.case = self.symbolic_return()
        self.raw_bytes = self.raw.read_bytes()
        self.assertEqual(self.case["status"], "UNKNOWN")
        control = self.refine("negative-control")
        self.assertEqual(control["status"], "FAIL")
        self.assertEqual(control["phases"]["postcondition"], "FAIL")
        self.assertFalse(control["auto_route"]["itp_required"])
        before = {key: deepcopy(self.case[key]) for key in
                  ("status", "overall", "test_result", "satisfied", "reason", "phases")}
        paths = {"goal": Path(self.case["vc"]["files"]["goal"]),
                 "source": Path(self.case["generated_source"])}
        for name, path in paths.items():
            original = path.read_bytes()
            for action in ("missing", "changed"):
                with self.subTest(file=name, action=action):
                    try:
                        if action == "missing":
                            path.unlink()
                        elif name == "source":
                            path.write_bytes(original.replace(b"data_at(p+1,int,8)",
                                                              b"data_at(p+1,int,9)"))
                        else:
                            path.write_bytes(original + b"\n(* changed original goal *)\n")
                        case = self.refine("negative-" + name + "-" + action)
                        self.assertEqual(case["vc_results"], self.case["vc_results"])
                        self.assertEqual({key: case[key] for key in before}, before)
                        self.assertTrue(case["auto_route"]["itp_required"])
                        self.assertIn("error", case["auto_route"])
                    finally:
                        path.write_bytes(original)

    def test_missing_manifest_does_not_use_unit_fixture_bypass(self):
        self.case.pop("vc")
        case = self.refine("no-manifest")
        self.assertEqual(case["status"], "UNKNOWN")
        self.assertEqual(case["auto_route"]["status"], "NOT_RUN")


if __name__ == "__main__":
    unittest.main()
