"""Exercise QCP's declaration reader and the joint Auto solver end to end."""

import json
import os
import tempfile
import unittest
from pathlib import Path

import z3

from spectest.contract_query import _checked_symbol
from spectest.core import JobError, run_job
from spectest.heap_encoding import CONSTANTS, Unsupported


class SymbolTests(unittest.TestCase):
    def test_parser_constants_and_internal_names_never_become_binders(self):
        for symbol in [
            *CONSTANTS,
            "prop_true",
            "False",
            "__fsm_owned",
            "qcp_bound_list_x_0",
        ]:
            with (
                self.subTest(symbol=symbol),
                self.assertRaisesRegex(Unsupported, "ambiguous_symbol"),
            ):
                _checked_symbol(symbol)
        self.assertEqual(_checked_symbol("SHRT_MAX_copy"), "SHRT_MAX_copy")


EXAMPLES = Path(__file__).resolve().parents[1] / "examples/contracts"


def cell(value, address=4096):
    return {"type": "int", "value": value, "address": address}


@unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires QCP contract export")
class ContractTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.output = self.root / "out"

    def query(self, source, binds, function="f", **options):
        if isinstance(source, str):
            (self.root / "query.c").write_text(source)
            source = self.root / "query.c"
        job = {
            "source": str(source),
            "function": function,
            "query": "contract",
            "binds": binds,
            "qcp": {"binary": os.environ["SAC_SYMEXEC"], **options},
        }
        path = self.root / "job.json"
        path.write_text(json.dumps(job))
        r = run_job(path, self.output)
        self.assertEqual(r["schema"], "qcp-contract-report/v1")
        for result in r["results"]:
            self.assertEqual(result["execution"], "NOT_RUN")
            if result["relation"] != "UNKNOWN":
                replay = z3.Solver()
                replay.from_file(
                    str(self.output / "contracts" / result["id"] / "relation.smt2")
                )
                self.assertEqual(
                    replay.check(),
                    z3.sat if result["relation"] == "ADMITTED" else z3.unsat,
                )
        return r["results"]

    def test_missing_memory_is_open_and_empty_is_exact(self):
        cases = [
            {"values": {"v": 19}, "outcome": {"return": 19}},
            {"memory": [], "expect": "reject"},
            {"memory": [cell(7)], "outcome": {"memory": []}, "expect": "reject"},
            {"memory": [cell(None)]},
        ]
        results = self.query(EXAMPLES / "observations.c", cases, "read")
        self.assertEqual(
            [r["status"] for r in results],
            ["PASS", "INVALID_INPUT", "PASS", "INVALID_INPUT"],
        )
        self.assertEqual(results[0]["witness"]["values"], {"v": 19})
        self.assertEqual(results[1]["relation"], "UNKNOWN")

    def test_shadows_of_integer_literals_are_never_silently_substituted(self):
        for source in (
            "int f(int SHRT_MAX) /*@ Require emp Ensure __return == SHRT_MAX */;",
            "int f(int x) /*@ With SHRT_MAX Require x == SHRT_MAX Ensure __return == SHRT_MAX */;",
            "int f(int x) /*@ Require emp Ensure exists SHRT_MAX, __return == SHRT_MAX */;",
        ):
            with self.subTest(source=source):
                (row,) = self.query(source, [{"outcome": {"return": 13}}])
                self.assertEqual(row["relation"], "UNKNOWN")
                self.assertEqual(row["reason"], "ambiguous_symbol:SHRT_MAX")

    def test_joint_query_does_not_commit_the_first_sat_model(self):
        binds = [{"outcome": {"return": k}} for k in (37, -13, 6)]
        for x in self.query(EXAMPLES / "observations.c", binds, "read"):
            self.assertEqual(
                x["witness"]["values"]["v"], x["bind"]["outcome"]["return"]
            )
        cases = [{"memory": [cell(3)], "outcome": {"return": 7, "memory": [cell(7)]}}]
        self.assertEqual(
            self.query(EXAMPLES / "observations.c", cases, "read")[0]["relation"],
            "REJECTED",
        )

    def test_local_binder_shadows_entry_and_maps_are_fresh(self):
        sig = "int f(int *p) /*@ With v Require *p == v Ensure exists v, __return == v && *p == v */;"
        (r,) = self.query(
            sig,
            [{"memory": [cell(1)], "outcome": {"return": -4, "memory": [cell(-4)]}}],
        )
        self.assertEqual(r["status"], "PASS")
        self.assertEqual(r["witness"]["values"], {"v": 1})
        self.assertEqual(r["witness"]["final_bytes"][-1], [4099, 252])

    def test_disjunction_and_ignored_body(self):
        sig = "int f(int x) /*@ Require x >= 0 Ensure (__return == x && emp) || (__return == 1 && emp) */"
        bindings = [{"args": {"x": 7}, "outcome": {"return": i}} for i in (7, 1, -2)]
        for suffix in (";", "{return 42;}"):
            results = self.query(sig + suffix, bindings)
            self.assertEqual(
                [r["relation"] for r in results], ["ADMITTED", "ADMITTED", "REJECTED"]
            )

    def test_exact_separation_and_empty_relation(self):
        sig = "void f(int *p,int *q) /*@ Require *p == 1 && *q == 2 Ensure 0 == 1 && emp */;"
        a, b = self.query(
            sig,
            [
                {"args": {"p": 4096, "q": 4096}},
                {"args": {"p": 4096, "q": 4100}, "expect": "reject"},
            ],
        )
        self.assertEqual(a["status"], "INVALID_INPUT")
        self.assertEqual(
            (b["entry"], b["relation"], b["status"]), ("SAT", "REJECTED", "PASS")
        )

    def test_recursive_store_and_finite_quantifier(self):
        example = json.loads((EXAMPLES / "trail.json").read_text())
        rows = self.query(EXAMPLES / "trail.c", example["binds"], "size")
        self.assertEqual([r["status"] for r in rows], ["PASS", "PASS"])
        self.assertIn("trail", rows[0]["expanded"])
        sig = """int f(int *a,int n) /*@ With (l : list Z)
        Require (forall i, 0 <= i && i < n => l[i] >= 0) && IntArray::full(a,n,l)
        Ensure __return == Zlength(l) && IntArray::full(a,n,l) */;"""
        binds = [
            {
                "args": {"n": 2},
                "memory": [cell(1), cell(x, 4100)],
                "outcome": {"return": 2},
            }
            for x in (3, -1)
        ]
        a, b = self.query(sig, binds)
        self.assertEqual(a["witness"]["values"]["l"], [1, 3])
        self.assertEqual(b["entry"], "UNSAT")

    def test_variation_compares_only_observable_bytes_at_the_same_entry(self):
        cases = [{"vary": v} for v in ("return", "memory", "outcome")]
        for name in ("read", "lost", "weak"):
            a, b, c = self.query(EXAMPLES / "observations.c", cases, name)
            self.assertEqual(a["relation"], "REJECTED")
            for row in (b, c):
                if name == "weak":
                    self.assertEqual(row["relation"], "ADMITTED")
                    x, y = row["witness"], row["alternative"]
                    for k in ("initial_bytes", "args", "values", "return_value"):
                        self.assertEqual(x[k], y[k])
                    self.assertNotEqual(x["final_bytes"], y["final_bytes"])
                else:
                    self.assertEqual(row["relation"], "REJECTED")

    def test_variation_can_choose_different_branches(self):
        sig = "int f(int *p) /*@ Require emp Ensure (__return == 1 && emp) || (__return == 2 && *p == 0) */;"
        for row in self.query(sig, [{"vary": "memory"}, {"vary": "return"}]):
            self.assertEqual(row["relation"], "ADMITTED")
            x, y = row["witness"], row["alternative"]
            self.assertEqual({x["return_value"], y["return_value"]}, {1, 2})
            self.assertNotEqual(x["final_bytes"], y["final_bytes"])
        with self.assertRaises(JobError):
            self.query(sig, [{"vary": "return", "outcome": {}}])

    def test_variation_preserves_shared_inputs_and_renames_witnesses(self):
        sig = "int f(int x) /*@ Require x == 0 || x == 1 Ensure __return == x */;"
        (row,) = self.query(sig, [{"vary": "outcome", "expect": "reject"}])
        self.assertEqual(row["status"], "PASS")
        sig = "int f(int x) /*@ Require emp Ensure exists y, __return == y && y > x */;"
        (row,) = self.query(sig, [{"vary": "return"}])
        self.assertEqual(row["relation"], "ADMITTED")
        self.assertNotEqual(
            row["witness"]["return_value"], row["alternative"]["return_value"]
        )

    def test_missing_predicate_has_no_decision(self):
        sig = "/*@ Extern (unseen : Z -> Assertion) */ void f(int p) /*@ Require emp Ensure unseen(p) */;"
        (row,) = self.query(sig, [{"expect": "reject"}])
        self.assertEqual((row["entry"], row["status"]), ("SAT", "UNKNOWN"))
        self.assertIn("unseen", row["reason"])

    def test_invalid_execution_option_and_stale_artifacts(self):
        self.query(EXAMPLES / "observations.c", [{}], "read")
        with self.assertRaises(JobError):
            self.query(EXAMPLES / "observations.c", [{}], "read", execution="inline")
        self.assertFalse((self.output / "report.json").exists())
