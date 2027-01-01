"""Imported spatial laws must preserve the frame and prove every side condition."""

import os
import shutil
import subprocess
import time
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from spectest.auto_decide import (
    _TACTICS,
    _audited_program,
    _batch_program,
    _batch_roots,
    _verified_assumptions,
)
from spectest.auto_imported_facts import _module_index, imported_tactics
from spectest.auto_original_arm import _compile_original
from spectest.auto_spatial_rules import _laws, _resources
from spectest.core import bundled_qcip_root

_HEADER = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.
"""
_LIBRARY = (
    _HEADER
    + """
Definition tag (x y : Z) : Assertion := x # Int |-> y.
Lemma reveal : forall x y, x <> 0 -> tag x y |-- EX z : Z, “ z = y ” && tag x z.
Proof. intros. Exists y. entailer!. Qed.
Module Helpers.
  Lemma inaccessible : forall x y, tag x y |-- tag x y.
  Proof. reflexivity. Qed.
End Helpers.
Lemma pair : forall x y a b, x < a ->
  tag x y ** tag a b |-- EX v : Z, “ v = y ” && (tag x v ** tag a b).
Proof. intros. Exists y. entailer!. Qed.
Definition both (p q : Assertion) := p ** q.
Definition bundle (p : Assertion) := p.
Definition packet (a : Z) (p : Assertion) : Assertion :=
  EX b : Z, (a # Ptr |-> b) ** bundle p.
Lemma pack : forall x y z w, x > 4 ->
  (x # Int |-> y) ** (z # Ptr |-> w) |--
  bundle (both (x # Int |-> y) (z # Ptr |-> w)).
Proof. intros. reflexivity. Qed.
Lemma splice : forall p q, bundle p ** bundle q |-- bundle (both p q).
Proof. intros. reflexivity. Qed.
Global Opaque bundle.
Definition mark (v i : Z) := v = i.
Lemma advance : forall v i, mark v i -> mark (v + 1) (i + 1).
Proof. unfold mark. intros. lia. Qed.
Global Opaque mark.
"""
).encode()
_SOURCE = (
    _HEADER
    + """
Require Import Views.
Definition revealed := tag 8 3 |-- EX y : Z, “ y = 3 ” && tag 8 y.
Definition stale := tag 8 3 |-- EX y : Z, “ y = 4 ” && tag 8 y.
Definition framed :=
  tag 8 3 ** (20 # Int |-> 6) ** tag 12 4
  |-- EX z : Z, “ z = 3 ” && (tag 8 z ** tag 12 4 ** (20 # Int |-> 6)).
Definition wrong_frame :=
  tag 8 3 ** (20 # Int |-> 6) ** tag 12 4
  |-- EX z : Z, “ z = 3 ” && (tag 8 z ** tag 12 4 ** (20 # Int |-> 7)).
Definition duplicated :=
  tag 8 3 |-- EX z : Z, “ z = 3 ” && (tag 8 z ** tag 8 3).
Definition carried := (20 # Int |-> 6).
Definition folded :=
  (8 # Int |-> 1) ** (12 # Ptr |-> 24) ** (16 # Ptr |-> 4) ** bundle carried
  |-- packet 16 (both (both (8 # Int |-> 1) (12 # Ptr |-> 24)) carried).
Definition denied :=
  (4 # Int |-> 1) ** (12 # Ptr |-> 24) ** (16 # Ptr |-> 4) ** bundle carried
  |-- packet 16 (both (both (4 # Int |-> 1) (12 # Ptr |-> 24)) carried).
Definition dropped :=
  (8 # Int |-> 1) ** (12 # Ptr |-> 24) ** (16 # Ptr |-> 4) ** bundle carried
  |-- packet 16 (both (8 # Int |-> 1) (12 # Ptr |-> 24)).
Definition projected := False \\/ (forall v i, mark v i -> 0 <= i ->
  TT && emp |-- EX k : Z, “ 0 <= k ” && “ mark v k ” && “ mark (v + 1) (i + 1) ” && emp).
Definition inconsistent := forall v i, mark v i ->
  TT && emp |-- EX k : Z, “ k <> i ” && “ mark v k ” && emp.
Definition missing := forall v i, mark v i ->
  TT && emp |-- “ mark v i ” && (8 # Int |-> 1).
Definition retained := forall v i, mark v i ->
  (8 # Int |-> 1) |-- “ mark v i ” && emp.
"""
).encode()


class ImportedSpatialRules(unittest.TestCase):
    def test_rules_need_applicable_heads_and_unambiguous_conclusions(self):
        laws = [
            ("M.see", ": forall x, U x |-- EX y, U y"),
            ("M.bad", ": forall x, U x |-- EX y, U y || emp"),
            ("M.fold", ": forall i j, (i # Int |-> 1) ** (j # Int |-> 2) |-- U i"),
            ("M.link", ": forall x y, U x ** U y |-- U (f x y)"),
        ]
        hints = {"path": "U(x) store(x,v,Int)", "goal": "EX y U(y)"}
        resources = _resources(_laws(laws), hints, True)
        self.assertIn("resource_open M.see", resources)
        self.assertNotIn("M.bad", resources)
        self.assertIn("resource_join M.link", resources)
        self.assertNotIn("M.link", _resources(_laws(laws), hints, False))
        self.assertNotIn("M.fold", _resources(_laws(laws[:-1]), hints, True))
        self.assertFalse(_resources(_laws(laws), dict(hints, path="V(x)"), True))

    def test_only_top_level_rules_and_exports_are_suggested(self):
        source = b"""
        Require Export Public.
        Lemma visible : True. Proof. exact I. Qed.
        Module Type M'. Module Inner. Require Export Private.
        Lemma shadowed : True. End Inner. End M'.
        Module Alias := M.
        Lemma last : True. Proof. exact I. Qed.
        """
        _, facts, exports, _ = _module_index(source)
        self.assertEqual([name for name, _, _ in facts], ["visible", "last"])
        self.assertEqual(exports, ("Public",))
        self.assertEqual(_module_index(source.replace(b"End M'.", b""))[1], ())

    def test_frozen_law_application(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "Views.v"
            path.write_bytes(_LIBRARY)
            manifest = {
                "files": {"goal": "Goals.v"},
                "coq_dependencies": [
                    {
                        "module": "Views",
                        "source": str(path),
                        "staged": str(path),
                        "sha256": sha256(_LIBRARY).hexdigest(),
                    }
                ],
                "generated_coq_dependencies": [],
                "runtime_dependencies": [],
                "qcip_root": str(bundled_qcip_root()),
            }
            spatial = ["revealed", "stale", "folded", "denied", "dropped"]
            pure = ["projected", "inconsistent", "missing", "retained"]
            framed = ["framed", "wrong_frame", "duplicated"]
            roots = spatial + pure + framed
            hints = {
                "path": "tag(x,y) bundle(p) store(x,y,Int)",
                "goal": "EX y tag(x,y) packet(a,p) mark(v,i)",
            }
            imported = imported_tactics(manifest, _SOURCE, hints)
            self.assertIn("view_match Views.pair", imported)
            self.assertNotIn("Views.inaccessible", imported)
            self.assertIn("resource_open Views.reveal", imported)
            self.assertIn("resource_pack Views.pack", imported)
            self.assertIn("resource_join Views.splice", imported)
            self.assertNotIn(
                "imported_resource",
                imported_tactics(
                    manifest, _SOURCE, {"path": "absent(x)", "goal": "EX y tag(x,y)"}
                ),
            )
            lemmas = []
            for i, root in enumerate(roots):
                check = "imported_resource" if root in spatial else "unshelve pure_tail"
                if root in framed:
                    check = "imported_chain"
                lemmas.append(f"Lemma checked_{i} : {root}.\nProof. unfold {root}. {check}. Qed.\n")
            program = _audited_program(_TACTICS + imported, lemmas, len(roots))
            log = _compile_original(
                manifest,
                None,
                _SOURCE,
                _batch_program(program, roots),
                time.monotonic() + 30,
            )
            self.assertEqual(_batch_roots(log, roots), ["revealed", "folded", "projected", "framed"])
            _verified_assumptions(log, len(roots))
