"""The array-view search only proposes arguments for a checked entailment."""

import hashlib
import os
import shutil
import subprocess
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from spectest.auto_array_views import _RULES, _merge, proposals, readback
from spectest.auto_bound_entry import _matcher, _store_symbols
from spectest.auto_original_arm import _compile_original
from spectest.auto_decide import (
    _COMMON_TACTICS,
    _TACTICS,
    _audited_program,
    _verified_assumptions,
)

_SOURCE = """
From SimpleC.SL Require Import Mem SeparationLogic ArrayLib.
Module Rows := ArrayLib (Entry).
Definition cell (p: addr) (x: Z) : Assertion :=
  (&((p) # "R" ->ₛ "col") # Int |-> x).
"""
_SIZES = {"width": ("Layout.width", "R", 4)}


class ArrayViewTests(unittest.TestCase):
    def propose(self, source=_SOURCE, sizes=_SIZES, support=_COMMON_TACTICS):
        with TemporaryDirectory() as wd:
            path = Path(wd, "Layout.v")
            data = source.encode()
            path.write_bytes(data)
            manifest = {
                "coq_dependencies": [
                    {
                        "module": "Layout",
                        "staged": str(path),
                        "sha256": hashlib.sha256(data).hexdigest(),
                    }
                ]
            }
            bodies = {
                name: f"emp |-- {name}.full 8 1 (@cons Z 42 nil)"
                for name in ("Rows", "OtherRows")
            }
            return proposals(manifest, bodies, sizes, support)

    def test_only_available_symbols_and_matching_roots(self):
        rules, active = self.propose()
        self.assertEqual(active, {"Rows"})
        self.assertIn("Rows.full", rules)
        for symbol in ("undef_full", "missing_i", "undef_seg_valid", "OtherRows"):
            self.assertNotIn(symbol, rules)

    def test_missing_capabilities_skip_the_route(self):
        empty = ("", set())
        self.assertEqual(self.propose(sizes={}), empty)
        self.assertEqual(self.propose(support=""), empty)
        self.assertEqual(
            self.propose(_SOURCE.replace("ArrayLib (", "UnknownLib (")), empty
        )
        self.assertEqual(self.propose(_SOURCE.replace("SimpleC.SL", "Foo")), empty)
        self.assertEqual(self.propose(_SOURCE + "Module ArrayLib := Shadow."), empty)
        self.assertEqual(
            self.propose(_SOURCE + "Module OtherRows := ArrayLib (Other)."), empty
        )

    def test_slot_and_default_follow_the_signature(self):
        rule = """: forall d n j xs p, 0 <= j < n ->
          elem (p+j) (Znth j xs d) ** Rows.missing_i p j 0 n xs |-- Rows.full p n xs"""
        self.assertIn("A.restore v n i l b", _merge("Rows", "A.restore", rule))
        self.assertFalse(_merge("Rows", "A.restore", rule.replace("Znth j", "Znth k")))

    def test_nonzero_lower_bound_and_exact_coverage(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        source = """From Coq Require Import ZArith Lia.
Local Open Scope Z_scope.
"""
        steps = r"""
Lemma checked_0 : forall x : Z, 0 <= x -> x < 4 -> x <> 2 ->
  True /\ (forall i : Z, 2 <= i < 3 -> x = i) -> False.
Proof. intros. array_refute. Qed.
Goal forall x : Z, 0 <= x -> x < 4 ->
  True /\ (forall i : Z, 2 <= i < 3 -> x = i) -> False.
Proof. intros. Fail solve [array_refute]. Abort.
Goal forall x : Z, 0 <= x -> x < 4 ->
  True /\ (forall i : Z, 2 <= i < 2 -> x = i) -> False.
Proof. intros. Fail solve [array_refute]. Abort.
"""
        split = _COMMON_TACTICS[
            _COMMON_TACTICS.index("Ltac split_index_upto ") : _COMMON_TACTICS.index(
                "Ltac compute_list_argument "
            )
        ]
        rules = split + _RULES.partition("Lemma array_conj")[0]
        with TemporaryDirectory() as wd:
            probe = Path(wd, "ArrayBounds.v")
            probe.write_text(source + rules + steps + "Print Assumptions checked_0.\n")
            out = subprocess.run(
                [compiler, "-q", str(probe)],
                cwd=wd,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn("Closed under the global context", out.stdout)


_HEADER = r"""From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.

Record Triple := BuildTriple { left_slot: Z; center_slot: Z; right_slot: Z }.
Definition sample (x y z: Z) : Triple := BuildTriple x y z.
Fixpoint chain (b: Z) (xs: list Triple) : Assertion :=
  match xs with
  | nil => emp
  | cons h t => (b # Int |-> right_slot h) ** ((b+4) # Int |-> left_slot h) **
        ((b+8) # Int |-> center_slot h) ** chain (b+12) t
  end.
Definition bag_test (seed records:list Triple) : Prop :=
  Zlength seed = 1 /\ Forall (fun h => center_slot h = 14) records /\
  (forall k, 0 <= k < Zlength records ->
     left_slot (Znth k records (sample 0 0 0)) = k+10).
"""
_SRC = r"""(64 # Int |-> 13) ** (68 # Int |-> 10) ** (72 # Int |-> 14) **
  (76 # Int |-> 33) ** (80 # Int |-> 11) ** (84 # Int |-> 14)
|-- EX xs : (@list Triple),
  “ Zlength xs = 2 ” &&
  “ bag_test ((@cons Triple) (sample 30 31 32) ((@nil Triple))) xs ” &&
  chain 64 xs"""
_VARIANTS = {
    "fresh_payload": (True, _SRC),
    "wrong_payload": (False, _SRC.replace("80 # Int |-> 11", "80 # Int |-> 14")),
    "wrong_address": (False, _SRC.replace("80 # Int |-> 11", "88 # Int |-> 11")),
    "uninitialized": (False, _SRC.replace("80 # Int |-> 11", "80 # Int |->_")),
    "excess_frame": (False, _SRC.replace("|--", "** (96 # Int |-> 42) |--")),
    "different_tag": (False, _SRC.replace("80 # Int |->", "80 # Ptr |->")),
    "oversized": (False, _SRC.replace("Zlength xs = 2", "Zlength xs = 1000000000")),
    "right_arm": (True, r"(False) \/ (" + _SRC + ")"),
}


class ReadbackTests(unittest.TestCase):
    def test_readback_requires_evidence_of_shape_and_cells(self):
        for term in ("EX ", "Zlength", "|--", "@cons ", "|->"):
            self.assertEqual(
                readback({"a": _SRC.replace(term, " ")}, _store_symbols()), ("", set())
            )

    @unittest.skipUnless(os.getenv("TESPEC_COQ_INTEGRATION"), "QCP runtime required")
    def test_fields_are_recovered_by_address_and_type(self):
        # Neither successful witness occurs in the printed list literal.
        # Its head only supplies the type and constructor spine.
        raw = (
            _HEADER
            + "".join(
                f"Definition {name} := {body}.\n"
                for name, (_, body) in _VARIANTS.items()
            )
        ).encode()
        manifest = dict(
            files={"goal": "TypedCellTest.v"},
            coq_dependencies=[],
            generated_coq_dependencies=[],
            runtime_dependencies=[],
            qcip_root=os.environ["TESPEC_TEST_RUNTIME"],
        )
        bodies = {k: b for k, (_, b) in _VARIANTS.items()}
        tactic, roots = readback(bodies, _store_symbols())
        self.assertEqual(roots, set(bodies))
        for word in ("sample", "Triple", "bag_test", "chain", "slot h"):
            self.assertNotIn(word, tactic)
        parts = []
        count = 0
        for name, (valid, _) in _VARIANTS.items():
            attempt = "solve [unshelve reconstruct_rows]."
            if valid:
                parts.append(
                    f"Lemma checked_{count} : {name}. Proof. unfold {name}. {attempt} Qed.\n"
                )
                count += 1
            else:
                parts.append(
                    f"Goal {name}. Proof. unfold {name}. Fail {attempt} Abort.\n"
                )
        program = _audited_program(_TACTICS + _matcher() + tactic, parts, count)
        log = _compile_original(manifest, None, raw, program, time.monotonic() + 60)
        allowed = {
            "Coq.Logic.FunctionalExtensionality.functional_extensionality_dep",
            "Coq.Logic.PropExtensionality.propositional_extensionality",
        }
        self.assertLessEqual(set(_verified_assumptions(log, count)), allowed)
