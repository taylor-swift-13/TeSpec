"""End-to-end controls with identical C data and independent guard/client changes."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from spectest import core, run_job
from spectest.c_driver import capture

DEMO = Path(__file__).resolve().parents[1] / "examples" / "call-effects"


@unittest.skipUnless(
    os.getenv("TESPEC_COQ_INTEGRATION") == "1", "requires QCP and Rocq"
)
class EffectDemoTests(unittest.TestCase):
    def test_client_result_requires_a_legal_call(self):
        original = (DEMO / "client.c").read_text()
        for legal, answer, expected in (
            (True, 0, "PASS"),
            (True, 1, "FAIL"),
            (False, 0, "UNKNOWN"),
            (False, 1, "UNKNOWN"),
        ):
            with (
                self.subTest(legal=legal, answer=answer),
                tempfile.TemporaryDirectory() as temp,
            ):
                folder = Path(temp)
                source = original.replace("__return == 0", f"__return == {answer}")
                if not legal:
                    source = source.replace("0 <= x * x", "0 < x * x")
                program = folder / "client.c"
                program.write_text(source)
                entry = capture(program, "client", DEMO / "main.c", include_dirs=[])
                job = {
                    "source": str(program),
                    "function": "client",
                    "qcp": {
                        "execution": "both",
                        "memory_scope": "caller",
                        "binary": os.environ.get(
                            "TESPEC_TEST_EXECUTOR", str(core.bundled_qcp_binary())
                        ),
                    },
                    "binds": [{"id": "call", **entry}],
                }
                path = folder / "job.json"
                path.write_text(json.dumps(job))
                report = run_job(path, folder / "result")
                [case] = report["results"]
                self.assertEqual(case["status"], expected, case["reason"])
                obs = case["instance"]
                self.assertEqual(obs["complete"], legal)
                [call] = obs["external_calls"]
                self.assertEqual(call["validation"], "post")
                if legal:
                    self.assertEqual(
                        [c["value"] for c in obs["final_memory"]], [7, 0, 5]
                    )
                    self.assertEqual(obs["return_value"], 0)
                else:
                    self.assertEqual(case["inline"]["status"], "UNKNOWN")
                    self.assertIsNone(report["executions"])

    def test_choice_between_legal_returns_cannot_prove_a_universal_postcondition(self):
        program = DEMO / "choice.c"
        entry = capture(program, "client", DEMO / "bounds.c")
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            job = {
                "source": str(program),
                "function": "client",
                "qcp": {
                    "execution": "both",
                    "memory_scope": "caller",
                    "binary": os.environ.get(
                        "TESPEC_TEST_EXECUTOR", str(core.bundled_qcp_binary())
                    ),
                },
                "binds": [entry],
            }
            path = folder / "job.json"
            path.write_text(json.dumps(job))
            report = run_job(path, folder / "result")
            [row] = report["results"]
            self.assertEqual(report["summary"]["paired_outcomes"], {"PASS/FAIL": 1})
            self.assertTrue(row["instance"]["complete"])
            self.assertEqual(row["instance"]["return_value"], 3)
            self.assertEqual(row["status"], "FAIL")

    def test_later_observation_uses_the_proved_result_of_the_earlier_call(self):
        folder = DEMO.parent / "adaptive-calls"
        program = folder / "client.c"
        includes = ["QCP_examples/QCP_demos_human"]
        for driver, n, bit, impossible in (
            ("main.c", 3, 0, "reached"),
            ("above.c", 9, 1, "below"),
        ):
            with self.subTest(n=n), tempfile.TemporaryDirectory() as tmp:
                entry = capture(program, "client", folder / driver, include_dirs=includes)
                self.assertEqual(entry["args"], {"n": n})
                job = {
                    "source": str(program),
                    "function": "client",
                    "qcp": {
                        "execution": "both",
                        "memory_scope": "caller",
                        "include_dirs": includes,
                        "binary": os.environ.get(
                            "TESPEC_TEST_EXECUTOR", str(core.bundled_qcp_binary())
                        ),
                    },
                    "binds": [entry],
                }
                path = Path(tmp) / "job.json"
                path.write_text(json.dumps(job))
                result = run_job(path, path.parent / "result")
                [row] = result["results"]
                self.assertEqual(row["status"], "PASS", row["reason"])
                self.assertTrue(row["same_entry"] and row["instance"]["complete"])
                self.assertEqual(row["instance"]["return_value"], bit)
                [write] = row["instance"]["external_calls"]
                self.assertEqual((write["consumed"], write["returned"]), (1, 1))
                modular = Path(result["branches"]["modular"]["report"])
                [arm] = json.loads(modular.read_text())["results"]
                projections = arm["instance"]["result_projections"]
                self.assertEqual(
                    {r["term"]: r["value"] for r in projections},
                    {f"R:shift_result({n},?)": str(n + 3), f"P:{impossible}({n + 3})": "0"},
                )
                for projection in projections:
                    guard = arm["vc_results"][projection["guard_vc"]]
                    self.assertEqual(guard["auto_decision"]["certificate"], "KERNEL_CHECKED")
