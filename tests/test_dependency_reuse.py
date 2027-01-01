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

from spectest import coq_objects, paired_entry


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

    def test_overlapping_closures_share_storage_but_require_independent_audits(self):
        from collections import OrderedDict

        a, b = Path("A.vo"), Path("B.vo")
        groups = OrderedDict()
        with patch.object(coq_objects, "_MAX_BYTES", 9), patch.object(
            coq_objects, "_checked_objects", groups
        ):
            (self.base / a).write_bytes(b"first")
            (self.base / b).write_bytes(b"next")
            for key, paths in [("prefix", [a]), ("full", [a, b])]:
                with coq_objects.checked_build(key, self.base, paths, self.deadline) as hit:
                    self.assertFalse(hit)
            self.assertIs(groups["prefix"][a], groups["full"][a])
            self.assertFalse(coq_objects.restore("different", self.base))
            (self.base / b).write_bytes(b"edit")
            coq_objects.remember("edit", self.base, [b])
            self.assertFalse(coq_objects.restore("prefix", self.base))
            self.assertFalse(coq_objects.restore("full", self.base))
            self.assertTrue(coq_objects.restore("edit", self.base))

    def fake_compiler(self, imports=None, stdout=b"ok"):
        from contextlib import ExitStack

        stack = ExitStack()
        self.addCleanup(stack.close)
        calls = []

        def compile(command, **kw):
            unit = Path(command[-1])
            calls.append(unit.name)
            unit.with_suffix(".vo").write_bytes(b"object")
            unit.with_suffix(".glob").write_bytes((imports or {}).get(unit.name, b""))
            return subprocess.CompletedProcess(command, 0, stdout=stdout)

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

    def test_a_common_admission_can_have_one_compiler_invocation(self):
        from spectest import auto_decide

        manifest, calls = self.fake_compiler()
        manifest["target_layout"] = {"bits": 32}
        pair = paired_entry.Admissions()
        stack = patch.object(auto_decide, "_verified_assumptions", return_value=[])
        audit = stack.start()
        self.addCleanup(stack.stop)

        def run(arm, raw=b"Statement.", proof="Proof.", owner=pair):
            evidence = {}
            with owner.arm(arm):
                self.assertIsNone(paired_entry.current())
                with paired_entry.admission():
                    self.arm._compile_original(
                        manifest, None, raw, proof, self.deadline,
                        compiler_evidence=evidence,
                    )
                self.assertIsNone(paired_entry.current())
            return evidence["paired_entry"]

        a, b = run("modular"), run("inline")
        self.assertEqual(calls, ["Query.v"])
        self.assertEqual(b, dict(a, shared=True))
        self.assertEqual(b["owner"], "modular")
        self.assertFalse(run("modular")["shared"])
        self.assertFalse(run("inline", proof="Other heap.")["shared"])
        self.assertFalse(run("inline", raw=b"Other root.")["shared"])
        self.assertFalse(run("inline", b"Statement.P", "roof.")["shared"])
        self.assertFalse(run("inline", owner=paired_entry.Admissions())["shared"])
        with patch.dict(os.environ, {"TESPEC_TEST_CHANGED": "1"}):
            self.assertFalse(run("inline")["shared"])
        manifest["target_layout"]["bits"] = 64
        self.assertFalse(run("inline")["shared"])
        self.assertEqual(audit.call_count, len(calls))

    def test_only_identical_typed_requests_share_their_checked_transcript(self):
        manifest, calls = self.fake_compiler(stdout=b"ROOT_0\nEND_0\n")
        manifest["target_layout"] = {"bits": 32}
        pair = paired_entry.Admissions()
        positive = paired_entry.Original(("root",), ())
        quote = paired_entry.Projection((("root",),))

        def run(arm, request, raw=b"Goal.", proof="Proof."):
            evidence = {}
            with pair.arm(arm):
                self.arm._compile_original(
                    manifest, None, raw, proof, self.deadline,
                    compiler_evidence=evidence, request=request,
                )
            return evidence

        with patch("spectest.auto_decide._verified_assumptions", return_value=[]) as audit:
            owner = run("inline", positive)["paired_original"]
            self.assertEqual(run("modular", positive)["paired_original"], dict(owner, shared=True))
            self.assertEqual(len(calls), 1)
            audit.assert_called_once_with("ROOT_0\nEND_0\n", 1, sizes={})
            self.assertFalse(run("modular", quote)["paired_projection"]["shared"])
            self.assertTrue(run("inline", quote)["paired_projection"]["shared"])
            self.assertEqual(len(calls), 2)
            self.assertEqual(audit.call_count, 1)
            with paired_entry.admission():
                self.assertFalse(run("modular", None)["paired_entry"]["shared"])
            for changed in (
                paired_entry.Original(("different",), ()),
                paired_entry.Original(("root",), (("size", ("M.size", "t", 4)),)),
            ):
                self.assertFalse(run("modular", changed)["paired_original"]["shared"])
            self.assertFalse(run("modular", positive, b"Goal.P", "roof.")["paired_original"]["shared"])
            self.assertNotIn("paired_original", run("modular", None))
            self.assertEqual(len(calls), 7)

    def test_projector_refusal_requires_the_exact_generated_command(self):
        quote = paired_entry.Projection((("first", "second"),))
        path = self.base / "Query.v"
        cmd = quote.command(1, "second").encode()
        start = cmd.index(b"tsp_root")
        tags = b"ROOT_0\nEND_0\nROOT_1\n"

        def parse(code=1, output=tags, offset=start, line=2, boundary=1,
                  source=b"\n" + cmd, detail="No applicable tactic."):
            msg = (f'File "{path}", line {line}, characters {offset}-{offset + 8}:\n'
                   f'Error: {detail}\n\n')
            error = subprocess.CalledProcessError(code, [], output, msg.encode())
            return quote.refusal(error, path, source, boundary)

        for detail in ("No applicable tactic.", 'Unable to unify "T" with "Z".'):
            self.assertEqual(parse(detail=detail), paired_entry.Refusal(1, detail))
        for mismatch in (
            dict(code=-9), dict(output=b"ROOT_1\n"), dict(output=tags + b"END_1\n"),
            dict(offset=start + 1), dict(line=1), dict(boundary=2),
            dict(source=b"\n" + cmd.replace(b"Abort.", b"Qed.")),
            dict(detail="Timeout!"), dict(detail="No applicable tactic.\nWarning."),
        ):
            self.assertIsNone(parse(**mismatch))

    def test_read_only_refusal_is_not_a_failed_proof_cache(self):
        manifest, _ = self.fake_compiler()
        manifest["target_layout"] = {"bits": 32}
        pair = paired_entry.Admissions()
        quote = paired_entry.Projection((("root",),))
        suffix = quote.command(0, "root")
        start = suffix.index("tsp_root")

        def refuse(args, **kwargs):
            msg = (f'File "{args[-1]}", line 2, characters {start}-{start + 8}:\n'
                   'Error: No applicable tactic.\n\n')
            raise subprocess.CalledProcessError(1, args, b"ROOT_0\n", msg.encode())

        def run(arm, request, expected):
            with pair.arm(arm), self.assertRaises(expected):
                self.arm._compile_original(
                    manifest, None, b"Goal.\n", suffix, self.deadline,
                    compiler_evidence={}, request=request,
                )

        with patch.object(subprocess, "run", side_effect=refuse) as compiler:
            for arm in ("inline", "modular"):
                run(arm, quote, paired_entry.Unquotable)
            self.assertEqual(compiler.call_count, 1)
            with patch.dict(os.environ, {"TESPEC_TEST_CHANGED": "yes"}):
                run("modular", quote, paired_entry.Unquotable)
            for arm in ("inline", "modular"):
                run(arm, paired_entry.Original(("root",), ()), subprocess.CalledProcessError)
            self.assertEqual(compiler.call_count, 4)

    def test_incomplete_projection_is_never_published(self):
        manifest, calls = self.fake_compiler(stdout=b"ROOT_0\n")
        manifest["target_layout"] = {"bits": 32}
        pair = paired_entry.Admissions()
        for arm in ("inline", "modular"):
            with pair.arm(arm), self.assertRaisesRegex(self.arm.Unsupported, "ambiguous_root"):
                self.arm._compile_original(
                    manifest, None, b"Goal.", "Quote.", self.deadline,
                    compiler_evidence={}, request=paired_entry.Projection((("root",),)),
                )
        self.assertEqual(len(calls), 2)

    def test_pair_recovers_after_failed_audit_and_preserves_deadlines(self):
        pair = paired_entry.Admissions()
        key = object()
        entered = Event()
        release = Event()

        def fails():
            entered.set()
            release.wait(4)
            raise ValueError("unsupported assumption")

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(pair.prove, "inline", key, self.deadline, fails)
            self.assertTrue(entered.wait(2))
            with self.assertRaisesRegex(self.arm.Unsupported, "original_proof_timeout"):
                pair.prove("modular", key, time.monotonic() + 0.05, lambda: b"early")
            second = pool.submit(pair.prove, "modular", key, self.deadline, lambda: b"new")
            release.set()
            with self.assertRaisesRegex(ValueError, "unsupported assumption"):
                first.result()
            self.assertEqual(second.result(), (b"new", "modular"))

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

    def test_cold_closures_share_only_the_same_compiled_prefix(self):
        manifest, calls = self.fake_compiler()

        def run(a=b"v1", b=b"v1", c=b"v1"):
            deps = []
            for name, data in zip(("A", "B", "C"), (a, b, c)):
                path = self.base / (name + ".v")
                path.write_bytes(data)
                deps.append({"module": name, "sha256": self.arm.digest(path), "staged": str(path)})
            # Staged order disagrees with topological order.
            manifest["coq_dependencies"] = list(reversed(deps))
            calls.clear()
            self.arm._compile_original(manifest, None, b"", "", self.deadline)
            return list(calls)

        def chain(a=b"v1", b=b"v1", c=b"v1"):
            return run(a, b"Require A. " + b, b"Require B. " + c)

        all_units = ["A.v", "B.v", "C.v", "Query.v"]
        self.assertEqual(chain(), all_units)
        self.assertEqual(chain(), ["Query.v"])
        self.assertEqual(chain(c=b"v2"), ["C.v", "Query.v"])
        self.assertEqual(chain(b=b"v2"), ["B.v", "C.v", "Query.v"])
        # The mock compiler emits identical objects even for different inputs.
        self.assertEqual(chain(a=b"v2"), all_units)
        with patch.dict(os.environ, {"TESPEC_TEST_CHANGED": "1"}):
            self.assertEqual(chain(), all_units)

    def test_a_shared_prefix_cannot_import_a_module_in_the_unbuilt_suffix(self):
        imports = {"A.v": b"R0:1 B <> <> lib\n"}
        manifest, calls = self.fake_compiler(imports)
        for name in ("A", "B"):
            path = self.base / (name + ".v")
            path.write_bytes(b"v1")
            manifest["coq_dependencies"].append(
                {"module": name, "sha256": self.arm.digest(path), "staged": str(path)}
            )
        with self.assertRaisesRegex(self.arm.Unsupported, "undeclared_proof_library"):
            self.arm._compile_original(manifest, None, b"", "", self.deadline)
        imports.clear()
        self.arm._compile_original(manifest, None, b"", "", self.deadline)
        self.assertEqual(calls, ["A.v", "A.v", "B.v", "Query.v"])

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
