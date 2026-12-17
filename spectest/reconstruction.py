"""Reconstruct proposed solver decisions at the original Rocq interface."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import time

from .auto_decide import (
    _TACTICS,
    _audited_program,
    check_original_decision,
    record_inconclusive,
)
from .auto_decide_negative import _DISPROVE, _refutation
from .certificates import strip_comments
from .auto_definitions import frozen_bytes
from .core import JobError
from .heap_encoding import Unsupported
from .instance import check_observation
from .native_obligations import _obligation_artifacts
from .verdict import EXECUTION_FAULT_CODES, _executor_result
from .auto_entry_decide import _ENTRY_TACTICS

_REPLAY = r"""
(* A concrete state consists of pairwise separated finite byte fragments. *)
Definition bytes := list (Z * mem_var).
Fixpoint cells (xs : bytes) : mem :=
  match xs with
  | nil => empty_mem
  | (p,v)::rest => fun q => if addr_eqb q p then v else cells rest q
  end.
Definition state_of (xs : bytes) : model :=
 {| ConAssertion.s_mem := cells xs;
    ConAssertion.s_STS := Sets.full;
    ConAssertion.s_token := Sets.empty |}.
Definition holds (P : Assertion) (xs : bytes) := P (state_of xs).
Fixpoint apart (xs ys : bytes) : bool :=
  match xs with
  | nil => true
  | (p,_)::rest => match cells ys p with
                   | Noperm => apart rest ys
                   | _ => false
                   end
  end.
Lemma cells_join : forall xs ys, apart xs ys = true ->
    mem_join (cells xs) (cells ys) (cells (List.app xs ys)).
Proof.
  induction xs as [|[a b] xs IH]; intros ys H p.
  -
    simpl; unfold empty_mem; destruct (cells ys p); intuition eauto.
  - simpl in H. destruct (cells ys a) eqn:E; try discriminate.
    simpl. destruct (addr_eqb p a) eqn:Ep.
    + apply addr_eqb_eq in Ep. subst. rewrite E. destruct b; intuition eauto.
    + exact (IH ys H p).
Qed.
Lemma pair_holds (P Q : Assertion) (xs ys : bytes) :
    holds P xs -> holds Q ys -> apart xs ys = true ->
    holds (P ** Q) (List.app xs ys).
Proof.
  intros HP HQ H. exists (state_of xs), (state_of ys).
  split; [ | split; assumption].
  split; [exact (cells_join xs ys H) | ].
  split; [split | ]; simpl; sets_unfold; firstorder.
Qed.
Lemma and_holds (P Q : Assertion) (xs : bytes) :
  holds P xs -> holds Q xs -> holds (P && Q) xs.
Proof. split; assumption. Qed.
Lemma pure_holds (P : Prop) (xs : bytes) : P -> holds (“ P ”) xs.
Proof. exact (fun H => H). Qed.
Lemma empty_holds : holds emp nil.
Proof. exact (@ConAssertion.empty_state_is_empty sts). Qed.
Lemma byte_holds (p v : Z) : holds (store_byte p v) ((p,value v)::nil).
Proof.
  exists v. split; [exists 0; ring | ]. split; [reflexivity | ].
  split; reflexivity.
Qed.
Lemma undef_holds (p : Z) : holds (store_byte_noninit p) ((p,Noninit)::nil).
Proof. split; [reflexivity | ]. split; [reflexivity | left; reflexivity]. Qed.
Lemma refute_false (P : Assertion) (xs : bytes) : holds P xs -> ~ (P |-- “ False ”).
Proof. intros H bad. exact (bad (state_of xs) H). Qed.
Lemma ex_holds {A : Type} (P : A -> Assertion) (xs : bytes) (a : A) :
  holds (P a) xs -> holds (EX x, P x) xs.
Proof. intros H. exists a. exact H. Qed.
Ltac apr_range i lo fuel :=
  first [ solve [lia]
        | lazymatch fuel with
          | S ?n =>
            let H := fresh in
            assert (H: i = lo \/ lo+1 <= i) by lia;
            destruct H as [H|H];
              [subst i; repeat split; first [solve [reflexivity | lia | reflected] | vm_compute; congruence]
              | let k := eval vm_compute in (lo+1)%Z in apr_range i k n]
          end ].
Ltac apr_pure :=
  first [ solve [reflexivity | assumption | exact I | contradiction | discriminate]
        | solve [reflected]
        | solve [lia]
        | solve [lazymatch goal with
          | |- forall i:Z, (?lo <= i /\ i < _) -> _ =>
            let j := fresh in intros j ?; apr_range j lo 16%nat
          end]
        | solve [certify] ].
Ltac apr_arrays :=
  cbv beta iota zeta delta [Pos.to_nat Pos.iter_op Nat.add Z.to_nat List.repeat repeat_Z
    store_array store_undef_array store_array_rec store_undef_array_rec
    IntArray.full IntArray.seg IntArray.undef_full IntArray.undef_seg StoreIntAsElement.storeA StoreIntAsElement.undefstoreA UIntArray.full UIntArray.seg UIntArray.undef_full UIntArray.undef_seg StoreUIntAsElement.storeA StoreUIntAsElement.undefstoreA ShortArray.full ShortArray.seg ShortArray.undef_full ShortArray.undef_seg StoreShortAsElement.storeA StoreShortAsElement.undefstoreA UShortArray.full UShortArray.seg UShortArray.undef_full UShortArray.undef_seg StoreUShortAsElement.storeA StoreUShortAsElement.undefstoreA CharArray.full CharArray.seg CharArray.undef_full CharArray.undef_seg StoreCharAsElement.storeA StoreCharAsElement.undefstoreA UCharArray.full UCharArray.seg UCharArray.undef_full UCharArray.undef_seg StoreUCharAsElement.storeA StoreUCharAsElement.undefstoreA Int64Array.full Int64Array.seg Int64Array.undef_full Int64Array.undef_seg StoreInt64AsElement.storeA StoreInt64AsElement.undefstoreA UInt64Array.full UInt64Array.seg UInt64Array.undef_full UInt64Array.undef_seg StoreUInt64AsElement.storeA StoreUInt64AsElement.undefstoreA PtrArray.full PtrArray.seg PtrArray.undef_full PtrArray.undef_seg StorePtrAsElement.storeA StorePtrAsElement.undefstoreA].
Lemma post_ex {A: Type} (P: Assertion) (Q: A -> Assertion) (a:A) :
  (P |-- Q a) -> (P |-- EX x, Q x).
Proof. intros H m Hp. exists a. exact (H m Hp). Qed.
Ltac apr_entail :=
  intros; subst;
  first [ solve [reflexivity | contradiction]
        | solve [cbv beta iota zeta delta
            [naive_C_Rules.derivable1 naive_C_Rules.andp naive_C_Rules.orp
             naive_C_Rules.truep naive_C_Rules.coq_prop naive_C_Rules.impp];
             intros; normalize_context;
             repeat lazymatch goal with |- _ /\ _ => split end; apr_pure]
        | solve [apr_arrays; entailer!; apr_pure]
        | solve [repeat eapply post_ex; apr_arrays; entailer!; apr_pure]
        | solve [original] ].
Ltac apr_goal :=
  lazymatch goal with
  | |- _ \/ _ => first [solve [left; apr_goal] | solve [right; apr_goal]]
  | _ => apr_entail
  end.
Ltac apr_cells :=
  lazymatch goal with
  | |- holds naive_C_Rules.truep _ => exact I
  | |- holds (store_4byte ?x ?v) _ =>
     eapply ex_holds with (a := (v / 16777216));
     eapply ex_holds with (a := (v / 65536));
     eapply ex_holds with (a := (v / 256));
     eapply ex_holds with (a := v); apr_cells
  | |- holds (store_2byte ?x ?v) _ =>
     eapply ex_holds with (a := (v / 256));
     eapply ex_holds with (a := v); apr_cells
  | |- holds (store_byte _ _) _ => apply byte_holds
  | |- holds (store_byte_noninit _) _ => apply undef_holds
  | |- holds emp _ => apply empty_holds
  | |- holds (“ _ ”) _ => apply pure_holds; apr_pure
  | |- holds (_ ** _) _ => eapply pair_holds; [apr_cells | apr_cells | vm_compute; reflexivity]
  | |- holds (_ && _) _ => apply and_holds; apr_cells
  | |- holds ?P ?xs =>
      let body := eval red in P in
      change (holds body xs); apr_cells
  end.
Ltac disprove_entry :=
  first [solve [refute_entry]
    | let H := fresh in intro H;
      repeat lazymatch type of H with ex _ =>
        let v := fresh in destruct H as [v H]
      end;
      apply H; let m := fresh in let a := fresh in intros m a; cbv beta iota zeta delta
        [naive_C_Rules.andp naive_C_Rules.orp naive_C_Rules.coq_prop naive_C_Rules.truep] in *;
      intuition congruence ].
Ltac apr_entry :=
  repeat lazymatch goal with |- exists _, _ => eexists end;
  eapply refute_false; apr_cells.
"""

_NEGATIVE = r"""
Lemma right_byte (m1 m2 m: mem) p n :
  mem_join m1 m2 m -> m2 p = value n -> m p = value n.
Proof.
  intros J E. specialize (J p).
  repeat destruct J as [J | J]; firstorder congruence.
Qed.
Lemma low_byte (p v : Z) (xs : bytes) (b : Z) :
  holds (store_int p v) xs -> cells xs (p+3) = value b ->
  v mod 256 = b mod 256.
Proof.
  intros [_ [a [c [d [e [E K]]]]]] E0.
  destruct K as [m1 [r1 [[J1 _] [_ K]]]].
  destruct K as [m2 [r2 [[J2 _] [_ K]]]].
  destruct K as [m3 [r3 [[J3 _] [_ [u [H [S _]]]]]]].
  assert (U: ConAssertion.s_mem r3 (p+3) = value u).
  { rewrite S. unfold single_byte_mem. rewrite addr_eqb_refl. reflexivity. }
  apply (right_byte _ _ _ _ _ J3) in U.
  apply (right_byte _ _ _ _ _ J2) in U.
  apply (right_byte _ _ _ _ _ J1) in U.
  change (cells xs (p+3) = value u) in U. rewrite U in E0. injection E0 as <-.
  apply Byte.eqm_mod_eq in H. change (e mod 256 = u mod 256) in H.
  unfold merge_int in E. change (v mod 4294967296 =
    a mod 256 * 16777216 + c mod 256 * 65536 + d mod 256 * 256 + e mod 256) in E.
  rewrite <- H.
  assert (T: v = e + (v / 4294967296 * 16777216 + a mod 256 * 65536 +
    c mod 256 * 256 + d mod 256 - e / 256) * 256).
  { pose proof (Z.div_mod v 4294967296 ltac:(discriminate)).
    pose proof (Z.div_mod e 256 ltac:(discriminate)). lia. }
  rewrite T at 1. rewrite Z.mod_add by discriminate. reflexivity.
Qed.
Lemma negate_entail (P Q: Assertion) (xs: bytes) :
  holds P xs -> (holds Q xs -> False) -> (P |-- Q) -> False.
Proof. intros HP HQ F. exact (HQ (F _ HP)). Qed.
Lemma holds_and (P Q : Assertion) xs : holds (P && Q) xs -> holds P xs /\ holds Q xs.
Proof. exact (fun H => H). Qed.
Lemma holds_ex (P : Z -> Assertion) xs : holds (EX x, P x) xs -> exists x, holds (P x) xs.
Proof. exact (fun H => H). Qed.
Lemma holds_pure (P : Prop) xs : holds (“ P ”) xs -> P.
Proof. exact (fun H => H). Qed.
Lemma emp_at (xs:bytes) (p:Z) : holds emp xs -> cells xs p = Noperm.
Proof. intros [E _]. exact (E p). Qed.
Ltac apr_deny H :=
  lazymatch type of H with
  | holds (EX x, _) _ => let v := fresh in apply holds_ex in H; destruct H as [v H]; apr_deny H
  | holds (_ && _) _ =>
      let L := fresh in let R := fresh in
      apply holds_and in H; destruct H as [L R]; first [apr_deny L | apply holds_pure in L; subst; apr_deny R | apr_deny R]
  | holds (“ _ ”) _ => apply holds_pure in H; first [discriminate H | refute_fact H | lia]
  | holds emp ?xs =>
      let data := eval vm_compute in xs in
      lazymatch data with
      | (?p,_)::_ => let D := fresh in pose proof (emp_at xs p H) as D; vm_compute in D; discriminate D
      end
  | holds (?p # Int |-> ?v) ?xs =>
     let T := eval vm_compute in (cells xs (p+3)) in
     lazymatch T with
     | value ?b => let D := fresh in pose proof (low_byte p v xs b H ltac:(vm_compute; reflexivity)) as D; vm_compute in D; discriminate D
     end
  end.
Ltac apr_refute H :=
  lazymatch type of H with
  | (?P |-- ?Q) =>
      eapply (negate_entail P Q _); [apr_cells | | exact H];
      let bad := fresh in intro bad; apr_deny bad
  end.
"""


def program(roots, negative, source="", unsat_entries=()):
    lemmas = []
    bindings = []
    tactics = _TACTICS + _ENTRY_TACTICS + _REPLAY
    for i, root in enumerate(roots):
        entry = "_precondition_wit_" in root
        if root in unsat_entries:
            # For a native UNSAT query the printer already negates the
            # existential. A residual query still prints its positive form.
            printed_negative = re.search(
                r"(?m)^Definition\s+" + re.escape(root) + r"\s*:=\s*~",
                strip_comments(source),
            )
            typ, proof = root if printed_negative else f"~ {root}", "disprove_entry"
        elif root in negative:
            typ, proof = f"~ {root}", "disprove_entry"
            if not entry:
                tactics = _TACTICS + _ENTRY_TACTICS + _REPLAY + _DISPROVE + _NEGATIVE
                hit = re.search(
                    r"(?ms)^Definition\s+"
                    + re.escape(root)
                    + r"\s*:=\s*(.*?)\.(?=\s|$)",
                    strip_comments(source),
                )
                if not hit or len(hit[1]) > 65536:
                    raise ValueError("unsupported_original_counterexample")
                proof = "intro claim; " + _refutation(hit[1], bindings, spatial=True)
        else:
            typ, proof = root, "apr_entry" if entry else "apr_goal"
        lemmas.append(
            f"Lemma checked_{i} : {typ}.\nProof. unfold {root}. {proof}. Qed.\n"
        )
    return _audited_program(tactics, lemmas, len(roots))


def _check(native, case, function, deadline):
    raw = Path(native["stdout"]).read_bytes()
    executor = json.loads(raw)
    binding = _obligation_artifacts(native, executor, allow_automatic=True)
    observed = _executor_result(
        raw.decode(),
        native["returncode"],
        native["vc"],
        expected_strategy=native.get("execution_strategy"),
    )
    if "instance" in native:
        check_observation(observed, raw.decode(), native.get("generated_inputs"))
    for key in (
        "instance",
        "preconditions",
        "vc_results",
        "status",
        "reason",
        "phases",
        "precondition_result",
        "scope",
        "execution_completed",
        "target_layout",
    ):
        if native.get(key) != observed.get(key):
            raise ValueError("native_result_mismatch:" + key)
    if executor["functionName"] != function or case["vc"] != native["vc"]:
        raise ValueError("reconstruction_source_mismatch")
    roots = [name.removeprefix("proof_of_") for name in binding["all_interface_roots"]]
    negative = set()
    status = case["status"]
    unsat_entries = set()
    if status == "INVALID" or case["precondition_result"] == "UNSAT":
        unsat_entries = {
            p["goal"] for p in case["preconditions"] if p["status"] == "UNSAT"
        }
    elif status in ("FAIL", "CRASH"):
        kinds = (
            {"safety"}
            if status == "CRASH"
            else {"return", "entailment", "which_implies"}
        )
        for old, new in zip(native["vc_results"], case["vc_results"], strict=True):
            if old["kind"] in kinds and new["status"] == "INVALID":
                negative.update(old.get("proof_roots", []))
    targets = negative | unsat_entries
    if (status == "PASS" and targets) or (
        status != "PASS" and (not targets or not targets.issubset(roots))
    ):
        raise ValueError("missing_original_refutation_target")
    record = {
        "layout": case["target_layout"],
        "check_mode": "exact",
        "vc": {"proof_roots": roots},
    }
    source = frozen_bytes(binding["files"]["goal"], binding["sha256"]["goal"])
    proof = check_original_decision(
        case,
        record,
        deadline,
        lambda names: program(names, negative, source.decode(), unsat_entries),
        full_interface=True,
    )
    proof.update(
        refuted_roots=sorted(negative),
        unsat_entries=sorted(unsat_entries),
        decision_backend="rocq-reconstruction",
        executor_sha256=hashlib.sha256(raw).hexdigest(),
        generated_source_sha256=native["generated_source_sha256"],
    )
    return proof


def reconstruct(native, case, function, folder, timeout_ms):
    """Only complete, audited original goals may settle a solver verdict."""
    info = case["auto_route"]
    status = case["status"]
    receipt = case["reconstruction"] = {
        "status": "NOT_RUN",
        "proposed_status": status,
        "proposed_reason": case.get("reason"),
    }
    if (
        status == "CRASH"
        and case.get("reason") in EXECUTION_FAULT_CODES
        and not any(x.get("status") == "INVALID" for x in case.get("vc_results", []))
    ):
        # A concrete execution fault is an observation rather than an SMT refutation.
        receipt["reason"] = "executor_fault"
        return
    if status in ("UNKNOWN", "ERROR"):
        if status == "UNKNOWN":
            info["decision_goals"] = list(case.get("residual_vcs", []))
        return
    start = time.monotonic()
    folder.mkdir(exist_ok=True)
    try:
        evidence = _check(native, case, function, start + timeout_ms / 1000)
        path = folder / "reconstruction.json"
        data = (json.dumps(evidence, indent=2) + "\n").encode()
        path.write_bytes(data)
        receipt.update(
            status="KERNEL_CHECKED",
            artifact=str(path),
            sha256=hashlib.sha256(data).hexdigest(),
            proof_roots=evidence["proof_roots"],
            refuted_roots=evidence["refuted_roots"],
            unsat_entries=evidence["unsat_entries"],
        )
        case["evidence"] = dict(
            case.get("evidence", {}),
            certificate="KERNEL_CHECKED",
            reconstruction=str(path),
        )
        info["decision_goals"] = []
    except (
        OSError,
        KeyError,
        ValueError,
        TypeError,
        AttributeError,
        IndexError,
        ImportError,
        RecursionError,
        subprocess.SubprocessError,
        JobError,
        Unsupported,
    ) as error:
        record_inconclusive(receipt, error)
        receipt["status"] = "UNKNOWN"
        case.update(
            status="UNKNOWN",
            overall="UNKNOWN",
            reason="rocq_reconstruction_pending",
            satisfied=None,
            test_result="UNKNOWN",
        )
        info["status"] = "UNKNOWN"
        case["evidence"] = dict(case.get("evidence", {}), certificate="NOT_CHECKED")
        info["decision_goals"] = list(case.get("residual_vcs", []))
    receipt["wall_seconds"] = time.monotonic() - start
