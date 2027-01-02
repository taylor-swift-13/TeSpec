"""Relation rules are hints. Each state, frame and premise remains a kernel goal."""

import os
import re
import shutil
import subprocess
import time
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from spectest import auto_decide
from spectest.auto_bound_entry import bound_post_program
from spectest.auto_imported_facts import imported_tactics
from spectest.auto_original_arm import _compile_original
from spectest.auto_transitions import eligible, transition_rules
from spectest.core import bundled_qcip_root

_STATE = "MonadLib.StateRelMonad.safeexec_lib"


class RelationalSteps(unittest.TestCase):
    def test_shared_observations_do_not_lose_their_predecessors_at_a_checkpoint(self):
        view = "x |-> 0 |-- EX vs, “ safeExec P C Q ” && IntArray.full x 1 vs"
        names = ["first", "other", "last"]
        rows = [{"vc": {"proof_roots": [r]}} for r in names]
        indices = [0, 1, 2]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "Goals.v"
            for prior, width in ((view, auto_decide._ROOT_LIMIT), ("safeExec P C Q -> " + view, 2)):
                path.write_text(f"Definition first := {prior}.\nDefinition other := emp |-- emp.\n"
                                f"Definition last := {view}.\n")
                case = dict(vc=dict(files={"goal": str(path)},
                                    immutable_sha256={"goal": sha256(path.read_bytes()).hexdigest()}),
                            instance={"entry_confirmed": True}, entry_match={"status": "MATCHED"})
                self.assertEqual(auto_decide._checkpoint_plan(case, rows, indices, 2), (indices, width))

    def test_index_only_predecessors_and_visible_steps(self):
        self.assertTrue(eligible("safeExec P c Q -> emp |-- emp"))
        self.assertFalse(eligible("emp |-- safeExec P c Q"))
        self.assertFalse(eligible("unsafeExec P c Q -> emp |-- emp"))
        state = {"runtime_dependencies": [{"module": _STATE}]}
        stmt = ": safeExec P c Q -> safeExec P c' Q"
        terms = [("Lib.advance'", stmt), ("Lib.x. Abort.", stmt)]
        self.assertEqual(transition_rules(terms, {}, [], {"safeExec"}), "")
        self.assertEqual(transition_rules(terms, state, [], set()), "")
        single = [("Lib.one", ": safeExec P c Q")]
        self.assertEqual(transition_rules(single, state, [], {"safeExec"}), "")
        index = transition_rules(terms, state, [], {"safeExec"})
        self.assertIn("use Lib.advance'", index)
        self.assertNotIn("Abort", index)
        self.assertNotIn(stmt, index)

    def test_symbolic_step_and_initialization(self):
        compiler = shutil.which(os.environ.get("COQC", "coqc"))
        if not compiler or "version 8.20.1" not in subprocess.check_output(
            [compiler, "-v"], text=True
        ):
            self.skipTest("requires the QCP Coq 8.20.1 environment")
        header = """From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Require Import MonadLib.StateRelMonad.StateRelMonad.
Local Open Scope sac.
Local Open Scope Z_scope.
"""
        library = (header + r"""
Definition at_list (xs : list Z) := fun s : list Z => s = xs.
Definition reading (i : Z) : program (list Z) unit := StateRelMonad.ret tt.
Definition moving (xs : list Z) := reading (Zlength xs).
Lemma cross_view : forall (xs : list Z) X,
  safeExec (at_list (rev xs)) (reading 2) X ->
  safeExec (at_list (rev xs)) (moving xs) X.
Proof. unfold moving, reading. intros. assumption. Qed.
Global Opaque moving.
Definition label (i : Z) : program Z Z := StateRelMonad.ret i.
Definition dispatch (i : Z) := if Z.eq_dec i 0 then label 0 else label (i+1).
Lemma step : forall (i : Z) P X, i <> 0 ->
  safeExec P (dispatch i) X -> safeExec P (label (i+1)) X.
Proof. intros. unfold dispatch in *. destruct (Z.eq_dec i 0); auto. contradiction. Qed.
Global Opaque dispatch.
Definition resumed (i : Z) := label i.
Definition shifted (i : Z) : program Z Z := fun s r t => label (i-1) s r t /\ True.
Definition finished (i : Z) := shifted i.
Lemma advance_index : forall (i k : Z) P X, k = i+1 -> 0 < k ->
  safeExec P (resumed i) X -> safeExec P (shifted (i+1)) X.
Proof.
  intros i k P X _ _ [s [H E]]. exists s. split; [exact H|].
  intros r t [R _]. replace (i+1-1) with i in R by lia. exact (E r t R).
Qed.
Lemma finish_index : forall (i : Z) P X,
  safeExec P (shifted (i+1)) X -> safeExec P (finished (i+1)) X.
Proof. intros. exact H. Qed.
Global Opaque shifted finished.
Definition run_prefix (R : program Z Z) (r t : Z) :=
  exists n : nat, Init.Nat.iter n
    (fun _ : Z -> Z -> Prop => fun a u => exists z : Z, z = a /\ R 7 z u)
    (fun _ _ => False) r t.
""").encode()
        step = """forall (i : Z) (P : Z -> Prop) (X Y : Z -> Z -> Prop),
          0 < i -> safeExec P (dispatch i) X -> TT && emp |--
          “ safeExec P (label (i+1)) X ” && emp"""
        seed = """safeExec (fun s : Z => s = 7) (label 4)
          (fun r s => Monad.bind (update' (fun _ : Z => 7)) (fun _ => label 4) 2 r s)"""
        def folded(guard):
            return ("(8 # Int |-> 3) |-- EX (xs : list Z), "
                    f"“ {guard} ” && IntArray.full 8 1 xs")

        # The first transition infers k by equality. Its observed index
        # is 5, but the next rule consumes the expression (i+1).
        advance = seed.replace("(label 4)", "(shifted 5)", 1)
        finish = seed.replace("(label 4)", "(finished 5)", 1)
        pair = folded(f"{advance} ” && “ 5 <= 5 -> {finish}")
        domain = "(fun s : Z => s = 7)"
        image = f"{_STATE}.result_state {domain} (dispatch 4)"
        post = "(fun b t : Z => b = 11 /\\ t = 1)"
        continuation = f"(fun a s b t => {image} a s -> {post} b t)"
        residual = f"safeExec {domain} (StateRelMonad.bind (dispatch 4) {continuation}) {post}"
        def obligation(claim):
            return f"(8 # Int |-> 3) |-- “ {claim} ” && (8 # Int |-> 3)"

        right = (f"(False) \\/ (forall x : Z, x = 3 -> TT && emp |-- "
                 f"“ safeExec {domain} (dispatch 4) ({image}) ” && “ x = 3 ” && emp)")
        target = "(reading 2 (2 :: 7 :: nil))"
        state = f"safeExec (at_list (2 :: 7 :: nil)) (reading 2) {target}"
        move = f"safeExec (at_list (rev (7 :: 2 :: nil))) (moving (7 :: 2 :: nil)) {target}"
        cases = {
            "copy_cut": right,
            "bad_cut": right.replace("“ x = 3 ”", "“ x = 4 ”"),
            "moved_cut": right.replace("&& emp)", "&& (12 # Int |-> 1))"),
            "empty_cut": right.replace("s = 7", "False"),
            "image": obligation(f"safeExec {domain} (dispatch 4) ({image})"),
            "residual": obligation(residual),
            "member": obligation(f"safeExec {domain} (dispatch 4) (run_prefix (dispatch 4))"),
            "wrong_member": obligation(f"safeExec {domain} (label 4) (run_prefix (label 3))"),
            "empty_domain": obligation(residual.replace("s = 7", "False")),
            "wrong_domain": obligation(residual.replace("s = 7", "s = 6", 1)),
            "lost_frame": obligation(residual).replace("&& (8 # Int |-> 3)", "&& emp"),
            "advance": step,
            "bad_guard": step.replace("0 < i", "i = 0"),
            "bad_output": step.replace("i+1", "i+2"),
            "bad_post": step.replace("(i+1)) X", "(i+1)) Y"),
            "bad_frame": step.replace("” && emp", "” && (8 # Int |-> 2)"),
            "init": seed,
            "bad_init": seed.replace("s = 7", "s = 3"),
            "closed_package": folded(seed),
            # A definitionally equal program still has its own visible rules.
            "renamed": folded(seed.replace("(label 4)", "(resumed 4)", 1)),
            "continued": pair,
            "bad_continuation": pair.replace("finished 5", "finished 6"),
            "unreachable": pair.replace("finished 5", "finished 6").replace("5 <= 5", "6 <= 5"),
            # A valid proof under a binder cannot export its local relation.
            "local_package": "forall z : Z, " + folded(seed.replace("7", "z")),
            "wrong_package": folded(seed.replace("s = 7", "s = 3")),
            "prior_list": folded(state),
            "next_view": folded(move),
            "bad_view": folded(move.replace("7 :: 2", "7 :: 3")),
        }
        raw = (header + "Require Import Channels.\n" + "".join(
            f"Definition {name} := {goal}.\n" for name, goal in cases.items()
        )).encode()
        root = bundled_qcip_root()
        runtime = []
        for module in (_STATE, "MonadLib.StateRelMonad.StateRelMonad"):
            src = root / "SeparationLogic" / Path(*module.split(".")).with_suffix(".v")
            obj = src.with_suffix(".vo")
            runtime.append({
                "module": module, "source": str(src), "sha256": sha256(src.read_bytes()).hexdigest(),
                "compiled": str(obj), "compiled_sha256": sha256(obj.read_bytes()).hexdigest(),
            })
        with TemporaryDirectory() as folder:
            path = Path(folder) / "Channels.v"
            path.write_bytes(library)
            manifest = {
                "files": {"goal": "Goals.v"},
                "coq_dependencies": [{
                    "module": "Channels", "source": str(path), "staged": str(path),
                    "sha256": sha256(library).hexdigest(),
                }],
                "generated_coq_dependencies": [],
                "runtime_dependencies": runtime,
                "qcip_root": str(root),
            }
            roots = list(cases)
            hints = {"path": "safeExec(P,dispatch(i),X) && safeExec(P,resumed(i),X)",
                     "goal": "safeExec(P,label(i+1),X) && safeExec(P,shifted(i),X) && safeExec(P,finished(i),X)"}
            hints["path"] += " && safeExec(P,reading(2),X)"
            hints["goal"] += " && safeExec(P,moving(xs),X)"
            imported = imported_tactics(manifest, raw, hints)
            self.assertIn("use Channels.step", imported)

            def isolate(search, *args, body, **kwargs):
                if "safeexec_lib.result_state" in body and "TT && emp" in body:
                    self.assertIn("image_cut", kwargs["preferred"])
                    return "timeout 1 image_cut"
                if "safeexec_lib.result_state" in body or "run_prefix" in body:
                    self.assertIn("timeout 1 bound_post", search)
                    return "timeout 1 bound_post"
                if "IntArray.full" in body:
                    step = re.search(r"let k := constr:\(tespec_package_\d+\) in exact \(proj1 k\)", kwargs["preferred"])
                    self.assertIsNotNone(step)
                    return step[0]
                if eligible(body):
                    self.assertIn("unshelve transition_search", search)
                    return "unshelve transition_search"
                return "unshelve transition_seed"

            with patch.object(auto_decide, "fair_search", isolate):
                proof = bound_post_program(roots, [], {}, {}, raw=raw, imported=imported)
            log = _compile_original(
                manifest, None, raw, auto_decide._batch_program(proof, roots),
                time.monotonic() + 35,
            )
            self.assertEqual(auto_decide._batch_roots(log, roots),
                             ["copy_cut", "image", "residual", "member", "advance", "init", "closed_package",
                              "renamed", "continued", "unreachable", "prior_list", "next_view"])
            auto_decide._verified_assumptions(log, len(roots))
