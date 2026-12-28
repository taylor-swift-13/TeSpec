"""One observation fixes an entire class of logical entries."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import z3

from spectest.contract_bounds import Slice
from spectest.contract_footprint import Footprint
from spectest.contract_ir import Entry
from spectest.contract_ir import Path as Exit
from spectest.contract_realizability import _graph, _same_bytes, intersection
from spectest.heap_encoding import Unsupported, byte_at
from tests import test_contract_domain as domains


class GraphTests(unittest.TestCase):
    def test_bounds_must_have_the_right_polarity(self):
        heap = Footprint([], [], [])
        yes = z3.BoolVal(True)
        entry = Entry(yes, heap, Slice({}, {}), 0, 0)
        plan = SimpleNamespace(
            entries=[entry],
            paths=[],
            exit_gaps={0: [yes]},
            domain=SimpleNamespace(gaps=[]),
        )
        compiled = (plan, {}, {}, set(), True, None)
        with tempfile.TemporaryDirectory() as root:

            def check():
                return intersection({"args": []}, compiled, Path(root), 1000, False)

            # The only exit might have been omitted.
            with self.assertRaisesRegex(Unsupported, "incomplete_exits"):
                check()
            # One common exit suffices even if other exits are missing.
            plan.paths.append(Exit(yes, entry, heap, 0, z3.IntVal(7)))
            self.assertEqual(check()["decision"], "intersection")
            # The very same proof cannot cover an omitted entry.
            plan.domain.gaps.append(yes)
            with self.assertRaisesRegex(Unsupported, "incomplete_domain"):
                check()

    def test_permutation_and_uninitialized_storage(self):
        def graph(keys, values):
            return Footprint(
                list(map(z3.IntVal, keys)), list(map(z3.IntVal, values)), []
            )

        g = graph([1, 2], [0, -1])
        for keys, values, ok in [
            ([2, 1], [-1, 0], True),
            ([2, 2], [-1, 0], False),
            ([1, 2], [0, 0], False),
            ([1], [0], False),
        ]:
            self.assertEqual(
                z3.is_true(z3.simplify(_graph(g, graph(keys, values)))), ok
            )

    def test_congruence_preserves_signed_values_and_incomplete_words(self):
        x, y = z3.Ints("x y")
        word = [z3.simplify(byte_at(x, 4, i)) for i in range(4)]
        for cells, a, b, ok in [
            (word, -1, 2**32 - 1, True),
            (word, 0, 256, False),
            (word[-2:], 0, 65536, True),
            (word[:-1], 0, 1, True),
        ]:
            same = _same_bytes(cells, lambda t: z3.substitute(t, (x, y)))
            self.assertEqual(
                z3.is_true(
                    z3.simplify(
                        z3.substitute(same, (x, z3.IntVal(a)), (y, z3.IntVal(b)))
                    )
                ),
                ok,
            )


@unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires QCP contract export")
class CommonExitTests(unittest.TestCase):
    setUp = domains.DeclarationTests.setUp
    run_checks = domains.DeclarationTests.run_checks

    def uniform(self, pre, post, sig="int f(int a)", **pins):
        (r,) = self.run_checks(
            f"{sig} /*@ With g Require {pre} Ensure {post} */;",
            dict(id="u", check="realizable", **pins),
        )
        return r

    def test_triple_conflict_has_no_disjoint_pair(self):
        r = self.uniform(
            "0 <= g && g <= 2 && emp",
            "0 <= __return && __return <= 2 && __return != g && emp",
        )
        self.assertEqual(r["pointwise"]["status"], "PASS")
        self.assertEqual(r["status"], "FAIL")
        family = r["realizability"]["family"]
        self.assertEqual({m["values"]["g"] for m in family}, {0, 1, 2})
        self.assertTrue(
            all(
                m["args"] == family[0]["args"] and not m["initial_bytes"]
                for m in family
            )
        )
        for file, result in [("candidate", z3.sat), ("extensions", z3.unsat)]:
            s = z3.Solver()
            s.from_file(str(self.root / f"out/contracts/u/{file}.smt2"))
            self.assertEqual(s.check(), result)

    def test_distinguish_logical_choice_from_physical_selector(self):
        code = """int f(int a) /*@ With g Require 0 <= g && g <= 1 && emp
                    Ensure __return == g && emp */;"""
        one, all_, pinned = self.run_checks(
            code,
            {"check": "function"},
            {"check": "realizable"},
            {"check": "realizable", "values": {"g": 1}},
        )
        self.assertEqual(
            [x["status"] for x in (one, all_, pinned)], ["PASS", "FAIL", "PASS"]
        )

    def test_common_value_despite_private_witnesses(self):
        for post in [
            "(__return == 3 || __return == g) && emp",
            "exists z, z == g && __return == (g-z) && emp",
        ]:
            r = self.uniform("0 <= g && g <= 2 && emp", post)
            self.assertEqual(r["realizability"]["decision"], "intersection")

    def test_shared_final_memory_and_visible_read(self):
        r = self.uniform(
            "0 <= g && g <= 1 && undef_data_at(p,int)",
            "data_at(p,int,g)",
            "void f(int *p)",
        )
        self.assertEqual(r["pointwise"]["status"], "PASS")
        self.assertEqual(r["status"], "FAIL")
        a, b = r["realizability"]["family"]
        self.assertEqual(a["initial_bytes"], b["initial_bytes"])
        self.assertNotEqual(a["values"], b["values"])
        r = self.uniform(
            "data_at(p,int,g)", "__return == g && data_at(p,int,g)", "int f(int *p)"
        )
        self.assertEqual(r["realizability"]["decision"], "visible_key")

    def test_disjoint_arms_and_nonvacuity(self):
        r = self.uniform("g == 0 || g == 1", "__return == g")
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(
            self.uniform("0 == 1", "__return == g")["status"], "INVALID_INPUT"
        )
        r = self.uniform("g == a", "__return == a + 1")
        self.assertEqual(r["reason"], "pointwise_failure")
        self.assertEqual(r["pointwise"]["witness"]["args"]["a"], 2**31 - 1)

    def test_budget_does_not_turn_a_partial_family_into_a_conflict(self):
        r = self.uniform(
            "0 <= g && g <= 12 && emp",
            "0 <= __return && __return <= 12 && __return != g && emp",
        )
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertEqual(r["reason"], "common_family_budget")
        self.assertNotIn("realizability", r)
