"""Exercise folding on a fresh recursive type with no frontend witness hints."""

import os
import shutil
import subprocess
import time
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from spectest.auto_decide import (
    _batch_program,
    _batch_roots,
    _proof_program,
    _verified_assumptions,
)
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_original_arm import _compile_original
from spectest.core import bundled_qcip_root

_PRELUDE = b"""From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
"""
_LIBRARY = (
    _PRELUDE
    + """
Definition ready (xs : list Z) := 0 < Zlength xs.
Lemma ready_intro : forall xs : list Z, 0 < Zlength xs -> ready xs.
Proof. intros; assumption. Qed.

Inductive model := Empty | Token (v: Z) | Join (l r: model).
Fixpoint holds (p: Z) (m: model) : Assertion :=
  match m with
  | Empty => “ p = 0 ” && emp
  | Token v => “ p <> 0 ” && p # Int |-> v
  | Join left_part right_part => “ p <> 0 ” &&
      EX a b: Z, p # Ptr |-> a ** (p + 4) # Ptr |-> b **
               holds a left_part ** holds b right_part
  end.
Definition covered (p: Z) : Assertion := EX m: model, holds p m.
Definition indirect (p: Z) : Assertion := covered p.

Inductive itinerary := Halt | Visit (tail : itinerary).
Fixpoint follow (stop x: Z) (s: itinerary) : Assertion :=
  match s with
  | Halt => “ x = stop ” && emp
  | Visit suffix => EX y: Z, “ y <> 8 ” && x # Ptr |-> y ** follow stop y suffix
  end.
Definition route (x stop: Z) : Assertion := EX s: itinerary, follow stop x s.
Definition reserve (x: Z) (s: itinerary) : Assertion :=
  match s with Halt => x # Int |-> 1 | Visit _ => “ False ” && emp end.
Definition occupied (x: Z) : Assertion := EX s: itinerary, reserve x s.

Definition shard (a: Z) (xs: list Z) : Assertion := IntArray.full a (Zlength xs) xs.
Global Opaque shard.
Definition mirror (p: Z) (data: list Z) : Assertion :=
  EX a b: Z, EX xs ys: list Z,
    “ data = (xs ++ ys)%list ” &&
    p # Ptr |-> a ** (p + 4) # Ptr |-> b ** shard a (rev xs) ** shard b (rev ys).
""".encode()
)
_SOURCE = (
    _PRELUDE
    + b"""Require Import FoldExample.
Definition branch :=
  (44 # Int |-> -7) ** (80 # Ptr |-> 44) ** (84 # Ptr |-> 96) ** (96 # Int |-> 5).
Definition valid := branch |-- covered 80.
Definition missing := (80 # Ptr |-> 44) ** (84 # Ptr |-> 0) |-- covered 80.
Definition extra := branch ** (128 # Int |-> 3) |-- covered 80.
Definition changed := branch |-- covered 44 ** (96 # Int |-> 7) **
                               (80 # Ptr |-> 44) ** (84 # Ptr |-> 96).
"""
)
_QUERY = {"path": "store(80, 44, PTR)", "goal": "covered(80)"}


def library(folder):
    path = Path(folder) / "FoldExample.v"
    path.write_bytes(_LIBRARY)
    return {
        "files": {"goal": "FoldGoals.v"},
        "coq_dependencies": [
            {
                "module": "FoldExample",
                "source": str(path),
                "staged": str(path),
                "sha256": sha256(_LIBRARY).hexdigest(),
            }
        ],
        "generated_coq_dependencies": [],
        "runtime_dependencies": [],
        "qcip_root": str(bundled_qcip_root()),
    }


class SpatialFoldingTests(unittest.TestCase):
    def test_only_request_search_for_visible_model_and_concrete_cell(self):
        with TemporaryDirectory() as folder:
            manifest = library(folder)
            for query, expected in (
                (_QUERY, True),
                ({"goal": "indirect(80)", "path": "store((76 + 4), 44, PTR)"}, True),
                (dict(_QUERY, path="store(p, x, PTR)"), False),
                (dict(_QUERY, goal="unseen(80)"), False),
            ):
                program = imported_tactics(manifest, _SOURCE, query)
                self.assertEqual("Ltac fold_views" in program, expected)

    def checked_roots(self, roots, source, query, *, program=None):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        with TemporaryDirectory() as folder:
            manifest = library(folder)
            program = program or _proof_program(
                roots,
                structural=True,
                imported=imported_tactics(manifest, source, query),
                raw=source,
            )
            log = _compile_original(
                manifest,
                None,
                source,
                _batch_program(program, roots),
                time.monotonic() + 30,
            )
        _verified_assumptions(log, len(roots))
        return _batch_roots(log, roots)

    def test_shared_conditions_preserve_cells_values_and_read_bounds(self):
        source = _SOURCE + """
From Coq Require Import Sorting.Permutation.
Definition aligned := forall xs : list Z, 0 < Zlength xs ->
    IntArray.seg 16 0 2 xs |-- EX base : Z, EX ys : list Z,
    “ ready ys ” && “ 0 < Zlength ys ” && “ base = 16 ” && IntArray.seg base 0 2 ys.
Definition shifted := forall xs : list Z, 0 < Zlength xs ->
    IntArray.seg 16 0 2 xs |-- EX ys : list Z,
    “ ready ys ” && IntArray.seg 20 0 2 ys.
Definition blocked := forall xs : list Z,
    IntArray.seg 16 0 2 xs |-- EX ys : list Z, “ False ” && IntArray.seg 16 0 2 ys.
Definition uniform := forall xs : list Z, Permutation (4 :: 4 :: nil)%list xs ->
    Znth 0 xs 0 < Znth 1 xs 0 -> False.
Definition outside := forall xs : list Z, Permutation (4 :: 4 :: nil)%list xs ->
    Znth 2 xs 0 < Znth 0 xs 0 -> False.
Definition mixed := forall xs : list Z, Permutation (3 :: 4 :: nil)%list xs ->
    Znth 0 xs 0 < Znth 1 xs 0 -> False.
""".encode()
        roots = ["aligned", "shifted", "blocked", "uniform", "outside", "mixed"]
        query = {"path": "", "goal": "EX ys, ready(ys)"}
        self.assertEqual(self.checked_roots(roots, source, query), ["aligned", "uniform"])

    def test_whole_heap_and_scalar_obligations_survive_narrowing(self):
        roots = ["valid", "missing", "extra", "changed"]
        self.assertEqual(self.checked_roots(roots, _SOURCE, _QUERY), ["valid"])

    def test_symbolic_fields_and_list_cuts_share_one_spatial_assignment(self):
        from spectest.auto_decide import _TACTICS, _audited_program

        # The data expression is built at 3 + 1. The two opaque regions
        # require a 2 + 2 cut and occur in the opposite order in the heap.
        def assemble(name, offset=4, item=1):
            return f"""
Definition {name} := forall p a b : Z,
    shard b (8 :: 7 :: nil) ** (p + {offset}) # Ptr |-> b **
    shard a (2 :: {item} :: nil) ** p # Ptr |-> a
  |-- mirror p (rev (7 :: 2 :: 1 :: nil) ++ 8 :: nil)%list.
"""

        source = _SOURCE + (
            assemble("assembled")
            + assemble("shifted", offset=8)
            + assemble("changed_item", item=0)
            + """
Definition exposed := forall p data, mirror p data |--
  EX b a: Z, EX ys xs: list Z,
    shard b ys ** (p + 4) # Ptr |-> b ** shard a xs ** p # Ptr |-> a.
Definition reordered := forall p data, mirror p data |--
  EX b a: Z, EX ys xs: list Z,
    “ data = (xs ++ ys)%list ” &&
    shard b (rev ys) ** (p + 4) # Ptr |-> b ** shard a (rev xs) ** p # Ptr |-> a.
Definition reused := forall p data, mirror p data |--
  EX b a: Z, EX ys xs: list Z,
    shard b ys ** (p + 4) # Ptr |-> b ** shard a xs ** p # Ptr |-> a ** shard a xs.
"""
        ).encode()
        roots = ["assembled", "exposed", "reordered", "shifted", "changed_item", "reused"]
        query = {"path": "shard(a,xs) store(p,a,PTR)", "goal": "mirror(p,data)"}
        with TemporaryDirectory() as folder:
            imported = imported_tactics(library(folder), source, query)
        # Isolate the resource rule from the rest of the proof search.
        program = _audited_program(
            _TACTICS + imported,
            [
                f"Lemma checked_{i} : {root}.\nProof. unfold {root}. imported_resource. Qed.\n"
                for i, root in enumerate(roots)
            ],
            len(roots),
        )
        self.assertEqual(self.checked_roots(roots, source, query, program=program), roots[:3])

    def test_partial_observation_still_requires_disjoint_ownership_and_values(self):
        source = _SOURCE + b"""
Definition partial := branch ** (128 # Int |-> 3) |-- TT ** covered 80.
Definition exact := branch |-- TT ** covered 80.
Definition reused := branch |-- TT ** covered 80 ** (44 # Int |-> -7).
Definition incomplete := (80 # Ptr |-> 44) ** (84 # Ptr |-> 0) |-- TT ** covered 80.
Definition wrong := branch |-- TT ** covered 44 ** (96 # Int |-> 7).
"""
        roots = ["partial", "exact", "reused", "incomplete", "wrong"]
        self.assertEqual(self.checked_roots(roots, source, _QUERY), roots[:2])

    def test_frame_strengthening_is_covariant_and_preserves_witness_scope(self):
        from spectest.auto_decide import _COMMON_TACTICS, _audited_program
        from spectest.auto_spatial_folding import frame_rules

        source = _SOURCE + r"""
Definition framed_choice := False \/ (forall v : Z, (44 # Int |-> v) |--
  (EX w : Z, “ w = v ” && (naive_C_Rules.truep ** (44 # Int |-> w))) ||
  (naive_C_Rules.truep ** (44 # Int |-> 0))).
Definition negative := naive_C_Rules.truep ** branch |-- branch.
Definition mismatch := branch |-- naive_C_Rules.truep ** (44 # Int |-> 9).
""".encode()
        # Require a nontrivial strengthening and replay the result as a
        # closed proof. Neither a negative occurrence nor a changed payload
        # can be justified by stripping a frame.
        roots = ["framed_choice", "negative", "mismatch"]
        program = _audited_program(
            _COMMON_TACTICS + frame_rules(source),
            [
                f"Lemma checked_{i} : {name}.\nProof. unfold {name}. "
                f"progress exact_footprint. {check}. Qed.\n"
                for i, (name, check) in enumerate(zip(roots, [
                    "right; intros v m H; left; exists v; split; [reflexivity|exact H]",
                    "reflexivity",
                    "reflexivity",
                ]))
            ],
            len(roots),
        )
        self.assertEqual(
            self.checked_roots(roots, source, {}, program=program), ["framed_choice"]
        )

    def test_emptiness_requires_a_forced_base_and_an_empty_base_heap(self):
        source = _SOURCE + rb"""
Definition forced := False \/ (forall k : Z, k = 8 -> route k k |-- TT && emp).
Definition direct := route 8 8 |-- emp.
Definition open_route := route 12 12 |-- TT && emp.
Definition framed := route 8 8 ** (24 # Int |-> 0) |-- TT && emp.
Definition nonempty_base := occupied 16 |-- TT && emp.
"""
        # Fixing the first parameter of follow to 8 contradicts every Visit.
        # At 12 even the one-step itinerary Visit Halt is possible.
        roots = ["forced", "direct", "open_route", "framed", "nonempty_base"]
        query = {"path": "route(x, k)", "goal": "emp"}
        self.assertEqual(self.checked_roots(roots, source, query), ["forced", "direct"])

    def test_seed_matches_only_a_compatible_index_and_heap(self):
        from spectest.auto_decide import _TACTICS, _audited_program

        # A neutral itinerary and the closed side of the equation supply
        # the first two witnesses. The pointer cell alone fixes the third.
        def target(name, equation="m = Token 9", addr=24, fragment="follow p p s"):
            return f"""
Definition {name} :=
    (64 # Ptr |-> {addr}) ** (24 # Int |-> 9) |--
    EX s : itinerary, EX m : model, EX p : Z,
      “ {equation} ” && (64 # Ptr |-> p) ** {fragment} ** holds p m ** route 8 8.
"""

        source = _SOURCE + (
            target("seeded")
            + target("reversed", equation="Token 9 = m")
            + target("wrong_token", equation="m = Token 7")
            + target("wrong_pointer", addr=28)
            + target("occupied_base", fragment="reserve 8 s")
            + target("aliased", fragment="follow p p s ** holds p m")
        ).encode()
        roots = ["seeded", "reversed", "wrong_token", "wrong_pointer", "occupied_base", "aliased"]
        query = {
            "path": "store(64, 24, PTR) store(24, 9, Int)",
            "goal": "EX s m p, m == Token(9) follow(p,p,s) holds(p,m) route(8,8)",
        }
        with TemporaryDirectory() as folder:
            imported = imported_tactics(library(folder), source, query)
        self.assertIn("seed_model", imported.partition("Ltac expand_target :=")[2])
        program = _audited_program(
            _TACTICS + imported,
            [
                f"Lemma checked_{i} : {name}.\nProof. unfold {name}. seed_model. Qed.\n"
                for i, name in enumerate(roots)
            ],
            len(roots),
        )
        self.assertEqual(self.checked_roots(roots, source, query, program=program), roots[:2])


if __name__ == "__main__":
    unittest.main()
