"""Refutation requires the original entry and the actual pointer slot on one heap."""

from copy import deepcopy
import os
from pathlib import Path
import subprocess
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from spectest.coq_objects import entry_dependency_cache
from spectest import auto_safety, paired_entry, safety_entry as entry


def word(address, value, type_="int"):
    return dict(address=address, value=value, type=type_)


def item(why="Foreign", uid="one"):
    raw = why == "Uninitialized"
    p = 0 if why == "Missing" else 100
    replay = dict(
        operation=dict(op="read", address=p, kind=why, type="int"),
        slots=dict(src=word(4, p, "ptr"), tmp=word(8, None)),
        private=[word(p, None)] if raw else [],
        frame=[word(p, 10)] if why == "Foreign" else [],
        steps=[],
    )
    return dict(
        id=uid,
        replay=replay,
        arguments={"src": p},
        bindings={},
        realization_sha256="4" * 64,
        source_sha256="5" * 64,
    )


def raw(p=100, pre="emp"):
    return (
        auto_safety.HEADER
        + f"""
Definition foo_precondition_wit_1 :=
exists (src: Z) ,
~ ((  “ (src = {p}) ”
  &&  {pre}) |-- “ False ”).

Module Type VC_Correct.

Axiom proof_of_foo_precondition_wit_1 : foo_precondition_wit_1.

End VC_Correct.
"""
    )


class AccessEntry(unittest.TestCase):
    def test_probe_is_require_only(self):
        seen = []

        def fake(cmd, **opts):
            seen.append(cmd)
            self.assertFalse((Path(opts["cwd"]) / "input_goal.v").exists())
            (Path(opts["cwd"]) / "input_goal.v").write_text(raw())
            return SimpleNamespace(
                stderr=b"[precondition] foo_precondition_wit_1: SAT (auto)\n"
            )

        cfg = SimpleNamespace(binary="checker", include_dirs=[], timeout_seconds=30)
        with patch.object(entry.subprocess, "run", fake):
            self.assertEqual(
                entry._probe(cfg, "foo", "program", "candidate", time.monotonic() + 1),
                raw(),
            )
            with self.assertRaises(ValueError):
                entry._probe(cfg, "foo", "program", "candidate", 0)
        (command,) = seen
        self.assertIn("--check-preconditions", command)
        self.assertNotIn("--spec-test", command)
        self.assertEqual(command[-4:], ["--function", "foo", "--spec", "candidate"])

    def test_declaration_rejects_changed_namespace_or_extra_command(self):
        for changed in (
            raw().replace("foo_", "bar_"),
            raw() + "Axiom bad: False.\n",
            raw().replace("emp", "emp. Abort. Definition bad := emp"),
            raw().replace("emp", "(* x *) emp"),
            raw().replace("emp", "ltac:(exact emp)"),
            raw().replace("exists (src: Z) ,", "exists (src: Z) ,\nexists (src: Z) ,"),
        ):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                entry.program("foo", changed, [item()])

    def test_pointer_and_ownership_are_not_guesses(self):
        one = item()
        for changed in (
            {"slots": dict(src=word(4, 104, "ptr"))},
            {"slots": dict(src=word(100, 100, "ptr"))},
            {"slots": dict(src=word(4, 100, "ptr"), alias=word(8, 100, "ptr"))},
            {"slots": dict(src=word(4, 100))},
            {"private": [word(100, 9)]},
            {"steps": [["assign", "src", 100]]},
            {"frame": []},
        ):
            with self.subTest(change=changed), self.assertRaises(ValueError):
                entry.program("foo", raw(), [dict(one, replay=one["replay"] | changed)])
        init = item("Uninitialized")
        init["replay"]["private"][0]["value"] = 8
        store = item("Uninitialized")
        store["replay"]["operation"]["op"] = "write"
        for bad in (
            init,
            store,
            dict(one, arguments={"src": 101}),
            dict(one, bindings={"src": 100}),
        ):
            with self.assertRaises(ValueError):
                entry.program("foo", raw(), [bad])
        with self.assertRaises(ValueError):
            entry.program("foo", raw(), [one, one])

    def test_receipt_reconstruction_binds_order_root_program_and_context(self):
        items = [item(), item(uid="two")]
        code = entry.program("foo", raw(), items)
        audit = dict(
            compiler_sha256="1" * 64,
            prelude_sha256="2" * 64,
            assumptions=[],
            goal_sha256=auto_safety.digest(raw()),
            program_sha256=auto_safety.digest(code),
        )
        recs = entry._receipts("foo", raw(), items, "3" * 64, audit)

        def verify(rows=items, certs=recs):
            entry.verify_batch("foo", rows, certs, "3" * 64, "1" * 64, "2" * 64)

        verify()
        for changes in (
            {"position": 1},
            {"program_sha256": "b" * 64},
            {"assumptions": ["postulate"]},
            {"goal": raw(104)},
            {"source_sha256": "0" * 64},
            {"root": "missing"},
            {"prelude_sha256": "6" * 64},
            {"binary_sha256": "7" * 64},
        ):
            with self.assertRaises(ValueError):
                verify(certs=[recs[0] | changes, recs[1]])
        with self.assertRaises(ValueError):
            verify(rows=items[::-1])
        other = deepcopy(items)
        other[1]["replay"]["frame"][0]["value"] = 1
        with self.assertRaises(ValueError):
            verify(rows=other)

    def test_refusal_never_changes_functional_status(self):
        case = dict(
            status="CRASH",
            safety_realization={},
            safety_evidence={"kind": "denied_access"},
        )
        report = dict(results=[case])
        expected = deepcopy(report)
        entry.audit_access(report, time.monotonic() + 1)
        self.assertEqual(report, expected)
        entry.audit_access(report, 0)
        self.assertEqual(report, expected)

    @unittest.skipUnless(os.getenv("TESPEC_COQ_INTEGRATION"), "QCP runtime required")
    def test_closed_claim_and_negative_controls(self):
        def check(goal, cases):
            return entry._check(
                os.environ["TESPEC_TEST_RUNTIME"],
                goal,
                entry.program("foo", goal, cases),
                len(cases),
                time.monotonic() + 15,
            )

        alt = item(uid="write")
        alt["replay"]["operation"]["op"] = "write"
        alt["replay"]["frame"][0]["value"] = None
        with entry_dependency_cache(), paired_entry.Admissions().arm("inline"):
            self.assertEqual(check(raw(), [item(), alt])["assumptions"], [])
        self.assertEqual(check(raw(0), [item("Missing")])["assumptions"], [])
        undef = "((src) # Int |->_)"
        self.assertEqual(
            check(raw(pre=undef), [item("Uninitialized")])["assumptions"], []
        )
        for goal, record in (
            (raw(104), item()),
            (raw(pre=undef), item()),
            (raw(pre="((src) # Int |-> 10)"), item("Uninitialized")),
        ):
            with (
                self.subTest(goal=goal),
                self.assertRaises(subprocess.CalledProcessError),
            ):
                check(goal, [record])
