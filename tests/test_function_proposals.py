"""Checked, generated function inputs at a fixed concrete call."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from spectest import core, instance


class FunctionProposals(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "test.c"
        self.source.write_text("""
/*@ Import Coq Require Import Terms */
/*@ Extern (oracle :: *) */
int run(int x)
/*@ With (op : oracle) Require x == 4 && emp Ensure __return == x && emp */
{ return x; }
""")
        self.config = SimpleNamespace(qcip_root=core.bundled_qcip_root(), include_dirs=())

    def propose(self, definitions, values=None, memory=()):
        self.source.with_name("Terms.v").write_text(
            "Require Import Coq.ZArith.ZArith.\n" + definitions
        )
        text = self.source.read_text()
        case = core.BindCase("call", {"x": 4}, values or {}, {}, None,
                             None if memory is None else list(memory))
        return instance.propose(
            text, core._extern_logic_signatures(text), "run", case, 32,
            logic_context=(text, self.source, self.config),
        )

    def test_aliases_and_original_obligations(self):
        case, generated = self.propose(
            "Definition argument := Z. Definition element := Z.\n"
            "Definition oracle : Type := argument -> option element."
        )
        self.assertEqual(generated, ["op"])
        self.assertEqual(case.values["op"], {"type": "oracle", "rocq": "(fun _ : Z => @None Z)"})
        specialized, _ = core.specialize_entry_source(
            self.source.read_text(), "run", case.values, None, argument_bindings=case.arguments,
        )
        self.assertIn("op == (__tespec_value_", specialized)
        self.assertIn("x == 4 && emp", specialized)
        self.assertIn("Ensure __return == x && emp", specialized)

    def test_custom_range_and_multiple_domains(self):
        case, _ = self.propose(
            "Inductive outcome := Wait | Ready : Z -> outcome.\n"
            "Definition oracle : Type := Z -> Z -> outcome."
        )
        self.assertEqual(case.values["op"]["rocq"], "(fun _ : Z => fun _ : Z => Wait)")

    def test_no_unique_leaf_or_missing_scope(self):
        for declaration in (
            "Inductive result := On | Off.",
            "Inductive result := Wrap : Z -> result.",
            "Module Nested. Inductive result := Stop. End Nested.",
            "Definition result := opaque.",
        ):
            with self.subTest(declaration=declaration), self.assertRaises(instance.NoInstance):
                self.propose(declaration + " Definition oracle : Type := Z -> result.")

    def test_preserve_supplied_values_and_unsampled_scope(self):
        ty = "Definition oracle : Type := Z -> option Z."
        explicit = {"op": {"type": "oracle", "rocq": "(fun x : Z => Some x)"}}
        case, generated = self.propose(ty, explicit)
        self.assertEqual(case.values, explicit)
        self.assertEqual(generated, [])
        with self.assertRaises(instance.NoInstance):
            self.propose(ty, memory=None)

    def test_rejected_function_does_not_invalidate_fixed_c_entry(self):
        _, generated = self.propose("Definition oracle : Type := Z -> list Z.")
        verdict = {"status": "FAIL", "execution_strategy": "inline",
                       "result_scope": "concrete-execution", "precondition_result": "UNSAT"}
        output = json.dumps({"spec_test": {"instance": {
            "schema": "sac-concrete-instance/v1", "entry_branch": 0, "return_count": 0,
        }}})
        instance.check_observation(verdict, output, generated)
        self.assertEqual(verdict["status"], "UNKNOWN")
        self.assertEqual(verdict["reason"], "generated_candidate_rejected")

    @unittest.skipUnless(os.environ.get("TESPEC_COQ_INTEGRATION"), "requires Rocq")
    def test_rejecting_a_proposal_does_not_refute_an_inhabited_entry(self):
        root = self.source.parent
        (root / "Terms.v").write_text(
            "Require Import Coq.ZArith.ZArith.\n"
            "Definition oracle : Type := Z -> option Z.\n"
            "Definition reject (f : oracle) : Prop := f 0%Z = Some 3%Z.\n"
        )
        (root / "input.h").write_text(
            "/*@ Import Coq Require Import Terms */\n"
            "/*@ Extern (oracle :: *) */\n"
            "/*@ Extern (reject : oracle -> Prop) */\n"
        )
        self.source.write_text(
            '#include "input.h"\nint run(int x)\n'
            "/*@ With (op : oracle) Require reject(op) && emp Ensure __return == 0 && emp */\n"
            "{ return x; }\n"
        )
        job = root / "job.json"
        job.write_text(json.dumps({
            "source": str(self.source), "function": "run",
            "qcp": {"execution": "both", "include_dirs": [str(root)]},
            "binds": [{"args": {"x": 4}, "memory": []}],
        }))
        report = core.run_job(job, root / "out")
        self.assertEqual(set(report["branches"]), {"inline", "modular"})
        for rec in report["branches"].values():
            case, = json.loads(Path(rec["report"]).read_bytes())["results"]
            self.assertEqual(case["generated_inputs"], ["op"])
            self.assertEqual(case["entry_match"]["status"], "UNKNOWN")
            self.assertEqual(case["status"], "UNKNOWN")
