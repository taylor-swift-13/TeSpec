"""Compute witnesses or refutations for original QCP entry satisfiability goals."""

import subprocess
import time

from .auto_decide import (
    _TACTICS,
    _audited_program,
    check_original_decision,
    record_inconclusive,
)


_ENTRY_TACTICS = r"""
Ltac witness_entry :=
  repeat lazymatch goal with |- exists _, _ => eexists end;
  let h := fresh "impossible" in
  intro h; apply (h (@SimpleC.SL.ConAssertion.empty_state naive_C_Rules.sts));
  cbv beta iota zeta delta [naive_C_Rules.andp naive_C_Rules.coq_prop naive_C_Rules.truep];
  repeat lazymatch goal with |- _ /\ _ => split end.
Ltac refute_ground_atom H := fail.
Ltac refute_entry :=
  let h := fresh "entry" in
  intro h;
  repeat lazymatch type of h with ex _ =>
    let x := fresh "witness" in destruct h as [x h]
  end;
  apply h; let m := fresh "state" in let a := fresh "antecedent" in
  intros m a;
  cbv beta iota zeta delta [naive_C_Rules.andp naive_C_Rules.coq_prop naive_C_Rules.truep] in a |- *;
  normalize_context;
  first [match goal with H : _ |- False => solve [refute_ground_atom H] end
        | solve [certify] | match goal with H : ?P |- False =>
    let neg := fresh "negation" in assert (neg : ~P) by certify; exact (neg H)
    end].
"""


GROUND_REFUTATION = r"""
(* A mandatory factor contributes every one of its elements to the
   enclosing word. A missing element can refute the entire decomposition,
   independently of every unknown prefix and suffix. *)
Ltac absent_component whole part :=
  is_ground whole; is_ground part;
  let ys := eval vm_compute in part in
  match ys with
  | context [(?x :: _)%list] =>
      let K := fresh in
      assert (K : ~List.In x whole) by (vm_compute; intuition discriminate);
      apply K
  end.
Ltac refute_ground_atom H ::=
  let P := type of H in is_ground P;
  first [solve [let K := fresh in assert (K : ~P) by reject_interval; exact (K H)]
        | let Q := fresh in pose proof H as Q; hnf in Q;
          decompose [and ex] Q;
          match goal with
          | E : ?xs = ?word |- False =>
             is_ground xs;
             match word with
             | context [@List.app _ ?a ?b] =>
                 first [absent_component xs a | absent_component xs b];
                 rewrite E; repeat rewrite List.in_app_iff; simpl; tauto
             end
          end].
"""


def _entry_program(roots, *, refute_ground=False):
    (root,) = roots
    # A sumbool retains a proof in either direction, including when search for
    # a positive witness fails. Report the constructor of the checked term.
    # Once a fixed heap is supplied, an unrelated positive witness is
    # unusable. Only the negative arm can reject the original input.
    tactic = "right; timeout 4 refute_entry" if refute_ground else """first [
      solve [left; witness_entry;
             first [exact (@SimpleC.SL.ConAssertion.empty_state_is_empty _) | reflexivity | certify]]
    | right; refute_entry]"""
    decision = f"""Definition checked_0 : Coq.Init.Specif.sumbool {root} (Coq.Init.Logic.not {root}).
Proof.
  unfold {root}.
  {tactic}.
Defined.
Goal True.
  let d := (eval hnf in checked_0) in
  lazymatch d with
  | @Coq.Init.Specif.left _ _ _ => idtac "TESPEC_ENTRY_SAT"
  | @Coq.Init.Specif.right _ _ _ => idtac "TESPEC_ENTRY_UNSAT"
  end. exact I.
Qed.
"""
    tactics = _TACTICS + _ENTRY_TACTICS
    if refute_ground:
        tactics = "\nRequire Import GroundIntervals GroundRelations.\n" + tactics + GROUND_REFUTATION
    return _audited_program(tactics, [decision], 1)


def decide_entry(case, entry_roots, timeout_ms, *, diagnostics=None, refute_ground=False):
    """Return SAT or UNSAT evidence only for the case's original entry root."""
    if len(entry_roots) != 1:
        record_inconclusive(
            diagnostics, ValueError("entry_requires_one_original_target")
        )
        return None
    (target,) = entry_roots
    try:
        native_roots = {
            "proof_of_" + entry["goal"]
            for entry in case["preconditions"]
            if entry["status"] == "UNKNOWN"
        }
        if native_roots != {target}:
            record_inconclusive(diagnostics, ValueError("unbound_entry_target"))
            return None
        record = {
            "vc": {"proof_roots": [target.removeprefix("proof_of_")]},
            "layout": case["target_layout"],
            "check_mode": "exact",
        }
        deadline = time.monotonic() + timeout_ms / 1000
        evidence = check_original_decision(
            case,
            record,
            deadline,
            lambda roots: _entry_program(roots, refute_ground=refute_ground),
            entry_decision=True,
        )
        return {
            **evidence,
            "reason": "original_entry_decide_kernel_checked",
            "targets": [target],
        }
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RecursionError,
        subprocess.SubprocessError,
    ) as error:
        record_inconclusive(diagnostics, error)
        return None
