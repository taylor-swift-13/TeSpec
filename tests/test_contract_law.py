"""External input and observation laws on QCP declarations without bodies."""

import math
import os
import unittest
from typing import ClassVar

import z3

from spectest.contract_law import Law
from spectest.errors import JobError
from tests import test_contract_domain as domains


class LawSyntaxTests(unittest.TestCase):
    contract: ClassVar[dict] = {
        "args": [{"name": "x", "ctype": "int"}, {"name": "y", "ctype": "double"}],
        "return_type": "int",
    }

    def test_law_selects_one_polarity(self):
        for raw in (
            [],
            {},
            {"entry": 1},
            {"any": "True"},
            {"when": "True"},
            {"entry": True, "all": "True"},
            {"all": "True", "some": "True"},
            {"some": "result == other.result"},
            {"entry": True, "when": "arg.x == other.arg.x"},
        ):
            with self.subTest(raw=raw), self.assertRaises(JobError):
                Law(raw)

    def test_rejects_ill_typed_or_unsupported_expressions(self):
        for goal in (
            True,
            "",
            "result +",
            "result",
            "arg.missing == 0",
            "arg.x == arg.y",
            "arg.y < arg.y",
            "result == 1.0",
            "result == True",
            "arg.x and True",
            "arg.x + True == 1",
            "before(False) == 0",
            "after(p=arg.x) == 0",
            "arg.x ** 2 == 1",
            "result[0] == 1",
            "(lambda x: x)(True)",
            "__import__('os')",
            f"arg.x == {2**128}",
            " or ".join(["True"] * 512),
            "True" + " " * 4096,
        ):
            with self.subTest(goal=str(goal)[:40]), self.assertRaises(JobError):
                Law({"all": goal}).validate(self.contract)

    def test_guards_see_only_inputs(self):
        for expr in (
            "result == 0",
            "other.result == 0",
            "after(arg.x) == 0",
            "same_domain",
            "other.unchanged",
        ):
            with self.subTest(expr=expr), self.assertRaises(JobError):
                Law({"all": "True", "when": expr}).validate(self.contract)


@unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires QCP contract export")
class DeclarationLawTests(unittest.TestCase):
    setUp = domains.DeclarationTests.setUp
    run_checks = domains.DeclarationTests.run_checks

    def replay(self, case, file, expected):
        solver = z3.Solver()
        solver.from_file(str(self.root / f"out/contracts/{case}/{file}.smt2"))
        self.assertEqual(solver.check(), expected)

    def test_forbidden_and_required_observations_reopen_exit_locals(self):
        code = """int f(int x) /*@ Require -1 <= x && x <= 1 && emp
              Ensure exists z, 0 <= z && z <= 1 && __return == x + z && emp */;"""
        bad, good, covered, missing = self.run_checks(
            code,
            {"id": "bad", "law": {"all": "result == arg.x"}},
            {"law": {"all": "arg.x <= result <= arg.x + 1"}},
            {"law": {"some": "result == arg.x"}},
            {"id": "missing", "law": {"some": "result == 0"}},
        )
        self.assertEqual(
            (bad["status"], bad["reason"]), ("FAIL", "forbidden_observation")
        )
        self.assertEqual(
            bad["witness"]["return_value"], bad["witness"]["args"]["x"] + 1
        )
        self.assertEqual(
            (good["status"], good["reason"]), ("PASS", "all_observations_allowed")
        )
        self.assertEqual(
            (covered["status"], covered["reason"]),
            ("PASS", "required_observation_covered"),
        )
        self.assertEqual(
            (missing["status"], missing["reason"]),
            ("FAIL", "required_observation_missing"),
        )
        self.assertEqual(missing["witness"]["args"], {"x": 1})
        self.assertNotIn("return_value", missing["witness"])
        self.replay("bad", "violation", z3.sat)
        self.replay("missing", "candidate", z3.sat)
        self.replay("missing", "extensions", z3.unsat)

    def test_required_observation_keeps_the_logical_binding_fixed(self):
        code = """int f(int x) /*@ With g Require 0 <= g && g <= 1 && emp
                  Ensure __return == g && emp */;"""
        missing, permitted = self.run_checks(
            code,
            {"law": {"some": "result == 0"}},
            {"values": {"g": 0}, "law": {"some": "result == 0"}},
        )
        self.assertEqual(missing["status"], "FAIL")
        self.assertEqual(missing["law_scope"], "logical_entry")
        self.assertEqual(missing["witness"]["values"], {"g": 1})
        self.assertEqual(permitted["status"], "PASS")

    def test_input_coverage_and_empty_guards(self):
        code = "int f(int x) /*@ Require x >= 0 Ensure __return == x */;"
        empty = "arg.x < 0"
        yes, no, upper, lower, pinned = self.run_checks(
            code,
            {"law": {"entry": True, "when": "arg.x * 2 == 6 and not arg.x < 0"}},
            {"id": "no", "law": {"entry": True, "when": empty}},
            {"law": {"all": "True", "when": empty}},
            {"law": {"some": "True", "when": empty}},
            {"args": {"x": -1}, "law": {"entry": True}},
        )
        self.assertEqual(
            (yes["status"], yes["reason"]), ("PASS", "required_input_admitted")
        )
        self.assertEqual(yes["witness"]["args"], {"x": 3})
        self.assertEqual(no["entry"], "SAT")
        self.assertEqual(pinned["entry"], "UNSAT")
        for row in (no, pinned):
            self.assertEqual(
                (row["status"], row["reason"]), ("FAIL", "required_input_excluded")
            )
        self.assertEqual(
            (upper["status"], upper["reason"]),
            ("INVALID_INPUT", "no_active_transition"),
        )
        self.assertEqual(
            (lower["status"], lower["reason"]), ("INVALID_INPUT", "empty_law_domain")
        )
        self.replay("no", "active", z3.unsat)

    def test_empty_exit_does_not_remove_legal_entry(self):
        domain, upper, lower = self.run_checks(
            "int f(int x) /*@ Require emp Ensure 0 == 1 && emp */;",
            {"law": {"entry": True}},
            {"law": {"all": "True"}},
            {"law": {"some": "True"}},
        )
        self.assertEqual(domain["status"], "PASS")
        self.assertEqual(upper["status"], "INVALID_INPUT")
        self.assertEqual(lower["status"], "FAIL")

    def test_pair_renames_arguments_and_results(self):
        guard = "arg.x < other.arg.x"
        increasing, unequal = self.run_checks(
            "int f(int x) /*@ Require emp Ensure __return == x */;",
            {"law": {"all": "result < other.result", "when": guard}},
            {"law": {"all": "result == other.result", "when": guard}},
        )
        self.assertEqual(increasing["status"], "PASS")
        self.assertEqual(unequal["status"], "FAIL")
        self.assertEqual(unequal["law_scope"], "paired")
        a, b = unequal["witness"], unequal["alternative"]
        self.assertLess(a["args"]["x"], b["args"]["x"])
        for w in (a, b):
            self.assertEqual(w["return_value"], w["args"]["x"])

    def test_pair_can_choose_different_exit_branches(self):
        (row,) = self.run_checks(
            """int f(int x) /*@ Require emp Ensure (__return == 1 && emp)
                      || (__return == 2 && emp) */;""",
            {"law": {"when": "arg.x == other.arg.x", "all": "result == other.result"}},
        )
        self.assertEqual(row["status"], "FAIL")
        a, b = row["witness"], row["alternative"]
        self.assertEqual(a["args"], b["args"])
        self.assertNotEqual(a["ensure_branch"], b["ensure_branch"])
        self.assertEqual({a["return_value"], b["return_value"]}, {1, 2})

    def test_pair_renames_logical_bindings_and_heap_at_same_pointer(self):
        code = """int f(int *p) /*@ With g
                  Require 0 <= g && g <= 255 && data_at(p,int,g)
                  Ensure __return == g && data_at(p,int,g) */;"""
        guard = (
            "arg.p == other.arg.p and before(arg.p + 3) < other.before(other.arg.p + 3)"
        )
        (row,) = self.run_checks(
            code,
            {
                "id": "pair",
                "law": {
                    "all": "after(arg.p + 3) == other.after(other.arg.p + 3)",
                    "when": guard,
                },
            },
        )
        self.assertEqual(row["status"], "FAIL")
        a, b = row["witness"], row["alternative"]
        self.assertEqual(a["args"], b["args"])
        self.assertLess(a["values"]["g"], b["values"]["g"])
        for w in (a, b):
            self.assertEqual(w["return_value"], w["values"]["g"])
            self.assertEqual(w["initial_bytes"], w["final_bytes"])
            self.assertEqual(
                w["initial_bytes"][-1], [w["args"]["p"] + 3, w["values"]["g"]]
            )
        self.replay("pair", "violation", z3.sat)

    def test_same_domain_and_unchanged_compare_byte_graphs(self):
        for value, expected in ((2, "PASS"), (3, "FAIL")):
            domain, upper, lower = self.run_checks(
                f"""void f(int *p, int *q) /*@ Require data_at(p,int,1) * data_at(q,int,2)
                    Ensure data_at(q,int,{value}) * data_at(p,int,1) */;""",
                {"law": {"all": "same_domain"}},
                {"law": {"all": "unchanged"}},
                {"law": {"some": "unchanged"}},
            )
            self.assertEqual(domain["status"], "PASS")
            self.assertEqual(upper["status"], expected)
            self.assertEqual(lower["status"], expected)

    def test_suggested_store_must_also_meet_the_guard(self):
        for condition, expected in (("", "PASS"), ("w != v && ", "FAIL")):
            (result,) = self.run_checks(
                f"""int f(int *p) /*@ With v Require *p == v
                  Ensure exists w, {condition}__return == v && data_at(p,int,w) */;""",
                {"law": {"some": "unchanged"}},
            )
            self.assertEqual(result["status"], expected)

    def test_absent_and_uninitialized_bytes_are_distinct(self):
        dropped, read = self.run_checks(
            "void f(int *p) /*@ Require undef_data_at(p,int) Ensure emp */;",
            {"law": {"all": "same_domain"}},
            {"law": {"when": "before(arg.p) == -1", "all": "after(arg.p) == -2"}},
        )
        self.assertEqual(dropped["status"], "FAIL")
        self.assertEqual(read["status"], "PASS")

    @unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION"), "requires Rocq")
    def test_ground_batch_preserves_polarity_and_result_scope(self):
        (self.root / "Domain.v").write_text(
            "From Coq Require Import List ZArith. Import ListNotations. "
            "Local Open Scope Z_scope. "
            "Definition legal (x:Z) : Prop := Forall (fun n => 0 <= n < 11) [x;x+1]."
        )
        (self.root / "Answers.v").write_text(
            "From Coq Require Import List ZArith. Require Import Domain. "
            "Import ListNotations. Local Open Scope Z_scope. "
            "Definition target (x y:Z) : Prop := y = fold_left Z.add [x;x] 0."
        )
        rows = self.run_checks(
            """/*@ Extern Coq (legal : Z -> Prop) (target : Z -> Z -> Prop) */
            /*@ Import Coq Require Import Domain */
            /*@ Import Coq Require Import Answers */
            int f(int x) /*@ Require legal(x) && emp
                             Ensure target(x, __return) && emp */;""",
            {"args": {"x": 5}, "law": {"entry": True}},
            {"args": {"x": 5}, "outcome": {"return": 10}},
            {"args": {"x": 5}, "outcome": {"return": 9}},
            {"args": {"x": 5}, "check": "unique"},
        )
        self.assertEqual(
            [r["status"] for r in rows], ["PASS", "PASS", "FAIL", "UNKNOWN"]
        )
        self.assertNotIn("ground_evidence", rows[-1])
        first = rows[0]["ground_evidence"]["claims"][0]["theorem"]
        for r in rows[1:3]:
            self.assertEqual(r["ground_evidence"]["claims"][0]["theorem"], first)
        for r in rows[:3]:
            evidence = r["ground_evidence"]
            self.assertEqual(set(evidence["modules"]), {"Domain", "Answers"})
            proof = (self.root / "out" / evidence["proof"]).read_text()
            self.assertIn("Print Assumptions", proof)
            self.assertNotIn("Abort.", proof)
            self.assertFalse(r["core"]["eligible"])
        self.assertTrue(
            all(p["side"] == "require" for p in rows[0]["ground_evidence"]["claims"])
        )

    def test_entry_ignores_only_exit_symbols(self):
        code = """/*@ Extern Coq (p : Z -> bool -> Prop) (false : bool) */
                  int f(int x) /*@ Require x > 0 && emp
                        Ensure p(x, false) && emp */;"""
        legal, excluded, answer = self.run_checks(
            code,
            {"args": {"x": 1}, "law": {"entry": True}},
            {"args": {"x": 0}, "law": {"entry": True}},
            {"args": {"x": 1}, "outcome": {"return": 1}},
        )
        self.assertEqual(
            [r["status"] for r in [legal, excluded, answer]],
            ["PASS", "FAIL", "UNKNOWN"],
        )
        self.assertEqual(answer["reason"], "ambiguous_symbol:false")

    def test_check_domain_before_lowering_postcondition(self):
        entry, outcome = self.run_checks(
            """/*@ Extern (mystery : Z -> Assertion) */ float f(int x)
               /*@ Require x == 1 && emp Ensure mystery(x) */;""",
            {"law": {"entry": True}},
            {"law": {"all": "True"}},
        )
        self.assertEqual(entry["status"], "PASS")
        self.assertEqual(outcome["status"], "UNKNOWN")

    def test_float_observations_distinguish_signed_zeros(self):
        code = "float f(float x) /*@ Require emp Ensure __return == x && emp */;"
        same = "result == arg.x"
        zero = {"x": 0.0}
        bad, good, covered, pair = self.run_checks(
            code,
            {"args": zero, "law": {"all": same}},
            {"args": {"x": 1.0}, "law": {"all": same}},
            {"args": zero, "law": {"some": same}},
            {"args": zero, "law": {"all": "result == other.result"}},
        )
        self.assertEqual(bad["status"], "FAIL")
        self.assertEqual(math.copysign(1, bad["witness"]["return_value"]), -1)
        self.assertEqual(good["status"], "PASS")
        self.assertEqual(covered["status"], "PASS")
        self.assertEqual(pair["status"], "FAIL")
        self.assertEqual(
            {
                math.copysign(1, pair[k]["return_value"])
                for k in ("witness", "alternative")
            },
            {-1, 1},
        )

    def test_untranslated_alternative_only_allows_decisive_evidence(self):
        code = """/*@ Extern (mystery : Z -> Assertion) */ int f(int x)
                  /*@ Require emp Ensure mystery(x) || (__return == 3 && emp) */;"""
        upper, bad, covered, missing = self.run_checks(
            code,
            {"law": {"all": "result == 3"}},
            {"law": {"all": "result == 4"}},
            {"law": {"some": "result == 3"}},
            {"law": {"some": "result == 4"}},
        )
        self.assertEqual(upper["status"], "UNKNOWN")
        self.assertTrue(upper["reason"].startswith("incomplete_law_relation:"))
        self.assertEqual(bad["status"], "FAIL")
        self.assertEqual(bad["witness"]["return_value"], 3)
        self.assertEqual(covered["status"], "PASS")
        self.assertEqual(missing["status"], "UNKNOWN")
        self.assertNotIn("witness", missing)

    def test_untranslated_entry_does_not_prove_exclusion(self):
        yes, unresolved = self.run_checks(
            """/*@ Extern (mystery : Z -> Assertion) */ int f(int x)
               /*@ Require mystery(x) || (x == 0 && emp) Ensure __return == x */;""",
            {"law": {"entry": True, "when": "arg.x == 0"}},
            {"law": {"entry": True, "when": "arg.x == 1"}},
        )
        self.assertEqual(yes["status"], "PASS")
        self.assertEqual(unresolved["status"], "UNKNOWN")
        self.assertEqual(unresolved["reason"], "incomplete_law_domain")

    def test_validate_unreachable_observations(self):
        code = "void f(int x) /*@ Require 0 == 1 && emp Ensure emp */;"
        for name in ("arg.typo", "result"):
            with self.subTest(name=name), self.assertRaises(JobError):
                self.run_checks(code, {"law": {"all": f"{name} == 0"}})

    def test_law_is_a_separate_query(self):
        for key, value in (
            ("check", "total"),
            ("vary", "return"),
            ("expect", "reject"),
            ("outcome", {}),
        ):
            with self.subTest(key=key), self.assertRaises(JobError):
                self.run_checks(
                    "int f(int x) /*@ Require emp Ensure __return == x */;",
                    {key: value, "law": {"entry": True}},
                )
