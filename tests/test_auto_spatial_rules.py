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
from spectest.auto_spatial_rules import _chains, _laws, _resources, _view_hints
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

    def test_inversion_requires_same_prefix_and_a_compound_witness(self):
        path = "SEP[edge(p, offset(i, j), s); store(p, x, PTR)]"
        goal = "EX n m \nPROP[] SEP[edge(p, offset(i, j), node{Z}(n, m))]"
        self.assertEqual(_view_hints(path, goal), (True, False))
        for other in (
            goal.replace("edge(p", "edge(q"),
            goal.replace("offset(i, j)", "offset(j, i)"),
            goal.replace("node{Z}(n, m)", "n"),
            goal.replace("node{Z}(n, m)", "node{Z}(x, y)"),
            goal.replace("EX n m", ""),
        ):
            self.assertEqual(_view_hints(path, other), (False, False))
        self.assertEqual(_view_hints(path.replace(", s)", ", leaf(x))"), goal), (False, False))
        self.assertEqual(_view_hints(path, "SEP[pair(p, s)]"), (False, True))
        self.assertEqual(_view_hints("PROP[edge(p,s)] SEP[store(p,x,PTR)]", goal), (False, False))

    def test_inversion_follows_existing_spatial_cuts(self):
        facts = [("M.open", ": forall p s, tagged p s |-- EX x, tagged p x")]
        hints = {"path": "SEP[tagged(p, s)]", "goal": "EX x \nSEP[tagged(p, used(x))]"}
        plan = _chains(tuple(_laws(facts)), hints, fold=False, runtime=(), lemmas=facts)
        self.assertLess(plan.index("view_match M.open"), plan.index("view_indices; view_finish"))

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

    def views(self, folder, library):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        path = Path(folder) / "Views.v"
        path.write_bytes(library)
        return {
            "files": {"goal": "Goals.v"},
            "coq_dependencies": [
                {
                    "module": "Views",
                    "source": str(path),
                    "staged": str(path),
                    "sha256": sha256(library).hexdigest(),
                }
            ],
            "generated_coq_dependencies": [],
            "runtime_dependencies": [],
            "qcip_root": str(bundled_qcip_root()),
        }

    def test_frozen_law_application(self):
        with TemporaryDirectory() as folder:
            manifest = self.views(folder, _LIBRARY)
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

    def add_state_library(self, manifest):
        module = "MonadLib.StateRelMonad.StateRelMonad"
        src = bundled_qcip_root() / "SeparationLogic" / Path(*module.split(".")).with_suffix(".v")
        obj = src.with_suffix(".vo")
        manifest["runtime_dependencies"].append({
            "module": module, "source": str(src), "sha256": sha256(src.read_bytes()).hexdigest(),
            "compiled": str(obj), "compiled_sha256": sha256(obj.read_bytes()).hexdigest(),
        })

    def test_state_transition_and_opaque_join_share_the_witness(self):
        library = _HEADER + """
Definition slot (p n : Z) := p # Int |-> n.
Definition block (p n : Z) := slot p n ** slot (p + 4) n.
Lemma pack_slots : forall p n, slot p n ** slot (p + 4) n |-- block p n.
Proof. reflexivity. Qed.
Global Opaque block.
"""
        header = _HEADER + """
Require Import Views MonadLib.StateRelMonad.StateRelMonad.
Import MonadNotation.
Local Open Scope monad.
Definition shift (s : Z * Z) : MONAD (CntOrBrk (Z * Z) Z) :=
  let '(i, n) := s in
  choice (test' (0 < i);; return (by_continue (0, n + i)))
         (test' (i <= 0);; return (by_break n)).
Definition run i n := repeat_break shift (i, n).
"""
        targets = {
            "advance": ("0 < i", "n + i", "run 0 w", "X", "block p w"),
            "finish": ("i <= 0", "n", "return w", "X", "block p w"),
            "bad_guard": ("i < 0", "n + i", "run 0 w", "X", "block p w"),
            "bad_value": ("0 < i", "n + 1 + i", "run 0 w", "X", "block p w"),
            "bad_post": ("i <= 0", "n", "return w", "Y", "block p w"),
            "bad_frame": ("i <= 0", "n", "return w", "X", "block p w ** slot p w"),
        }
        source = header + "".join(
            f"""Definition {name} := forall (X Y : Z -> unit -> Prop) (p i n : Z),
              {guard} -> safeExec ATrue (run i n) X ->
              slot p ({v}) ** slot (p + 4) ({v}) |--
              EX w : Z, “ safeExec ATrue ({step}) {post} ” && ({heap}).
"""
            for name, (guard, v, step, post, heap) in targets.items()
        )
        hints = {"path": "safeExec{unit,Z}(P,h,X) slot(p,v)", "goal": "EX w safeExec(P,c,X) block(p,w)"}
        with TemporaryDirectory() as folder:
            manifest = self.views(folder, library.encode())
            raw = source.encode()
            self.assertNotIn("safe_loop_step", imported_tactics(manifest, raw, hints))
            self.add_state_library(manifest)
            imported = imported_tactics(manifest, raw, hints)
            self.assertIn("view_match Views.pack_slots", imported)
            self.assertIn("safe_loop_step", imported)
            checked = self.checked_chain(manifest, raw, imported, list(targets))
            self.assertEqual(checked, ["advance", "finish"])

    def checked_chain(self, manifest, raw, imported, roots, *, tactic="imported_chain"):
        lemmas = [
            f"Lemma checked_{i} : {name}.\nProof. unfold {name}. {tactic}. Qed.\n"
            for i, name in enumerate(roots)
        ]
        program = _audited_program(_TACTICS + imported, lemmas, len(roots))
        log = _compile_original(
            manifest, None, raw, _batch_program(program, roots), time.monotonic() + 30
        )
        _verified_assumptions(log, len(roots))
        return _batch_roots(log, roots)

    def test_fold_preimage_must_hold_for_every_step_and_keep_the_heap(self):
        library = _LIBRARY + r"""
Inductive color := blank | blue (c : color) | orange (c : color).
Fixpoint paint (keys : list bool) (c : color) : color :=
  match keys with
  | nil => c
  | true :: ks => paint ks (blue c)
  | false :: ks => paint ks (orange c)
  end.
Fixpoint reset (keys : list bool) (c : color) : color :=
  match keys with
  | nil => c
  | true :: ks => reset ks (blue c)
  | false :: _ => blank
  end.
""".encode()
        roots = ["empty_left", "empty_right", "reset_step", "wrong_slot"]
        equations = ["blank = paint ks c", "paint ks c = blank", "blank = reset ks c",
                     "blank = paint ks c"]
        raw = (_HEADER + "Require Import Views.\n" + "".join(
            f"Definition {name} := forall (ks : list bool) (c : color) (H : {eq}), "
            "8 # Int |-> 7 |-- EX v : Z, “ ks = nil ” && “ c = blank ” && "
            f"“ v = {value} ” && 8 # Int |-> v.\n"
            for name, eq, value in zip(roots, equations, [7, 7, 7, 8])
        )).encode()
        hints = {"path": "packet(x,p) paint(ks,c) == blank",
                 "goal": "EX z paint(ks,z) == blank"}
        with TemporaryDirectory() as folder:
            manifest = self.views(folder, library)
            manifest["qcip_root"] = os.environ.get("TESPEC_TEST_RUNTIME") or manifest["qcip_root"]
            imported = imported_tactics(manifest, raw, hints)
            self.assertIn("Ltac fold_preimage", imported)
            self.assertEqual(
                self.checked_chain(manifest, raw, imported, roots, tactic="fold_preimage"),
                roots[:2],
            )
            hints["goal"] = "EX z paint(other,z) == blank"
            self.assertNotIn("Ltac fold_preimage", imported_tactics(manifest, raw, hints))

    def test_shared_witness_preserves_only_provably_unchanged_updates(self):
        library = _LIBRARY + (
            r"""
Definition edit (xs : list Z) (i j : Z) :=
  replace_Znth i (Znth j xs 0) (replace_Znth j (Znth i xs 0) xs).
Definition tracked (P : list Z -> Prop) xs := True /\ P xs.
"""
        ).encode()
        targets = {
            "unchanged": ("2", "3"),
            "unfixed": ("3", "3"),
            "altered": ("2", "4"),
        }
        raw = (_HEADER + "Require Import Views.\n" + "".join(
            f"""Definition {name} := forall (xs : list Z) (i : Z) (P Q : list Z -> Prop),
              2 <= i -> i <= {limit} -> tracked P xs -> Q (edit xs i 2) ->
              tag 8 3 |-- EX w : list Z, “ Q w ” && “ P w ” && tag 8 {value}.
"""
            for name, (limit, value) in targets.items()
        )).encode()
        with TemporaryDirectory() as folder:
            manifest = self.views(folder, library)
            imported = imported_tactics(manifest, raw, {"goal": "EX w Q(w) P(w) tag(8,v)"})
            checked = self.checked_chain(
                manifest, raw, imported, list(targets), tactic="unshelve close_aligned"
            )
            self.assertEqual(checked, ["unchanged"])

    def test_projection_retains_the_hidden_index_and_the_frame(self):
        library = _HEADER + """
Definition payload (p : Z) (s : Z * Z) :=
  (p # Int |-> (fst s)) ** ((p + 4) # Int |-> (snd s)).
Definition link (h p : Z) := h # Ptr |-> p.
Lemma pack : forall p u v, (p # Int |-> u) ** ((p + 4) # Int |-> v) |-- payload p (u,v).
Proof. reflexivity. Qed.
Lemma project : forall h p s, link h p ** payload p s |--
  EX q : Z, (h # Ptr |-> q) ** payload q s.
Proof. intros. Exists p. reflexivity. Qed.
Global Opaque payload link.
Definition represented (p u : Z) :=
  EX s : Z * Z, “ exists v, s = (u,v) ” && payload p s.
"""
        # The frame includes a second payload which must not be used as
        # evidence for the abstract state of the newly packed cells.
        def target(name, fact="(u,v) = (6,8)", value="6", frame="payload 40 (1,2)"):
            return f"""
Definition {name} := forall u v : Z, {fact} ->
  link 4 16 ** (16 # Int |-> u) ** ((16 + 4) # Int |-> v) ** payload 40 (1,2) |--
  EX p : Z, (4 # Ptr |-> p) ** represented p {value} ** {frame}.
"""

        source = (
            _HEADER + "Require Import Views.\n"
            + target("projected")
            + target("direct", fact="True", value="u")
            + target("wrong_index", value="1")
            + target("unconstrained", fact="True")
            + target("wrong_frame", frame="payload 40 (1,3)")
            + target("dropped", frame="emp")
            + target("duplicate", frame="payload 40 (1,2) ** payload p (6,8)")
        ).encode()
        roots = [
            "projected", "direct", "wrong_index", "unconstrained", "wrong_frame", "dropped", "duplicate"
        ]
        hints = {
            "path": "link(h,p) store(p,u,Int) store(p+4,v,Int) payload(q,s)",
            "goal": "EX p, store(4,p,PTR) represented(p,u) payload(q,s)",
        }
        with TemporaryDirectory() as folder:
            manifest = self.views(folder, library.encode())
            imported = imported_tactics(manifest, source, hints)
            self.assertIn("view_representation", imported.partition("Ltac imported_chain :=")[2])
            self.assertEqual(self.checked_chain(manifest, source, imported, roots), ["projected", "direct"])

    def test_equational_step_checks_composite_continuations(self):
        library = _HEADER + """
Require Import MonadLib.StateRelMonad.StateRelMonad SetsClass.SetsClass.
Import SetsNotation MonadNotation.
Local Open Scope sets.
Local Open Scope monad.
Definition toggle (b : bool) : MONAD bool := return (negb b).
Definition keep (b : bool) : MONAD bool := return b.
Definition step (f : bool -> MONAD bool) (b : bool) : MONAD bool :=
  if b then Monad.bind (f false) toggle else return true.
Definition machine (b : bool) : MONAD bool :=
  if b then Monad.bind (return true) toggle else return true.
Lemma unroll : machine == step machine.
Proof. intros b. destruct b; reflexivity. Qed.
Global Opaque machine.
Definition dispatch (_ : bool -> MONAD bool) (b : bool) : MONAD bool :=
  Monad.bind (machine b) toggle.
Definition composed (b : bool) := dispatch machine b.
Lemma expand : composed == dispatch composed.
Proof. reflexivity. Qed.
Global Opaque composed.
Definition guarded (p : Z) (b : bool) : Assertion :=
  if b then (p # Int |-> 1) else (“ p = 0 ” && emp).
"""
        targets = {
            "cancel_pair": ("Monad.bind (run true) toggle", "run false", "X"),
            "base_case": ("run false", "return true", "X"),
            "bad_composition": ("Monad.bind (run true) keep", "run false", "X"),
            "bad_value": ("run false", "return false", "X"),
            "bad_post": ("Monad.bind (run true) toggle", "run false", "Y"),
        }
        source = _HEADER + """
Require Import Views MonadLib.StateRelMonad.StateRelMonad.
Import MonadNotation.
Local Open Scope monad.
Definition run b := machine b.
Definition graph := TT && emp |--
  “ safeExec ATrue (run true) (fun x s => run true tt x s) ” && emp.
Definition bad_graph := TT && emp |--
  “ safeExec ATrue (run true) (fun x s => False) ” && emp.
Definition graph_step := TT && emp |--
  “ safeExec ATrue (return false) (fun x s => composed false tt x s) ” && emp.
Definition indirect_graph := TT && emp |--
  “ safeExec ATrue (return false) (fun x s => Monad.bind (composed false) keep tt x s) ” && emp.
Definition wrong_graph := TT && emp |--
  “ safeExec ATrue (return true) (fun x s => composed false tt x s) ” && emp.
Definition wrong_bind := TT && emp |--
  “ safeExec ATrue (return false) (fun x s => Monad.bind (composed false) toggle tt x s) ” && emp.
Definition guarded_step := forall (X : bool -> unit -> Prop) (p : Z) (b : bool),
  p <> 0 -> safeExec ATrue (return b) X -> guarded p b |--
  EX k : bool, “ safeExec ATrue (return true) X ” && guarded p k.
Definition missing_guard := forall (X : bool -> unit -> Prop) (p : Z) (b : bool),
  safeExec ATrue (return b) X -> guarded p b |--
  EX k : bool, “ safeExec ATrue (return true) X ” && guarded p k.
Definition same_return := forall (X : bool -> unit -> Prop) (x : bool),
  safeExec ATrue (return x) X -> TT && emp |--
  “ safeExec ATrue (fun s y t => y = x /\\ t = s) X ” && emp.
Definition changed_return := forall (X : bool -> unit -> Prop) (x : bool),
  safeExec ATrue (return x) X -> TT && emp |--
  “ safeExec ATrue (fun s y t => y = negb x /\\ t = s) X ” && emp.
""" + "".join(
            f"""Definition {name} := forall X Y : bool -> unit -> Prop,
              safeExec ATrue ({src}) X ->
              TT && emp |-- “ safeExec ATrue ({dst}) {post} ” && emp.
"""
            for name, (src, dst, post) in targets.items()
        )
        hints = {
            "path": "safeExec(P,machine(b),X) guarded(p,b)",
            "goal": "EX k safeExec(P,machine(a),composed) guarded(p,k)",
        }
        with TemporaryDirectory() as folder:
            manifest = self.views(folder, library.encode())
            raw = source.encode()
            self.add_state_library(manifest)
            imported = imported_tactics(manifest, raw, hints)
            self.assertIn("view_equation Views.unroll", imported)
            self.assertIn("view_from_graph Views.expand", imported)
            roots = [
                *targets, "graph", "bad_graph", "graph_step", "indirect_graph", "wrong_graph",
                "wrong_bind", "same_return", "changed_return", "guarded_step", "missing_guard",
            ]
            checked = self.checked_chain(manifest, raw, imported, roots)
            self.assertEqual(
                checked,
                ["cancel_pair", "base_case", "graph", "graph_step", "indirect_graph", "same_return", "guarded_step"],
            )

    def test_index_inversion_and_hidden_neutral_component_preserve_the_frame(self):
        library = _HEADER + """
Inductive stamp := blank | used (n : Z).
Definition marked (p : Z) (s : stamp) : Assertion :=
  match s with
  | blank => “ p = 0 ” && emp
  | used n => “ p <> 0 ” && (p # Int |-> n)
  end.
Lemma open_mark : forall p s, p <> 0 -> marked p s |--
  EX n : Z, “ s = used n ” && (p # Int |-> n).
Proof. intros p [|n] H; cbn; Intros. contradiction. Exists n. entailer!. Qed.
Definition pair_view (h : Z) (s : stamp) : Assertion :=
  EX (p q : Z) (a b : stamp),
    “ a = s /\\ b = blank ” &&
    (h # Ptr |-> p) ** ((h + 4) # Ptr |-> q) ** marked p a ** marked q b.
"""
        header = _HEADER + "Require Import Views.\n"
        source = header + """
Definition invert := forall p s, p <> 0 ->
  (4 # Ptr |-> p) ** marked p s |--
  EX n : Z, “ s = used n ” && (4 # Ptr |-> p) ** marked p (used n).
Definition no_guard := forall p s,
  (4 # Ptr |-> p) ** marked p s |--
  EX n : Z, “ s = used n ” && (4 # Ptr |-> p) ** marked p (used n).
Definition no_frame := forall p s, p <> 0 ->
  (4 # Ptr |-> p) ** marked p s |--
  EX n : Z, “ s = used n ” && marked p (used n).
"""
        def pack(name, address="0", value="8", result="x = 1"):
            return f"""
Definition {name} := forall p x : Z, x = 1 ->
  (12 # Ptr |-> p) ** marked p (used 8) ** (16 # Ptr |-> {address}) |--
  “ {result} ” && pair_view 12 (used {value}).
"""

        raw = (source + pack("packed") + pack("occupied", address="32")
               + pack("wrong_value", value="9") + pack("wrong_result", result="x = 2")).encode()
        hints = {
            "path": "p != 0 store(4,p,PTR) marked(p,s)",
            "goal": "EX n, s == used(n) marked(p,used(n)) pair_view(12,used(8))",
        }
        with TemporaryDirectory() as folder:
            manifest = self.views(folder, library.encode())
            imported = imported_tactics(manifest, raw, hints)
            self.assertIn("view_indices; view_finish", imported)
            self.assertIn("unshelve view_hidden", imported)
            roots = ["invert", "no_guard", "no_frame", "packed", "occupied", "wrong_value", "wrong_result"]
            self.assertEqual(self.checked_chain(manifest, raw, imported, roots), ["invert", "packed"])

    def test_symbolic_prefix_keeps_the_original_equation(self):
        library = _HEADER + """
Definition anchor (xs : list Z) := “ xs = nil ” && emp.
Lemma empty : forall xs, anchor xs |-- “ xs = nil ” && emp.
Proof. reflexivity. Qed.
Definition part (k : Z) (xs : list Z) : Assertion := emp.
Lemma join : forall k xs ys, part k xs ** part (k + 1) ys |-- part k (xs ++ ys).
Proof. intros. unfold part. entailer!. Qed.
Global Opaque anchor part.
"""
        source = _HEADER + """
Require Import Views.
Definition impossible := anchor (3::nil) |-- (8 # Int |-> 5).
Definition possible := anchor nil |-- (8 # Int |-> 5).
""" + "".join(
            f"""Definition {name} := forall (xs ys : list Z) (v : Z),
              xs ++ (v :: ys) = 3 :: 4 :: nil ->
              anchor nil ** part 2 xs ** part (2 + 1) (v :: nil)
              |-- EX t : list Z, “ t ++ ys = 3 :: {w} :: nil ” && part 2 t.
"""
            for name, w in [("aligned", 4), ("wrong", 5)]
        )
        hints = {
            "path": "anchor(nil) part(k,xs) part(k,cons(v,nil)) app(xs,cons(v,ys))",
            "goal": "EX t part(k,t)",
        }
        roots = ["impossible", "possible", "aligned", "wrong"]
        with TemporaryDirectory() as folder:
            manifest = self.views(folder, library.encode())
            imported = imported_tactics(manifest, source.encode(), hints)
            checked = self.checked_chain(manifest, source.encode(), imported, roots)
            self.assertEqual(checked, ["impossible", "aligned"])
