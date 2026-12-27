"""Differential and boundary checks for finite guarded integer paths."""

import itertools
import unittest
from pathlib import Path as Folder
from tempfile import TemporaryDirectory
from unittest.mock import patch

import z3

from spectest import contract_query as query
from spectest.contract_bounds import Bounds, Slice
from spectest.contract_footprint import Footprint
from spectest.contract_ir import Entry, Path, Plan, compare, obstacle, union
from spectest.contract_terms import Terms
from spectest.core import BindCase
from spectest.heap_encoding import Unsupported
from tests.test_contract_library import layout
from tests.test_contract_symbolic import assertion, contract


def entry(index=0):
    return Entry(z3.BoolVal(True), Footprint([], [], []), Slice({}, {}), index, index)


class AdmissionTests(unittest.TestCase):
    def test_presburger_syntax(self):
        x, y = z3.Ints("x y")
        self.assertIsNone(
            obstacle([z3.If(x < y, 2 * x - y, (-x) / 7) % 3 == 1, z3.Distinct(x, y, 0)])
        )
        self.assertEqual(obstacle([x * y]), "nonlinear_product")
        self.assertEqual(obstacle([x % y]), "nonliteral_or_nonpositive_divisor")
        for term in [
            x / 0,
            x / -2,
            z3.Exists([x], x > 0),
            z3.Real("r"),
            z3.BitVec("b", 32),
            z3.Select(z3.Array("m", z3.IntSort(), z3.IntSort()), x),
        ]:
            with self.subTest(term=term):
                self.assertTrue(obstacle([term]))
        f = z3.Function("f", z3.IntSort(), z3.IntSort())
        self.assertIsNone(obstacle([f(x) == y], projection=True))
        self.assertEqual(obstacle([f(x) == y]), "uninterpreted_application")

    def test_uncovered_or_non_affine_exit_cannot_be_hidden(self):
        x, y = z3.Ints("a b")
        a = entry()
        b = Bounds(10)
        for paths in ([], [Path(z3.BoolVal(True), a, a.heap, 0, x)]):
            self.assertTrue(Plan.build([a], paths, b).admission["eligible"])
            p = Path(z3.BoolVal(False), a, Footprint([x], [x * y], []), 1, x)
            self.assertFalse(Plan.build([a], [*paths, p], b).admission["eligible"])
        b.omit(z3.BoolVal(False), "untranslated")
        self.assertEqual(Plan.build([a], [], b).admission["reason"], "untranslated")

    def check_preflight(self, post, expected):
        data = contract([assertion("x == 0")], [assertion(post)])
        data.update(args=[], type_parameters=[])
        data["with"] = [{"name": n, "type": "Z", "symbol": n} for n in ("x", "y")]
        profile = {
            "architecture_bits": 32,
            "byte_order": "big",
            "memory_rules": "naive_C_Rules",
        }
        row = {"expect": "admit", "relation": "UNKNOWN"}
        rules = Terms(layout(), [], None, None, row)

        def stop(*args, **kwargs):
            self.assertEqual(row["core"]["eligible"], expected)
            self.assertNotIn("entry", row)
            raise Unsupported("forced_timeout")

        with (
            TemporaryDirectory() as folder,
            patch.object(query, "_solve", side_effect=stop),
            self.assertRaisesRegex(Unsupported, "forced_timeout"),
        ):
            query.decide(
                data,
                profile,
                BindCase("test", {}, {}, {}, None),
                {},
                row,
                Folder(folder),
                1,
                rules,
            )
        self.assertEqual(row["core"]["eligible"], expected)

    def test_admission_precedes_solver_and_survives_timeout(self):
        self.check_preflight("r == x + 2 * y", True)
        self.check_preflight("r == x * y", False)


class ProjectionTests(unittest.TestCase):
    def test_equal_guards_can_describe_distinct_outputs(self):
        def path(i, value, frame):
            addresses = [z3.IntVal(n) for n, _ in frame]
            values = [z3.IntVal(v) for _, v in frame]
            return Path(
                z3.BoolVal(True),
                entry(i),
                Footprint(addresses, values, []),
                0,
                z3.IntVal(value),
            )

        # A direct product serves as a finite oracle, including aliasing of
        # observations with different list order and an uninitialized byte.
        choices = [
            (0, ()),
            (0, ((4, -1),)),
            (0, ((4, 0),)),
            (1, ((4, 0),)),
            (0, ((5, 0),)),
            (1, ((4, 0), (5, 1))),
            (1, ((5, 1), (4, 0))),
        ]
        for (x, a), (y, b) in itertools.combinations_with_replacement(choices, 2):
            for vary in ("memory", "return", "outcome"):
                expected = (x != y and vary != "memory") or (
                    dict(a) != dict(b) and vary != "return"
                )
                paths = [path(0, x, a), path(0, y, b)]
                left, right, _ = compare(paths, vary, [])
                solver = z3.SolverFor("QF_LIA")
                solver.add(union(left), union(right))
                self.assertEqual(solver.check(), z3.sat if expected else z3.unsat)
        left, right, _ = compare(
            [path(0, 0, ()), path(1, 1, ((5, -1),))], "outcome", []
        )
        solver = z3.Solver()
        solver.add(union(left), union(right))
        self.assertEqual(solver.check(), z3.unsat)

    def test_every_fast_projection_implies_the_full_comparison(self):
        x, y = z3.Ints("address local")
        h = Footprint([x], [y], [y])
        paths = [Path(y >= 0, entry(), h, 0, y), Path(y == 1, entry(), h, 1, y + 1)]
        for vary in ("memory", "outcome"):
            left, right, projections = compare(paths, vary, [])
            full = z3.And(union(left), union(right))
            self.assertIsNone(obstacle([full]))
            for q in projections:
                s = z3.Solver()
                s.add(q, z3.Not(full))
                self.assertEqual(s.check(), z3.unsat)
