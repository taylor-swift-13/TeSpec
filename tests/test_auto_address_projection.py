"""Checks on logical addresses, guarded specialization and finite alternatives."""

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

import z3

from spectest.auto_finite_roots import _root, finite_roots
from spectest.auto_support import check_linear
from spectest.core import bundled_qcip_root
from spectest.heap_encoding import Unsupported

LAYOUT = {
    "architecture_bits": 32,
    "byte_order": "big",
    "memory_rules": "naive_C_Rules",
}


def decide(query):
    check_linear(query)
    solver = z3.Solver()
    solver.add(query)
    return solver.check()


class AddressProjectionTests(unittest.TestCase):
    def test_one_address_environment_across_independent_disjuncts(self):
        prefix = "arm\nleft\nemp\nright\nprop\n"
        pair = 'addr "x"\naddr "y"\n'
        equal = prefix + "eq\n" + pair
        different = prefix + "neq\n" + pair
        # Neither equality nor separation is automatic for fresh labels.
        self.assertEqual(decide(_root(equal, LAYOUT)), z3.sat)
        self.assertEqual(decide(_root(different, LAYOUT)), z3.sat)
        self.assertEqual(decide(_root(equal + different, LAYOUT)), z3.unsat)
        nonzero = prefix + 'neq\naddr "x"\nlit 0\n'
        self.assertEqual(decide(_root(nonzero, LAYOUT)), z3.unsat)

    def test_no_guess_for_numerical_address_or_bad_label(self):
        arm = 'arm\nleft\nemp\nright\nprop\neq\naddr "{}"\nlit 256\n'
        with self.assertRaisesRegex(Unsupported, "unbound_address_identity"):
            _root(arm.format("x"), LAYOUT)
        for label in ("", "bad name", "x.y", "xK", 'x" "y'):
            with self.assertRaises(Unsupported):
                _root(arm.format(label), LAYOUT)

    def test_ownership_constrains_distinct_addresses(self):
        left = 'arm\nleft\nsep\nint\naddr "x"\nlit 1\nundef int\naddr "y"\n'
        distinct = 'right\nprop\nneq\naddr "x"\naddr "y"\n'
        self.assertEqual(decide(_root(left + distinct, LAYOUT)), z3.unsat)

    def test_initialized_cell_implies_permission_but_not_conversely(self):
        arm = "arm\nleft\n{}right\n{}"
        initialized = 'char\naddr "slot"\nlit 1\n'
        permission = 'undef char\naddr "slot"\n'
        self.assertEqual(
            decide(_root(arm.format(initialized, permission), LAYOUT)), z3.unsat
        )
        self.assertEqual(
            decide(_root(arm.format(permission, initialized), LAYOUT)), z3.sat
        )

    def test_eval_spatial_disjunction_on_one_heap(self):
        arm = "arm\nleft\n{}right\n{}"
        a = 'int\naddr "x"\nlit 1\n'
        b = 'int\naddr "x"\nlit 2\n'
        either = "orp\n" + a + b
        self.assertEqual(decide(_root(arm.format(a, either), LAYOUT)), z3.unsat)
        self.assertEqual(decide(_root(arm.format(either, a), LAYOUT)), z3.sat)
        mixed = "orp\nprop\neq\nlit 0\nlit 0\n" + b
        with self.assertRaisesRegex(Unsupported, "mixed_spatial_postcondition"):
            _root(arm.format(a, mixed), LAYOUT)

    @unittest.skipUnless(os.getenv("TESPEC_COQ_INTEGRATION"), "requires Rocq")
    def test_frozen_projection_with_symbolic_indices_and_guarded_quantifiers(self):
        source = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
Definition f (x : Z) := if Z.eqb x 1 then 23 else 10.
Definition cell := &( "a" ) # Int |-> 1.
Definition alternative := cell |-- ( &( "a" ) # Int |-> 2 ) || cell.
Definition same := cell |-- &( "a" ) # Int |-> 1.
Definition changed := cell |-- &( "a" ) # Int |-> 2.
Definition perm := cell |-- &( "a" ) # Int |->_.
Definition abs_ok := forall z : Z, emp |-- “ z <= Z.abs z ”.
Definition bounds := forall z : Z, -2 <= z -> z <= 2 -> emp |-- “ f z <= 23 ”.
Definition middle := forall z : Z, -2 <= z -> z <= 2 -> emp |-- “ f z = 10 ”.
Definition forall_ok := emp |-- “ forall i: Z, -2 <= i < 2 -> i < 2 ”.
Definition forall_bad := emp |-- “ forall i: Z, -2 <= i < 2 -> i < 1 ”.
Definition vacuous := emp |-- “ forall i: Z, 2 <= i < 2 -> False ”.
"""
        names = [
            "alternative",
            "same",
            "changed",
            "perm",
            "abs_ok",
            "bounds",
            "middle",
            "forall_ok",
            "forall_bad",
            "vacuous",
        ]
        with tempfile.TemporaryDirectory() as directory:
            goal = Path(directory) / "goal.v"
            goal.write_text(source)
            file = Path(directory) / "manifest.json"
            vc = {
                "files": {"goal": str(goal)},
                "target_layout": LAYOUT,
                "manifest": str(file),
                "qcip_root": str(bundled_qcip_root()),
                "immutable_sha256": {
                    "goal": hashlib.sha256(goal.read_bytes()).hexdigest()
                },
                "coq_dependencies": [],
                "runtime_dependencies": [],
                "generated_coq_dependencies": [],
            }
            file.write_text(json.dumps(vc))
            case = {"vc": vc, "target_layout": LAYOUT}
            queries = finite_roots(case, groups=[[n] for n in names])
            for name, query in zip(names, queries, strict=True):
                with self.subTest(name=name):
                    failed = name in {"changed", "middle", "forall_bad"}
                    self.assertEqual(decide(query), z3.sat if failed else z3.unsat)
