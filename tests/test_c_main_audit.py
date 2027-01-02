"""Cross-check the callback transition and the mixed/whole-C denominators."""

import json
import tempfile
import unittest
from pathlib import Path

from tools.benchmark import c_main_audit as audit


class CMainAuditTest(unittest.TestCase):
    def test_missing_arm_and_invalid_do_not_count_as_decided(self):
        rows = {}
        for task, uid, status in [
            ("f", "one", "PASS"), ("f", "two", "UNKNOWN"),
            ("g", "one", "FAIL"), ("h", "one", "INVALID"),
        ]:
            rows["suite", task, uid] = dict(paired=status, modular=status, inline=status,
                                           complete=int(status in ("PASS", "FAIL")))
        rows["suite", "f", "two"]["modular"] = "NOT_RUN"
        summary = audit.coverage(rows)
        self.assertEqual((summary["inputs"], summary["tasks"], summary["complete"]), (4, 3, 2))
        self.assertEqual(summary["paired"]["fully_decided_tasks"], 1)
        self.assertEqual(summary["paired"]["decided"], 2)
        self.assertEqual(summary["modular"]["counts"]["NOT_RUN"], 1)

    def test_same_paired_verdict_keeps_arm_and_heap_differences(self):
        with tempfile.TemporaryDirectory() as folder:
            final = Path(folder) / "final"
            callbacks = Path(folder) / "callbacks"
            k = ("suite", "task", "point")

            def sample(base, scope, bind, modular, *, limit=1):
                path = base / k[0] / k[1]
                path.mkdir(parents=True, exist_ok=True)
                job = dict(binds=[bind], qcp=dict(binary="runner", qcip_root="runtime",
                                                  memory_scope=scope, call_depth_limit=limit))
                (path / "job.json").write_text(json.dumps(job))
                outcome = dict.fromkeys(audit.pair.OBSERVED)
                outcome.update(paired="UNKNOWN", inline="UNKNOWN", modular=modular)
                return dict(bind_sha256=audit.digest(bind)), outcome

            bind = dict(id=k[2], args={"param": 5})
            old = sample(final / "fallback", "owned", bind, "NOT_RUN")
            new = sample(callbacks, "caller", dict(bind, memory=[]), "UNKNOWN")
            contrast = audit.compare_callback(k, final, callbacks, old, new)
            self.assertEqual(set(contrast["changed"]), {"memory_scope", "bind", "modular"})
            self.assertNotIn("memory", contrast["numeric"]["bind"])
            self.assertEqual(contrast["captured"]["bind"]["memory"], [])
            changed = sample(callbacks, "caller", dict(bind, memory=[]), "UNKNOWN", limit=2)
            with self.assertRaisesRegex(ValueError, "target or limits"):
                audit.compare_callback(k, final, callbacks, old, changed)
