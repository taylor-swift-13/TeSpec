(* The family is indexed by complete precondition matches, including
   the frame. An observer may inspect the post-state but not this index.
   Empty fibers cannot witness either test. *)
From Coq Require Import List ZArith.
Require Import CallEffects ObservationBasis.
Set Implicit Arguments.

Definition enabled (row : outcome -> Prop) := exists o, row o.
Definition contained (a b : outcome -> Prop) :=
  forall o, a o -> exists u, b u /\ same o u.
Definition union_of {W : Type} (s : W -> outcome -> Prop) o :=
  exists w, s w o.
Definition below_each {W V : Type} (s : W -> outcome -> Prop)
    (t : V -> outcome -> Prop) :=
  forall w, enabled (s w) -> exists v, enabled (t v) /\ contained (t v) (s w).

(* There need not be a finite enumeration of the matches. Only the
   observable support of each enabled source row needs a finite basis. *)
Definition based {W : Type} (s : W -> outcome -> Prop) :=
  forall w, enabled (s w) -> exists sample : list outcome,
    (forall b, In b sample -> s w b) /\ represents sample (s w).

Section Matching.
  Context {X W V : Type} (n : Z) (sigma : X -> option Z).
  Variable s : W -> outcome -> Prop.
  Variable t : V -> outcome -> Prop.
  Hypothesis legal_s : forall w o, s w o -> admissible n o.

  Definition may_call {A : Type} (f : A -> outcome -> Prop) p :=
    exists o, union_of f o /\ observes n sigma p o.
  Definition can_ensure {A : Type} (f : A -> outcome -> Prop) p :=
    exists a, enabled (f a) /\ forall o, f a o -> observes n sigma p o.

  Theorem path_transfer :
      (forall p, may_call s p -> may_call t p) <->
      contained (union_of s) (union_of t).
  Proof.
    split.
    - intros H o [w S].
      assert (C : may_call s (characteristic o)).
      { exists o. split; [now exists w|].
        apply characteristic_exact. split; [exact (legal_s S)|apply same_refl]. }
      destruct (H _ C) as [u [T O]].
      apply characteristic_exact in O as [_ E]. exists u. split; [exact T|now apply same_sym].
    - intros C p [o [S O]]. destruct (C o S) as [u [T E]].
      exists u. split; [exact T|now apply (proj1 (transport n sigma p E))].
  Qed.

  Theorem strategy_transfer (B : based s) :
      (forall p, can_ensure s p -> can_ensure t p) <-> below_each s t.
  Proof.
    split.
    - intros H w L. destruct (B w L) as [sample [I D]].
      assert (A : can_ensure s (alternatives sample)).
      { exists w. split; [exact L|]. intros o S. apply alternatives_exact.
        split; [exact (legal_s S)|now apply D]. }
      destruct (H _ A) as [v [N K]].
      exists v. split; [exact N|]. intros o T.
      destruct (proj1 (alternatives_exact n sigma sample o) (K o T))
        as [_ [b [M E]]].
      exists b. split; [now apply I|exact E].
    - intros C p [w [L K]]. destruct (C w L) as [v [N D]].
      exists v. split; [exact N|]. intros o T.
      destruct (D o T) as [b [I E]]. apply (proj2 (transport n sigma p E)).
      exact (K b I).
  Qed.
End Matching.

(* Splitting one nondeterministic call into two deterministic matches
   leaves all paths intact and can turn a false assertion into a success. *)
Definition one_row (_ : unit) (o : outcome) := o = (0%Z, nil) \/ o = (1%Z, nil).
Definition split_rows (b : bool) (o : outcome) :=
  o = (if b then 0%Z else 1%Z, nil).

Example same_paths_different_strategies {X : Type} n (sigma : X -> option Z) :
    (forall p, may_call n sigma one_row p <-> may_call n sigma split_rows p) /\
    (exists p, can_ensure n sigma split_rows p /\ ~can_ensure n sigma one_row p).
Proof.
  split.
  - assert (U : forall o, union_of one_row o <-> union_of split_rows o).
    { intros o. split.
      - intros [_ [E|E]]; [now exists true|now exists false].
      - intros [[] E]; exists tt; [now left|now right]. }
    intro p. unfold may_call. setoid_rewrite U. reflexivity.
  - exists (characteristic (0%Z, nil)). split.
    + exists true. split; [eexists; reflexivity|].
      intros o E. unfold split_rows in E. subst o.
      apply characteristic_exact. split; [exact I|apply same_refl].
    + intros [w [_ P]]. specialize (P (1%Z, nil) (or_intror eq_refl)).
      apply characteristic_exact in P as [_ [E _]]. discriminate.
Qed.
