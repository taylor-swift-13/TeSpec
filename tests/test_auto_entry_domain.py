"""Reject a C input only after ruling out every compatible logical word."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from hashlib import sha256
from pathlib import Path

from spectest.auto_entry_domain import _shape, refute_input
from spectest.concrete_memory import Memory
from spectest.core import bundled_qcip_root
from spectest.heap_encoding import Unsupported

_GOAL = r"""From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.

Definition contains_mark (xs : list Z) :=
  exists l r : list Z, xs = (l ++ (8 :: nil) ++ r)%list.

Definition read_precondition_wit_1 :=
exists (payload: (@list Z)) ,
exists (n: Z) ,
exists (p: Z) ,
~ ((  “ (p = 1024) ”
  &&  “ (payload = (9 :: nil)%list) ”
  &&  “ (n = 1) ”
  &&  “ (Zlength payload = n) ”
  &&  “ (contains_mark payload) ”
  &&  “ forall k : Z, (0 <= k < n) -> Znth k payload 13 <> 7 ”
  &&  (ShortArray.full p (n + 1) (payload ++ 7 :: nil)%list)) |-- “ False ”).

Module Type VC_Correct.
Axiom proof_of_read_precondition_wit_1 : read_precondition_wit_1.
End VC_Correct.
"""


class DomainTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def observation(self, values, source=_GOAL, *, dependencies=()):
        mem = Memory.from_binding(
            32,
            [
                {"address": 1024 + 2 * i, "type": "short", "value": x}
                for i, x in enumerate(values)
            ],
        )
        layout = {"architecture_bits": 32}
        goal = self.root / "input_goal.v"
        goal.write_text(source)
        manifest = {
            "files": {"goal": str(goal)},
            "immutable_sha256": {"goal": sha256(goal.read_bytes()).hexdigest()},
            "target_layout": layout,
            "coq_dependencies": list(dependencies),
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }
        saved = self.root / "manifest.json"
        saved.write_text(json.dumps(manifest))
        return {
            "arguments": {"p": 1024},
            "bindings": {"payload": [9], "n": 1},
            "generated_inputs": ["payload", "n"],
            "preconditions": [{"goal": "read_precondition_wit_1", "status": "UNKNOWN"}],
            "target_layout": layout,
            "memory_search": {"fixed": True, "plan": mem.receipt()},
            "vc": dict(manifest, manifest=str(saved)),
        }, mem

    def test_snapshot_and_specialization_must_agree(self):
        case, mem = self.observation([9, 7])
        self.assertEqual(_shape(case, mem)[:2], ("ShortArray", 1024))
        for updates in (
            {"arguments": {"p": 1026}},
            {"entry_scope": {"a": ["Q"]}},
            {"generated_inputs": ["payload", "p"]},
            {"type_bindings": {"t": "Z"}},
            {"target_layout": {"architecture_bits": 64}},
        ):
            self.assertIsNone(_shape({**case, **updates}, mem))
        mem.cells[1026] = ("short", 8)
        self.assertIsNone(_shape(case, mem))
        for values in ([], [None], [9, None]):
            self.assertIsNone(_shape(*self.observation(values)))
        for src in (
            _GOAL.replace("ShortArray.full", "CharArray.full"),
            _GOAL.replace("n = 1", "payload = nil"),
            _GOAL.replace("p = 1024", "n = 1"),
        ):
            self.assertIsNone(_shape(*self.observation([9, 7], src)))

    def test_changed_obligation_is_not_replayed(self):
        case, mem = self.observation([9, 7])
        Path(case["vc"]["files"]["goal"]).write_text(_GOAL.replace("8 ::", "9 ::"))
        with self.assertRaises(Unsupported):
            _shape(case, mem)

    def require_coqc(self):
        coqc = shutil.which(os.environ.get("COQC", "coqc"))
        if not coqc or "version 8.20.1" not in subprocess.check_output(
            [coqc, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")

    def test_imported_notation_cannot_change_an_observed_cell(self):
        self.require_coqc()
        library = self.root / "AlternateLists.v"
        library.write_text(
            "From Coq Require Import ZArith List.\n"
            'Notation "x :: y" := (@cons Z (Z.succ x) y) '
            "(at level 60, right associativity) : list_scope.\n"
        )
        dep = {
            "module": library.stem,
            "staged": str(library),
            "source": str(library),
            "sha256": sha256(library.read_bytes()).hexdigest(),
        }
        # The printer uses constructors for the candidate. Only an observation
        # printed with infix notation would turn the legal input [8] into [9].
        source = (
            _GOAL.replace(
                "Import naive_C_Rules.",
                "Import naive_C_Rules.\nRequire Import AlternateLists.",
            )
            .replace("(9 :: nil)%list", "(@cons Z 9 (@nil Z))")
            .replace("contains_mark payload", "n = 1")
            .replace("Znth k payload 13 <> 7", "Znth k payload 13 = 8")
            .replace("(n + 1) (payload ++ 7 :: nil)%list", "n payload")
        )

        def prove(value):
            case, mem = self.observation([value], source, dependencies=[dep])
            return refute_input(case, mem, time.monotonic() + 20)

        with self.assertRaises(subprocess.CalledProcessError):
            prove(8)
        self.assertEqual(prove(9)["entry_decision"], "UNSAT")

    def test_bad_candidate_compatible_alternative_and_nonzero_delimiter(self):
        self.require_coqc()

        def prove(data, src=_GOAL):
            return refute_input(*self.observation(data, src), time.monotonic() + 20)

        # The fourth element belongs to the frame, outside the terminated word.
        result = prove([9, 4, 7, 8])
        self.assertEqual(result["certificate"], "KERNEL_CHECKED")
        self.assertEqual(result["entry_decision"], "UNSAT")
        # The synthesized binding [9] continues to fail in all variants.
        # A shorter observation or a removed guard may admit another word.
        for values, src in (
            ([8, 7], _GOAL),
            ([9], _GOAL),
            ([9, 7, 8, 7], _GOAL.replace("Znth k payload 13 <> 7", "True")),
        ):
            with (
                self.subTest(values=values),
                self.assertRaises(subprocess.CalledProcessError),
            ):
                prove(values, src)
