"""Independent source checks and interfaces, with fresh declaration-only clients."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from spectest.contract_expectations import (
    Fact,
    classify,
    compare_interfaces,
    encode,
    independence,
    observation_law,
    proposals,
    signature,
    single,
)
from spectest.contract_task_text import inspect
from tools import contract_expectations as survey
from tools.contract_regression import check


def param(name, pointer=False):
    return {
        "name": name,
        "symbol": name,
        "type": "Z",
        "ctype": "int32 *" if pointer else "int32",
        "layout": {"kind": "pointer" if pointer else "basic"},
    }


def claim(text):
    return {"exists": [], "text": text}


def scalar(name, variable="x", rhs="5"):
    return {
        "function": name,
        "return_type": "int32",
        "args": [param(variable)],
        "with": [],
        "globals": [],
        "result": "r",
        "require": [claim(f"{variable} >= 0")],
        "ensure": [claim(f"r == {rhs}")],
    }


def integer(base, value):
    return [[base + i, v] for i, v in enumerate(value.to_bytes(4, "big", signed=True))]


def event(ident, base=64, after=9, result=7):
    c = scalar("stage_" + ident)
    c["args"] = [param("x", True)]
    w = {
        "args": {"x": base},
        "values": {},
        "return_value": result,
        "initial_bytes": integer(base, -3),
        "final_bytes": integer(base, after),
    }
    return Fact(ident, 0, c, w)


class InputProposals(unittest.TestCase):
    def test_vary_sequence_leaves_drop_stale_memory_and_hold_shape(self):
        c = scalar("operation")
        c.update(
            args=[param("base", True), param("size"), param("t")],
            require=[claim("Zlength{Z}(xs) == size")],
        )
        seed = {
            "args": {"base": 64, "size": 2, "t": 3},
            "values": {
                "xs": [{"tag": "C", "args": [3, 5]}, {"tag": "C", "args": [4, 9]}]
            },
            "memory": [{"address": 64}],
        }
        frozen = encode(seed)
        items = list(proposals(seed, signature(c), 20))
        self.assertEqual(frozen, encode(seed))
        self.assertEqual(len(items), len(set(map(encode, items))))
        self.assertEqual(items[:2], list(proposals(seed, signature(c), 2)))
        self.assertTrue(any(row["args"]["t"] != 3 for row in items))
        self.assertTrue(any("memory" not in row for row in items))
        for row in items:
            self.assertEqual(row["args"]["base"], 64)
            self.assertEqual(row["args"]["size"], 2)
            self.assertEqual([x["tag"] for x in row["values"]["xs"]], ["C", "C"])
            if row["values"] != seed["values"]:
                self.assertNotIn("memory", row)
        self.assertNotIn("ensure", signature(c))
        self.assertEqual(signature(c), signature(c | {"ensure": [], "result": "other"}))

    def test_only_provably_infeasible_variants_are_pruned(self):
        c = scalar("sample")
        c["require"] = [
            claim("PROP[ x == 0 ] LOCAL[] SEP[]"),
            claim("PROP[ x == 2 ] LOCAL[] SEP[]"),
        ]
        seed = {"args": {"x": 3}}

        def values():
            return [p["args"]["x"] for p in proposals(seed, signature(c), 8)]

        self.assertEqual(values(), [3, 0, 2])
        c["require"].append(claim("PROP[ opaque(x) ] LOCAL[] SEP[]"))
        self.assertEqual(values(), [3, 0, 1, 2])

    def test_finite_observation_projection(self):
        self.assertEqual(observation_law({"return": -1}), "result == -1")
        self.assertEqual(
            observation_law({"bytes": [[16, -2], [17, -1]]}),
            "after(16) == -2 and after(17) == -1",
        )
        for malformed in (
            {},
            {"return": True},
            {"bytes": []},
            {"bytes": [[0, 0], [0, 0]]},
            {"bytes": [[2**32, 0]]},
            {"bytes": [[1, 256]]},
        ):
            with self.subTest(malformed=malformed), self.assertRaises(ValueError):
                observation_law(malformed)

    def test_transitive_overlap_and_cycles(self):
        graph = {
            "run": ["cycle"],
            "cycle": ["run", "base"],
            "base": [],
            "elsewhere": [],
        }
        self.assertEqual(independence({"base"}, ["run"], graph), "shared_definition")
        self.assertEqual(independence({"elsewhere"}, ["run"], graph), "disjoint")
        self.assertEqual(
            independence({"elsewhere"}, ["run"], graph | {"base": ["missing"]}),
            "missing_dependency",
        )

    def test_classify_checks_entry_and_both_polarities(self):
        self.assertTrue(single({"unbound_function": "PASS", "unbound_uniform": "PASS"}))
        self.assertFalse(
            single({"unbound_function": "PASS", "unbound_uniform": "UNKNOWN"})
        )
        for entry, upper, lower, unique, decision in [
            ("FAIL", "FAIL", "FAIL", True, "input_excluded"),
            ("UNKNOWN", "FAIL", "FAIL", True, "unresolved"),
            ("PASS", "PASS", "PASS", True, "agrees"),
            ("PASS", "FAIL", "FAIL", True, "unique_conflict"),
            ("PASS", "FAIL", "PASS", False, "forbidden"),
            ("PASS", "PASS", "FAIL", False, "missing"),
            ("PASS", "PASS", "UNKNOWN", True, "unresolved"),
        ]:
            answers = {
                k: {"status": v}
                for k, v in [("entry", entry), ("all", upper), ("some", lower)]
            }
            self.assertEqual(classify(answers, unique), decision)
        self.assertEqual(
            classify({"entry": {"status": "PASS"}}, True), "input_admitted"
        )


class AlignedCalls(unittest.TestCase):
    def test_direct_ignores_hidden_variables_and_orders_storage(self):
        a, b = event("a"), event("b")
        b.witness["values"] = {"ghost": 42}
        b.witness["initial_bytes"].reverse()
        b.witness["final_bytes"].reverse()
        self.assertEqual(a.direct(), b.direct())
        (row,) = compare_interfaces([a, b])
        self.assertEqual(row["route"], "visible")
        self.assertEqual(row["differences"], [])
        for f in (a, b):
            f.contract["globals"] = [{"name": "g", "size": 4}]
            f.witness["globals"] = {"g": 128}
        self.assertEqual(a.direct(), b.direct())
        b.witness["globals"]["g"] = 256
        self.assertNotEqual(a.direct(), b.direct())

    def test_disjoint_input_and_final_storage(self):
        a, b = event("a"), event("b")
        b.witness["initial_bytes"][0][1] = 0
        self.assertEqual(list(compare_interfaces([a, b])), [])
        self.assertNotEqual(encode(-0.0), encode(0.0))
        self.assertNotEqual(encode(1), encode(True))

    def test_observable_agreement_of_renamed_copies(self):
        a = Fact(
            "a",
            1,
            scalar("same"),
            {
                "args": {"x": 3},
                "values": {},
                "return_value": 5,
                "initial_bytes": [],
                "final_bytes": [],
            },
        )
        b = Fact("b", 1, scalar("same", "z"), a.witness | {"args": {"z": 3}})
        (edge,) = compare_interfaces([a, b])
        self.assertTrue(edge["same_text"])
        self.assertEqual(edge["differences"], [])
        self.assertFalse(list(compare_interfaces([a, a])))
        other = Fact("q", 0, scalar("same", rhs="6"), a.witness | {"return_value": 6})
        (edge,) = compare_interfaces([a, other])
        self.assertFalse(edge["same_text"])
        self.assertEqual(edge["differences"], ["return"])

    def test_word_projection_requires_fully_initialized_aligned_blocks(self):
        f = event("a")
        key, out = f.numeric()
        self.assertEqual(json.loads(key), [[-3], 1])
        self.assertEqual(out, [7])
        self.assertIsNone(event("b", base=65).numeric())
        f.witness["initial_bytes"][0][1] = None
        self.assertIsNone(f.numeric())
        f = event("t")
        f.witness["final_bytes"].pop()
        self.assertIsNone(f.numeric())

    def test_versions_can_share_a_call_but_constants_are_unrelated(self):
        a, b = event("a"), event("b")
        a.contract["function"] = "operation21"
        b.contract["function"] = "operation_other"
        (edge,) = compare_interfaces([a, b])
        self.assertEqual(edge["prefix"], ["operation"])
        for f in (a, b):
            f.contract["args"] = []
            f.witness.update(args={}, initial_bytes=[], final_bytes=[])
        self.assertFalse(list(compare_interfaces([a, b])))

    def test_direct_pair_takes_priority_over_coarser_projection(self):
        # A third call shares the numeric input and differs in its address.
        # Group insertion order cannot cause us to lose the changed cell.
        a, b, c = event("a", base=128), event("b"), event("c", after=27)
        for order in ([a, b, c], [b, c, a]):
            (edge,) = [
                r
                for r in compare_interfaces(order)
                if r["left"][0] == "b" and r["right"][0] == "c"
            ]
            self.assertEqual(edge["route"], "visible")
            self.assertEqual(edge["differences"], ["storage"])


@unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires QCP declaration export")
class DeclarationExpectations(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.out = self.base / "reports"

    def prepare(self, code):
        source = self.base / "client.c"
        source.write_text(code)
        job = {
            "source": str(source),
            "function": "f",
            "query": "contract",
            "qcp": {"binary": os.environ["SAC_SYMEXEC"]},
            "binds": [
                {"id": "unbound", "check": "function"},
                {"id": "uniform", "check": "realizable"},
                {"id": "origin", "law": {"entry": True}},
            ],
        }
        fn, common, origin = check(job, self.base / "unit")
        self.assertEqual((fn["status"], common["status"]), ("PASS", "PASS"))
        self.assertEqual(origin["status"], "PASS")
        return source, origin["witness"]

    def test_wrong_unique_answer_recovered_from_task(self):
        source, _ = self.prepare("""/*
Input: x=4
Output: 7
*/
int f(int x) /*@ Require 0 <= x && x < 10 && emp Ensure __return == x + 2 && emp */;""")
        (record,) = survey.evaluate(
            (self.base, self.out, "unit", inspect(source), [], True)
        )
        self.assertEqual(record["basis"], "documented")
        self.assertTrue(record["attributed"])
        self.assertEqual(record["decision"], "unique_conflict")
        self.assertEqual(record["answers"]["all"]["witness"]["return_value"], 6)
        self.assertEqual(record["answers"]["some"]["status"], "FAIL")
        data = survey.get(self.out / "laws/unit/report.json")
        self.assertTrue(all(r["execution"] == "NOT_RUN" for r in data["results"]))

    def test_conflicting_examples_do_not_authorize_a_wrong_answer_report(self):
        source, _ = self.prepare("""/*
Input: x=2
Output: 2
Input: x=2
Output: 3
*/
int f(int x) /*@ Require 0 <= x && x < 10 && emp Ensure __return == x && emp */;""")
        records = survey.evaluate(
            (self.base, self.out, "unit", inspect(source), [], True)
        )
        self.assertEqual(
            [x["decision"] for x in records], ["agrees", "unique_conflict"]
        )
        self.assertFalse(any(r["attributed"] for r in records))

    def test_model_at_unpinned_seed_cannot_constrain_other_callers(self):
        _, entry = self.prepare(
            """int f(int x) /*@ Require 0 <= x && x <= 1 && emp Ensure __return == x && emp */;"""
        )

        def model(_job, signature, point):
            self.assertNotIn("ensure", signature)
            yield {
                "observed": {"return": point["args"]["x"]},
                "name": "direct",
                "basis": "conditional",
                "dependency_graph": {"direct": []},
            }

        trials = [{"bind": {}, "index": 0, "input": entry}]
        with patch.object(survey, "models", model):
            (claim,) = survey.evaluate((self.base, self.out, "unit", [], trials, True))
        self.assertEqual(claim["decision"], "agrees")
        self.assertEqual(claim["bind"]["args"], entry["args"])

    def test_named_provider_checks_both_events_against_same_entry(self):
        source = self.base / "toy.c"
        source.write_text(
            """int f(int x)
            /*@ wide Require x == 0 && emp
                      Ensure 0 <= __return && __return <= 1 && emp */;
            int f(int x)
            /*@ client <= wide Require x == 0 && emp
                                Ensure __return == 0 && emp */;
            """
        )
        contracts, data, trials = {}, {}, {}
        for spec in ("wide", "client"):
            job = {
                "source": str(source),
                "function": "f",
                "query": "contract",
                "spec": spec,
                "qcp": {"binary": os.environ["SAC_SYMEXEC"]},
                "binds": [
                    {"id": "unbound", "law": {"entry": True}},
                    {"id": "first", "outcome": {"return": 0}},
                    {"id": "last", "outcome": {"return": 1}},
                ],
            }
            pre, *events = check(job, self.base / spec)
            contracts[spec] = survey.get(
                self.base / spec / "contracts/unbound/frontend.json"
            )["contract"]
            data[spec] = {"source": source.name, "function": "f", "spec": spec}
            trials[spec] = [{"index": 0, "input": pre["witness"]}] + [
                {"index": i, "event": e["witness"]}
                for i, e in enumerate(events, 1)
                if e["status"] == "PASS"
            ]
        rows = list(survey.directed(self.base, self.out, data, contracts, trials))
        self.assertTrue(
            all(r["provider"] == "wide" and r["target"] == "client" for r in rows)
        )
        self.assertEqual(
            {r["provider_event"]["return_value"]: r["state"] for r in rows},
            {0: "ADMITTED", 1: "REJECTED"},
        )
