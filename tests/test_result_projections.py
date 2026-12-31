"""A computed return or an excluded successor must own an original QCP root."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from spectest.core import JobError, _extern_logic_signatures, run_job
from spectest.effect_words import _scalar_terms
from spectest.instance import check_observation
from spectest.itp_schedule import admitted_instance

ROOT = Path(__file__).resolve().parents[1]


class ProjectionTests(unittest.TestCase):
    def test_seed_only_referenced_observations_including_closed_words(self):
        source = """
/*@ Extern Coq (f: Z -> Z) (g: list Z -> bool) (h: Z -> Z) */
int a(int i) /*@ Require emp Ensure f(i) == __return && emp */;
int b(int i) /*@ With (xs: list Z) Require emp Ensure g(xs) == false && emp */;
int c(int i) /*@ Require emp Ensure __return == h(i) && emp */;
int target(int x, int *p) { /* c(x); */ return a(x) + b(*p); }
"""
        case = SimpleNamespace(arguments={"x": -2, "p": 4096}, values={"ys": [3, -4]})
        memory = SimpleNamespace(cells={4096: ("int", 3), 4100: ("void*", 123)})
        terms = _scalar_terms(
            source, "target", _extern_logic_signatures(source), case, memory
        )
        self.assertEqual(set(terms), {"Z:f(-2)", "Z:f(3)", "B:g([3,-4])"})

    @staticmethod
    def observation(strategy, *, cutoff=False, count=1):
        guard = {"term": "Z:f(9)", "value": "12", "guard_vc": 0}
        record = {
            "schema": "sac-concrete-instance/v1",
            "initial_memory": [],
            "entry_branch": 1,
            "return_count": 0,
            "return_value": None,
            "final_memory": None,
            "result_projections": [guard] * count,
        }
        if strategy == "modular":
            record["entry_only"] = True
        vcs = [
            {
                "kind": "partial_solve",
                "status": "UNKNOWN",
                "proof_roots": [] if cutoff else ["root"],
            },
            {"kind": "return", "status": "INVALID"},
        ]
        native = {
            "instance": record,
            "vc_results": vcs,
            "completed": not cutoff,
            "limit_reason": "loop_unroll_limit" if cutoff else None,
        }
        verdict = {
            "status": "FAIL",
            "test_result": "FAIL",
            "execution_strategy": strategy,
            "precondition_result": "SAT",
            "scope": "execution",
            "call_vc": True,
            "execution_completed": not cutoff,
            "vc_results": vcs,
            "result_scope": "contract-and-invariant-symbolic"
            if strategy == "modular"
            else "inline-with-symbolic-contracts",
        }
        check_observation(verdict, json.dumps({"spec_test": native}), [])
        return verdict

    def test_pending_observations_never_validate_an_unchecked_counterexample(self):
        for strategy in ("inline", "modular"):
            with self.subTest(strategy=strategy):
                for cutoff in (True, False):
                    verdict = self.observation(strategy, cutoff=cutoff)
                    self.assertEqual(verdict["status"], "UNKNOWN")
                    self.assertEqual(verdict["test_result"], "UNKNOWN")
                    self.assertFalse(verdict["instance"]["complete"])
                    if cutoff or strategy == "inline":
                        self.assertFalse(admitted_instance(verdict))
                with self.assertRaisesRegex(JobError, "unbound result projection"):
                    self.observation(strategy, count=2)


@unittest.skipUnless(os.getenv("TESPEC_COQ_INTEGRATION"), "requires QCP runtime")
class ProjectionIntegration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def execute(self, name, post, caller, expected, *, inline=False, shadow=False):
        (self.root / "Closed.v").write_text(r"""From Coq Require Import ZArith List.
Local Open Scope Z_scope.
Definition eligible (x : Z) : Prop := 0 <= x.
Definition shape (x : Z) : Z := x + 3.
Definition bit (x : Z) : bool := Z.leb x 10.
Definition band (x : Z) : Prop := x < 10.
Definition outside (x : Z) : Prop := ~ band x.
Definition graph (r x : Z) : Prop := x > 0 /\ shape x = r.
Definition loose (r x : Z) : Prop := r = x \/ r = shape x.
""")
        override = ""
        if shadow:
            (self.root / "Over.v").write_text("""From Coq Require Import ZArith.
Local Open Scope Z_scope.
Definition shape (x : Z) : Z := x - 3.
""")
            override = "/*@ Import Coq Require Import Over */"
        (self.root / "sample.c").write_text(f"""#include "verification_stdlib.h"
/*@ Extern Coq (shape: Z -> Z) (bit: Z -> bool) (true: bool) (false: bool) (eligible: Z -> Prop)
    (band outside: Z -> Prop) (graph loose: Z -> Z -> Prop) */
/*@ Import Coq Require Import Closed */
{override}
int evaluate(int y)
  /*@ Require emp Ensure {post} && emp */;
int target(int x)
  /*@ Require eligible(x) && emp Ensure __return == {expected} && emp */
{{ {caller} }}
""")
        config = {
            "execution": "modular",
            "include_dirs": ["QCP_examples/QCP_demos_human", str(self.root)],
            "qcip_root": str(ROOT / "runtime/qcip"),
        }
        if inline:
            config.update(execution="inline", call_vc=False)
        if binary := os.getenv("TESPEC_TEST_EXECUTOR"):
            config["binary"] = binary
        job = self.root / "job.json"
        job.write_text(
            json.dumps(
                {
                    "source": "sample.c",
                    "function": "target",
                    "binds": [{"args": {"x": 9}, "memory": []}],
                    "qcp": config,
                }
            )
        )
        [row] = run_job(job, self.root / name)["results"]
        return row

    def test_each_projection_has_a_fresh_guard_and_no_concrete_exit(self):
        post = "__return == shape(y)"
        caller = (
            "int a = evaluate(x); int b = evaluate(x); if (a != b) return -1; return a;"
        )
        row = self.execute("good", post, caller, 12)
        self.assertEqual(row["status"], "PASS", row["reason"])
        self.assertFalse(row["instance"]["complete"])
        self.assertTrue(row["instance"]["entry_only"])
        indices = {p["guard_vc"] for p in row["instance"]["result_projections"]}
        self.assertEqual(len(indices), 2)
        for i in indices:
            vc = row["vc_results"][i]
            self.assertIn("shape(9) == 12", vc["goal"])
            self.assertNotIn("shape", vc["path"])
            self.assertEqual(vc["auto_decision"]["certificate"], "KERNEL_CHECKED")
        with patch("spectest.effect_words.scalar_proposals") as query:
            disabled = self.execute("disabled", post, caller, 12, inline=True)
            query.assert_not_called()
            self.assertNotIn("--effect-values", disabled.get("command", []))

    def test_exact_guard_for_pruning_and_wrong_hint_cannot_decide(self):
        post = (
            "((__return == 7 && bit(y) == true) || (__return == 9 && bit(y) == false))"
        )
        caller = "return evaluate(x);"
        row = self.execute("good", post, caller, 7)
        self.assertEqual(row["status"], "PASS", row["reason"])
        [transfer] = row["resource_transfers"]
        self.assertEqual((transfer["opened"], transfer["surviving"]), (2, 1))
        [p] = row["instance"]["result_projections"]
        guard = row["vc_results"][p["guard_vc"]]
        self.assertIn("bit(9) != false", guard["goal"])
        self.assertEqual(guard["auto_decision"]["certificate"], "KERNEL_CHECKED")
        with patch(
            "spectest.effect_words.scalar_proposals", return_value={"B:bit(9)": "0"}
        ):
            for expected in (7, 9):
                bad = self.execute(f"bad{expected}", post, caller, expected)
                self.assertEqual(bad["status"], "UNKNOWN", bad["reason"])
                self.assertEqual(bad["test_result"], "UNKNOWN")
                self.assertTrue(bad["instance"]["pending_effect_vcs"])

    def test_a_wrong_truth_hint_cannot_determine_a_verdict(self):
        post = "((__return == 7 && band(y)) || (__return == 8 && outside(y)))"
        caller = "return evaluate(x);"
        good = self.execute("yes", post, caller, 7)
        self.assertEqual(good["status"], "PASS")
        [used] = good["instance"]["result_projections"]
        self.assertEqual(used["term"], "P:outside(9)")
        guard = good["vc_results"][used["guard_vc"]]
        self.assertIn("!(outside(9))", guard["goal"])
        self.assertEqual(guard["auto_decision"]["certificate"], "KERNEL_CHECKED")
        with patch("spectest.effect_queries.GroundQueries.evaluate",
                   side_effect=lambda k: k == "P:outside(9)"):
            for expected in (7, 8):
                bad = self.execute(f"wrong{expected}", post, caller, expected)
                self.assertEqual(bad["status"], "UNKNOWN", bad["reason"])
                self.assertTrue(bad["instance"]["pending_effect_vcs"])

    def test_relational_result_requires_membership_and_uniqueness(self):
        post = "graph(__return, y)"
        caller = "return evaluate(x);"
        good = self.execute("function", post, caller, 12)
        self.assertEqual(good["status"], "PASS", good["reason"])
        [used] = good["instance"]["result_projections"]
        self.assertEqual(used["term"], "R:graph(?,9)")
        guard = good["vc_results"][used["guard_vc"]]
        self.assertEqual(guard["auto_decision"]["certificate"], "KERNEL_CHECKED")
        # 11 is outside the first graph. 12 belongs to the second, but
        # cannot be used to replace every result.
        for name, value in [("graph", 11), ("loose", 12)]:
            with patch("spectest.effect_words.scalar_proposals",
                       return_value={f"R:{name}(?,9)": str(value)}):
                bad = self.execute(name, name + "(__return, y)", caller, value)
                self.assertEqual(bad["status"], "UNKNOWN", bad["reason"])
                self.assertTrue(bad["instance"]["pending_effect_vcs"])

    def test_other_legitimate_outputs_are_not_pruned(self):
        post = "(__return == shape(y) || __return == 13)"
        row = self.execute("disjoint", post, "return evaluate(x);", 12)
        [transfer] = row["resource_transfers"]
        self.assertEqual((transfer["opened"], transfer["surviving"]), (2, 2))
        self.assertNotEqual(row["status"], "PASS")

    def test_open_post_binder_does_not_read_the_caller_argument(self):
        row = self.execute(
            "binder", "exists x, __return == shape(x)", "return evaluate(x);", 12
        )
        self.assertEqual(row["projection_query"]["proposals"], {"Z:shape(9)": "12"})
        self.assertNotIn("result_projections", row["instance"])
        self.assertNotEqual(row["status"], "PASS")

    def test_same_spelling_in_another_module_proves_nothing(self):
        post, caller = "__return == shape(y)", "return evaluate(x);"
        good = self.execute("visible", post, caller, 6, shadow=True)
        self.assertEqual(good["status"], "PASS", good["reason"])
        self.assertEqual(good["projection_query"]["proposals"], {"Z:shape(9)": "6"})
        with patch(
            "spectest.effect_words.scalar_proposals", return_value={"Z:shape(9)": "12"}
        ):
            bad = self.execute("hidden", post, caller, 6, shadow=True)
            self.assertEqual(bad["status"], "UNKNOWN")
            self.assertTrue(bad["instance"]["pending_effect_vcs"])
