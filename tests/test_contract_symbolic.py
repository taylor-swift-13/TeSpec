"""Necessary joint constraints and reuse of exact contract formulas."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import z3

from spectest.contract_query import decide
from spectest.contract_quotient import Quotient
from spectest.contract_terms import Terms
from tests.test_contract_library import layout


def assertion(pure="", spatial="", local=None):
    prefix = f"EX {local}\n" if local else ""
    return {
        "text": f"{prefix}PROP[{pure}]\nLOCAL[]\nSEP[{spatial}]\n",
        "exists": [{"symbol": local, "type": "Z"}] if local else [],
    }


def contract(pre, post):
    return {
        "require": pre,
        "ensure": post,
        "return_type": "int32",
        "return_layout": {"kind": "basic", "name": "int"},
        "return_binder": {"symbol": "r", "type": "Z"},
        "result": "r",
    }


def block(n):
    return dict.fromkeys(range(64, 64 + n), 0)


class ProjectionTests(unittest.TestCase):
    def check(self, formula, expected):
        solver = z3.Solver()
        solver.set(timeout=2000)
        solver.add(formula)
        self.assertEqual(solver.check(), expected)

    def test_require_bound_and_observations_use_one_shared_length(self):
        q = Quotient({"p", "n", "k"}, {"xs": None})
        data = contract(
            [assertion("n == 2 * k + 1", "IntArray.full(p, n, xs)")],
            [assertion("r == k", "ShortArray.seg(p, 2, n + 2, xs)")],
        )
        for k, ret, before, after, expected in [
            (2, 2, 20, 10, z3.sat),
            (2, 1, 20, 10, z3.unsat),
            (3, 3, 20, 14, z3.unsat),
            (2, 2, 20, 8, z3.unsat),
        ]:
            with self.subTest(k=k, ret=ret, before=before, after=after):
                self.check(
                    q.necessary(
                        data,
                        None,
                        {"return": ret},
                        block(after),
                        before=block(before),
                        assumptions=[q.shared["k"] == k],
                    ),
                    expected,
                )

    def test_list_length_transfers_when_scalar_bounds_are_independent(self):
        q = Quotient({"p", "n", "lo", "hi"}, {"xs": None, "ys": None})
        data = contract(
            [assertion(spatial="IntArray.full(p, n, xs)")],
            [assertion("r == hi - lo", "ShortArray.seg(p, lo, hi, xs)")],
        )
        # Only identity of the abstract sequence connects the two extents.
        for ret, expected in [(3, z3.sat), (2, z3.unsat)]:
            self.check(
                q.necessary(data, None, {"return": ret}, None, before=block(12)),
                expected,
            )
        data["ensure"] = [assertion("r == hi - lo", "ShortArray.seg(p, lo, hi, ys)")]
        self.check(
            q.necessary(data, None, {"return": 2}, None, before=block(12)), z3.sat
        )

    def test_disjunction_and_existentials_do_not_cross_branch_boundaries(self):
        q = Quotient({"n"}, {})
        data = contract(
            [assertion("n == 2"), assertion("n == 5")],
            [assertion("w == n + 1; r == w", local="w")],
        )
        for value, expected in [(3, z3.sat), (6, z3.sat), (5, z3.unsat)]:
            self.check(q.necessary(data, None, {"return": value}, None), expected)
        # Two outcomes must concern one input, even if a different input
        # would return something else.
        self.check(q.necessary(data, "return", {}, None), z3.unsat)
        data["ensure"] = [assertion("w >= n; r == w", local="w")]
        self.check(q.necessary(data, "return", {}, None), z3.sat)

    def test_segments_use_nonnegative_lengths_and_skip_exactly_one_slot(self):
        q = Quotient({"p"}, {"xs": ["1", "2", "3"]})
        for atom, size, expected in [
            ("IntArray.seg(p, -2, 1, xs)", 12, z3.sat),
            ("IntArray.seg(p, 1, 3, xs)", 8, z3.unsat),
            ("IntArray.full(p, 2, xs)", 8, z3.unsat),
            ("IntArray.undef_seg(p, 3, 2)", None, z3.unsat),
            ("IntArray.undef_seg(p, 2, 2)", 0, z3.sat),
            ("IntArray.missing_i(p, 3, 2, 5, xs)", 8, z3.sat),
            ("IntArray.missing_i(p, 3, 2, 5, xs)", 12, z3.unsat),
        ]:
            with self.subTest(atom=atom, size=size):
                data = contract([assertion()], [assertion(spatial=atom)])
                self.check(
                    q.necessary(data, None, {}, None if size is None else block(size)),
                    expected,
                )

    def test_unknown_resources_and_initialization_are_one_sided(self):
        q = Quotient({"p"}, {})
        known = "store(p, 4, signed int); has_permission(p+4, signed int)"
        vague = assertion(spatial=known + "; opaque(p+8)")
        self.check(q.entry(vague, block(7)), z3.unsat)
        self.check(q.entry(vague, block(12)), z3.sat)
        self.check(q.entry(assertion(spatial=known), block(12)), z3.unsat)
        partial = block(8) | dict.fromkeys(range(68, 72), -1)
        self.check(q.entry(vague, partial), z3.sat)
        self.check(q.entry(vague, partial | {67: -1}), z3.unsat)
        self.check(
            q.entry(assertion(spatial="IntArray.full_shape(p, 2)"), partial), z3.unsat
        )
        self.check(
            q.entry(assertion(spatial="IntArray.undef_full(p, 2)"), partial), z3.sat
        )

    def test_computed_field_and_byte_offset_identify_the_same_resource(self):
        rules = Terms(layout(), [], None, None, {})
        q = Quotient({"p", "v"}, {}, rules)
        data = contract(
            [assertion()],
            [
                assertion(spatial="store(&(p->link), v, PTR)"),
                assertion(spatial="store(p + 4, v, PTR)"),
            ],
        )
        self.check(q.necessary(data, "memory", {}, None), z3.unsat)
        data["ensure"][1] = assertion(spatial="store(p + 8, v, PTR)")
        self.check(q.necessary(data, "memory", {}, None), z3.sat)
        data["ensure"][1] = assertion(spatial="has_permission(p+4, PTR)")
        self.check(q.necessary(data, "memory", {}, None), z3.sat)

    def test_unknown_operators_preserve_congruence_without_injectivity(self):
        q = Quotient({"a", "b", "x", "y"}, {})
        for facts, expected in [
            ("x == y; a * x != a * y", z3.unsat),
            ("x == y; opaque(x); !opaque(y)", z3.unsat),
            ("x != y; opaque(x) == opaque(y)", z3.sat),
            ("opaque{Z}(x) != opaque{U}(x)", z3.sat),
            # Only congruence is assumed for a product of two symbols.
            # A model of this projection cannot certify a concrete outcome.
            ("a == 2; b == 3; a * b != 6", z3.sat),
            ("x == 1; (x == 0) -> (y == 1); y == 0", z3.sat),
            ("x == 0; (x == 0) -> (y == 1); y == 0", z3.unsat),
        ]:
            with self.subTest(facts=facts):
                self.check(q.entry(assertion(facts)), expected)


class ObservationCacheTests(unittest.TestCase):
    def test_cached_exits_match_fresh_queries_for_each_observation(self):
        data = contract(
            [assertion(spatial="store(p, 17, signed int)")],
            [
                assertion(
                    "r == v",
                    "store(p, v, signed int); store(p+4, v + 1, signed int)",
                    local="v",
                )
            ],
        )
        data["args"] = [
            {"name": "p", "symbol": "p", "type": "Z", "layout": {"kind": "pointer"}}
        ]
        data["with"] = []
        data["type_parameters"] = []
        profile = {
            "memory_rules": "naive_C_Rules",
            "architecture_bits": 32,
            "byte_order": "big",
        }
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        memo = {}

        def query(i, outcome, *, shared=True, before=None, vary=None):
            folder = Path(root.name) / str(i)
            folder.mkdir()
            case = SimpleNamespace(
                spec="default",
                arguments={"p": 64},
                values={},
                types={},
                externals=[],
                memory=before,
            )
            row = {"expect": "admit", "relation": "UNKNOWN"}
            if vary:
                row["vary"] = vary
            rules = Terms(layout(), [], None, None, row)
            rules.entries = memo if shared else {}
            decide(data, profile, case, outcome, row, folder, 2000, rules)
            return row

        def cells(v, base=64):
            return [
                {"address": base + 4 * i, "type": "int", "value": v + i}
                for i in range(2)
            ]

        first = query("open", {})
        self.assertFalse(first["bounds"]["entry"].get("reused", False))
        for i, (outcome, expected) in enumerate(
            [
                ({"return": 7, "memory": cells(7)}, "ADMITTED"),
                ({"return": 8, "memory": cells(7)}, "REJECTED"),
                ({"return": 7, "memory": cells(7, 68)}, "REJECTED"),
                ({"memory": []}, "REJECTED"),
                ({"return": -3, "memory": cells(-3)}, "ADMITTED"),
            ]
        ):
            with self.subTest(outcome=outcome):
                cached = query(i, outcome)
                fresh = query(f"fresh-{i}", outcome, shared=False)
                self.assertTrue(cached["bounds"]["entry"]["reused"])
                self.assertEqual(cached["relation"], expected)
                self.assertEqual(cached["relation"], fresh["relation"])
                self.assertEqual(cached.get("witness"), fresh.get("witness"))
        varied = query("pair", {}, vary="return")
        self.assertNotEqual(
            varied["witness"]["return_value"], varied["alternative"]["return_value"]
        )
        # The same arguments with an exact empty entry have a different domain.
        self.assertEqual(query("empty", {}, before=[])["entry"], "UNSAT")
        self.assertFalse(first["bounds"]["entry"].get("reused", False))


class RefinementTests(unittest.TestCase):
    def query(self, predicate):
        from spectest.core import BindCase, bundled_qcip_root
        from spectest.heap_encoding import Unsupported
        from tests.test_contract_ground import HEADER

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "LocalRules.v").write_text(
                HEADER + "Definition choice (x : Z) : Prop := " + predicate + "."
            )
            config = SimpleNamespace(qcip_root=bundled_qcip_root(), include_dirs=[root])
            data = contract(
                [assertion("Zlength{Z}(xs) == n; 0 <= n", "IntArray.full(p, n, xs)")],
                [assertion("choice(r)", "IntArray.full(p, n, xs)")],
            )
            data.update(
                args=[
                    {
                        "name": "p",
                        "symbol": "p",
                        "type": "Z",
                        "layout": {"kind": "pointer"},
                    },
                    {
                        "name": "n",
                        "symbol": "n",
                        "type": "Z",
                        "layout": {"kind": "basic", "name": "int"},
                    },
                ],
                type_parameters=[],
            )
            data["with"] = [{"name": "xs", "symbol": "xs", "type": "list(Z)"}]
            profile = {
                "architecture_bits": 32,
                "byte_order": "big",
                "memory_rules": "naive_C_Rules",
            }
            row = {"expect": "admit", "relation": "UNKNOWN", "vary": "return"}
            case = BindCase("pair", {}, {}, {}, None)
            rules = Terms(layout(), ["LocalRules"], root / "f.c", config, row)
            try:
                decide(data, profile, case, {}, row, root, 2000, rules)
            except Unsupported as exc:
                row["limit"] = str(exc)
            return row

    def test_distinct_exits_checked_against_one_input(self):
        row = self.query("x = 0 \\/ x = 1")
        self.assertEqual(row["relation"], "ADMITTED", row)
        self.assertGreater(row["finite_models"]["checked"], 0)
        a, b = row["witness"], row["alternative"]
        self.assertEqual({a["return_value"], b["return_value"]}, {0, 1})
        self.assertEqual(a["initial_bytes"], b["initial_bytes"])
        self.assertEqual(a["values"], b["values"])

    def test_missing_exit_outside_search_cannot_prove_uniqueness(self):
        row = self.query("x = 0 \\/ x = 100")
        self.assertEqual(row["relation"], "UNKNOWN", row)
        self.assertGreater(row["finite_models"]["checked"], 0)
        self.assertEqual(row["bounds"]["relation"]["decision"], "gap")
