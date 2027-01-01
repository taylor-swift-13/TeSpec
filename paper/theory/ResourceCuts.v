(* Frame-preserving composition of imported spatial entailments.
   Each continuation must work for every witness a rule can reveal. *)
From Coq Require Import List ZArith Sorting.Permutation.
Require Import CallEffects.
Import ListNotations.
Set Implicit Arguments.

Module SpatialCuts.

Definition view := heap -> Prop.
Definition pieces (xs : list view) (h : heap) :=
  exists parts, Forall2 (fun (P : view) a => P a) xs parts /\
                Permutation h (flat_map (@id heap) parts).

Lemma exchange xs ys h :
  Permutation xs ys -> pieces xs h -> pieces ys h.
Proof.
  intros P [parts [Hp E]].
  destruct (Permutation_Forall2 P Hp) as [rest [Hrest H]].
  exists rest. split; [exact H|].
  eapply Permutation_trans; [exact E|].
  exact (Permutation_flat_map (@id heap) Hrest).
Qed.

Lemma regroup xs ys h :
  pieces (xs ++ ys) h <->
  exists a b, Permutation h (a ++ b) /\ pieces xs a /\ pieces ys b.
Proof.
  split.
  - intros [parts [H E]].
    apply Forall2_app_inv_l in H as (p & q & X & Y & ->).
    rewrite flat_map_app in E.
    eexists; eexists. split; [exact E|].
    split; [exists p|exists q]; split; auto using Permutation_refl.
  - intros (a & b & P & (p & X & U) & (q & Y & V)).
    exists (p ++ q). split; [now apply Forall2_app|].
    rewrite flat_map_app. eapply Permutation_trans; [exact P|].
    now apply Permutation_app.
Qed.

Lemma legal_prefix n (a b : heap) : legal n (a ++ b) -> legal n a.
Proof.
  induction a as [|c a IH]; simpl; auto.
  intros [H [D T]]. split; [assumption|]. split.
  - intros d E. apply D, in_or_app. now left.
  - now apply IH.
Qed.

(* Packing and joining use unit as witness type. Premises of conditional
   laws must be discharged in the ambient logical context. *)
Definition law {A : Type} n xs (ys : A -> list view) :=
  forall h, legal n h -> pieces xs h -> exists w, pieces (ys w) h.

Inductive plan (n : Z) : list view -> list view -> Prop :=
| finish xs ys : Permutation xs ys -> plan n xs ys
| cut (A : Type) xs left frame (right : A -> list view) goal :
    Permutation xs (left ++ frame) ->
    law n left right ->
    (forall w, plan n (right w ++ frame) goal) ->
    plan n xs goal.

Theorem cuts_sound n xs ys : plan n xs ys ->
  forall h, legal n h -> pieces xs h -> pieces ys h.
Proof.
  induction 1 as [xs ys P | A xs left frame right goal P rule branches IH].
  - intros. eapply exchange; eauto.
  - intros h L E.
    apply (exchange P) in E. apply regroup in E as (a & b & Q & X & F).
    destruct (rule a (legal_prefix n a b (legal_perm n Q L)) X) as [w H].
    apply (IH w h L), regroup. exists a, b. auto.
Qed.

Theorem frame_plan n xs ys : plan n xs ys -> forall f, plan n (xs ++ f) (ys ++ f).
Proof.
  induction 1 as [xs ys P | A xs left frame right goal P rule branches IH]; intro f.
  - apply finish. now apply Permutation_app_tail.
  - eapply cut with (frame := frame ++ f) (right := right) (left := left).
    + rewrite app_assoc. now apply Permutation_app_tail.
    + exact rule.
    + intro w. rewrite app_assoc. apply IH.
Qed.

Theorem compose_cuts n xs ys zs :
  plan n xs ys -> plan n ys zs -> plan n xs zs.
Proof.
  intros H K. induction H as [xs ys P | A xs left frame right goal P rule branches IH].
  - destruct K as [ys zs Q | A ys left frame right goal Q rule branches].
    + apply finish. now transitivity ys.
    + eapply cut; [exact (Permutation_trans P Q)|exact rule|exact branches].
  - eapply cut; [exact P|exact rule|]. intro w. now apply IH.
Qed.

(* Two uses of a proof still require two input footprints. *)
Corollary use_twice n xs ys us vs :
  plan n xs ys -> plan n us vs -> plan n (xs ++ us) (ys ++ vs).
Proof.
  intros X U. eapply compose_cuts; [exact (frame_plan X us)|].
  eapply compose_cuts; [apply finish, Permutation_app_comm|].
  eapply compose_cuts; [exact (frame_plan U ys)|apply finish, Permutation_app_comm].
Qed.

Definition owns (c : cell) : view := fun h => h = [c].

Example no_copy n c : legal n [c] ->
  ~ plan n [owns c] [owns c; owns c].
Proof.
  intros L P.
  assert (S : pieces [owns c] [c]).
  { exists [[c]]. split; [constructor; [reflexivity|constructor]|reflexivity]. }
  destruct (cuts_sound P L S) as [parts [H E]].
  inversion H as [|? a ? tail A T]; subst.
  inversion T as [|? b ? rest B R]; subst. inversion R; subst.
  unfold owns in *. subst. apply Permutation_length in E. discriminate.
Qed.

(* Invert a hidden model at a fixed boundary. Induction ranges over every
   other index. A step gives a smaller witness whose base case is excluded
   by the step guard. Nothing is assumed about the shape of those indices. *)
Section ForcedBase.
  Context {M I : Type} (sub : M -> M -> Prop) (wf : well_founded sub).
  Variable base : M.
  Variable R : I -> M -> view.
  Hypothesis step : forall i m h, R i m h ->
    R i base h \/ exists j child k, sub child m /\ R j child k /\ ~ R j base k.

  Theorem hidden_base i h :
    (exists m, R i m h) <-> R i base h.
  Proof.
    split; [|intro H; now exists base].
    intros [m H]. revert i h H.
    induction m as [m IH] using (well_founded_induction wf).
    intros i h H. destruct (step H) as [B|(j & child & k & S & C & N)].
    - exact B.
    - exfalso. apply N. exact (IH child S j k C).
  Qed.
End ForcedBase.

End SpatialCuts.
