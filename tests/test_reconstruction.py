"""Run actual native proposals through the public Rocq reconstruction gate."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from spectest.auto_route import run_auto
from spectest.certificates import goal_interface
from spectest.core import run_job

from tests.test_concrete_instance import BINARY, BUMP, PICK


class ReconstructionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)

    def native(self, source, function, binds):
        path = self.base / "program.c"
        path.write_text(source)
        job = self.base / "job.json"
        job.write_text(
            json.dumps(
                {
                    "source": str(path),
                    "function": function,
                    "auto_bind": True,
                    "binds": binds,
                    "qcp": {"binary": str(BINARY)},
                }
            )
        )
        return run_job(job, self.base / "raw", backend="native")

    def test_expired_and_missing_compiler_do_not_confirm_solver(self):
        native = self.native(PICK, "pick", [{"args": {"x": 1}}])
        self.assertEqual(native["results"][0]["status"], "PASS")
        original = deepcopy(native)
        for index, exception in enumerate(
            (subprocess.TimeoutExpired("coqc", 1), FileNotFoundError("coqc"))
        ):
            with patch("spectest.auto_decide._compile_original", side_effect=exception):
                case = run_auto(native, self.base / str(index))["results"][0]
            self.assertTrue(case["instance"]["complete"])
            self.assertEqual(case["status"], "UNKNOWN")
            self.assertIsNone(case["satisfied"])
            self.assertEqual(case["reconstruction"]["status"], "UNKNOWN")
            self.assertEqual(case["evidence"]["certificate"], "NOT_CHECKED")
        self.assertEqual(native, original)

    def test_changed_source_and_goals_are_not_reconstructed(self):
        native = self.native(PICK, "pick", [{"args": {"x": 0}}])
        c = native["results"][0]
        for index, path in enumerate(
            [Path(c["generated_source"]), Path(c["vc"]["files"]["goal"])]
        ):
            data = path.read_bytes()
            path.write_bytes(data + b"\n")
            with patch("spectest.auto_decide._compile_original") as compile_proof:
                r = run_auto(native, self.base / str(index))["results"][0]
                compile_proof.assert_not_called()
            self.assertEqual(r["status"], "UNKNOWN")
            path.write_bytes(data)

    @unittest.skipUnless(shutil.which("coqc"), "requires compiled QCP and Coq 8.20")
    def test_all_original_roots_and_both_counterexamples(self):
        native = self.native(
            BUMP,
            "bump",
            [{"spec": tag, "values": {"v": 7}} for tag in ("inc", "result", "heap")],
        )
        report = run_auto(native, self.base / "checked")
        self.assertEqual(
            [x["status"] for x in report["results"]], ["PASS", "FAIL", "FAIL"]
        )
        for case in report["results"]:
            m = case["reconstruction"]
            self.assertEqual(m["status"], "KERNEL_CHECKED")
            data = Path(m["artifact"]).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), m["sha256"])
            proof = json.loads(data)
            source = Path(case["vc"]["files"]["goal"]).read_bytes()
            self.assertEqual(proof["goal_sha256"], hashlib.sha256(source).hexdigest())
            self.assertEqual(
                set(proof["proof_roots"]),
                {n for _, n in goal_interface(source.decode())},
            )
            self.assertEqual(bool(proof["refuted_roots"]), case["status"] == "FAIL")
            self.assertEqual(case["instance"]["return_value"], 8)
            self.assertEqual(case["instance"]["final_memory"][0]["value"], 8)

    def test_diagnostic_execution_is_not_an_admission(self):
        native = self.native(
            """struct branch { int n; struct branch *a; struct branch *b; };
        /*@ Extern (Shape :: *) */
        /*@ Extern (zero : Shape) (fork : Shape -> Z -> Shape -> Shape)
            (image : Z -> Shape -> Assertion) */
        int payload(struct branch *root)
        /*@ With (t : Shape) Require root != 0 && image(root,t)
            Ensure __return == 42 && image(root,t) */
        { return root->n; }""",
            "payload",
            [{}],
        )
        result = run_auto(native, self.base / "checked")["results"][0]
        probe = result["memory_search"]["physical_replay"]
        self.assertEqual(probe["original_require"], "NOT_ESTABLISHED")
        self.assertEqual(probe["instance"]["return_value"], 1)
        self.assertFalse(result["instance"]["complete"])
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["reconstruction"]["status"], "NOT_RUN")
