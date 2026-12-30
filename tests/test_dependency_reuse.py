"""Boundaries for sharing audited imports while checking every original goal."""

import hashlib
import importlib.util
import os
import subprocess
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import patch

from spectest import coq_objects


@unittest.skipUnless(importlib.util.find_spec("z3"), "optional Auto backend")
class CheckedBuildTests(unittest.TestCase):
    def setUp(self):
        from spectest import auto_original_arm

        self.arm = auto_original_arm
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.deadline = time.monotonic() + 10

    def test_paired_builds_share_bytes_without_sharing_deadlines(self):
        key = object()
        path = Path("Module.vo")
        work = self.base / "new"
        started = Event()

        def waiter():
            started.set()
            with coq_objects.checked_build(key, work, [path], self.deadline) as hit:
                return hit, (work / path).read_bytes()

        with ThreadPoolExecutor(max_workers=1) as pool:
            with coq_objects.checked_build(
                key, self.base, [path], self.deadline
            ) as hit:
                self.assertFalse(hit)
                second = pool.submit(waiter)
                self.assertTrue(started.wait(2))
                with (
                    self.assertRaisesRegex(
                        self.arm.Unsupported, "original_proof_timeout"
                    ),
                    coq_objects.checked_build(key, work, [path], time.monotonic()),
                ):
                    self.fail("a timed-out reader must not build")
                self.assertFalse(second.done())
                (self.base / path).write_bytes(b"checked")
            self.assertEqual(second.result(timeout=3), (True, b"checked"))

    def test_failed_audit_cannot_publish_a_partial_object(self):
        key = object()
        path = Path("Module.vo")
        with (
            self.assertRaisesRegex(ValueError, "audit failed"),
            coq_objects.checked_build(key, self.base, [path], self.deadline),
        ):
            (self.base / path).write_bytes(b"partial")
            raise ValueError("audit failed")
        with coq_objects.checked_build(key, self.base, [path], self.deadline) as hit:
            self.assertFalse(hit)
            (self.base / path).write_bytes(b"checked")
        with coq_objects.checked_build(key, self.base, [path], self.deadline) as hit:
            self.assertTrue(hit)

    def fake_compiler(self, imports=None):
        from contextlib import ExitStack

        stack = ExitStack()
        self.addCleanup(stack.close)
        calls = []

        def compile(command, **kw):
            unit = Path(command[-1])
            calls.append(unit.name)
            unit.with_suffix(".vo").write_bytes(b"object")
            unit.with_suffix(".glob").write_bytes((imports or {}).get(unit.name, b""))
            return subprocess.CompletedProcess(command, 0, stdout=b"ok")

        tool = self.base / "coqc"
        tool.write_bytes(b"compiler")
        compiler = {"path": str(tool), "sha256": self.arm.digest(tool)}
        stack.enter_context(
            patch.object(self.arm, "_decision_compiler", return_value=compiler)
        )
        stack.enter_context(
            patch.object(self.arm, "_check_runtime_prelude", return_value="p")
        )
        stack.enter_context(patch.object(subprocess, "run", side_effect=compile))
        stack.enter_context(coq_objects.entry_dependency_cache())
        manifest = {
            "qcip_root": str(self.base),
            "files": {"goal": "Query.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
        }
        return manifest, calls

    def test_probe_tracks_order_closure_environment_and_goal_boundary(self):
        manifest, calls = self.fake_compiler()
        staged = self.base / "Local.v"
        dependency = {"module": "Lib", "staged": str(staged)}
        manifest["coq_dependencies"].append(dependency)

        def run(header=b"Require Lib A.", probe=True):
            dependency["sha256"] = hashlib.sha256(staged.read_bytes()).hexdigest()
            return self.arm._compile_original(
                manifest,
                None,
                header,
                "\nCheck @T.\n",
                self.deadline,
                namespace_probe=probe,
            )

        staged.write_bytes(b"version1")
        run()
        run()
        self.assertEqual(calls, ["Lib.v", "Query.v"])
        run(b"Require A Lib.")
        self.assertEqual(calls[-2:], ["Query.v", "Query.v"])
        staged.write_bytes(b"version2")
        run()
        with patch.dict(os.environ, {"TESPEC_TEST_CHANGED": "1"}):
            run()
        self.assertEqual(calls[-4:], ["Lib.v", "Query.v"] * 2)
        with self.assertRaisesRegex(self.arm.Unsupported, "invalid_namespace_probe"):
            run(b"Require Lib. Definition goal := True.")
        manifest["immutable_sha256"] = {"goal": "..."}
        with self.assertRaisesRegex(self.arm.Unsupported, "invalid_namespace_probe"):
            run()
        for _ in range(2):
            self.assertEqual(run(probe=False), "ok")
        self.assertEqual(calls.count("Query.v"), 6)

    def test_shared_proof_cannot_import_the_staged_goal_context(self):
        imports = {"ProofTool.v": b"R0:1 LocalHelper <> <> lib\n"}
        manifest, calls = self.fake_compiler(imports)
        local = self.base / "LocalHelper.v"
        local.write_bytes(b"Definition helper := True.")
        manifest["coq_dependencies"].append(
            {
                "module": "LocalHelper",
                "staged": str(local),
                "sha256": self.arm.digest(local),
            }
        )
        with patch.object(self.arm, "_ground_support", return_value={"ProofTool": b""}):
            with self.assertRaisesRegex(
                self.arm.Unsupported, "undeclared_proof_library"
            ):
                self.arm._compile_original(manifest, None, b"", "", self.deadline)
            imports.clear()
            self.arm._compile_original(manifest, None, b"", "", self.deadline)
            self.assertEqual(
                calls, ["LocalHelper.v", "ProofTool.v", "ProofTool.v", "Query.v"]
            )

    def test_support_prefix_changes_invalidate_each_dependent_suffix(self):
        manifest, calls = self.fake_compiler()
        support = {"First": b"v1"}
        with patch.object(self.arm, "_ground_support", return_value=support):

            def run():
                self.arm._compile_original(manifest, None, b"", "", self.deadline)

            run()
            support["Next"] = b"Require First."
            run()
            self.assertEqual(calls, ["First.v", "Query.v", "Next.v", "Query.v"])
            support["First"] = b"v2"
            run()
            self.assertEqual(calls[-3:], ["First.v", "Next.v", "Query.v"])

    def test_pure_parser_rejection_is_scoped_to_visible_definitions(self):
        from spectest import auto_definitions as defs

        raw = b"Require Import Contextual. Definition probe (x:Z) : Z := x."
        with patch.object(defs, "parse_library", wraps=defs.parse_library) as parse:
            for _ in range(2):
                with self.assertRaises(self.arm.Unsupported):
                    defs.parsed_module(raw, ())
            visible = (("Contextual", ()),)
            defs.parsed_module(raw, visible).clear()
            self.assertIn("probe", defs.parsed_module(raw, visible))
            self.assertEqual(parse.call_count, 2)
