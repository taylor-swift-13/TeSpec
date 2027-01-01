From Coq Require Import ZArith Lia List Sorting.Permutation Sorting.Sorted.
Require Import GroundIntervals GroundRelations.
Local Open Scope Z_scope.

(* Constructor search after evaluation of closed comparison expressions.
   No order axioms, equality oracle, or specification-specific rules. *)
Ltac close_with fuel :=
 lazymatch goal with
 | |- _ /\ _ => split; close_with fuel
 | |- _ \/ _ => first [solve [left; close_with fuel] | right; close_with fuel]
 | |- @eq _ _ _ => reflexivity
 | _ => first [exact I | solve [lia] | discriminate
              |lazymatch fuel with
               | S ?d => constructor; vm_compute; close_with d
               end]
 end.
Ltac closed_atom := close_with 32%nat.

Ltac closed_index :=
 lazymatch goal with
 | |- @ex Z ?P =>
     let body := eval cbv beta iota zeta in (P 0) in
     lazymatch body with
     | ((?lo <= _ < ?hi) /\ _) =>
       small_width lo hi;
       let n := eval vm_compute in (Z.to_nat (hi - lo)) in
       let rec try_index i fuel :=
         lazymatch fuel with
         | S ?d =>
             first [solve [exists i; vm_compute; closed_atom]
                   |let j := eval vm_compute in (i + 1) in try_index j d]
         end in try_index lo n
     end
 end.

Ltac closed_pairs :=
 lazymatch goal with
 | |- _ /\ _ => split; closed_pairs
 | |- forall i : Z, ?lo <= i < ?hi -> _ =>
     small_width lo hi; refine (proj1 (interval_points lo hi _) _);
     expose_points lo hi; closed_pairs
 | |- Forall2 _ nil nil => constructor
 | |- Forall2 _ (_ :: _) (_ :: _) =>
     constructor; [closed_index | closed_pairs]
 | |- @Permutation _ _ _ => vm_compute; permute_closed
 | |- StronglySorted _ _ => ordered_spine ltac:(vm_compute; closed_atom)
 | _ => first [solve [reflexivity] | progress hnf; closed_pairs
              |vm_compute; closed_atom]
 end.

(* One proof search over every candidate, retaining the index only after
   all obligations at that index have closed. The script checks the
   chosen arm again in its own theorem. *)
Ltac select_closed_from i :=
  lazymatch goal with
  | |- ?P \/ _ =>
    first [solve [let H := fresh in assert (H : P) by (solve [closed_pairs]);
                  left; idtac "CLOSED_ARM" i; exact H]
          | right; let j := eval compute in (S i) in select_closed_from j]
  end.

Ltac select_closed := select_closed_from O.

Lemma zipped_head {A B : Type} (R : A -> B -> Prop) x y xs ys :
  Forall2 R (x::xs) (y::ys) -> R x y.
Proof. inversion 1; assumption. Qed.

Lemma missing_support {A : Type} (xs ys : list A) z :
  Permutation xs ys -> In z xs -> ~In z ys -> False.
Proof. intros P X Y. apply Y; eapply Permutation_in; eauto. Qed.

Lemma sorted_head {A : Type} (R : A -> A -> Prop) x y xs :
  StronglySorted R (x::y::xs) -> R x y.
Proof. inversion 1; subst. match goal with H : Forall _ _ |- _ => inversion H end. assumption. Qed.

Ltac reject_index H :=
  apply zipped_head in H;
  let i := fresh in let B := fresh in let P := fresh in
  destruct H as [i [B P]];
  lazymatch type of B with
  | ?lo <= i < ?hi =>
    small_width lo hi;
    let lower := eval vm_compute in lo in let upper := eval vm_compute in hi in
    change (lower <= i < upper) in B;
    finite_cases i lower upper; vm_compute in P; intuition discriminate
  end.

Ltac seek_absent H xs :=
  lazymatch xs with
  | ?x :: ?tl =>
    first [solve [eapply (missing_support _ _ x H); vm_compute; intuition discriminate]
          |seek_absent H tl]
  end.

Ltac refute_atom fuel P :=
  first [solve [discriminate P] | solve [lia] |
    lazymatch type of P with
    | _ \/ _ => destruct P as [P|P]; refute_atom fuel P
    | _ /\ _ => let A := fresh in let B := fresh in destruct P as [A B];
                first [solve [refute_atom fuel A] | refute_atom fuel B]
    | @eq _ _ _ => fail
    | _ => lazymatch fuel with
           | S ?d => clear -P; inversion P; subst; clear P;
                     match goal with H : _ |- _ => vm_compute in H; refute_atom d H end
           end
    end].

Ltac reject_closed :=
  let A := fresh in intros [A | []];
  repeat match goal with
         | H : _ /\ _ |- _ => destruct H
         end;
  match goal with
  | H : _ |- _ =>
    hnf in H; clear -H;
    lazymatch type of H with
    | Forall2 _ _ _ => solve [reject_index H]
    | Permutation ?xs _ => solve [seek_absent H xs]
    | StronglySorted _ _ => solve [vm_compute in H; apply sorted_head in H;
                                 vm_compute in H; refute_atom 4%nat H]
    end
  end.
