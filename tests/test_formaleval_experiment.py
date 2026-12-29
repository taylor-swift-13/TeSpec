"""Independent adapters share only the input plan and the selected function."""

import hashlib
import unittest

from spectest.contract_ground_facts import atoms, residual, script, terms, visible_terms
from tools.benchmark.formaleval_bind import bind, call_body, project
from tools.benchmark.formaleval_cn import negative as cn_control
from tools.benchmark.formaleval_controls import negative as qcp_control


def branch(fact, heap=""):
    return {"text": f"PROP[ {fact} ]\nLOCAL[]\nSEP[ {heap} ]\n", "exists": []}


def descriptor(src, spec):
    start = src.index(spec)
    return {
        "spec_start": start,
        "spec_end": start + len(spec),
        "spec_sha256": hashlib.sha256(spec.encode()).hexdigest(),
    }


class SharedPlan(unittest.TestCase):
    def test_alternate_changes_only_the_requested_return(self):
        from tools.benchmark.formaleval_jobs import bindings

        points = [
            dict(
                id=name,
                expected=value,
                bind=dict(id=name, args={"a": 3}, values={"xs": [5]}, memory=[]),
            )
            for name, value in [("a", True), ("b", 1), ("c", False), ("d", -1)]
        ]
        cohort = {(x["id"], "ensure") for x in points}
        original = bindings(points, cohort)
        changed = bindings(points, cohort, alternate=True)
        self.assertEqual([r["outcome"]["return"] for r in changed], [0, 2, 1, 0])
        for x, y in zip(original[1::2], changed, strict=True):
            self.assertEqual(x | {"outcome": y["outcome"]}, y)
            self.assertNotEqual(x["outcome"], y["outcome"])

    def test_argument_order_and_no_answer_leakage(self):
        row = {"qcp": {"signature": "int f ( char * s , int k )"}}
        e = {"args": {"k": 2, "s": "xy"}, "expected": 125}
        plan = project(row, e)
        self.assertEqual(
            call_body(plan, "f"), "char buf0[3] = {120, 121, 0};\nf(buf0, 2);"
        )
        c = {
            "args": [
                {"name": "s", "symbol": "s", "ctype": "int8 *"},
                {"name": "k", "symbol": "k", "ctype": "int32"},
            ],
            "with": [
                {"name": n, "symbol": n, "type": t}
                for n, t in [("l", "list(Z )"), ("n", "Z"), ("len", "Z")]
            ],
            "require": [
                branch(
                    "n == len; Zlength{Z}(l) == len",
                    "CharArray.full (s, (len + 1), app{Z}(l, cons{Z}(0, nil{Z})))",
                )
            ],
        }
        b = bind(plan, c, "t")
        self.assertEqual(b["values"], {"l": [120, 121], "n": 2, "len": 2})
        self.assertEqual([v["value"] for v in b["memory"]], [120, 121, 0])
        self.assertEqual(project(row, e | {"expected": 250}), plan)

    def test_nested_arrays_and_output_capacity(self):
        p = project(
            {"qcp": {"signature": "void f ( int * * a , int * out )"}},
            {"args": {"a": [[7], [8, 9]], "out": {"capacity": 3}}},
        )
        self.assertEqual(p["objects"][2]["values"], [4096, 8192])
        self.assertEqual(p["objects"][3]["values"], [None] * 3)
        self.assertIn("int * buf2[2] = {buf0, buf1};", call_body(p, "f"))
        self.assertIn("int buf3[3];", call_body(p, "f"))

    def test_invalid_input_is_not_guessed(self):
        with self.assertRaises(ValueError):
            project({"qcp": {"signature": "int f ( int i )"}}, {"args": {"x": 1}})
        with self.assertRaises(ValueError):
            project({"qcp": {"signature": "int f ( int i )"}}, {"args": {"i": True}})

    def test_only_target_postcondition_changes(self):
        for fun, spec, marker in (
            (
                qcp_control,
                "/*@ Require i > 0 Ensure __return == 2 || __return == i */",
                "0 == 1 && (",
            ),
            (cn_control, "/*@ requires i > 0i32; ensures return == i; @*/", "false;"),
        ):
            start = "int g(int i) " + spec + "; int f(int i) "
            suffix = "{return i;}"
            s = start + spec + suffix
            d = descriptor(s[len(start) :], spec)
            for key in ("spec_start", "spec_end"):
                d[key] += len(start)
            t = fun(s, d)
            self.assertTrue(t.startswith(start))
            self.assertTrue(t.endswith(suffix))
            self.assertEqual(t.count(marker), 1)
            self.assertIn(spec.split("nsure")[0], t[len(start) :])

    def test_ambiguous_marker_is_rejected(self):
        for fun, spec in (
            (qcp_control, "/*@ Ensure 1 Ensure 2 */"),
            (cn_control, "/*@ ensures true; ensures false; @*/"),
        ):
            with self.assertRaises(ValueError):
                fun(spec, descriptor(spec, spec))


class ConjunctTests(unittest.TestCase):
    def test_shadowed_hints_and_support_names(self):
        defs, hints = visible_terms(
            {
                "A": b"Definition t : list Z := [1; 2].\nDefinition left_ok (x:Z) := x = 1.",
                "B": b"Definition t := 3.\nDefinition check_points (x:Z) := True.",
            }
        )
        self.assertEqual(defs["t"], "3")
        self.assertIn("left_ok", defs)
        self.assertNotIn("check_points", defs)
        self.assertNotIn("t", hints)
        with self.assertRaises(ValueError):
            visible_terms({"A. Import B": b""})

    def test_coverage_discovery_and_closed_replay(self):
        items = [{"relation": "p", "prop": "p 7", "hints": []}]
        self.assertNotIn("finite_closure", script("A B", items))
        self.assertIn("finite_closure", script("A B", items, closure=True))
        proof = script("A B", items, {0: "COVER"})
        self.assertIn("Require Import A B.", proof)
        self.assertIn("Example observed_0 : (p 7).", proof)
        self.assertIn("Print Assumptions observed_0.", proof)
        self.assertNotIn("Abort.", proof)

    def test_intersection_and_proof_replay(self):
        c = {
            "args": [{"name": "k", "symbol": "k", "ctype": "int32"}],
            "with": [{"name": "l", "symbol": "l"}],
            "result": "r",
            "return_type": "int32",
            "require": [branch("accept(l, k); local(l)"), branch("accept(l, k)")],
            "ensure": [branch("ok(k, r); local(l)")],
        }
        p = {
            "id": "s",
            "bind": {"args": {"k": -3}, "values": {"l": [1, 7]}},
            "expected": 2,
        }
        defs, consts = terms(
            b"Definition middle : list Z := [1; 2].\nDefinition accept (l : list Z) (k : Z) : Prop := exists xs, l = xs ++ middle.\nDefinition ok (k r : Z) : Prop := k < r.\nDefinition local (l : list Z) := True."
        )
        a = list(atoms(c, p, defs, consts))
        self.assertEqual([x["prop"] for x in a], ["accept [1; 7] (-3)", "ok (-3) 2"])
        self.assertEqual(a[0]["hints"], [("[1; 7]", "2")])
        self.assertIn("Abort.", script("Library", a))
        replay = script("Library", a, {0: "NO"})
        self.assertIn("~ (accept [1; 7] (-3))", replay)
        self.assertIn("Print Assumptions observed_0.", replay)
        self.assertNotIn("Abort.", replay)
        self.assertNotIn("observed_1", replay)

    def test_fixing_answer_does_not_eliminate_other_conjuncts(self):
        c = {
            "args": [{"name": "x", "symbol": "x", "ctype": "int32"}],
            "with": [],
            "result": "y",
            "return_type": "int32",
            "require": [branch("legal(x); 0 < x", "cell(x)")],
            "ensure": [branch("image(x, y); 0 < y", "cell(y)")],
        }
        point = {"id": "a", "bind": {"args": {"x": 1}, "values": {}}, "expected": 2}
        claims = [
            {
                "id": "a",
                "theorem": "test1",
                "side": "require",
                "claim": "legal 1",
                "fact": "legal(x)",
                "status": "YES",
            },
            {
                "id": "a",
                "theorem": "test2",
                "side": "ensure",
                "claim": "image 1 2",
                "fact": "image(x, y)",
                "status": "NO",
            },
        ]
        entry, closed = residual(c, point, "require", claims)
        self.assertEqual(closed, {})
        self.assertEqual(entry["ensure"], c["ensure"])
        self.assertIn("0 < x", entry["require"][0]["text"])
        self.assertIn("cell(x)", entry["require"][0]["text"])
        test, observation = residual(c, point, "ensure", claims)
        self.assertEqual(observation, {"return": 2})
        self.assertIn("0 == 1", test["ensure"][0]["text"])
        self.assertIn("0 < y", test["ensure"][0]["text"])
        self.assertIn("cell(y)", test["ensure"][0]["text"])
        for wrong in (
            {"id": "b"},
            {"expected": 3},
            {"bind": {"args": {"x": -1}, "values": {}}},
        ):
            with self.assertRaises(ValueError):
                residual(c, point | wrong, "ensure", claims)
        with self.assertRaises(ValueError):
            residual(
                c | {"ensure": [*c["ensure"], branch("y == 2")]},
                point,
                "ensure",
                claims,
            )
        with self.assertRaises(ValueError):
            residual(c, point, "require", [claims[0], claims[0] | {"status": "NO"}])

    def test_conditional_atoms_and_bound_names_are_excluded(self):
        c = {
            "args": [{"name": "x", "symbol": "x", "ctype": "int32"}],
            "with": [],
            "result": "y",
            "return_type": "int32",
            "require": [branch("x == 0 || legal(x); forall (i : Z), legal(i)")],
            "ensure": [branch("legal(x)")],
        }
        p = {"id": "call", "bind": {"args": {"x": 1}, "values": {}}, "expected": 2}
        self.assertEqual(list(atoms(c, p, {"legal": ""}, {})), [])
