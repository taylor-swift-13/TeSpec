(* One unsolved logical argument. A row lists values for which replacing
   every occurrence in one demanded atom gives a matching typed atom.
   Empty rows constrain the proof, but contribute no candidate. *)
From Coq Require Import List Bool.
Require Import CallEffects ObservationFrames.
Import ListNotations.
Set Implicit Arguments.

Section Intersection.
Context {A : Set} (eqd : forall x y : A, {x = y} + {x <> y}).

Definition supports (rows : list (list A)) (x : A) :=
  (exists r, In r rows /\ In x r) /\
  forall r, In r rows -> r <> [] -> In x r.

Definition accepts (x : A) (row : list A) :=
  match row with
  | [] => true
  | _ => if in_dec eqd x row then true else false
  end.

Definition common_values (rows : list (list A)) :=
  nodup eqd (filter (fun x => forallb (accepts x) rows) (concat rows)).

Lemma accepts_iff x r : accepts x r = true <-> (r <> [] -> In x r).
Proof.
  destruct r as [|a r].
  - split; [intros K E; contradiction|reflexivity].
  - unfold accepts. destruct (in_dec eqd x (a :: r)); split; auto.
    + discriminate.
    + intro H. exfalso. apply n, H. discriminate.
Qed.

Lemma common_values_spec rows x :
  In x (common_values rows) <-> supports rows x.
Proof.
  unfold common_values, supports. rewrite nodup_In, filter_In, in_concat, forallb_forall.
  split; intros [E H]; split; auto.
  - intros r I. apply accepts_iff, H, I.
  - intros r I. apply accepts_iff, H, I.
Qed.

Definition propose_value rows :=
  match common_values rows with
  | [x] => Some x
  | _ => None
  end.

Theorem proposed_iff rows x :
  propose_value rows = Some x <->
  supports rows x /\ (forall y, supports rows y -> y = x).
Proof.
  assert (ND : NoDup (common_values rows)) by apply NoDup_nodup.
  unfold propose_value. split.
  - destruct (common_values rows) as [|y [|z rest]] eqn:K; try discriminate.
    intro E. injection E as E. subst y.
    split; [apply common_values_spec; rewrite K; now left|].
    intros t H. apply common_values_spec in H.
    rewrite K in H. destruct H as [<-|[]]. reflexivity.
  - intros [S U]. apply common_values_spec in S.
    destruct (common_values rows) as [|a r] eqn:K; [contradiction|].
    assert (All : forall z, In z (a :: r) -> z = x).
    { intros z I. apply U, common_values_spec. now rewrite K. }
    assert (a = x) by (apply All; now left). subst a.
    destruct r as [|b r]; [reflexivity|].
    assert (b = x) by (apply All; now right; left).
    subst b. inversion ND as [|? ? Contra _]. exfalso. apply Contra. now left.
Qed.

(* The previous exit just supplies rows. It is checked on its own.
   A selected argument never enters the hypotheses of the next VC. *)
Context {G : Set -> Type} (s : observed_snapshot G) (r e : observed_env G).
Context (n : BinNums.Z) (h : heap) (pre : observed_formula (observed_scope G A)).
Hypothesis fit : forall B (i : G B), @observed_fill G s r B i = @e B i.

Theorem observed_call_checked x :
  observed_holds n (observed_project pre (observed_mask s)) (observed_push r x) h ->
  observed_holds n (ObservedEx pre) e h.
Proof.
  intro C. exists x.
  now apply (observed_project_exact n pre _ _ _ h (observed_shadow s r e x fit)).
Qed.

(* Relative completeness requires every legal witness to be visible
   in the intersection. No such hypothesis is used to certify a call. *)
Theorem observed_call_exact rows x :
  propose_value rows = Some x ->
  (forall y, observed_holds n pre (observed_push e y) h -> supports rows y) ->
  (observed_holds n (ObservedEx pre) e h <->
   observed_holds n (observed_project pre (observed_mask s)) (observed_push r x) h).
Proof.
  intros K C. apply proposed_iff in K as [_ U].
  rewrite (observed_project_exact n pre _ _ _ h (observed_shadow s r e x fit)).
  split; [intros [y H]; now rewrite <- (U y (C y H))|intro H; now exists x].
Qed.
End Intersection.

(* Even a unique syntactic match says nothing about values missing from
   the observed atoms. Failing the selected guard cannot refute the call. *)
Example unseen_solution :
  let rows := [[false; true]; [true]; []] in
  let guard := fun b => b = false in
  propose_value Bool.bool_dec rows = Some true /\
  ~ guard true /\ (exists b, guard b).
Proof. cbn. split; [reflexivity|]. split; [discriminate|now exists false]. Qed.
