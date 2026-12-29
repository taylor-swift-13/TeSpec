(* A closed proof of a finite universal quantifier can use computation
   on the predicate even when the predicate is defined in Prop. *)
From Coq Require Import ZArith Lia.
Local Open Scope Z_scope.
Fixpoint check_points (n : nat) (lo : Z) (P : Z -> Prop) : Prop :=
  match n with
  | O => True
  | S k => P lo /\ check_points k (lo + 1) P
  end.
Lemma check_point_range (n : nat) lo P :
  check_points n lo P <-> forall i, lo <= i < lo + Z.of_nat n -> P i.
Proof.
  revert lo; induction n as [|n IH]; intros lo; simpl check_points.
  - split; [intros _ i B; lia | easy].
  - rewrite IH. split.
    + intros [H T] i B. destruct (Z.eq_dec i lo) as [-> | D]; [exact H | apply T; lia].
    + intros E. split; [apply E; lia | intros i B; apply E; lia].
Qed.
Lemma interval_points (lo hi : Z) (P : Z -> Prop) :
  check_points (Z.to_nat (hi-lo)) lo P <-> forall i, lo <= i < hi -> P i.
Proof.
  rewrite check_point_range. split; intros H i B; apply H; lia.
Qed.
Lemma interval_points_closed (lo hi : Z) (P : Z -> Prop) :
  check_points (Z.to_nat (hi+1-lo)) lo P <-> forall i, lo <= i <= hi -> P i.
Proof.
  rewrite check_point_range. split; intros H i B; apply H; lia.
Qed.
Ltac small_width lo hi :=
  let ok := eval vm_compute in (Z.leb (hi-lo) 128) in
  constr_eq ok true.
Ltac check_interval rel :=
  unfold rel;
  repeat match goal with
  | |- _ /\ _ => split
  | |- forall i : Z, ?lo <= i < ?hi -> _ =>
      small_width lo hi; apply (proj1 (interval_points lo hi _))
  | |- forall i : Z, ?lo <= i <= ?hi -> _ =>
      small_width lo (hi + 1); apply (proj1 (interval_points_closed lo hi _))
  end;
  vm_compute; repeat split; try easy; intuition discriminate.
