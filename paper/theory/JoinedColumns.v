From Coq Require Import Lists.List Sorting.Permutation.
Import ListNotations.

Module JoinedRows.

(* An occurrence carries its own payload through each transposition. *)
Lemma transport_rows {A B} (R : A -> B -> Prop) (xs xs' : list A)
    (P : Permutation xs xs') :
  forall ys, Forall2 R xs ys ->
    exists ys', Forall2 R xs' ys' /\
                Permutation (combine xs ys) (combine xs' ys').
Proof.
  induction P as [|a l r P IH|a b l|l m r P IH Q JH]; intros ys H.
  - inversion H; subst. exists []; split; constructor.
  - inversion H as [|? y ? tail Hy Ht]; subst.
    destruct (IH _ Ht) as [us [K E]].
    exists (y :: us); split; constructor; assumption.
  - inversion H as [|? y ? tail Hy Ht]; subst.
    inversion Ht as [|? z ? rest Hz Hr]; subst.
    exists (z :: y :: rest); split; [constructor; [assumption|constructor; assumption]|].
    apply perm_swap.
  - destruct (IH _ H) as [us [Hu E]], (JH _ Hu) as [vs [Hv F]].
    exists vs; split; [exact Hv|eapply Permutation_trans; eassumption].
Qed.

Lemma keys {A B} (R : A -> B -> Prop) xs ys :
  Forall2 R xs ys -> map fst (combine xs ys) = xs.
Proof. induction 1; simpl; congruence. Qed.

Theorem joint_permutation_iff {A B} (R : A -> B -> Prop)
    (functional : forall x y z, R x y -> R x z -> y = z)
    xs ys xs' ys' (H : Forall2 R xs ys) (K : Forall2 R xs' ys') :
  Permutation xs xs' <-> Permutation (combine xs ys) (combine xs' ys').
Proof.
  split.
  - intro P. destruct (transport_rows R xs xs' P ys H) as [zs [L E]].
    enough (zs = ys') by now subst zs.
    clear E P H. revert ys' K.
    induction L as [|x y l r H L IH]; intros us U; inversion U; subst.
    + reflexivity.
    + f_equal; [eapply functional; eassumption|auto].
  - intro P. apply (Permutation_map fst) in P.
    now rewrite (keys R _ _ H), (keys R _ _ K) in P.
Qed.

Example nonfunctional_counterexample :
  exists R : unit -> bool -> Prop,
    (exists x y z, R x y /\ R x z /\ y <> z) /\
    Forall2 R [tt] [false] /\ Forall2 R [tt] [true] /\
    Permutation [tt] [tt] /\
    ~ Permutation (combine [tt] [false]) (combine [tt] [true]).
Proof.
  exists (fun _ _ => True); split.
  - exists tt, true, false. repeat split; discriminate.
  - split; [constructor; constructor|].
    split; [constructor; constructor|].
    split; [reflexivity|].
    intro E. apply Permutation_length_1 in E. discriminate.
Qed.

(* combine truncates, so row membership alone cannot rule out a missing cell. *)
Lemma finite_table_iff {A B} (table : list (A * B)) xs ys :
  Forall2 (fun x y => In (x,y) table) xs ys <->
  length xs = length ys /\ incl (combine xs ys) table.
Proof.
  split.
  - intro H. induction H as [|x y l r Here More [E I]].
    + split; [reflexivity|intros z H; inversion H].
    + split; [simpl; now rewrite E|].
      intros z [<-|H]; auto.
  - revert ys. induction xs as [|x l IH]; intros [|y r] [E I];
      simpl in E; try discriminate; constructor.
    + apply I. now left.
    + apply IH. split; [now injection E|].
      intros z H. apply I. now right.
Qed.

End JoinedRows.
