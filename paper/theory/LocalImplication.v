(* A local implication is checked on one part of a symbolic state.  The
   branch and its existential witnesses may depend on that part.  They
   cannot change the heap on which the continuation is checked. *)
From Coq Require Import List ZArith Sorting.Permutation.
Require Import CallEffects ObservationFrames ResourceCuts.
Import ListNotations.
Set Implicit Arguments.

(* A With tuple instantiates both sides. Each post branch has its own
   tuple of witnesses. The list is the family belonging to this source. *)
Record local_rule (G : Set -> Type) := {
  local_input : Type;
  local_branch : Type;
  local_branches : list local_branch;
  local_answer : local_branch -> Type;
  local_left : local_input -> observed_formula G;
  local_right : local_input -> forall b, local_answer b -> observed_formula G
}.
Arguments local_right {G} a x b y : rename.

Section Implication.
  Context {G : Set -> Type} (n : Z) (s : observed_snapshot G).
  Variable a : local_rule G.

  (* Some F records a successful match. None checks applicability with
     an arbitrary complement and keeps the source, as for an observation. *)
  Definition local_frame := option (local_input a -> observed_formula G).

  Definition local_remainder (frame : local_frame) (x : local_input a) :=
    match frame with Some f => f x | None => observed_any end.

  Definition local_at (p : observed_formula G) r h :=
    observed_holds n (observed_project p s) r h.

  Lemma local_at_agrees p r h :
      observed_agrees s r -> (local_at p r h <-> observed_holds n p r h).
  Proof.
    intro A. apply observed_project_exact. intros T x.
    unfold observed_fill. destruct (@s T x) eqn:E; [symmetry; now apply A|auto].
  Qed.

  Definition local_applicable p (frame : local_frame) :=
    forall r h, local_at p r h -> exists x,
      local_at (ObservedStar (local_left a x) (local_remainder frame x)) r h.

  Definition local_implication :=
    forall x r d, legal n d -> local_at (local_left a x) r d ->
      exists b, In b (local_branches a) /\
        exists y, local_at (local_right a x b y) r d.

  Definition local_successor (p : observed_formula G) (frame : local_frame)
      (q : observed_formula G) :=
    match frame with
    | None => q = p
    | Some f => exists x b, In b (local_branches a) /\
        exists y, q = ObservedStar (local_right a x b y) (f x)
    end.

  (* Inline can discard even a successful match, retaining its check. *)
  Lemma local_forget_frame p frame :
      local_applicable p frame -> local_applicable p None.
  Proof.
    intros M r h H. destruct (M r h H) as (x & L & d & f & E & D & F).
    exists x. split; [exact L|]. exists d, f. split; [exact E|]. now split.
  Qed.

  (* With no known frame, applicability is exactly the existence of a
     footprint in the concrete heap. Nothing about the remainder is used. *)
  Theorem local_observation_exact p :
      local_applicable p None <->
      forall r h, observed_agrees s r -> observed_holds n p r h ->
        legal n h /\ exists x d f, split_heap d h = Some f /\
          observed_holds n (local_left a x) r d.
  Proof.
    split.
    - intros M r h A H.
      destruct (M r h (proj2 (local_at_agrees p h A) H)) as (x & L & d & f & E & D & F).
      destruct (@split_complete d h f E) as (g & S & _).
      split; [exact L|]. exists x, d, g. split; [exact S|].
      now apply (proj1 (local_at_agrees _ d A)).
    - intros M r h H.
      pose (e := observed_fill s r).
      assert (A : observed_agrees s e).
      { intros T x v E. unfold e, observed_fill. now rewrite E. }
      unfold local_at in H.
      rewrite (observed_project_exact n p s r e h (fun _ _ => eq_refl)) in H.
      destruct (M e h A H) as (L & x & d & f & S & D).
      exists x. split; [exact L|]. exists d, f. split; [now apply split_sound|].
      split; [|exact I].
      now apply (proj2 (observed_project_exact n _ s r e d (fun _ _ => eq_refl))).
  Qed.

  (* The law is used on exactly d. Even if several choices of x or d
     work, the proof never assembles two independently chosen frames. *)
  Theorem local_split p frame r h :
      local_applicable p frame -> local_implication ->
      observed_agrees s r -> observed_holds n p r h ->
      legal n h /\ exists x d f,
        Permutation h (d ++ f) /\ observed_holds n (local_left a x) r d /\
        observed_holds n (local_remainder frame x) r f /\
        exists b, In b (local_branches a) /\
          exists y, observed_holds n (local_right a x b y) r d.
  Proof.
    intros M Law A H.
    destruct (M r h (proj2 (local_at_agrees p h A) H)) as [x Cut].
    apply (proj1 (local_at_agrees _ h A)) in Cut.
    destruct Cut as (L & d & f & E & D & F).
    pose proof (SpatialCuts.legal_prefix n d f (legal_perm n E L)) as LD.
    destruct (Law x r d LD (proj2 (local_at_agrees _ d A) D)) as (b & B & y & Y).
    split; [exact L|]. exists x, d, f. split; [exact E|]. split; [exact D|].
    split; [exact F|]. exists b. split; [exact B|]. exists y.
    now apply (proj1 (local_at_agrees _ d A)).
  Qed.

  (* A successful check cannot discard all alternatives on a live heap. *)
  Theorem local_progress p frame r h :
      local_applicable p frame -> local_implication ->
      observed_agrees s r -> observed_holds n p r h ->
      exists q, local_successor p frame q /\ observed_holds n q r h.
  Proof.
    intros M Law A H.
    destruct (@local_split p frame r h M Law A H) as (L & x & d & f & E & D & F & b & B & y & Y).
    destruct frame as [rest|].
    - exists (ObservedStar (local_right a x b y) (rest x)). split.
      + exists x, b. split; [exact B|]. now exists y.
      + split; [exact L|]. exists d, f. auto.
    - exists p. split; [reflexivity|exact H].
  Qed.

  (* For a match, continuation proofs must cover every branch, with
     arbitrary post witnesses. They all receive the very same frame. *)
  Theorem local_all_branches p f (K : observed_formula G -> Prop) :
      (forall q, local_successor p (Some f) q -> K q) <->
      forall x b, In b (local_branches a) ->
        forall y, K (ObservedStar (local_right a x b y) (f x)).
  Proof.
    split.
    - intros T x b B y. apply T. exists x, b. split; [exact B|]. now exists y.
    - intros T q (x & b & B & y & E). rewrite E. exact (T x b B y).
  Qed.

  (* With no matched footprint there is no post to install. This identity
     is unconditional, even while the two obligations remain open. *)
  Theorem local_no_match p (K : observed_formula G -> Prop) :
      (forall q, local_successor p None q -> K q) <-> K p.
  Proof.
    split; [intro T; apply T; reflexivity|].
    intros H q E. change (q = p) in E. now subst.
  Qed.
End Implication.

Section Sequences.
  Context {G : Set -> Type} (n : Z) (s : observed_snapshot G).
  Variable K : observed_env G -> heap -> Prop.

  (* Proofs may differ by branch, but each must establish the same C
     continuation. The checks include both applicability and the local law. *)
  Inductive local_plan : observed_formula G -> Prop :=
  | local_stop p :
      (forall r h, observed_agrees s r -> observed_holds n p r h -> K r h) ->
      local_plan p
  | local_step p a frame :
      @local_applicable G n s a p frame -> @local_implication G n s a ->
      (forall q, @local_successor G a p frame q -> local_plan q) ->
      local_plan p.

  Theorem local_plan_sound p :
      local_plan p -> forall r h, observed_agrees s r -> observed_holds n p r h -> K r h.
  Proof.
    induction 1 as [p Stop|p a frame M Law _ IH]; [exact Stop|].
    intros r h A H. destruct (@local_progress G n s a p frame r h M Law A H) as (q & S & Q).
    exact (IH q S r h A Q).
  Qed.
End Sequences.

(* Instantiate the continuation with the modular call semantics. *)
Corollary local_plan_run {G : Set -> Type} {X B : Type}
    n (s : observed_snapshot G) (t : observed_env G -> @tree X B) p r h :
    local_plan n s (fun e => winning n (t e)) p ->
    observed_agrees s r -> observed_holds n p r h ->
    exists es a, follows n (t r) h es a /\ satisfies n a.
Proof.
  intros Plan A H. apply winning_has_run.
  exact (@local_plan_sound G n s _ p Plan r h A H).
Qed.
