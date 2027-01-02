(* A cut fixes the spatial problem, including the frame. Interpretations
   vary only in the pure observations they support at this cut. *)
Module PureGuards.
Section Choice.
Context {A : Type}.
Definition below (P Q : A -> Prop) := forall a, P a -> Q a.
Variable models : (A -> Prop) -> Prop.

(* W packages the entire binding, even if the guard asks for only one
   component. Demand w can be infinite. For example it can be the image
   of all legal indices of an abstract sequence at w. *)
Definition choice :=
  forall (W : Type) (fits : W -> Prop) (demand : W -> A -> Prop),
    (forall P, models P -> exists w, fits w /\ below (demand w) P) ->
    exists w, fits w /\ forall P, models P -> below (demand w) P.

Theorem choice_iff_least :
  choice <-> exists L, models L /\ forall P, models P -> below L P.
Proof.
  split.
  - intro C. apply (C (A -> Prop) models (fun P => P)).
    intros P M. exists P. split; [exact M|intros a H; exact H].
  - intros (L & M & Le) W fits need success.
    destruct (success L M) as (w & F & D).
    exists w. split; [exact F|].
    intros P MP a H. apply Le; [exact MP|now apply D].
Qed.
End Choice.

Section Rules.
Context {A : Type}.
(* Each enabled rule is a checked implication. The index and its
   domain proof can both be parameters of a rule. *)
Variables (seen : A -> Prop) (rule : (A -> Prop) -> A -> Prop)
          (forbidden : (A -> Prop) -> Prop).

Record model (P : A -> Prop) : Prop := {
  reads : below seen P;
  closed : forall D a, rule D a -> below D P -> P a;
  consistent : forall D, forbidden D -> below D P -> False
}.

Inductive derived : A -> Prop :=
| observation a : seen a -> derived a
| consequence D a : rule D a -> (forall b, D b -> derived b) -> derived a.

Lemma derives_only P : model P -> below derived P.
Proof.
  intros [R C _] a H. induction H as [a H|D a B _ IH].
  - now apply R.
  - exact (C D a B IH).
Qed.

(* Negative constraints can eliminate a path, never justify a
   successful witness at a supposedly live cut. *)
Theorem live_iff_no_conflict :
  (exists P, model P) <-> (forall D, forbidden D -> below D derived -> False).
Proof.
  split.
  - intros [P H] D N S. apply (consistent _ H D N).
    intros a Da. exact (derives_only P H a (S a Da)).
  - intro N. exists derived. constructor.
    + exact observation.
    + exact consequence.
    + exact N.
Qed.

Lemma derived_model : (exists P, model P) -> model derived.
Proof.
  intro H. constructor; [exact observation | exact consequence |].
  now apply live_iff_no_conflict.
Qed.

Context {W I : Type}.
Variables (fits : W -> Prop) (guard : W -> I -> Prop) (ask : W -> I -> A).

Theorem one_indexed_witness (live : exists P, model P) :
  (forall P, model P -> exists w, fits w /\
     forall i, guard w i -> P (ask w i)) <->
  exists w, fits w /\ forall i, guard w i -> derived (ask w i).
Proof.
  split.
  - intro H. exact (H derived (derived_model live)).
  - intros (w & F & D) P H. exists w. split; [exact F|].
    intros i G. exact (derives_only P H _ (D i G)).
Qed.

(* The actual interpretation follows from the spatial premises on
   this very heap. Projecting out the facts does not consume the frame. *)
Context {H : Type}.
Variables (src : H -> Prop) (actual : H -> A -> Prop).
Hypothesis extract : forall h, src h -> model (actual h).

Corollary lift_at_cut
    (plan : exists w, fits w /\ forall i, guard w i -> derived (ask w i)) :
  forall h, src h -> exists w, fits w /\ forall i, guard w i -> actual h (ask w i).
Proof.
  intros h S. pose proof (extract h S) as M.
  exact (proj2 (one_indexed_witness (ex_intro _ _ M)) plan _ M).
Qed.

Corollary infeasible_cut D :
  forbidden D -> below D derived -> forall h, ~ src h.
Proof.
  intros Bad Known h S.
  exact (proj1 live_iff_no_conflict (ex_intro _ _ (extract h S)) D Bad Known).
Qed.
End Rules.

(* With just a disjunction, two singleton models admit a local witness
   each but do not admit a common one. *)
Example disjunction_without_choice :
  ~ choice (fun P : bool -> Prop => P true \/ P false).
Proof.
  intro C. destruct (proj1 (choice_iff_least _) C) as (L & [T|F] & least).
  - specialize (least (fun b => b = false) (or_intror eq_refl) true T).
    discriminate.
  - specialize (least (fun b => b = true) (or_introl eq_refl) false F).
    discriminate.
Qed.
End PureGuards.
