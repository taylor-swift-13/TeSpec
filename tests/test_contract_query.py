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

    def test_return_projection_preserves_void_and_memory_only_cases(self):
        sig = "void f(int *p) /*@ Require emp Ensure (*p == 1 || *p == 2) */;"
        value, both = self.query(sig, [{"vary": "return"}, {"vary": "outcome"}])
        self.assertEqual(value["relation"], "REJECTED")
        self.assertEqual(both["relation"], "ADMITTED")
        self.assertNotEqual(
            both["witness"]["final_bytes"], both["alternative"]["final_bytes"]
        )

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

    def test_logical_address_domain_round_trip(self):
        sig = "int f(int *p) /*@ Require *p == 5 Ensure __return == 5 && *p == 5 */;"
        initial = {"args": {"p": 0}}
        again = {**initial, "memory": [cell(5, 0)], "outcome": {"memory": [cell(5, 0)]}}
        a, b = self.query(sig, [initial, again])
        self.assertEqual(a["witness"], b["witness"])
        self.assertEqual(a["witness"]["initial_bytes"][0], [0, 0])
        for cells in (
            [cell(5, 0), cell(5, 0)],
            [cell(5, -4)],
            [cell(5, 1)],
            [cell(2**31)],
        ):
            with self.assertRaises(JobError):
                self.query(sig, [{"memory": cells}])

    def test_partial_dnf_keeps_both_the_witness_and_the_hole(self):
        sig = """/*@ Extern (mystery : Z -> Assertion) */
        int f(int x) /*@ Require emp
        Ensure (__return == 0 && emp) || (__return == 1 && mystery(x)) */;"""
        rows = self.query(sig, [{"outcome": {"return": i}} for i in range(3)])
        self.assertEqual(
            [r["relation"] for r in rows], ["ADMITTED", "UNKNOWN", "REJECTED"]
        )
        self.assertEqual(
            [r["bounds"]["relation"]["decision"] for r in rows],
            ["lower_sat", "gap", "upper_unsat"],
        )

    def test_uninterpreted_congruence_only_justifies_exclusion(self):
        sig = """/*@ Extern (mystery : Z -> Z) */
        int f(int x) /*@ Require emp Ensure __return == mystery(x) */;"""
        member, pair = self.query(sig, [{"outcome": {"return": 3}}, {"vary": "return"}])
        self.assertEqual(member["relation"], "UNKNOWN")
        self.assertEqual(pair["relation"], "REJECTED")
        self.assertEqual(pair["bounds"]["relation"]["decision"], "upper_unsat")

    def test_no_pair_across_distinct_symbolic_entry_slices(self):
        sig = """int f(int *p,int n) /*@ With (xs : list Z)
        Require 0 <= n && IntArray::full(p,n,xs)
        Ensure __return == n && IntArray::full(p,n,xs) */;"""
        (pair,) = self.query(sig, [{"vary": "outcome"}])
        self.assertEqual(pair["relation"], "REJECTED")
        self.assertEqual(pair["bounds"]["relation"]["decision"], "upper_unsat")
        self.assertTrue(pair["bounds"]["entry"]["cuts"])
        # A value-free array shape at the same addresses can change contents.
        sig = sig.replace("With (xs : list Z)", "").replace(
            "full(p,n,xs)", "full_shape(p,n)"
        )
        (pair,) = self.query(sig, [{"vary": "memory"}])
        self.assertEqual(pair["relation"], "ADMITTED")
        self.assertEqual(
            pair["witness"]["initial_bytes"], pair["alternative"]["initial_bytes"]
        )
        self.assertNotEqual(
            pair["witness"]["final_bytes"], pair["alternative"]["final_bytes"]
        )

    def test_unsearched_lengths_are_not_unsatisfiable(self):
        sig = """int f(int *p,int n) /*@ With (xs : list Z)
        Require 0 <= n && IntArray::full(p,n,xs)
        Ensure __return == n && IntArray::full(p,n,xs) */;"""
        partial, fixed = self.query(
            sig,
            [
                {"outcome": {"return": 16}},
                {"args": {"n": 16}, "outcome": {"return": 16}},
            ],
        )
        self.assertEqual(partial["relation"], "UNKNOWN")
        self.assertEqual(fixed["relation"], "ADMITTED")

    def test_exit_shapes_can_differ_at_the_same_entry(self):
        (self.root / "Trail.v").write_bytes((EXAMPLES / "Trail.v").read_bytes())
        sig = """/*@ Extern (trail : Z -> list Z -> Assertion) */
        /*@ Import Coq Require Import Trail */
        int f(int *p) /*@ Require emp Ensure exists (xs : list Z),
            __return == Zlength(xs) && trail(p, xs) */;"""
        (pair,) = self.query(sig, [{"vary": "return", "args": {"p": 4096}}])
        self.assertEqual(pair["relation"], "ADMITTED", pair.get("reason"))
        a, b = pair["witness"], pair["alternative"]
        self.assertNotEqual(a["return_value"], b["return_value"])
        for endpoint in (a, b):
            self.assertEqual(endpoint["initial_bytes"], [])
            self.assertEqual(len(endpoint["final_bytes"]), 4 * endpoint["return_value"])

    def test_opaque_resources_never_imply_exact_ownership(self):
        sig = """/*@ Extern (mystery : Z -> Assertion) */
        void f(int *p) /*@ Require emp Ensure *p == 5 && mystery(p) */;"""
        rows = self.query(
            sig,
            [
                {"outcome": {"memory": []}},
                {"outcome": {"memory": [cell(5), cell(6, 4100)]}},
                {"vary": "memory"},
            ],
        )
        self.assertEqual(
            [r["relation"] for r in rows], ["REJECTED", "UNKNOWN", "UNKNOWN"]
        )

    def test_quotient_invariant_under_alpha_renaming(self):
        for name in ("result", "another"):
            sig = f"""int f(int x) /*@ Require emp Ensure exists {name},
                __return >= x && {name} == 0 && (forall i, i + 1 > i) */;"""
            rows = self.query(
                sig, [{"args": {"x": 0}, "outcome": {"return": 1}}, {"vary": "return"}]
            )
            self.assertEqual([r["relation"] for r in rows], ["UNKNOWN", "UNKNOWN"])

    def test_external_literals_need_a_known_interpretation(self):
        for decl in (
            "int f(int x) /*@ Require exists SHRT_MAX, SHRT_MAX == 0 Ensure __return == x */;",
            "/*@ Extern (SHRT_MAX: Z) */ int f(int x) /*@ Require emp Ensure __return == SHRT_MAX */;",
            "/*@ Extern (false: Prop) */ int f(int x) /*@ Require false Ensure __return == x */;",
            "/*@ Extern (prop_false: Prop) */ int f(int x) /*@ Require prop_false Ensure __return == x */;",
        ):
            with self.subTest(decl=decl):
                (r,) = self.query(decl, [{"outcome": {"return": 0}}])
                self.assertEqual((r["status"], r["relation"]), ("UNKNOWN", "UNKNOWN"))

    def test_invert_unbounded_structural_shape_and_resource_guards(self):
        explicit = [cell(3 + i, 4096 + 4 * i) for i in range(7)]
        a, b, c = self.query(
            EXAMPLES / "trail.c",
            [
                {"memory": explicit, "outcome": {"return": 7, "memory": explicit}},
                {"vary": "outcome"},
                {
                    "outcome": {
                        "return": 7,
                        "memory": [cell(None, 4096 + 4 * i) for i in range(7)],
                    }
                },
            ],
            "size",
        )
        self.assertEqual(a["relation"], "ADMITTED")
        self.assertEqual(a["inferred_lengths"][0]["length"], 7)
        self.assertEqual(a["witness"]["values"]["xs"], list(range(3, 10)))
        self.assertEqual(b["relation"], "REJECTED")
        self.assertTrue(b["predicate_invariants"]["trail"]["functional"])
        self.assertEqual(c["relation"], "REJECTED")
        self.assertEqual(c["bounds"]["relation"]["decision"], "upper_unsat")

    def test_shared_global_objects_do_not_become_local_existentials(self):
        sig = """int src; int dest;
        void f(int delta) /*@ Require src >= 0 && dest >= 0 && emp
        Ensure src == src@pre && dest == src@pre + delta && emp */;"""
        a, b = self.query(sig, [{}, {"vary": "memory"}])
        self.assertEqual(a["relation"], "ADMITTED")
        objects = a["witness"]["globals"]
        self.assertEqual(set(objects), {"src", "dest"})
        self.assertNotEqual(objects["src"], objects["dest"])
        self.assertEqual(b["relation"], "REJECTED")

    def test_opaque_complements_and_overlapping_alternatives(self):
        prefix = "/*@ Extern (P : Z -> Prop) */ int f(int x) /*@ Require emp Ensure "
        for second, expected in (
            ("!(P(x))", "REJECTED"),
            ("P(x)", "UNKNOWN"),
            ("!(P(x + 1))", "UNKNOWN"),
        ):
            sig = prefix + f"(__return == 0 && P(x)) || (__return == 1 && {second}) */;"
            (r,) = self.query(sig, [{"vary": "return"}])
            self.assertEqual(r["relation"], expected)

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
