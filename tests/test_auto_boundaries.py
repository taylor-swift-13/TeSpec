"""An inline refutation must belong to this input and a checked call boundary."""

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

from spectest.auto_boundaries import _defined_calls, _refuted_boundary
from spectest.core import run_job


@unittest.skipUnless(
    os.environ.get("SAC_SYMEXEC"), "set SAC_SYMEXEC for native execution"
)
class BoundaryIntegrationTests(unittest.TestCase):
    def test_return_contract_even_when_caller_ignores_the_value(self):
        for value, expected in ((1, "FAIL"), (0, "PASS")):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "input.c").write_text(
                    "int inspect(void)\n"
                    "/*@ Require emp Ensure __return == 0 && emp */\n"
                    f"{{ return {value}; }}\n"
                    "int client(void)\n"
                    "/*@ Require emp Ensure __return == 1 && emp */\n"
                    "{ int r = inspect(); return 1; }\n"
                )
                job = root / "job.json"
                job.write_text(
                    json.dumps(
                        {
                            "source": "input.c",
                            "function": "client",
                            "binds": [{"id": "one", "args": {}, "values": {}}],
                            "qcp": {
                                "binary": str(
                                    Path(os.environ["SAC_SYMEXEC"]).resolve()
                                ),
                                "execution": "modular",
                                "call_vc": True, "assertion_vc": True,
                            },
                        }
                    )
                )
                report = run_job(job, root / "out")
                (case,) = report["results"]
                self.assertEqual(case["status"], expected)
                self.assertEqual(report["summary"][expected], 1)
                audit = case["boundary_check"]
                self.assertEqual(audit["modular_status"], "PASS")
                self.assertEqual(bool(audit["refuted"]), value != 0)
                self.assertEqual(audit["inline_status"], expected)
                replay = json.loads(Path(audit["report"]).read_text())
                self.assertTrue(replay["vc_policy"]["call_vc"])
                self.assertFalse(replay["vc_policy"]["assertion_vc"])
                self.assertFalse(replay["vc_policy"]["invariant_vc"])
                self.assertEqual(replay["results"][0]["generated_inputs"], [])


class BoundaryAuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        source = Path(temp.name) / "unit.c"
        source.write_text(
            "int opaque(int *p);\n"
            "int inspect(int *p) /*@ Require emp Ensure emp */ {return 1;}\n"
            "int client(void) {return inspect(0);}\n"
        )
        self.case = {
            "execution_strategy": "modular",
            "mode": "all-boundaries",
            "status": "PASS",
            "execution_completed": True,
            "id": "t",
            "arguments": {},
            "bindings": {},
            "type_bindings": {},
            "spec": None,
            "target_layout": {"architecture_bits": 32},
            "generated_source": str(source),
            "generated_source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "abstraction_events": [
                {"kind": "contract-use", "function": f} for f in ("opaque", "inspect")
            ],
        }
        self.replay = dict(
            self.case,
            execution_strategy="inline",
            status="FAIL",
            precondition_result="SAT",
            returncode=0,
            phases={"safety": "PASS", "annotations": "FAIL"},
            abstraction_events=[{"kind": "contract-check", "function": "inspect"}],
            vc_results=[
                {
                    "kind": "entailment",
                    "status": "INVALID",
                    "original_status": "UNKNOWN",
                    "proof_roots": ["client_entail_wit_1"],
                    "line": 2,
                }
            ],
            auto_route={"refuted_roots": {"proof_of_client_entail_wit_1": 0}},
        )

    def test_only_defined_reachable_calls_with_a_bound_refutation(self):
        names = _defined_calls(self.case)
        self.assertEqual(names, {"inspect"})
        self.assertEqual(_defined_calls(dict(self.case, mode="entry-exit")), set())
        self.assertEqual(
            _refuted_boundary(self.case, self.replay, names),
            [{"function": "inspect", "line": 2, "vc_index": 0}],
        )
        for change in (
            {"arguments": {"a": 0}},
            {"bindings": {"g": -1}},
            {"execution_completed": False},
            {"precondition_result": "UNKNOWN"},
            {"abstraction_events": []},
            {"auto_route": {}},
            {"status": "UNKNOWN"},
            {"auto_route": {"refuted_roots": {"proof_of_other": 0}}},
            {"auto_route": {"refuted_roots": {"proof_of_client_entail_wit_1": 1}}},
            {"vc_results": [dict(self.replay["vc_results"][0], line=3)]},
        ):
            self.assertFalse(
                _refuted_boundary(self.case, dict(self.replay, **change), names)
            )

    def test_native_failure_with_incomplete_phase_summary(self):
        vc = self.replay["vc_results"][0].copy()
        del vc["original_status"]
        raw = dict(
            self.replay,
            vc_results=[vc],
            executor_reported_status="FAIL",
            reason="invalid_path_vc",
            phases={"safety": "PASS", "annotations": "UNKNOWN"},
            auto_route={},
        )
        names = _defined_calls(self.case)
        self.assertTrue(_refuted_boundary(self.case, raw, names))
        for change in (
            {"returncode": 1},
            {"reason": "bindings_violate_require"},
            {"executor_reported_status": "UNKNOWN"},
            {"executor_error": "timeout"},
            {"vc_results": [dict(vc, original_status="UNKNOWN")]},
        ):
            self.assertFalse(_refuted_boundary(self.case, dict(raw, **change), names))
