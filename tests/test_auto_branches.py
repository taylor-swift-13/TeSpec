"""An imported proof for a strong branch must inject into each distinct original goal."""

import os
import shutil
import subprocess
import time
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from spectest import auto_decide
from spectest.auto_bound_entry import bound_post_program
from spectest.auto_branches import checkpoint, choice, proposals
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root
from tests.test_auto_forward import _LIBRARY, _SOURCE

SOURCE = "forall (v : Z), (8 # Int |-> v) ** (12 # Int |-> 6) |-- "
GOOD = "(EX (x : Z), “ pulse x 0 v ” && (8 # Int |-> x) ** (12 # Int |-> 6))"
BAD = GOOD.replace("0 v", "0 (v + 1)")
AWAY = GOOD.replace("12 #", "16 #")


def variants(branch):
    return [
        SOURCE + f"{x} || {y} || {z}"
        for x, y, z in [(branch, AWAY, AWAY), (AWAY, branch, AWAY), (AWAY, AWAY, branch)]
    ]


class Branches(unittest.TestCase):
    def test_multiplicity_context_and_ties(self):
        a, b, c = variants(GOOD)
        defs, calls = proposals(
            {"a": a, "b": b, "c": c, "stale": c.replace("v) **", "7) **")}, "Chosen."
        )
        self.assertEqual(list(calls), ["a", "b", "c"])
        self.assertIn("unfold Chosen.a", defs)
        self.assertNotIn("pulse", defs)
        self.assertIsNone(choice(SOURCE + GOOD + " || " + GOOD))
        self.assertIsNone(choice(SOURCE + "EX x : Z, " + GOOD + " || " + AWAY))
        self.assertIsNone(choice(a + " || " + b))

    def test_window_keeps_a_multi_root_vc_whole(self):
        a, b, c = variants(GOOD)
        bodies = {"a": a, "b": b, "c": c, "later": "P"}
        records = [{"vc": {"proof_roots": roots}} for roots in [["later"], ["a", "b"], ["c"]]]
        self.assertEqual(checkpoint(bodies, records, range(3), 2), ([2, 1, 0], 3))
        self.assertIsNone(checkpoint(bodies, records, range(3), 1))
        records[0]["vc"]["proof_roots"].append("a")
        records[1]["vc"]["proof_roots"].remove("a")
        self.assertIsNone(checkpoint(bodies, records, range(3), 2))

    def test_kernel_checks_complete_goal_and_residual_frame(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires QCP Coq 8.20.1")
        cases = dict(
            zip(["ga", "gb", "gc", "ba", "bb", "bc"], variants(GOOD) + variants(BAD), strict=True)
        )
        cases["copyok"] = cases["ga"]
        cases["copybad"] = cases["ba"]
        # The cheapest post is unprovable. A different post still verifies.
        alternative = "(EX (x : Z) (y : Z), “ x = v ” && (8 # Int |-> x) ** (12 # Int |-> y))"
        cases["fallback"] = SOURCE + BAD + " || " + alternative
        roots = list(cases)
        raw = _SOURCE + "".join(f"Definition {k} := {v}.\n" for k, v in cases.items()).encode()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "TraceModel.v"
            path.write_bytes(_LIBRARY)
            manifest = {
                "files": {"goal": "Goals.v"},
                "coq_dependencies": [
                    {
                        "module": "TraceModel",
                        "source": str(path),
                        "staged": str(path),
                        "sha256": sha256(_LIBRARY).hexdigest(),
                    }
                ],
                "runtime_dependencies": [],
                "generated_coq_dependencies": [],
                "qcip_root": os.environ.get("TESPEC_TEST_RUNTIME") or str(bundled_qcip_root()),
            }
            imported = imported_tactics(manifest, raw, {"goal": "EX x, pulse(x,0,v)"})

            def only_fallback(*args, body, **kwargs):
                return "unshelve assign_resources" if alternative in body else "fail"

            with patch.object(auto_decide, "fair_search", only_fallback):
                program = bound_post_program(
                    roots, [], {}, {}, raw=raw, imported=imported, batch_seconds=10
                )
            self.assertIn("exact checked_0", program)
            self.assertIn("inject_simple tespec_branch_0", program)
            log = _compile_original(
                manifest,
                None,
                raw,
                auto_decide._batch_program(program, roots),
                time.monotonic() + 20,
            )
            self.assertEqual(
                auto_decide._batch_roots(log, roots), ["ga", "gb", "gc", "copyok", "fallback"]
            )
            auto_decide._verified_assumptions(log, len(roots))
