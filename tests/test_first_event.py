"""A diagnostic never chooses its own path through the source."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pycparser import c_parser

from spectest import auto_first_event as events
from spectest import auto_safety
from tests.test_safety_prefix import MAX, cell, interpret


def tree(params, body, args):
    (fn,) = c_parser.CParser().parse(f"int run({params}) {{ {body} }}").ext
    return events._Translate().tree(fn, args)


class FirstEvent(unittest.TestCase):
    def test_pair_needs_both_proofs_and_same_input(self):
        row = {
            "schema": events._SCHEMA,
            "status": "REFUTED",
            "scope": "captured_prefix",
            "claim": "denied_local_access",
            "operation": {"kind": "Missing"},
            "input_sha256": "abc",
            "source_sha256": "xyz",
        }
        a = {"status": "CRASH", "safety_check": row}
        self.assertEqual(events.paired(a, a, True), row)
        self.assertEqual(events.paired(a, a, False), {"status": "UNKNOWN"})
        for b in [
            {"status": "CRASH"},
            dict(a, status="PASS"),
            dict(a, safety_check=dict(row, input_sha256="def")),
            dict(a, safety_check=dict(row, operation={"kind": "Foreign"})),
        ]:
            self.assertEqual(events.paired(a, b, True), {"status": "UNKNOWN"})

    def test_expired_budget_cannot_retain_proof(self):
        row = {"status": "CRASH", "safety_check": {}, "safety_realization": {}}
        with patch.object(auto_safety, "checked_diagnostic") as prove:
            auto_safety.audit_stops({"results": [row]}, 0)
            prove.assert_not_called()
        self.assertEqual(row, {"status": "CRASH"})

    def test_unsequenced_side_effect_or_shadowing(self):
        for body in [
            "return n++ + n;",
            "int n = 1; return n;",
            "return f(n);",
            "return n / 0;",
            "while (n) { n = n - 1; }",
        ]:
            with self.subTest(body=body), self.assertRaises(events._REJECT):
                tree("int n", body, {"n": 1})

    @unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION"), "requires Rocq")
    def test_checked_semantics(self):
        examples = [
            (
                "int *x, int d",
                "int z = *x; if(z<0) return 0; z=z+d; return z+d;",
                {"x": 8, "d": 1},
                [cell(8, MAX - 1)],
                [],
            ),
            ("int *p", "*p = *p + 1;", {"p": 4}, [cell(4, None)], []),
            ("int *p", "*p = 6;", {"p": 4}, [], [cell(4, 7)]),
            ("int *p", "return *p;", {"p": 0}, [], []),
            ("int x", "return -x;", {"x": -MAX - 1}, [], []),
        ]
        items = []
        for params, body, args, own, frame in examples:
            replay = interpret(params, body, args, own, frame)
            items.append(
                {
                    "own": own,
                    "frame": frame,
                    "tree": tree(params, body, args),
                    "operation": replay["operation"],
                }
            )
        a = tree("int *p, int *q", "return *p + *q;", {"p": 4, "q": 8})
        b = tree("int *p", "return *p + *p;", {"p": 4})
        d = tree("int x", "if (x) return 0; return x + 1;", {"x": MAX})
        w = tree("int *p", "*p=0; return *p + 1;", {"p": 4})
        m = tree("unsigned x", "return x+1;", {"x": 2**32 - 1})
        proof = (
            events.program(items)
            + f"""
Import PrefixOrder.
Definition own := @nil cell.
Definition caller := @nil cell.
Example two : conflict {a}. Proof. exact (reflects_summary {a}). Qed.
Example same_event : must_stop {b} (Denied Missing true false 4).
Proof. apply certify; [vm_compute; reflexivity | discriminate]. Qed.
Example pruned : summary {d} = Some (Value (W false 0)). Proof. reflexivity. Qed.
Example unsigned : summary {m} = Some (Value (W true 0)). Proof. reflexivity. Qed.
Example written : let own := cons (Cell 4 false (Some 17)) nil in
  summary {w} = Some (Stop Refused). Proof. reflexivity. Qed.
Fail Definition false_alarm : summary {d} = Some (Stop (Overflow Plus {MAX} 1)) := eq_refl.
Fail Definition wrong_cell : summary {b} = Some (Stop (Denied Missing true false 8)) := eq_refl.
"""
        )
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "Events.v").write_text(
                "From Coq Require Import ZArith.\nOpen Scope Z_scope.\n" + proof
            )
            proc = subprocess.run(
                ["coqc", "-q", "Events.v"],
                cwd=tmp,
                capture_output=True,
                timeout=30,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr.decode())
