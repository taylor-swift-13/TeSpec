"""An arithmetic receipt needs a legal entry, the exact safety root and a signed fault."""

import os
import subprocess
import time
import unittest

from spectest import auto_safety as safety
from spectest.safety_obstruction import entry_context

ROOT = "step_safety_wit_2"
TARGET = "step_precondition_wit_1"
CASE = dict(
    preconditions=[dict(goal=TARGET, status="SAT")],
    instance=dict(entry_branch=1),
    arguments=dict(p=8192),
    bindings=dict(v=2147483647),
)
CELLS = [
    ["p_spec_14", "ptr", 8192],
    [8192, "i32", 2147483647],
    [8196, "i32", 1],
    [8200, "u32", 7],
]
OP = dict(op="+", operands=[2147483647, 1], bits=32, signed=True)
PATH = """naive_C_Rules.store_ptr (&("p_spec_14")) 8192 **
  naive_C_Rules.store_int 8192 2147483647 **
  naive_C_Rules.store_int 8196 1 ** naive_C_Rules.store_uint 8200 7"""
GOAL = (
    safety.HEADER
    + rf"""
Definition {ROOT} := ({PATH} |-- “ False ”) \/ ({PATH} |-- “ False ”).
Definition {TARGET} :=
exists (v: Z) ,
exists (p: Z) ,
~ ((“ (p = 8192) ” && “ (v = INT_MAX) ” &&
   (naive_C_Rules.store_int p v ** naive_C_Rules.store_int (p+4) 1 **
    naive_C_Rules.store_uint (p+8) 7)) |-- “ False ”).
"""
).encode()


class SignedRange(unittest.TestCase):
    def test_reject_ambiguous_types_and_bindings(self):
        context = entry_context(CASE, GOAL, ROOT)
        self.assertEqual(context["precondition"]["binders"], ["v", "p"])
        for changed in [
            dict(signed=False),
            dict(bits=64),
            dict(op="/"),
            dict(operands=[True, 1]),
            dict(operands=[1]),
            dict(operands=[1, 2, 3]),
        ]:
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                safety.proof(ROOT, CELLS, operation=OP | changed, **context)
        with self.assertRaises(ValueError):
            entry_context(dict(CASE, bindings=dict(p=8192)), GOAL, ROOT)
        context["bindings"]["p"] += 4
        with self.assertRaises(ValueError):
            safety.proof(ROOT, CELLS, operation=OP, **context)

    @unittest.skipUnless(os.getenv("TESPEC_COQ_INTEGRATION"), "requires QCP and Coq")
    def test_kernel_checks_entry_and_every_safety_disjunct(self):
        vc = dict(
            files={"goal": "RangeTest.v"},
            qcip_root=os.environ["TESPEC_TEST_RUNTIME"],
            coq_dependencies=[],
            generated_coq_dependencies=[],
            runtime_dependencies=[],
        )

        def compile_case(goal=GOAL, case=CASE, operation=OP):
            program, _ = safety.proof(
                ROOT, CELLS, operation=operation, **entry_context(case, goal, ROOT)
            )
            return safety._compile_original(
                vc, None, goal, program, time.monotonic() + 12
            )

        log = compile_case()
        self.assertEqual(safety._verified_assumptions(log, 3), [safety.PARAMETER])
        for i in (0, 1):
            self.assertIn(
                f"TESPEC_DECIDE_ROOT {i}\nClosed under the global context\n", log
            )
        for changed in [
            dict(operation=dict(OP, operands=[2147483647, 0])),
            dict(operation=dict(OP, operands=[2147483648, 0])),
            dict(case=dict(CASE, bindings=dict(v=2147483646))),
            dict(goal=GOAL.replace(b"False", b"True", 1)),
        ]:
            with (
                self.subTest(changed=changed),
                self.assertRaises(subprocess.CalledProcessError),
            ):
                compile_case(**changed)
