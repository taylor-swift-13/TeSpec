(* A symbol can denote a value, a predicate, or a function of any arity.
   Interpretations are compared one symbol at a time. *)
From Coq Require Import Lists.List Bool.Bool.

Section Support.
Context {Symbol : Type} {Value : Symbol -> Type}.
Local Notation Model := (forall i, Value i).
Variables Law V : Model -> Prop.

Definition agrees_on (S : Symbol -> Prop) (x y : Model) :=
  forall i, S i -> x i = y i.

(* Quantifying over ordered pairs gives both directions. *)
Definition sufficient (S : Symbol -> Prop) :=
  forall x y, Law x -> Law y -> agrees_on S x y -> V x -> V y.

Definition opposite (x y : Model) := Law x /\ Law y /\ V x /\ ~ V y.

Definition hits (S : Symbol -> Prop) :=
  forall x y, opposite x y -> exists i, S i /\ x i <> y i.

Definition single_flip (i : Symbol) :=
  exists x y, opposite x y /\ x i <> y i /\ agrees_on (fun j => j <> i) x y.

(* One checked edge rules out every projection omitting its label.
   No assumption about closure of Law or decidability of V is used here. *)
Lemma flip_forces S i : sufficient S -> single_flip i -> ~ ~ S i.
Proof.
  intros H (x & y & (L & R & P & N) & _ & A) omit.
  apply N. apply (H x y L R); [|exact P].
  intros j J. apply A. intros ->. contradiction.
Qed.

Hypothesis decide : forall x, Law x -> {V x} + {~ V x}.

Lemma sufficient_iff_separates S :
  sufficient S <-> forall x y, opposite x y -> ~ agrees_on S x y.
Proof.
  split.
  - intros H x y (L & R & P & N) A. exact (N (H x y L R A P)).
  - intros H x y L R A P. destruct (decide y R) as [Y|N]; [exact Y|].
    exfalso. apply (H x y); [repeat split; assumption|exact A].
Qed.

Lemma hits_suffice S : hits S -> sufficient S.
Proof.
  intros H. apply sufficient_iff_separates. intros x y O A.
  destruct (H x y O) as (i & I & D). exact (D (A i I)).
Qed.

Variable symbols : list Symbol.
Hypothesis covered : forall i, In i symbols.

(* For arbitrary laws a finite scan extracts the hit if individual
   comparisons are decidable. The path argument below avoids this test. *)
Theorem sufficient_iff_hits (S : Symbol -> Prop)
    (member : forall i, {S i} + {~ S i})
    (compare : forall i (u v : Value i), {u = v} + {u <> v}) :
  sufficient S <-> hits S.
Proof.
  split; [|apply hits_suffice].
  intros H x y O.
  assert (scan : forall l,
      (forall i, In i l -> S i -> x i = y i) \/ exists i, S i /\ x i <> y i).
  { induction l as [|i l [rest|found]].
    - left. intros j [].
    - destruct (member i) as [I|I].
      + destruct (compare i (x i) (y i)) as [E|D].
        * left. intros j [<-|J] P; [exact E|exact (rest j J P)].
        * right. now exists i.
      + left. intros j [<-|J] P; [contradiction|exact (rest j J P)].
    - now right. }
  destruct (scan symbols) as [A|D]; [|exact D].
  exfalso. apply (proj1 (sufficient_iff_separates S) H x y O).
  intros i. exact (A i (covered i)).
Qed.

Hypothesis same_symbol : forall i j : Symbol, {i = j} + {i <> j}.
Hypothesis extensional : sufficient (fun _ => True).
Hypothesis replaceable : forall x y i, Law x -> Law y ->
  exists z, Law z /\ z i = y i /\ agrees_on (fun j => j <> i) z x.

(* Walk from a positive model to a negative one by copying coordinates
   from the latter. Each step preserves agreement off the remaining list.
   The changed coordinate must differ in the original models too. *)
Theorem localize_flip x y :
  opposite x y -> exists i, x i <> y i /\ single_flip i.
Proof.
  assert (off : forall i, ~ In i symbols -> x i = y i).
  { intros i H. exfalso. exact (H (covered i)). }
  clear covered. revert x off.
  induction symbols as [|i todo IH]; intros x off (L & R & P & N).
  - exfalso. apply N. apply (extensional x y L R); [|exact P].
    intros i _. apply off. intros [].
  - destruct (replaceable x y i L R) as (z & Z & at_i & away).
    destruct (decide z Z) as [Q|B].
    + assert (next : forall j, ~ In j todo -> z j = y j).
      { intros j out. destruct (same_symbol j i) as [->|D]; [exact at_i|].
        rewrite (away j D). apply off. intros [E|E]; [apply D; symmetry|apply out]; exact E. }
      destruct (IH z next (conj Z (conj R (conj Q N)))) as (j & D & F).
      exists j. split; [|exact F].
      assert (K : j <> i) by (intros ->; contradiction).
      now rewrite <- (away j K).
    + assert (D : x i <> z i).
      { intro E. apply B. apply (extensional x z L Z); [|exact P].
        intros j _. destruct (same_symbol j i) as [->|K]; [exact E|symmetry; apply away; exact K]. }
      exists i. split; [now rewrite <- at_i|].
      exists x, z. repeat split; try assumption.
      intros j K. symmetry. exact (away j K).
Qed.

Theorem hits_iff_contains_flips S :
  hits S <-> forall i, single_flip i -> S i.
Proof.
  split.
  - intros H i (x & y & O & _ & away).
    destruct (H x y O) as (j & J & D).
    destruct (same_symbol j i) as [<-|K]; [exact J|contradiction (D (away j K))].
  - intros H x y O. destruct (localize_flip x y O) as (i & D & F).
    exists i. split; [now apply H|exact D].
Qed.

(* The set of labels is defined semantically. Only membership in the
   competing projection needs a decision, even for function-valued symbols. *)
Theorem least_support :
  sufficient single_flip /\
  forall S : Symbol -> Prop, (forall i, {S i} + {~ S i}) ->
    (sufficient S <-> forall i, single_flip i -> S i).
Proof.
  split.
  - apply hits_suffice, hits_iff_contains_flips. auto.
  - intros S member. split.
    + intros H i F. destruct (member i); [assumption|].
      contradiction (flip_forces S i H F).
    + intro H. apply hits_suffice, hits_iff_contains_flips. exact H.
Qed.

Corollary replaceable_iff_hits (S : Symbol -> Prop)
    (member : forall i, {S i} + {~ S i}) :
  sufficient S <-> hits S.
Proof.
  rewrite hits_iff_contains_flips. exact (proj2 least_support S member).
Qed.
End Support.

(* The two legal rows are 00 and 11. Each singleton decides the verdict,
   but their intersection does not. *)
Definition linked (x : bool -> bool) := x true = x false.
Definition reads_left (x : bool -> bool) := x true = true.

Lemma linked_singleton b :
  sufficient linked reads_left (fun i => i = b).
Proof.
  intros x y L R A H. specialize (A b eq_refl).
  unfold reads_left in *. destruct b; [now rewrite <- A|now rewrite R, <- A, <- L].
Qed.

Example linked_opposite_without_flips :
  opposite linked reads_left (fun _ => true) (fun _ => false) /\
  forall i, ~ single_flip linked reads_left i.
Proof.
  split; [repeat split; discriminate|].
  intros i F. apply (flip_forces _ _ _ _ (linked_singleton (negb i)) F).
  destruct i; discriminate.
Qed.

Example linked_has_no_least :
  ~ exists S, sufficient linked reads_left S /\
    forall T : bool -> Prop, (forall i, {T i} + {~ T i}) ->
      sufficient linked reads_left T -> forall i, S i -> T i.
Proof.
  intros (S & H & least).
  assert (E : false = true).
  { apply (H (fun _ => true) (fun _ => false)); try reflexivity.
    intros i I. specialize (least _ (fun j => bool_dec j (negb i))
                                (linked_singleton (negb i)) i I).
    destruct i; discriminate. }
  discriminate.
Qed.
