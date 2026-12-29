(* Finite observations over ranked values. No rectangularity hypothesis:
   the children of two siblings may have different cardinalities. *)
From Coq Require Import ZArith List Lia Sorting.Permutation.
Require Import GroundIntervals.
Local Open Scope Z_scope.

Fixpoint carrier (r : nat) : Type :=
  match r with O => Z | S k => list (carrier k) end.

Fixpoint leaves (r : nat) : carrier r -> list Z :=
  match r return carrier r -> list Z with
  | O => fun z => z :: nil
  | S k => flat_map (leaves k)
  end.

Fixpoint visit (r : nat) (P : Z -> Prop) : carrier r -> Prop :=
  match r return carrier r -> Prop with
  | O => P
  | S k => check_list (visit k P)
  end.

Theorem visit_exact r P (x : carrier r) :
  visit r P x <-> forall z, In z (leaves r x) -> P z.
Proof.
  induction r as [|k IH]; simpl.
  - split; [intros H z [<-|[]]; assumption | intro H; apply H; auto].
  - rewrite check_members. split.
    + intros H z Hz. apply in_flat_map in Hz as [y [Y Z]].
      exact (proj1 (IH y) (H y Y) z Z).
    + intros H y Y. apply (proj2 (IH y)). intros z Z.
      apply H, in_flat_map. exists y; auto.
Qed.

(* Discharge a dependent guard by a finite cover, including strict
   lower bounds. A proposed witness suffices only for the positive sign. *)
Lemma strict_points (lo hi : Z) (P : Z -> Prop) :
  check_points (Z.to_nat (hi-(lo+1))) (lo+1) P <->
  forall i, lo < i < hi -> P i.
Proof. rewrite interval_points. split; intros H i B; apply H; lia. Qed.

Lemma specialize_relation {A B : Type} (f : A -> B) (x : A) y
      (P : B -> Prop) : f x = y -> (P (f x) <-> P y).
Proof. intros ->; reflexivity. Qed.

(* A closed leaf can contain arbitrary transparent terminating functions.
   Do not unfold them with symbolic arguments. *)
Ltac ground_leaf :=
  first [reflexivity | discriminate | exact I | assumption |
    match goal with
    | |- (_ <= _)%nat => apply Nat.leb_le; vm_compute; reflexivity
    | |- (_ < _)%nat => apply Nat.ltb_lt; vm_compute; reflexivity
    | |- (_ >= _)%nat => apply Nat.leb_le; vm_compute; reflexivity
    | |- (_ > _)%nat => apply Nat.ltb_lt; vm_compute; reflexivity
    | |- _ <= _ => apply Z.leb_le; vm_compute; reflexivity
    | |- _ < _ => apply Z.ltb_lt; vm_compute; reflexivity
    end].

Fixpoint check_nat (n : nat) (P : nat -> Prop) : Prop :=
  match n with O => True | S k => P k /\ check_nat k P end.

Lemma check_nat_exact n P : check_nat n P <-> forall i, (i < n)%nat -> P i.
Proof.
  induction n; simpl.
  - split; [intros; lia | auto].
  - rewrite IHn. split.
    + intros [H T] i B. destruct (Nat.eq_dec i n); [subst; auto | apply T; lia].
    + intros H; split; [apply H; lia | intros; apply H; lia].
Qed.

Ltac dependent_box :=
  first [ solve [lia] |
    match goal with
    | B : _ < ?hi, x : Z |- _ =>
        is_ground hi;
        let upper := eval vm_compute in hi in
        let ok := eval vm_compute in (Z.leb upper 16) in
        constr_eq ok true;
        change hi with upper in B;
        let bound := fresh in assert (bound : 0 <= x < upper) by lia;
        finite_cases x 0 upper; dependent_box
    end
  | solve [vm_compute; intuition discriminate] ].

Fixpoint check_splits {A} (xs : list A) (P : list A -> list A -> Prop) :=
  P nil xs /\
  match xs with
  | nil => True
  | x :: tail => check_splits tail (fun l r => P (x :: l) r)
  end.

Lemma check_splits_exact {A} (xs : list A) P :
  check_splits xs P <-> forall l r, xs = l ++ r -> P l r.
Proof.
  revert P; induction xs as [|x xs IH]; intro P; simpl.
  - split; [intros [H _] [|a l] r E; simpl in E; inversion E; auto | intro H; split; [apply H; reflexivity | trivial]].
  - rewrite IH. split.
    + intros [H T] [|a l] r E; simpl in E; inversion E; subst; auto.
    + intro H. split; [apply H; auto | intros l r ->; apply H; auto].
Qed.

Ltac permute_closed :=
  lazymatch goal with
  | |- Permutation nil nil => constructor
  | |- @Permutation ?A (?x :: ?tail) ?ys =>
      let rec pick prefix rest :=
        lazymatch rest with
        | x :: ?more =>
            refine (@Permutation_cons_app A tail prefix more x _);
            cbn [app]; permute_closed
        | ?y :: ?more =>
            let pre := eval cbv [app] in (prefix ++ y :: nil)%list in
            pick pre more
        end in pick (@nil A) ys
  end.

Lemma check_pairs {A B} (xs : list (A * B)) (P : A -> B -> Prop) :
  check_list (fun p => P (fst p) (snd p)) xs <->
  forall x y, In (x,y) xs -> P x y.
Proof.
  rewrite check_members. split.
  - intros H x y. apply (H (x,y)).
  - intros H [x y]. apply H.
Qed.

Ltac relation_closure :=
  first [ solve [ground_leaf]
  | lazymatch goal with
    | |- _ /\ _ => split; relation_closure
    | |- _ \/ _ => first [left; relation_closure | right; relation_closure]
    | |- _ <-> _ => split; intro; relation_closure
    | |- forall x y, In (x, y) ?xs -> _ =>
        let ys := eval vm_compute in xs in
        refine (proj1 (check_pairs ys _) _); cbn [check_list fst snd]; relation_closure
    | |- @Permutation ?A ?xs ?ys => vm_compute; permute_closed
    | |- exists x : nat, _ =>
        eexists; progress hnf;
        match goal with
        | |- context [@eq nat ?n ?x] =>
            is_ground n; is_evar x; unify x n; relation_closure
        end
    | |- forall l r, ?xs = (l ++ r)%list -> _ =>
        let ys := eval vm_compute in xs in
        refine (proj1 (check_splits_exact ys _) _);
        cbn [check_splits]; relation_closure
    | |- @Forall ?A ?P ?xs =>
        let ys := eval vm_compute in xs in
        change (Forall P ys); apply (proj1 (check_list_exact P ys));
        cbn [check_list]; relation_closure
    | |- @NoDup ?A ?xs =>
        first [apply NoDup_nil | apply NoDup_cons;
          [simpl; intuition congruence | relation_closure]]
    | |- forall i : Z, ?lo < i < ?hi -> _ =>
        small_width lo hi; refine (proj1 (strict_points lo hi _) _);
        expose_points (lo+1) hi; relation_closure
    | |- forall i : Z, ?lo <= i < ?hi -> _ =>
        small_width lo hi; refine (proj1 (interval_points lo hi _) _);
        first [solve [vm_compute; repeat split; intuition discriminate] |
               expose_points lo hi; relation_closure]
    | |- forall i : Z, ?lo <= i <= ?hi -> _ =>
        small_width lo (hi+1); refine (proj1 (interval_points_closed lo hi _) _);
        expose_points lo (hi+1); relation_closure
    | |- forall i : nat, (i < ?n)%nat -> _ =>
        let k := eval vm_compute in n in
        let ok := eval vm_compute in (Nat.leb k 128) in constr_eq ok true;
        refine (proj1 (check_nat_exact k _) _); cbn [check_nat]; relation_closure
    | |- forall i : Z, ?G ?x i -> _ =>
        first [constr_eq G Z.le; intros; dependent_box |
               constr_eq G Z.lt; intros; dependent_box |
               unfold G; relation_closure]
    | |- forall i : Z, ?G i -> _ => unfold G; relation_closure
    | |- forall i : Z, _ => intros;
        repeat match goal with H : _ /\ _ |- _ => destruct H end; dependent_box
    | |- _ -> _ => intro; relation_closure
    end
  | progress hnf; relation_closure
  | solve [vm_compute; intuition discriminate]
  | solve [lia] ].

(* Negative observations require evidence too. Failure of positive search
   never proves the negation. *)
Ltac reject_interval :=
  let H := fresh in intro H; hnf in H;
  lazymatch type of H with
  | forall i : Z, ?lo <= i < ?hi -> _ =>
      small_width lo hi;
      apply (proj2 (interval_points lo hi _)) in H;
      vm_compute in H; intuition discriminate
  end.

Ltac join_witnesses :=
  first [eassumption |
    lazymatch goal with
    | |- exists _, _ => eexists; join_witnesses
    | |- _ /\ _ => split; join_witnesses
    end | progress hnf; join_witnesses | solve [ground_leaf]].
