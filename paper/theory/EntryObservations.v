(* A spatial justification for forgetting an inferred sequence. The
   capture and the entry may select different subheaps of one typed heap. *)
From Coq Require Import List ZArith Lia Sorting.Permutation.
Require Import CallEffects ObservedWords.
Import ListNotations.
Open Scope Z_scope.

Fixpoint lookup (t : layout) (h : heap) (a : Z) : option Z :=
  match h with
  | [] => None
  | c :: more =>
      if slot_dec (loc c) (Slot a t) then data c else lookup t more a
  end.

Lemma lookup_legal limit h t a x :
  legal limit h -> In (Cell (Slot a t) (Some x)) h -> lookup t h a = Some x.
Proof.
  induction h as [|c more IH]; simpl; [tauto|].
  intros [Ok [D L]] [->|I].
  - cbn [loc data]. destruct (slot_dec (Slot a t) (Slot a t)); congruence.
  - destruct (slot_dec (loc c) (Slot a t)) as [E|N]; [|now apply IH].
    specialize (D _ I).
    unfold address_ok, apart, stop, start in *. rewrite E in Ok, D. simpl in *. lia.
Qed.

Fixpoint cells (t : layout) (p : Z) (xs : list Z) : heap :=
  match xs with
  | [] => []
  | x :: tail => Cell (Slot p t) (Some x) :: cells t (p + width t) tail
  end.

Definition owns h t p xs :=
  exists frame, Permutation h (cells t p xs ++ frame).

Lemma cell_in_word t p xs i x :
  nth_error xs i = Some x ->
  In (Cell (Slot (p + Z.of_nat i * width t) t) (Some x)) (cells t p xs).
Proof.
  revert p i. induction xs as [|y ys IH]; intros p [|i] H; try discriminate.
  - injection H as <-. replace (p + Z.of_nat 0 * width t) with p by lia.
    now left.
  - right. rewrite Nat2Z.inj_succ.
    replace (p + Z.succ (Z.of_nat i) * width t)
       with (p + width t + Z.of_nat i * width t) by ring.
    now apply IH.
Qed.

Lemma spatial_readback limit h t p xs :
  legal limit h -> owns h t p xs -> reads_span (lookup t h) p (width t) xs.
Proof.
  intros L [frame E] i x I. apply (lookup_legal _ _ _ _ _ L).
  eapply Permutation_in; [apply Permutation_sym, E|].
  apply in_or_app. left. now apply cell_in_word.
Qed.

Lemma word_prefix h t p xs ys :
  owns h t p (xs ++ ys) -> owns h t p xs.
Proof.
  assert (E : forall a, exists rest, cells t a (xs ++ ys) = cells t a xs ++ rest).
  { induction xs as [|x xs IH]; intro a.
    - exists (cells t a ys). reflexivity.
    - destruct (IH (a + width t)) as [rest eqn].
      exists rest. simpl. now rewrite eqn. }
  intros [frame P]. destruct (E p) as [rest R].
  exists (rest ++ frame). now rewrite R, <- app_assoc in P.
Qed.

Section Input.
  Context {B : Type} (pure : B -> Prop) (address : B -> Z) (word : B -> list Z).
  Variable (limit : Z) (h : heap) (t : layout) (base : Z) (observed : list Z).
  Hypothesis legal_capture : legal limit h.
  Hypothesis observed_part : owns h t base observed.

  (* Keep only necessary pure conditions. No size or alias assumption is
     needed for the exclusion direction. The captured part may be shorter. *)
  Theorem exclude_all (entry : B -> Prop) :
    (forall b, entry b -> pure b /\ owns h t (address b) (word b)) ->
    ~ (exists b, pure b /\
        compatible_span (address b) base (width t) (word b) observed) ->
    ~ (exists b, entry b).
  Proof.
    intros project refute [b E]. destruct (project b E) as [P W].
    apply refute. exists b. split; [exact P|].
    intros _. exists (lookup t h). split;
      apply (spatial_readback limit); assumption.
  Qed.

  (* If all compatible words have the observed shape, forgetting the frame
     loses no information for this fragment. *)
  Theorem fixed_word_exact :
    (forall b, pure b -> address b = base /\ length (word b) = length observed) ->
    ((exists b, pure b /\ owns h t (address b) (word b)) <->
     (exists b, pure b /\ compatible_span (address b) base (width t) (word b) observed)).
  Proof.
    intros rigid. split; intros [b [P W]]; exists b; split; try assumption.
    - intros _. exists (lookup t h). split;
        apply (spatial_readback limit); assumption.
    - destruct (rigid b P) as [E N]. rewrite E in W |- *.
      apply compatible_readback in W.
      now rewrite (same_count_readback _ _ W N).
  Qed.

  (* A delimiter gives a second exact fragment, even with an unknown
     caller-owned suffix past the first delimiter. *)
  Theorem terminated_word_exact mark payload suffix (prefix : B -> list Z) :
    observed = payload ++ mark :: suffix ->
    ~ In mark payload ->
    (forall b, pure b -> address b = base /\ word b = prefix b ++ [mark]
                            /\ ~ In mark (prefix b)) ->
    ((exists b, pure b /\ owns h t (address b) (word b)) <->
     (exists b, pure b /\ compatible_span (address b) base (width t) (word b) observed)).
  Proof.
    intros E D rigid. split; intros [b [P W]]; exists b; split; try assumption.
    - intros _. exists (lookup t h). split;
        apply (spatial_readback limit); assumption.
    - destruct (rigid b P) as [B0 [X N]]. rewrite B0, X in W |- *.
      apply compatible_readback in W. rewrite E in W.
      rewrite (delimited_readback mark _ _ suffix W N D).
      apply (word_prefix _ _ _ _ suffix). rewrite <- app_assoc. simpl.
      now rewrite <- E.
  Qed.
End Input.

(* A missing mathematical interpretation is a different source of
   ambiguity. A single verdict must be sound for each allowed completion. *)
Theorem opposing_interpretations {I : Type} (P : I -> Prop) a b (v : option bool) :
  P a -> ~ P b ->
  (forall i, v = Some true -> P i) ->
  (forall i, v = Some false -> ~ P i) ->
  v = None.
Proof.
  intros A B yes no. destruct v as [[|]|]; [exfalso; exact (B (yes b eq_refl))|
    exfalso; exact (no a eq_refl A)|reflexivity].
Qed.
