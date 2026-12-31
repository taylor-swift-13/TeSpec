"""Exact state images propose closed inputs. They never decide obligations."""

import copy
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from spectest import core
from spectest.contract_query import _export
from spectest.contract_relational_entry import _check_image_layout, exact_inputs
from spectest.contract_terms import Terms
from spectest.preflight import export_program_preflight
from tests.test_contract_relational_entry import GUARD, STATE, contract

OBSERVATION = GUARD.replace("transition", "return{unit,unit}(tt)")


def relation(entry=GUARD, exit_=OBSERVATION, **kw):
    spec = contract(entry, **kw)
    spec["ensure"] = contract(exit_)["require"]
    return spec


class ExactImageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.module = self.root / "ImageExample.v"
        self.module.write_text(STATE)
        self.call = core.BindCase("example", {"a": 7}, {}, {}, None, [])
        self.rules = Terms(
            {},
            ["ImageExample"],
            self.root / "entry.c",
            SimpleNamespace(
                qcip_root=core.bundled_qcip_root(), include_dirs=[self.root]
            ),
            {},
        )

    def image(
        self, spec, *, supplied=None, inferred=None, missing=("finish",), observed=None
    ):
        case = supplied or self.call
        bound = replace(case, values=case.values | (inferred or {}))
        return exact_inputs(spec, self.rules, case, bound, missing, observed or {})

    def test_empty_transition_stays_empty_and_all_obligations_survive(self):
        # transition has no outgoing edge. A constant True would hide this bug.
        spec = relation("a == 7; " + GUARD, spatial="store(a, b, signed int)")
        original = copy.deepcopy(spec)
        values, types = self.image(spec)
        self.assertEqual(
            values,
            {
                "finish": {
                    "type": "unit -> unit -> Prop",
                    "rocq": "(fun r s => transition tt r s)",
                }
            },
        )
        self.assertEqual(types, {})
        self.assertEqual(original, spec)
        self.assertEqual(self.call.values, {})
        with self.assertRaises(ValueError):
            self.image(spec, supplied=replace(self.call, values=values))

    def test_only_observed_or_supplied_coordinates_enter_the_image(self):
        self.module.write_text(STATE + "Definition choose (xs : list Z) := transition.")
        spec = relation(
            GUARD.replace("transition", "choose(items)"),
            binders={"finish": "(unit -> (unit -> Prop))", "items": "list(Z)"},
        )
        fixed = {"items": [-1, 7]}
        values, _ = self.image(spec, inferred=fixed, observed=fixed)
        self.assertEqual(
            values["finish"]["rocq"],
            "(fun r s => choose (cons (-1) (cons 7 (@nil Z))) tt r s)",
        )
        supplied = replace(self.call, values=fixed)
        self.assertEqual(self.image(spec, supplied=supplied), (values, {}))
        for observed in ({}, {"items": [7]}):
            with self.assertRaises(ValueError):
                self.image(spec, inferred=fixed, observed=observed)

    def test_continuation_is_typed_identity_on_the_same_domain(self):
        spec = relation(
            "safeExec{unit,T}(ATrue{unit}, bind{unit,unit,T}(transition, step), finish)",
            "safeExec{unit,T}(ATrue{unit}, applyf{unit,program(unit T )}(step,tt), finish)",
            binders={
                "step": "(unit -> program(unit T ))",
                "finish": "(T -> (unit -> Prop))",
            },
            params=("T",),
        )
        missing = ("step", "finish")
        values, types = self.image(spec, missing=missing)
        self.assertEqual(types, {"T": "unit"})
        self.assertEqual(self.call.types, {})
        identity = r"(fun (x : unit) (s : unit) y t => y = x /\ t = s)"
        self.assertEqual(
            values["step"], {"type": "unit -> program unit unit", "rocq": identity}
        )
        self.assertEqual(
            values["finish"]["rocq"],
            f"(fun r s => Monad.bind (transition) {identity} tt r s)",
        )
        existing = replace(self.call, values={"step": values["step"]}, types=types)
        self.assertEqual(
            self.image(spec, supplied=existing), ({"finish": values["finish"]}, types)
        )
        # A supplied, implicitly typed identity keeps its original spelling.
        implicit = r"(fun x => (fun s y t => y = x /\ t = s))"
        fixed = replace(existing, values={"step": dict(values["step"], rocq=implicit)})
        chosen, _ = self.image(spec, supplied=fixed)
        self.assertIn(implicit, chosen["finish"]["rocq"])
        with self.assertRaises(ValueError):
            self.image(
                spec, supplied=replace(self.call, types={"T": "Z"}), missing=missing
            )
        with self.assertRaises(ValueError):
            self.image(spec, supplied=replace(self.call, values={"step": "other"}))

    @unittest.skipUnless(shutil.which("coqc"), "requires the local Coq compiler")
    def test_substitution_leaves_no_expected_type_for_a_function_equality(self):
        self.module.write_text(STATE.replace("program unit unit", "program unit (list Z)"))
        spec = relation(
            "safeExec{unit,list(Z)}(ATrue{unit}, bind{unit,list(Z),list(Z)}(transition, step), finish)",
            "safeExec{unit,list(Z)}(ATrue{unit}, applyf{list(Z),program(unit list(Z))}(step,nil{Z}), finish)",
            binders={
                "step": "(list(Z) -> program(unit list(Z)))",
                "finish": "(list(Z) -> (unit -> Prop))",
            },
        )
        values, _ = self.image(spec, missing=("step", "finish"))
        term = values["step"]["rocq"]
        goal = self.root / "ObservedIdentity.v"
        goal.write_text(
            "From Coq Require Import List ZArith.\n"
            f"Example same : {term} = {term}. Proof. reflexivity. Qed.\n"
        )
        subprocess.run(["coqc", "-q", goal.name], cwd=self.root, check=True, timeout=20)

    def test_rejects_unknown_scope_shadowing_and_unmatched_occurrences(self):
        for source in (
            "",
            STATE + "Definition safeExec := False.",
            STATE.replace("StateRelMonad", "MonadErr"),
        ):
            self.module.write_text(source)
            with self.assertRaises(ValueError):
                self.image(relation())
        self.module.write_text(STATE)
        for spec in (
            relation(GUARD.replace("transition", "unknown")),
            relation(GUARD.replace("ATrue", "opaque")),
            relation(GUARD + "; other(finish)"),
            relation(exit_=GUARD),
            relation(exit_=OBSERVATION + "; other(finish)"),
            relation(binders={"finish": "(Z -> (unit -> Prop))"}),
            relation(binders={"safeExec": "Z", "finish": "(unit -> (unit -> Prop))"}),
        ):
            with self.assertRaises(ValueError):
                self.image(spec)
        with self.assertRaises(ValueError):
            self.image(relation(), missing=("finish", "another"))

    def test_manifest_alone_never_certifies_a_rewritten_provider(self):
        from spectest.layout import generate_layout_source, target_layout_digest

        layout = {
            "schema": "sac-target-layout/v1",
            "architecture_bits": 64,
            "pointer_size": 8,
            "aggregates": [],
            "aliases": [],
        }
        folder = self.root / "dependencies/coq"
        folder.mkdir(parents=True)
        staged = folder / ("TeSpecLayout_" + "a" * 24 + ".v")
        context = {
            "modules": {"Fixture.Module": staged.stem},
            "target_layout_sha256": target_layout_digest(layout),
        }
        (self.root / "job.json").write_text(
            json.dumps({"field_layout_context": context})
        )
        generated = folder / "GeneratedLayout.v"
        generated.write_text(generate_layout_source(layout))
        address = core.bundled_qcip_root().parent / "tespec/LayoutAddress.v"
        (folder / "LayoutAddress.v").write_bytes(address.read_bytes())
        with (
            patch("spectest.core._runtime_coq_module", return_value=self.module),
            patch("spectest.layout_libraries.elaborate_library", return_value=STATE),
        ):
            _check_image_layout(staged, STATE.encode(), layout)
            with self.assertRaises(ValueError):
                _check_image_layout(staged, b"Definition safeExec := False.", layout)
            generated.write_text("Definition wrong_offset := 42.")
            with self.assertRaises(ValueError):
                _check_image_layout(staged, STATE.encode(), layout)

    @unittest.skipUnless(os.environ.get("SAC_SYMEXEC"), "requires candidate executor")
    def test_preflight_does_not_reenter_search_or_execute_a_candidate(self):
        header = self.root / "model.h"
        header.write_text("""/*@ Extern (program :: * => * => *) */
/*@ Extern (unit :: *) */
/*@ Extern (safeExec : {S} {A} -> (S -> Prop) -> program S A -> (A -> S -> Prop) -> Prop)
            (return : {S} {A} -> A -> program S A)
            (tt: unit)
            (ATrue: {A} -> A -> Prop)
            (transition: program unit unit) */
/*@ Printing Coq Name program := StateRelMonad.M */
/*@ Import Coq Require Import ImageExample */
""")
        source = self.root / "entry.c"
        source.write_text("""#include "model.h"
int probe(int a)
/*@ With post
    Require safeExec(ATrue, transition, post) && a == 7 && emp
    Ensure safeExec(ATrue, return(tt), post) && __return == 7 && emp */
{ return a; }
""")
        case = {"id": "sample", "args": {"a": 7}, "memory": []}
        job = self.root / "input.json"
        data = {
            "source": "entry.c",
            "function": "probe",
            "binds": [case],
            "qcp": {"execution": "inline", "binary": os.environ["SAC_SYMEXEC"]},
        }
        job.write_text(json.dumps(data))
        before = (job.read_bytes(), source.read_bytes())
        with (
            patch("spectest.contract_query._export", wraps=_export) as export,
            patch(
                "spectest.concrete_search._trial",
                side_effect=AssertionError("unexpected execution"),
            ),
        ):
            receipt = export_program_preflight(job, self.root / "out")
            export.assert_called_once()
        self.assertEqual(receipt["execution"], "NOT_RUN")
        self.assertEqual(receipt["precondition"], "NOT_CHECKED")
        self.assertEqual(
            receipt["bindings"]["post"]["rocq"], "(fun r s => transition tt r s)"
        )
        self.assertEqual(before, (job.read_bytes(), source.read_bytes()))
        emitted = (self.root / "out/input.c").read_text()
        self.assertIn("safeExec(ATrue, transition, post) && a == 7 && emp", emitted)
        self.assertIn(
            "Ensure safeExec(ATrue, return(tt), post) && __return == 7 && emp", emitted
        )
        case["values"] = receipt["bindings"]
        job.write_text(json.dumps(data))
        with patch(
            "spectest.concrete_search.search", side_effect=AssertionError("retry")
        ):
            export_program_preflight(job, self.root / "fixed")
        case.pop("values")
        job.write_text(json.dumps(data))
        header.write_text(
            header.read_text() + "/*@ Printing Coq Name safeExec := mystery */"
        )
        with self.assertRaisesRegex(core.JobError, "no concrete candidate"):
            export_program_preflight(job, self.root / "ambiguous")
