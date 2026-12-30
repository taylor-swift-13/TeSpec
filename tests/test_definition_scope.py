"""Numeric scopes belong to the definition site, including imported helpers."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from spectest.auto_definitions import Reduction, parse_library, solve_entry, solve_path
from spectest.heap_encoding import Unsupported

_PRELUDE = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
"""


class DefinitionScopeTests(unittest.TestCase):
    def decisions(self, modules):
        """Check both admission and the possible vacuity of a return VC."""
        layout = {
            "architecture_bits": 32,
            "byte_order": "big",
            "memory_rules": "naive_C_Rules",
            "field_address_semantics": "base-plus-byte-offset/v1",
        }
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            deps = []
            for name, source in modules.items():
                path = root / (name + ".v")
                path.write_text(source)
                deps.append(
                    {
                        "module": name,
                        "staged": str(path),
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    }
                )
            goal = root / "Goal.v"
            goal.write_text(
                _PRELUDE
                + """Require Import Client.
Local Open Scope Z_scope.
Definition sample := ~ ((region 7) |-- “ False ”).
Axiom proof_of_sample : sample.
"""
            )
            manifest = root / "manifest.json"
            vc = {
                "manifest": str(manifest),
                "target_layout": layout,
                "coq_dependencies": deps,
                "runtime_dependencies": [],
                "files": {"goal": str(goal)},
                "immutable_sha256": {
                    "goal": hashlib.sha256(goal.read_bytes()).hexdigest()
                },
            }
            manifest.write_text(json.dumps(vc))
            case = {"vc": vc}
            entry = solve_entry(
                case,
                {"preconditions": [{"goal": "sample", "status": "UNKNOWN"}]},
                {"files": vc["files"], "interface_roots": ["proof_of_sample"]},
                timeout_ms=500,
            )
            path = solve_path(
                {
                    "layout": layout,
                    "check_mode": "exact",
                    "vc": {
                        "kind": "return",
                        "path": "PROP[]LOCAL[]SEP[region(7)]",
                        "goal": "PROP[prop_false]LOCAL[]SEP[]",
                    },
                },
                case,
                timeout_ms=500,
            )
        return entry, path

    def test_default_natural_subtraction_cannot_refute_entry_or_prove_false(self):
        # The closed terms are convertible at nat even if the client and
        # the goal both open Z_scope before using them.
        units = {
            "Numbers": """Require Import Coq.Arith.Arith.
Definition shortfall := 0 - 1.
Definition nothing := 0.
""",
            "Bridge": "Require Export Numbers.",
            "Client": _PRELUDE
            + """Require Import Bridge.
Local Open Scope Z_scope.
Definition region (p : Z) : Assertion := “ shortfall = nothing ” && emp.
""",
        }
        for result in self.decisions(units):
            self.assertEqual(result["status"], "UNKNOWN", result)
            self.assertEqual(result["reason"], "opaque_definition:shortfall")

    def test_explicit_integer_type_and_scope_preserve_both_outcomes(self):
        for clause, expected in (("=", ("UNSAT", "VALID")), ("<>", ("SAT", "INVALID"))):
            with self.subTest(clause=clause):
                results = self.decisions(
                    {
                        "Numbers": """Require Import Coq.ZArith.ZArith.
Definition shortfall : Z := 0 - 1.
Open Scope Z_scope.
Definition nothing := 0.
""",
                        "Client": _PRELUDE + "Require Import Numbers.\n"
                        f"Definition region (p : Z) : Assertion := “ shortfall {clause} nothing ” && emp.",
                    }
                )
                self.assertEqual(tuple(r["status"] for r in results), expected, results)

    def test_scope_changes_are_ordered_and_local_to_each_declaration(self):
        parsed = parse_library(
            _PRELUDE
            + """
Definition first := 3 - 4.
Local Open Scope nat_scope.
Definition second := 3 - 4.
Definition forced : Z := 3 - 4.
Definition guarded : Assertion := “ (3 - 4) = 0 ” && emp.
Local Open Scope Z.
Definition last := 3 - 4.
Local Open Scope bool_scope.
Local Open Scope Z_scope.
Definition ambiguous : Assertion := “ True ” && emp.
""",
            {},
        )
        red = Reduction(parsed, {}, set(parsed))
        for name in ("first", "forced", "last"):
            self.assertEqual(red.apply(name, [], False, 0), "(3 - 4)")
        for name in ("second", "guarded", "ambiguous"):
            with self.assertRaisesRegex(Unsupported, "opaque_definition"):
                red.apply(name, [], name != "second", 0)

    def test_later_import_can_reopen_natural_scope_in_a_guard(self):
        for result in self.decisions(
            {
                "Scopes": "Require Import Coq.Arith.Arith. Open Scope nat_scope.",
                "Bridge": "Require Export Scopes.",
                "Client": _PRELUDE
                + """Require Import Bridge.
Definition region (p : Z) : Assertion := “ (1 - 2) = 0 ” && emp.
""",
            }
        ):
            self.assertEqual(result["status"], "UNKNOWN", result)
            self.assertEqual(result["reason"], "opaque_definition:region")

    def test_field_and_separation_notation_are_not_numeric_operations(self):
        parsed = parse_library(
            _PRELUDE
            + """
Local Open Scope Z_scope.
Require Import String GeneratedLayout.
Import GeneratedLayout.AddressNotations.
Definition slots (p x y : Z) : Assertion :=
  “ p <> 0 ” && &(p # "box" ->ₛ "value") # Int |-> x ** p # Ptr |-> y.
""",
            {"GeneratedLayout": ()},
        )
        self.assertEqual(parsed["slots"].result, "Assertion")
        self.assertTrue(parsed["slots"].field_notation)
