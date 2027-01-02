"""Only one unambiguous C obstruction can be attached to a safety receipt."""

import os
import subprocess
import time
import unittest

from pycparser import c_parser

from spectest import auto_safety
from spectest.safety_access import realization_program
from spectest.safety_prefix import _Prefix, align_layout

MAX = 2**31 - 1


def cell(p, v, ty="int"):
    return {"address": p, "value": v, "type": ty}


def interpret(params, body, args, own=(), frame=()):
    (fn,) = c_parser.CParser().parse("int inspect(" + params + ") {" + body + "}").ext
    run = _Prefix(own, frame)
    op = run.run(fn, args)
    return {
        "operation": op,
        "private": list(own),
        "frame": list(frame),
        "slots": run.slots(op.get("address")),
        "steps": run.steps,
    }


class FirstOperation(unittest.TestCase):
    def test_load_branch_and_derived_operands(self):
        r = interpret(
            "int *src, int delta",
            "if (*src < 0) return 1; return *src + 2*delta;",
            {"src": 4, "delta": 1},
            [cell(4, MAX - 1)],
        )
        self.assertEqual(
            r["operation"],
            {"op": "+", "operands": [MAX - 1, 2], "bits": 32, "signed": True},
        )
        self.assertEqual(r["steps"][1], ["branch", False])
        self.assertEqual(r["slots"]["src"], cell(8, 4, "ptr"))
        w = {
            "cells": [
                ["delta_spec_20", "i32", 1],
                ["src_spec_5", "ptr", 4],
                [4, "i32", MAX - 1],
            ],
            "layout": {"delta_spec_20": 8, "src_spec_5": 12},
        }
        align_layout(r, w)
        self.assertEqual(r["slots"]["src"], cell(12, 4, "ptr"))
        w["cells"][0][2] = 3
        with self.assertRaises(ValueError):
            align_layout(r, w)

    def test_scope_and_direction(self):
        r = interpret(
            "int *dst",
            "{ int offset = 2; } int next = *dst; *dst = next + 1;",
            {"dst": 12},
            frame=[cell(4, 7), cell(12, 5)],
        )
        self.assertEqual(
            r["slots"], {"dst": cell(8, 12, "ptr"), "next": cell(16, None)}
        )
        self.assertEqual(r["operation"]["kind"], "Foreign")
        self.assertEqual(r["operation"]["op"], "read")
        self.assertEqual(
            interpret("int *p", "*p=3;", {"p": 4}, frame=[cell(4, None)])["operation"][
                "op"
            ],
            "write",
        )
        self.assertEqual(
            interpret("int *p", "*p=*p+1;", {"p": 4}, [cell(4, None)])["operation"][
                "kind"
            ],
            "Uninitialized",
        )
        self.assertEqual(
            interpret("int *p", "return *p;", {"p": 0})["operation"]["kind"], "Missing"
        )

    def test_no_synthetic_fault_after_a_return_or_down_an_untaken_path(self):
        for body in (
            "if (n) return -n; return 0;",
            "return 0; return -n;",
            "return n;",
            "return (unsigned int)n;",
            "return 0 && -n;",
            "return -n + call();",
            "while (n) { return -n; }",
            "{ int n = 1; return -n; }",
            "return -n + -n;",
            "return -n + n++;",
        ):
            with self.subTest(body=body), self.assertRaises(ValueError):
                interpret(
                    "int n", body, {"n": 0 if body.startswith("if") else -MAX - 1}
                )
        for ty, v in (("int", True), ("int", MAX + 1), ("unsigned int", 1)):
            with self.subTest(ty=ty, value=v), self.assertRaises(ValueError):
                interpret(ty + " n", "return -n;", {"n": v})

    def test_alias_type_and_unordered_failures(self):
        for body, cells in (
            ("return *p+*q;", []),
            ("return *p;", [cell(4, 5, "unsigned int")]),
            ("*p=3; return *q;", [cell(4, None)]),
            ("return *p;", [cell(4, 0)]),
        ):
            with self.subTest(body=body), self.assertRaises(ValueError):
                interpret("int *p, int *q", body, {"p": 4, "q": 8}, cells)

    @unittest.skipUnless(os.getenv("TESPEC_COQ_INTEGRATION"), "requires QCP and Coq")
    def test_kernel_rejects_forged_joins_and_causes(self):
        samples = [
            interpret("int *p", "return *p;", {"p": 12}, frame=[cell(12, 9)]),
            interpret("int *p", "return *p;", {"p": 12}, [cell(12, None)]),
            interpret("int *p", "return *p;", {"p": 0}),
        ]
        program = realization_program(samples)
        vc = {
            "files": {"goal": "Subject.v"},
            "qcip_root": os.environ["TESPEC_TEST_RUNTIME"],
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
        }

        def compile_proof(text):
            return auto_safety._compile_original(
                vc, None, auto_safety.HEADER.encode(), text, time.monotonic() + 20
            )

        self.assertEqual(
            auto_safety._verified_assumptions(compile_proof(program), 3), []
        )
        for old, new in (
            ("store_int 12 (9)", "store_int 16 (9)"),
            ("store_int 12 (9)", "store_int 4 (9)"),
            ("undef_store_int 12", "store_int 12 (0)"),
            ("store_ptr 4 (0)", "store_ptr 0 (0)"),
        ):
            self.assertIn(old, program)
            with (
                self.subTest(change=new),
                self.assertRaises(subprocess.CalledProcessError),
            ):
                compile_proof(program.replace(old, new))
