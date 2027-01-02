(* A zero-step assertion changes the description of the owned heap. The
   continuation can observe the return value, safety events and final
   resources. Its relation includes every admitted callee choice. *)
From Coq Require Import List ZArith Sorting.Permutation.
Require Import CallEffects FootprintReplay.
Import ListNotations.
Set Implicit Arguments.
Open Scope Z_scope.

Module FoldedEntry.

Definition image {E : Type} (P : heap -> Prop) (K : heap -> E -> Prop) e :=
  exists d, P d /\ K d e.
Definition respects {E : Type} (K : heap -> E -> Prop) :=
  forall d d' e, Permutation d d' -> K d e -> K d' e.
Definition covers {E : Type} (p q : E -> Prop) := forall e, q e -> p e.
Definition detects {E : Type} (p bad : E -> Prop) := exists e, p e /\ bad e.
Definition verifies {E : Type} (p post : E -> Prop) := forall e, p e -> post e.

(* Constructive in both directions. Distinguish one observation with
   equality for the negative test and with membership for the positive. *)
Theorem exact_reflection {E : Type} (p q : E -> Prop) :
  (forall bad, detects q bad -> detects p bad) <->
  (forall post, verifies p post -> verifies q post).
Proof.
  split.
  - intros H Q V e I.
    destruct (H (fun x => x = e) (ex_intro _ e (conj I eq_refl))) as [x [P ->]].
    exact (V _ P).
  - intros H B [e [I T]]. exists e. split; [exact (H p (fun _ x => x) e I)|exact T].
Qed.

Section Refold.
  Context {E : Type} (limit : Z) (h f : heap) (A : heap -> Prop).
  Variable K : heap -> E -> Prop.
  Definition fixed d := Permutation h (d ++ f).
  Definition widened d := legal limit (d ++ f) /\ A d.

  Hypothesis layout : legal limit h.
  Hypothesis stable : Replay.invariant A.
  Hypothesis entry : Replay.view h f A.

  Lemma cut_inclusion : covers (image widened K) (image fixed K).
  Proof.
    intros e [d [D T]]. exists d. split; [|exact T].
    split; [eapply legal_perm; eauto|].
    destruct entry as [k [F P]]. apply (@stable k d); [|exact P].
    exact (@Replay.cancel_frame _ _ _ _ F D).
  Qed.

  Theorem cut_positive (post : E -> Prop) :
    verifies (image widened K) post -> verifies (image fixed K) post.
  Proof. intros H e I. exact (H _ (cut_inclusion I)). Qed.

  (* Fix one computed complement. Reflection is exact on observations,
     even for a predicate with multiple concrete representations. *)
  Theorem cut_reflection d :
    respects K -> split_heap f h = Some d ->
    ((forall bad, detects (image widened K) bad -> detects (image fixed K) bad)
     <-> forall k, widened k -> covers (K d) (K k)).
  Proof.
    intros perm F. rewrite exact_reflection. split.
    - intros H k W e I.
      refine (H (K d) _ e (ex_intro _ k (conj W I))).
      intros x [u [U B]]. apply (@perm u d x); [|exact B].
      exact (@Replay.cancel_frame _ _ _ _ U (Replay.complement _ _ F)).
    - intros sim post H e [k [W I]]. apply H.
      exists d. split; [apply Replay.complement; exact F|apply (sim k W e I)].
  Qed.
End Refold.

(* A sufficient local condition for the converse. The next call may
   have different hidden intermediate states. Each one must have a
   matching fixed successor with all of its observable continuations. *)
Theorem cut_composition {S E : Type} (step : heap -> S -> Prop)
    (suffix : S -> E -> Prop) (R : S -> S -> Prop) d k :
  (forall t, step k t -> exists u, step d u /\ R u t) ->
  (forall u t, R u t -> covers (suffix u) (suffix t)) ->
  covers (fun e => exists u, step d u /\ suffix u e)
         (fun e => exists t, step k t /\ suffix t e).
Proof.
  intros next close e [t [T B]]. destruct (next t T) as [u [U J]].
  exists u. split; [exact U|exact (close u t J e B)].
Qed.

Import Checks.
(* Two initialized words. The sum alone cannot justify rejecting a
   client that reads the first word. *)
Definition total_one d := exists x y, x + y = 1 /\
    Permutation [datum 4 x; datum 8 y] d.
Definition first_word d z := In (datum 4 z) d.
Example spurious_read :
  let h := [datum 4 0; datum 8 1] in
  legal 32 h /\ Replay.invariant total_one /\ Replay.view h [] total_one /\
  detects (image (widened 32 [] total_one) first_word) (eq 1) /\
  ~ detects (image (fixed h []) first_word) (eq 1).
Proof.
  cbv zeta. split; [apply valid_exact; reflexivity|].
  split.
  - intros d k D [x [y [E F]]]. exists x, y. split; [exact E|exact (Permutation_trans F D)].
  - split.
    + exists [datum 4 0; datum 8 1]. split; [reflexivity|].
      exists 0, 1. split; reflexivity.
    + split.
      * exists 1. split; [|reflexivity]. exists [datum 4 1; datum 8 0].
        split; [split|now left].
        -- apply valid_exact. reflexivity.
        -- exists 1, 0. split; reflexivity.
      * intros [z [[d [F I]] <-]]. unfold fixed in F. rewrite app_nil_r in F.
        apply (Permutation_in _ (Permutation_sym F)) in I.
        simpl in I. destruct I as [I|[I|I]]; discriminate || contradiction.
Qed.

End FoldedEntry.
