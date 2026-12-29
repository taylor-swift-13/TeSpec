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
      small_width lo hi; refine (proj1 (interval_points lo hi _) _)
  | |- forall i : Z, ?lo <= i <= ?hi -> _ =>
      small_width lo (hi + 1); refine (proj1 (interval_points_closed lo hi _) _)
  end;
  vm_compute; repeat split; try easy; intuition discriminate.

(* A finite carrier can supply a cover even when the guard mentions
   duplicates, or when it only implies membership in the carrier. *)
From Coq Require Import List.
Section ClosedSupport.
  Context {A : Type}.
  Fixpoint check_list (P : A -> Prop) (xs : list A) : Prop :=
    match xs with
    | nil => True
    | cons x tail => P x /\ check_list P tail
    end.

  Theorem check_list_exact P xs : check_list P xs <-> Forall P xs.
  Proof.
    induction xs as [| x xs IH]; simpl.
    - split; constructor.
    - rewrite IH. split; [intros [H K]; constructor; assumption |
                          intro H; inversion H; auto].
  Qed.

  Theorem check_members P xs :
    check_list P xs <-> forall x, In x xs -> P x.
  Proof. rewrite check_list_exact, Forall_forall. reflexivity. Qed.

  Theorem check_cover (guard P : A -> Prop) xs :
    (forall x, guard x -> In x xs) ->
    (check_list (fun x => guard x -> P x) xs <-> forall x, guard x -> P x).
  Proof.
    intros H. rewrite check_members. split.
    - intros E x G. apply E; auto.
    - auto.
  Qed.
End ClosedSupport.

Lemma check_guarded (lo hi : Z) (guard P : Z -> Prop) :
  (forall i, guard i -> lo <= i < hi) ->
  (check_points (Z.to_nat (hi-lo)) lo (fun i => guard i -> P i) <->
   forall i, guard i -> P i).
Proof.
  intros H. rewrite interval_points. split.
  - intros E i G. apply E; auto.
  - auto.
Qed.

Lemma check_two_guards (lo hi : Z) (G H P : Z -> Prop) :
  (forall i, G i -> H i -> lo <= i < hi) ->
  (check_points (Z.to_nat (hi-lo)) lo (fun i => G i -> H i -> P i) <->
   forall i, G i -> H i -> P i).
Proof.
  intros cover. rewrite interval_points. split.
  - intros E i g h. apply E; auto.
  - auto.
Qed.

(* Bound the search, never the original proposition. Each reduction
   either supplies a checked cover or proves the goal without it. *)
Ltac expose_points lo hi :=
  let size := eval vm_compute in (Z.to_nat (hi-lo)) in
  change (Z.to_nat (hi-lo)) with size; cbn [check_points].

(* Split a bounded integer only after proving both bounds in the
   current context. Infeasible products of dependent ranges are pruned. *)
Ltac finite_cases x lo hi :=
  let lower := eval vm_compute in lo in
  let upper := eval vm_compute in hi in
  let ok := eval vm_compute in (Z.ltb lower upper) in
  lazymatch ok with
  | true =>
    let E := fresh in destruct (Z.eq_dec x lower) as [E|E];
    [subst x | try solve [lia]; finite_cases x (lower+1) upper]
  | false => lia
  end.

Ltac finite_box :=
  first [solve [lia] | solve [vm_compute; repeat split; intuition discriminate] |
    match goal with
    | B : ?u < ?hi, x : Z |- _ =>
        is_var x; is_ground hi;
        let ok := eval vm_compute in (Z.leb hi 12) in
        constr_eq ok true;
        let K := fresh in assert (K : 0 <= x < hi) by lia;
        finite_cases x 0 hi; finite_box
    end].

Ltac finite_closure :=
  first [ solve [reflexivity | discriminate | exact I | assumption]
        | lazymatch goal with
          | |- _ /\ _ => split; finite_closure
          | |- _ \/ _ => first [left; finite_closure | right; finite_closure]
          | |- _ <-> _ => split; intro; finite_closure
          | |- @Forall ?A ?P ?xs =>
              apply (proj1 (check_list_exact P xs)); vm_compute;
              repeat split; intuition discriminate
          | |- @NoDup ?A ?xs =>
              vm_compute; repeat constructor; intuition discriminate
          | |- forall x, In x ?xs -> _ =>
              apply (proj1 (check_members _ xs)); vm_compute;
              repeat split; intuition discriminate
          | |- forall i : Z, ?lo <= i < ?hi -> _ =>
              small_width lo hi; refine (proj1 (interval_points lo hi _) _);
              expose_points lo hi; finite_closure
          | |- forall i : Z, ?lo <= i <= ?hi -> _ =>
              small_width lo (hi + 1); refine (proj1 (interval_points_closed lo hi _) _);
              expose_points lo (hi + 1); finite_closure
          | |- forall i : Z, ?lo <= i -> i < ?hi -> _ =>
              small_width lo hi;
              refine (proj1 (check_two_guards lo hi _ _ _ _) _); [intros; lia|];
              expose_points lo hi; finite_closure
          | |- forall i : Z, 0 <= i -> ?k * i < ?hi -> _ =>
              small_width 0 hi;
              refine (proj1 (check_two_guards 0 hi _ _ _ _) _); [intros; lia|];
              expose_points 0 hi; finite_closure
          | |- _ -> _ => intro; finite_closure
          end
        | solve [vm_compute; intuition discriminate]
        | progress hnf; finite_closure ].
