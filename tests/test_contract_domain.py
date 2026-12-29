"""Empty, singleton and multiple observable outcomes on the same declaration."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import z3

from spectest.contract_domain import Fiber, check_total, transfer
from spectest.core import JobError, run_job
from spectest.heap_encoding import Unsupported
from tools.contract_cardinality import replay as replay_query


class DomainTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.x, self.y = z3.Ints("x y")

    def decide(self, exits, *, omit=False, gap=False):
        f = Fiber(
            self.x >= 0,
            [self.x],
            exits,
            z3.BoolVal(omit),
            lambda m: {"x": m.eval(self.x).as_long()},
        )
        result = {}
        check_total([f], z3.BoolVal(gap), result, self.root, 2000)
        return result

    def test_replay_changes_arithmetic_only_on_unknown(self):
        (self.root / "relation.smt2").write_text(
            "(declare-const x Int) (assert (= (mod x 4) 3)) (check-sat)"
        )
        stalled = Mock()
        stalled.check.return_value = z3.unknown
        with patch.object(z3, "Solver", side_effect=[stalled, z3.Solver()]):
            replay_query(self.root, "relation", z3.sat)
        with (
            patch.object(z3, "Solver", side_effect=[z3.Solver()]),
            self.assertRaisesRegex(ValueError, "as sat, expected unsat"),
        ):
            replay_query(self.root, "relation", z3.unsat)
        with (
            patch.object(z3, "Solver", return_value=stalled),
            self.assertRaisesRegex(ValueError, "undecided replay"),
        ):
            replay_query(self.root, "relation", z3.sat)

    def test_opposite_polarity_of_omissions(self):
        with self.assertRaises(Unsupported):
            self.decide([], omit=True)
        with self.assertRaises(Unsupported):
            self.decide([self.y == self.x], gap=True)
        self.assertEqual(self.decide([], gap=True)["status"], "FAIL")
        self.assertEqual(self.decide([self.y == self.x], omit=True)["status"], "PASS")

    def test_incomplete_witness_terms_cannot_prove_absence(self):
        # Neither strict endpoint is a witness. A model of the original
        # relation can nevertheless certify a whole region of inputs.
        result = self.decide([z3.And(self.y > 0, self.y < 3)])
        self.assertEqual(result["status"], "PASS")
        self.assertNotIn("witness", result)
        self.assertFalse((self.root / "extensions.smt2").exists())

    def test_free_input_absent_from_pre_is_immutable(self):
        f = Fiber(
            z3.BoolVal(True),
            [self.x],
            [self.y == self.x, self.y == 1],
            z3.BoolVal(False),
            lambda m: {},
        )
        result = {}
        check_total([f], z3.BoolVal(False), result, self.root, 2000)
        self.assertEqual(result["status"], "PASS")
        f.exits[:] = [z3.And(self.y == self.x, self.y != 13)]
        result = {}
        check_total([f], z3.BoolVal(False), result, self.root, 2000)
        self.assertEqual(result["status"], "FAIL")

    def test_subheap_certificate_preserves_multiplicity_and_all_branches(self):
        def arm(atoms):
            return {"exists": [], "text": f"PROP[]\nLOCAL[]\nSEP[{atoms}]\n"}

        contract = {
            "args": [{"symbol": "p", "layout": "T"}],
            "return_type": "int32",
            "return_layout": "T",
            "result": "r",
            "return_binder": {"symbol": "r", "type": "Z"},
            "require": [arm("R(p); S(p)")],
            "ensure": [arm("R(r)")],
        }
        self.assertEqual(transfer(contract)[0]["return_argument"], "p")
        self.assertIsNone(transfer(dict(contract, ensure=[arm("R(r); R(r)")])))
        self.assertIsNone(
            transfer(dict(contract, require=[*contract["require"], arm("S(p)")]))
        )
        self.assertIsNone(transfer(dict(contract, return_layout="U")))


@unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires QCP contract export")
class DeclarationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_checks(self, code, *bindings):
        path = self.root / "job.json"
        (self.root / "test.c").write_text(code)
        path.write_text(
            json.dumps(
                {
                    "source": "test.c",
                    "function": "f",
                    "query": "contract",
                    "qcp": {"binary": os.environ["SAC_SYMEXEC"]},
                    "binds": bindings or [{"id": "test", "check": "function"}],
                }
            )
        )
        rows = run_job(path, self.root / "out")["results"]
        for r in rows:
            self.assertEqual(r["execution"], "NOT_RUN")
        return rows

    def indexed_buffer(self, upper):
        code = f"""void f(int *a, int n)
        /*@ Require a != 0 && 1 <= n && n <= 10000 && IntArray::undef_full(a,n)
            Ensure exists ds,
              (forall (j : Z), (0 <= j && j < n) => (j <= ds[j] && ds[j] < {upper})) &&
              IntArray::full(a,n,ds) */;"""
        (row,) = self.run_checks(code, {"id": "slots", "check": "realizable"})
        self.assertEqual(row["entry"], "SAT")
        return row

    def test_affine_slots_without_ghost_binders_or_imports(self):
        row = self.indexed_buffer("n")
        self.assertEqual(row["status"], "PASS")
        image = row["realizability"]["image"]
        self.assertEqual(image["columns"]["ds"]["domain"], "interval_intersection")

    def test_last_slot_has_no_value(self):
        row = self.indexed_buffer("n - 1")
        self.assertEqual(row["status"], "FAIL")
        point = row["pointwise"]
        self.assertEqual(point["reason"], "empty_fiber")
        self.assertGreaterEqual(point["witness"]["args"]["n"], 1)
        self.assertNotEqual(point["witness"]["args"]["a"], 0)
        self.replay_empty_fiber("slots")

    def replay_empty_fiber(self, key):
        folder = self.root / "out/contracts" / key / "total"
        for name, expected in [("candidate", z3.sat), ("extensions", z3.unsat)]:
            replay = z3.Solver()
            replay.from_file(str(folder / (name + ".smt2")))
            self.assertEqual(replay.check(), expected)
        return folder

    def test_output_range_and_closed_replay(self):
        # One pair exists, yet not every admissible input has a successor.
        code = "int f(int x) /*@ Require emp Ensure __return == x + 1 */;"
        pos, full, single = self.run_checks(
            code,
            {},
            {"id": "test", "check": "function"},
            {"check": "total", "args": {"x": 0}},
        )
        self.assertEqual(
            (pos["status"], full["status"], single["status"]), ("PASS", "FAIL", "PASS")
        )
        self.assertEqual(full["checks"]["unique"]["status"], "PASS")
        bad = full["checks"]["total"]
        self.assertEqual(bad["reason"], "empty_fiber")
        self.assertEqual(bad["witness"]["args"], {"x": 2**31 - 1})
        folder = self.replay_empty_fiber("test")
        self.run_checks(code, {"id": "test", "check": "unique"})
        self.assertFalse((folder / "candidate.smt2").exists())

    def test_one_declaration_both_violations(self):
        (row,) = self.run_checks(
            "int f(int x) /*@ Require x >= 0 Ensure x != 17 && __return >= 0 */;"
        )
        parts = row["checks"]
        self.assertEqual(parts["total"]["witness"]["args"], {"x": 17})
        self.assertEqual(parts["unique"]["reason"], "multiple_outputs")
        self.assertNotEqual(parts["unique"]["witness"]["args"], {"x": 17})

    def test_unions_locals_and_invalid_inputs(self):
        code = """int f(int x) /*@ Require x == 0 || x == 1
        Ensure (x == 0 && __return == 4) || (x == 1 && __return == 5)
            || (exists y, x == 0 && y > 0 && __return == 4) */;"""
        ok, invalid = self.run_checks(
            code, {"check": "function"}, {"check": "function", "args": {"x": 3}}
        )
        self.assertEqual(ok["status"], "PASS")
        self.assertEqual(invalid["status"], "INVALID_INPUT")

    def test_failed_heap_and_fresh_values(self):
        code = """void f(int *p, int *q) /*@ With v
                  Require *p == v Ensure *p == v && *q == 1 */;"""
        bad, good = self.run_checks(
            code,
            {"check": "total", "args": {"p": 4, "q": 4}},
            {"check": "total", "args": {"p": 4, "q": 8}},
        )
        self.assertEqual(bad["status"], "FAIL")
        self.assertEqual([a for a, _ in bad["witness"]["initial_bytes"]], [4, 5, 6, 7])
        self.assertEqual(good["status"], "PASS")

    def test_local_shadowing_and_frozen_with(self):
        code = "int f(int x) /*@ With v Require x == v Ensure exists v, v == 3 && __return == v */;"
        (row,) = self.run_checks(code)
        self.assertEqual(row["status"], "PASS")
        (row,) = self.run_checks(
            "int f(int x) /*@ With v Require x == v Ensure v != 21 && __return == 0 */;"
        )
        witness = row["checks"]["total"]["witness"]
        self.assertEqual((witness["args"]["x"], witness["values"]["v"]), (21, 21))

    def test_untranslated_exit_respects_its_input_guard(self):
        prefix = "/*@ Extern (mystery : Z -> Assertion) */ int f(int x) /*@ Require emp Ensure "
        (partial,) = self.run_checks(prefix + "mystery(x) */;", {"check": "total"})
        self.assertEqual(partial["status"], "UNKNOWN")
        (refuted,) = self.run_checks(
            prefix + "x != 7 && mystery(x) */;", {"check": "total"}
        )
        self.assertEqual(refuted["witness"]["args"], {"x": 7})
        (covered,) = self.run_checks(
            prefix + "mystery(x) || (__return == 3 && emp) */;"
        )
        self.assertEqual(covered["checks"]["total"]["status"], "PASS")
        self.assertEqual(covered["checks"]["unique"]["status"], "UNKNOWN")
        self.assertEqual(covered["status"], "UNKNOWN")

    def test_conflicting_query_kinds_rejected(self):
        for extra in [
            {"expect": "reject"},
            {"vary": "outcome"},
            {"outcome": {}},
            {"check": "other"},
        ]:
            with self.assertRaises(JobError):
                self.run_checks(
                    "int f(int x) /*@ Require emp Ensure emp */;",
                    {"check": "total", **extra},
                )
