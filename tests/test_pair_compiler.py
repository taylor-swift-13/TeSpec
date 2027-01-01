"""A paired execution may reuse discovery, but still checks every compiler."""
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from spectest import auto_original_arm as arm
from spectest.paired_entry import Admissions


class CompilerDiscoveryTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.compiler = Path(work.name, "coqc")
        self.compiler.write_bytes(b"executable A")
        self.identity = {"path": str(self.compiler), "sha256": arm.digest(self.compiler)}
        self.pair = Admissions()

    def identify(self, name="inline", env=None):
        with self.pair.arm(name):
            return arm._decision_compiler(time.monotonic() + 5, self.compiler.parent, env or {"X": "1"})

    def test_one_discovery_independent_results_and_changed_compiler(self):
        with patch.object(arm, "_discover_compiler", return_value=self.identity.copy()) as discover:
            with ThreadPoolExecutor(max_workers=2) as pool:
                left, right = pool.map(self.identify, ("inline", "modular"))
            self.assertEqual(left, right)
            self.assertEqual(discover.call_count, 1)
            left["sha256"] = "changed"
            self.assertEqual(self.identify(), self.identity)
            self.compiler.write_bytes(b"executable B")
            with self.assertRaisesRegex(arm.Unsupported, "qcp_compiler_changed"):
                self.identify("modular")

    def test_changed_environment_new_pair_and_fork_have_no_hit(self):
        with patch.object(arm, "_discover_compiler", return_value=self.identity) as discover:
            self.identify()
            self.identify("modular", {"X": "2"})
            self.pair.pid = os.getpid() + 1
            self.identify()
            self.pair = Admissions()
            self.identify()
            self.assertEqual(discover.call_count, 4)

    def test_failure_and_expired_deadline_cannot_publish_or_consume(self):
        with patch.object(arm, "_discover_compiler", side_effect=[OSError(), self.identity]) as discover:
            with self.assertRaises(OSError):
                self.identify()
            self.assertIsNone(self.pair.compiler)
            self.assertEqual(self.identify("modular"), self.identity)
            with self.pair.arm("inline"), self.assertRaisesRegex(arm.Unsupported, "timeout"):
                arm._decision_compiler(0, self.compiler.parent, {"X": "1"})
            self.assertEqual(discover.call_count, 2)
