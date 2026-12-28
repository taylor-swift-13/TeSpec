"""Witness restriction for liberal preconditions and phantom parameters."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from spectest.contract_branch import checked_branch
from spectest.contract_relational_entry import lower
from spectest.contract_terms import Terms
from spectest.core import bundled_qcip_root

STATE = """
From MonadLib.StateRelMonad Require Export StateRelMonad.
Definition transition : program unit unit := fun _ _ _ => False.
"""
GUARD = "safeExec{unit,unit}(ATrue{unit}, transition, finish)"
PARAMETRIC = """
Require Import Coq.Lists.List.
Require Import SimpleC.SL.SeparationLogic.
Import naive_C_Rules.
Local Open Scope sac.
Fixpoint trail {T : Type} (owns: addr -> T -> Assertion)
  (here: addr) (endpt: addr) (items: list T): Assertion :=
  match items with
  | nil => “ here = endpt ” && emp
  | v :: rest => owns here v ** trail owns here endpt rest
  end.
"""


def contract(pure=GUARD, spatial="", binders=None, params=()):
    if binders is None:
        binders = {"finish": "(unit -> (unit -> Prop))"}
    return {
        "type_parameters": list(params),
        "args": [{"symbol": k, "name": k, "type": "Z"} for k in ("a", "b")],
        "with": [{"symbol": k, "name": k, "type": t} for k, t in binders.items()],
        "require": [{"text": f"PROP[{pure}]\nLOCAL[]\nSEP[{spatial}]", "exists": []}],
    }


class RelationalEntryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def project(self, code, c, *, types=None, values=None):
        (self.root / "ProofDomain.v").write_text(code)
        rules = Terms(
            {},
            ["ProofDomain"],
            self.root / "main.c",
            SimpleNamespace(qcip_root=bundled_qcip_root(), include_dirs=[self.root]),
            {},
        )
        return lower(c, rules, SimpleNamespace(types=types or {}, values=values or {}))

    def test_constant_post_requires_no_transition(self):
        c = contract("a != 0; " + GUARD + "; b < 7", "store(a, b, signed int)")
        projected, proof = self.project(STATE, c)
        self.assertIn("MonadLib.StateRelMonad.StateRelHoare", proof["definitions"])
        self.assertEqual(proof["values"], {"finish": "fun _ _ => True"})
        part = checked_branch(projected["require"][0])
        self.assertEqual(part.facts, ("a != 0", "b < 7"))
        self.assertEqual(part.atoms, ("store(a, b, signed int)",))
        self.assertEqual(len(checked_branch(c["require"][0]).facts), 3)

    def test_unknown_and_error_semantics_do_not_use_top(self):
        for code in [
            "",
            STATE.replace("StateRelMonad", "MonadErr"),
            STATE + "Definition safeExec := False.",
            STATE + "Definition ATrue := False.",
        ]:
            with self.assertRaises(ValueError):
                self.project(code, contract())
        for guard in [
            GUARD.replace("ATrue", "AFalse"),
            GUARD.replace("transition", "undefined"),
            GUARD + " && a == b",
            GUARD + "; bad(finish)",
        ]:
            with self.assertRaises(ValueError):
                self.project(STATE, contract(guard))
        with self.assertRaises(ValueError):
            self.project(STATE, contract(), values={"finish": "fun _ _ => False"})

    def test_constant_continuation_and_shared_type(self):
        c = contract(
            "safeExec{unit,B}(ATrue{unit}, bind{unit,unit,B}(transition, k), finish)",
            binders={
                "k": "(unit -> program(unit B ))",
                "finish": "(B -> (unit -> Prop))",
            },
            params=("B",),
        )
        projected, proof = self.project(STATE, c, types={"B": "Z"})
        self.assertFalse(projected["type_parameters"])
        self.assertEqual(proof["types"], {"B": "Z"})
        self.assertEqual(proof["values"]["k"], "fun _ _ _ _ => False")
        with self.assertRaises(ValueError):
            self.project(STATE, c, values={"k": "fixed"})

    def test_fixed_post_is_the_same_closed_image(self):
        code = (
            STATE
            + """
Definition choose (xs : list Z) : program unit unit := transition.
"""
        )
        c = contract(
            GUARD.replace("transition", "choose(items)"),
            binders={"finish": "(unit -> (unit -> Prop))", "items": "list(Z)"},
        )
        image = {
            "type": "unit -> unit -> Prop",
            "rocq": "(fun r s => choose (cons 7 (@nil Z)) tt r s)",
        }
        values = {"finish": image, "items": [7]}
        projected, proof = self.project(code, c, values=values)
        self.assertEqual(proof["values"], {"finish": image})
        self.assertEqual(projected["with"], c["with"][1:])
        for changed in (
            {"finish": image},
            dict(values, items=[6]),
            dict(values, finish=dict(image, type="Z -> unit -> Prop")),
            dict(values, finish=dict(image, rocq=image["rocq"].replace("tt", "s"))),
        ):
            with self.assertRaises(ValueError):
                self.project(code, c, values=changed)

    def test_fixed_post_pins_the_same_continuation(self):
        c = contract(
            "safeExec{unit,T}(ATrue{unit}, bind{unit,unit,T}(transition, step), finish)",
            binders={
                "step": "(unit -> program(unit T ))",
                "finish": "(T -> (unit -> Prop))",
            },
            params=("T",),
        )
        identity = r"(fun x => (fun s y t => y = x /\ t = s))"
        step = {"type": "unit -> program unit unit", "rocq": identity}
        image = {
            "type": "unit -> unit -> Prop",
            "rocq": f"(fun r s => Monad.bind (transition) {identity} tt r s)",
        }
        values = {"finish": image, "step": step}
        _, proof = self.project(STATE, c, values=values)
        self.assertEqual(proof["values"], values)
        for other in (
            {"finish": image},
            dict(values, step=dict(step, rocq=identity.replace("t = s", "s = s"))),
            dict(values, finish=dict(image, rocq=image["rocq"].replace("x /", "y /"))),
        ):
            with self.assertRaises(ValueError):
                self.project(STATE, c, values=other)

    def test_unused_storage_relation_has_a_typed_inhabitant(self):
        c = contract(
            "a != 0",
            "trail {U}(relation, a, b, input)",
            {"relation": "(Z -> (U -> Assertion))", "input": "list(U )"},
            ("U",),
        )
        projected, proof = self.project(PARAMETRIC, c)
        self.assertEqual(proof["values"], {"relation": "fun _ _ => emp", "input": []})
        self.assertEqual(proof["types"], {"U": "unit"})
        part = checked_branch(projected["require"][0])
        self.assertEqual(part.facts, ("a != 0", "a == b"))
        self.assertFalse(part.atoms)
        for broken in [
            PARAMETRIC.replace("here = endpt", "here <> endpt"),
            PARAMETRIC.replace("“ here = endpt ”", "“ False ”"),
        ]:
            with self.assertRaises(ValueError):
                self.project(broken, c)
        with self.assertRaises(ValueError):
            self.project(PARAMETRIC, c, values={"input": [1]})
        pins = {
            "input": {"type": "list Z", "value": []},
            "relation": {
                "type": "Z -> Z -> Assertion",
                "rocq": "naive_C_Rules.store_int",
            },
        }
        _, proof = self.project(PARAMETRIC, c, types={"U": "Z"}, values=pins)
        self.assertEqual(proof["values"], pins)
        with self.assertRaises(ValueError):
            self.project(PARAMETRIC, c, types={"U": "unit"}, values=pins)
