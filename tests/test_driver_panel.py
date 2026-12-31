"""C-only evidence distinguishes the original call, repeat and retry."""

import csv
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.benchmark import driver_panel as panel


class DriverPanelTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.evidence = (self.data / panel.PANEL).parent
        self.evidence.mkdir(parents=True)
        hashes = dict.fromkeys(panel.HASHES, "a" * 64)
        normal = dict(
            hashes,
            suite="s",
            task="t",
            input="x",
            entry="C",
            function="fun",
            spec="",
            limits="2/5/8",
            after_complete=0,
            after_paired="UNKNOWN",
            after_reason="inline_loop_unroll_limit",
            after_inline="UNKNOWN",
            after_inline_reason="loop_unroll_limit",
            after_modular="PASS",
            after_modular_reason="ok",
        )
        numeric = dict(
            normal,
            input="y",
            entry="callback",
            main_sha256="",
            after_inline_reason="numeric",
            after_reason="numeric",
        )
        self.first = [normal, numeric]
        self.repeat = [dict(numeric), dict(normal, after_paired="FAIL")]
        self.depth = [dict(hashes, task="s/t", input="x", trial_limit=8, paired="PASS")]
        arm = {"status": "UNKNOWN", "reason": "no_permission"}
        self.callbacks = [
            dict(
                hashes,
                task="s/t",
                input="y",
                function="fun",
                entry_sha256="d" * 64,
                main_sha256="e" * 64,
                inline=arm,
                modular=arm,
                paired="UNKNOWN",
                reason="inline_no_permission",
                complete=False,
            )
        ]

    def render(self, series="streams"):
        for name, rows in ((series, self.first), ("streams-repeat", self.repeat)):
            with (self.data / (name + ".csv")).open("w", newline="") as stream:
                writer = csv.DictWriter(stream, self.first[0])
                writer.writeheader()
                writer.writerows(rows)
        for name, rows in (("callbacks", self.callbacks), ("depth", self.depth)):
            (self.evidence / f"{series}-{name}.json").write_text(
                json.dumps({"inputs": rows})
            )
        with patch.object(panel, "SUITES", {"s": "."}):
            return panel.render(self.data, series)

    def test_recovered_main_is_the_only_source_for_a_callback(self):
        raw = self.render()
        self.first.reverse()
        self.assertEqual(self.render(), raw)
        self.assertNotIn(b"numeric", raw)
        a, b = csv.DictReader(io.StringIO(raw.decode()))
        self.assertEqual(
            (a["paired"], a["repeat_paired"], a["depth_paired"]),
            ("UNKNOWN", "FAIL", "PASS"),
        )
        self.assertEqual(a["depth_loop_limit"], "8")
        self.assertEqual((b["repeat_paired"], b["depth_paired"]), ("", ""))
        self.assertEqual((b["main_sha256"], b["entry_sha256"]), ("e" * 64, "d" * 64))
        self.assertEqual((b["inline_reason"], b["complete"]), ("no_permission", "0"))

    def test_missing_duplicate_and_changed_calls_rejected(self):
        for rows in (self.repeat, self.depth, self.callbacks):
            item = rows.pop()
            with self.assertRaises(ValueError):
                self.render()
            rows.extend([item, item])
            with self.assertRaises(ValueError):
                self.render()
            rows.pop()
            rows[-1] = dict(item, source_sha256="0" * 64)
            with self.assertRaises(ValueError):
                self.render()
            rows[-1] = item

    def test_no_repeat_borrowed_from_another_binary(self):
        raw = self.render("observers")
        a, b = csv.DictReader(io.StringIO(raw.decode()))
        self.assertEqual((a["repeat_paired"], b["repeat_paired"]), ("", ""))
        self.assertEqual((a["paired"], a["depth_paired"]), ("UNKNOWN", "PASS"))
        self.assertEqual(b["driver"], "callback_main")

    def test_schedule_preserves_initial_and_independent_retry_results(self):
        path = self.evidence / "branches-scheduled.json"
        path.write_text(json.dumps({"inputs": []}))
        a, b = csv.DictReader(io.StringIO(self.render("branches").decode()))
        self.assertEqual((a["depth_paired"], a["paired_after_schedule"]), ("PASS", "UNKNOWN"))
        self.assertEqual(b["paired_after_schedule"], b["paired"])
        path.write_text(json.dumps({"inputs": self.depth}))
        a, _ = csv.DictReader(io.StringIO(self.render("branches").decode()))
        self.assertEqual((a["paired"], a["scheduled_limit"], a["paired_after_schedule"]),
                         ("UNKNOWN", "8", "PASS"))
        path.write_text(json.dumps({"inputs": [dict(self.depth[0], entry_sha256="0" * 64)]}))
        with self.assertRaises(ValueError):
            self.render("branches")
