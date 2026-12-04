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
  first [solve [certify] | match goal with H : ?P |- False =>
    let neg := fresh "negation" in assert (neg : ~P) by certify; exact (neg H)
    end].
"""


def _entry_program(roots):
    (root,) = roots
    # A sumbool retains a proof in either direction, including when search for
    # a positive witness fails. Report the constructor of the checked term.
    decision = f"""Definition checked_0 : Coq.Init.Specif.sumbool {root} (Coq.Init.Logic.not {root}).
Proof.
  unfold {root}.
  first [solve [left; witness_entry;
                first [exact (@SimpleC.SL.ConAssertion.empty_state_is_empty _) | reflexivity | certify]]
        | right; refute_entry].
Defined.
Goal True.
  let d := (eval hnf in checked_0) in
  lazymatch d with
  | @Coq.Init.Specif.left _ _ _ => idtac "TESPEC_ENTRY_SAT"
  | @Coq.Init.Specif.right _ _ _ => idtac "TESPEC_ENTRY_UNSAT"
  end. exact I.
Qed.
"""
    return _audited_program(_TACTICS + _ENTRY_TACTICS, [decision], 1)


def decide_entry(case, entry_roots, timeout_ms, *, diagnostics=None):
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
            case, record, deadline, _entry_program, entry_decision=True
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
