"""A projection can refute a path only with both original premises."""

import os
import shutil
import subprocess
import time
import unittest
from unittest.mock import patch

from spectest.auto_bound_entry import bound_post_program
from spectest.auto_decide import _batch_program, _batch_roots, _verified_assumptions
from spectest.auto_original_arm import _compile_original
from spectest.auto_path_guards import projections
from spectest.auto_root_witnesses import root_bodies
from spectest.core import bundled_qcip_root

_HEADER = r"""From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
Definition choice (n r : Z) := exists i, 0 <= i < n /\
  (forall j, 0 <= j < i -> j < n) /\
  ((i = 0 /\ r = 0) \/ (i = 1 /\ r = 17)).
Definition within (r : Z) := exists i, 3 <= i <= 5 /\ r = i.
Definition positive (n : Z) := Z.ltb 0 n.
Definition describe (x : Z) (xs : list Z) := xs = ((x + 1) :: nil)%list.
Definition derived :=
  80 # Int |-> 10 |-- EX (xs : list Z), “ describe 10 xs ” &&
    “ Zlength xs = 1 ” && 80 # Int |-> 10.
Definition bad_store :=
  80 # Int |-> 10 |-- EX (xs : list Z), “ describe 10 xs ” &&
    “ Zlength xs = 1 ” && 80 # Int |-> 11.
"""


def _case(name, limit, op):
    return f"""Definition {name} :=
  forall (x : Z) (n : Z) (E : (n = {limit})) (H : (choice n x)) (G : (x {op} 0)),
  emp |-- “ False ” && emp.
"""


def _interval(name, k, op="="):
    return f"""Definition {name} :=
  forall (x : Z) (G : (x {op} {k})) (H : (within x)), emp |-- “ False ” && emp.
"""


def _computed(name, answer):
    return f"""Definition {name} :=
  forall (H : ((positive (3)) = {answer})), emp |-- “ False ” && emp.
"""


_GOALS = (
    _case("excluded", 1, "<>")
    + _case("excluded_again", 1, "<>")
    + _case("feasible", 1, "=")
    + _case("feasible_again", 1, "=")
    + _case("ambiguous", 2, "<>")
    + _case("ambiguous_again", 2, "<>")
    + _interval("outside", 6)
    + _interval("outside_again", 6)
    + _interval("endpoint", 5)
    + _interval("endpoint_again", 5)
    + _computed("negative", "false")
    + _computed("negative_again", "false")
    + _computed("positive_case", "true")
    + _computed("positive_again", "true")
)
_ROOTS = [line.split()[1] for line in _GOALS.splitlines() if line.startswith("Definition ")]

# within ranges over [3, 5]. Each comparison has one reachable test and
# one refutable test, separated by exactly one integer. Repeat both polarities.
_BOUNDS = (
    ("below", "<", 3), ("below_again", "<", 3), ("first", "<", 4),
    ("before", "<=", 2), ("lower", "<=", 3),
    ("above", ">", 5), ("last", ">", 4),
    ("beyond", ">=", 6), ("upper", ">=", 5), ("upper_again", ">=", 5),
)
_COMPARISONS = "".join(_interval(name, k, op) for name, op, k in _BOUNDS)
_NAMES = [name for name, _, _ in _BOUNDS]


class GuardProjectionTests(unittest.TestCase):
    def test_shared_lemmas_keep_aliases_and_polarity_distinct(self):
        bodies = root_bodies(_GOALS.encode(), _ROOTS)
        # The alias n = 1 is itself a guard when the other argument is fixed.
        # Both projections must be established under the same premises.
        program, uses = projections(bodies)
        self.assertEqual(program.count("Definition projected_"), 8)
        self.assertEqual(uses["excluded"], uses["excluded_again"])
        self.assertNotEqual(uses["excluded"], uses["feasible"])
        self.assertNotEqual(uses["excluded"], uses["ambiguous"])
        self.assertNotEqual(uses["outside"], uses["endpoint"])
        self.assertNotEqual(uses["negative"], uses["positive_case"])

    def test_shared_and_singleton_comparisons_keep_operator_and_endpoint(self):
        bodies = root_bodies(_COMPARISONS.encode(), _NAMES)
        program, uses = projections(bodies)
        self.assertEqual(program.count("Definition projected_"), 8)
        self.assertEqual(set(uses), set(_NAMES))
        self.assertEqual(uses["below"], uses["below_again"])
        self.assertEqual(uses["upper"], uses["upper_again"])
        self.assertNotEqual(uses["below"], uses["lower"])
        self.assertNotEqual(uses["last"], uses["above"])
        for name, op, k in _BOUNDS:
            with self.subTest(name=name):
                one, calls = projections({name: bodies[name]})
                self.assertEqual(set(calls), {name})
                self.assertIn(f"(within tespec_result) -> tespec_result {op} ({k}) -> False", one)
        for name in ("outside", "excluded"):
            self.assertEqual(projections(root_bodies(_GOALS.encode(), [name])), ("", {}))

    def test_comparison_needs_a_typed_result_closed_limit_and_matching_relation(self):
        body = root_bodies(_COMPARISONS.encode(), ["below"])["below"]
        for text in (body.replace("x : Z", "x : nat"), body.replace("x < 3", "x < y"),
                     body.replace("within x", "within 4"), body.replace("x < 3", "x < 3 + 1")):
            with self.subTest(body=text):
                self.assertNotEqual(text, body)
                self.assertEqual(projections({"bad": text}), ("", {}))

    def test_open_terms_and_malformed_headers_propose_nothing(self):
        for replacement in ("n = x", "n = unresolved. Check True", "n = (fun t => t) 1"):
            text = _GOALS.replace("n = 1", replacement)
            self.assertEqual(projections(root_bodies(text.encode(), _ROOTS[:2])), ("", {}))
        self.assertEqual(projections({"a": "forall ((x: Z)", "b": "forall x, True"}), ("", {}))
        for arg in ("(x)", "(0). Check True", '(0) "success"'):
            body = f"forall (x : Z) (G : ((positive {arg}) = true)), False"
            self.assertEqual(projections({"a": body, "b": body}), ("", {}))

    def kernel_results(self, goals, roots, *, guided=False):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        raw = (_HEADER + goals).encode()
        program = bound_post_program(roots, [], {}, {}, check_return=False, guided=guided, raw=raw)
        self.assertEqual(program.count("Definition projected_"), 8)
        manifest = {
            "files": {"goal": "GuardProjection.v"},
            "coq_dependencies": [],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        log = _compile_original(
            manifest, None, raw, _batch_program(program, roots), time.monotonic() + 35
        )
        _verified_assumptions(log, len(roots))
        return _batch_roots(log, roots)

    def test_kernel_refutes_only_impossible_comparisons(self):
        # Block the generic proof search so only applications of the projected
        # implications can discharge these roots.
        with patch("spectest.auto_decide.proof_search", return_value="fail"):
            checked = self.kernel_results(_COMPARISONS, _NAMES, guided=True)
        self.assertEqual(checked, ["below", "below_again", "before", "above", "beyond"])

    def test_kernel_rejects_a_reachable_branch_and_a_changed_cell(self):
        self.assertEqual(
            self.kernel_results(_GOALS, [*_ROOTS, "derived", "bad_store"]),
            ["excluded", "excluded_again", "outside", "outside_again",
             "negative", "negative_again", "derived"],
        )
