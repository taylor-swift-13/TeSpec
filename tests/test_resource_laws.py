"""A split can exclude every entry while the resource still has an empty model."""
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from spectest import auto_job, auto_resource_laws as laws
from spectest.coq_objects import entry_dependency_cache
from spectest.core import bundled_qcip_root
from tests.test_pure_fibers import HEADER


class LawTests(unittest.TestCase):
    def test_proposals_are_not_proofs(self):
        self.assertEqual(laws.heads('f x ** Alt.f x', ['x1', 'Alt.f', 'f x', 'f']), ['Alt.f', 'f'])
        self.assertEqual(laws.heads('Alt.f x ** gf x', ['f']), [])
        self.assertEqual(list(laws.offers("buy: forall x k, a x |-- T k ** b x k", ["a"]))[0],
                         ("buy", ("T", "a")))
        self.assertFalse(list(laws.offers("buy: forall x k, c x |-- T k ** a x k", ["a"])))
        with self.assertRaises(ValueError):
            laws.program("r", "r. Admitted.", ["a"])
        with patch.object(laws, "diagnose") as diagnose:
            laws.explain({}, [{"candidate": 0, "preflight": True}], time.monotonic())
            laws.explain({}, [{"candidate": 1, "preflight": True}], time.monotonic() + 10)
            laws.explain({}, [{"candidate": 0}], time.monotonic() + 10)
            diagnose.assert_not_called()

    def test_conditional_split_on_integer_keys(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output([compiler, "-v"], text=True):
            self.skipTest("requires QCP's Rocq runtime")
        lib = HEADER + """
Parameter quota : Z -> Assertion.
Parameter balance : Z -> Z -> Assertion.
Definition debit (k:Z) : Assertion := “ 0 < k ” && emp.
Definition noop (k:Z) : Assertion := “ k = k ” && emp.
Axiom take_any : forall (x k:Z), quota x |-- balance x k ** debit k.
Axiom take_positive : forall (x k:Z), 0 < k -> quota x |-- balance x k ** debit k.
Axiom take_noop : forall (x k:Z), quota x |-- balance x k ** noop k.
"""
        raw = (HEADER + """Require Import Facts.
Definition request := exists x:Z, ~ ((“ x = 9 ” && (quota x ** emp)) |-- “ False ”).
Module Type VC_Correct.
Axiom proof_of_request : request.
End VC_Correct.
""").encode()
        with tempfile.TemporaryDirectory() as work, entry_dependency_cache():
            folder = Path(work)
            facts = folder / "Facts.v"
            facts.write_text(lib)
            goal = folder / "Checks.v"
            goal.write_bytes(raw)
            fingerprint = sha256(raw).hexdigest()
            dep = dict(module="Facts", source=str(facts), staged=str(facts),
                       sha256=sha256(facts.read_bytes()).hexdigest())
            manifest = dict(files={"goal": str(goal)}, immutable_sha256={"goal": fingerprint},
                            coq_dependencies=[dep], generated_coq_dependencies=[],
                            runtime_dependencies=[], qcip_root=str(bundled_qcip_root()))
            deadline = time.monotonic() + 45
            case = dict(vc=manifest, preconditions=[dict(goal="request")])
            compiler_info = {}
            laws.ad._compile_original(manifest, None, raw, "Check request.", deadline,
                                      compiler_evidence=compiler_info)
            attempt = dict(root="request", outside=["quota"], goal_sha256=fingerprint,
                           compiler_sha256=compiler_info["sha256"])
            result = laws.diagnose(case, attempt, deadline)
            self.assertEqual(result["rule"], "take_any")
            self.assertNotIn("take_any", result["universal_assumptions"])
            self.assertIn("take_any", result["specialized_assumptions"])
            self.assertNotIn("certificate", result)
            for rule in ("take_positive", "take_noop"):
                with self.assertRaises(subprocess.CalledProcessError):
                    laws.ad._compile_original(manifest, None, raw,
                        laws.program("request", rule, ["balance", "quota"]), deadline)
            with self.assertRaises(ValueError):
                laws.diagnose(case, dict(attempt, goal_sha256="0" * 64), deadline)

    def test_report_includes_discarded_probe(self):
        def execute(path, folder, *, native_charges, **options):
            native_charges["test"] = 0.25
            def retry():
                native_charges["test"] += 1.5
            options["entry_attempts"]["test"] = retry
            return dict(results=[dict(id="test", native_elapsed_seconds=0.25, status="UNKNOWN")],
                        report="original", summary=dict(duration_seconds=0.25))

        def admit(native, attempts, *args, **kwargs):
            attempts["test"]()
            return native

        with tempfile.TemporaryDirectory() as folder, patch.object(auto_job, "_run_job", execute), \
             patch.object(auto_job, "admit_entries", admit), patch.object(auto_job, "check_logic_inputs"), \
             patch.object(auto_job.auto_route, "run_auto", lambda checked, *a, **kw: checked):
            job = Path(folder) / "job.json"
            job.write_text("{}")
            report = auto_job.run_auto_job(job, Path(folder), None, None,
                                           paired_layout={"status": "prepared"})
            self.assertEqual(report["results"][0]["native_elapsed_seconds"], 1.75)
