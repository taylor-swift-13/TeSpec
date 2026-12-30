(* Heap lists represent multisets. A fixed frame determines a single
   complement up to permutation even when both views are imprecise. *)
From Coq Require Import List ZArith Sorting.Permutation.
Require Import CallEffects.
Import ListNotations.
Set Implicit Arguments.
Open Scope Z_scope.

Module Replay.

Definition invariant (P : heap -> Prop) :=
  forall h k, Permutation h k -> P h -> P k.

Lemma complement h f d :
  split_heap f h = Some d -> Permutation h (d ++ f).
Proof.
  intro E. eapply Permutation_trans; [exact (split_sound _ _ E)|].
  apply Permutation_app_comm.
Qed.

Lemma cancel_frame (h f a b : heap) :
  Permutation h (a ++ f) -> Permutation h (b ++ f) -> Permutation a b.
Proof.
  intros H K. apply Permutation_app_inv_r with f.
  eapply Permutation_trans; [exact (Permutation_sym H)|exact K].
Qed.

Definition view (h f : heap) (P : heap -> Prop) :=
  exists d, Permutation h (d ++ f) /\ P d.

Lemma view_exact h f P : invariant P ->
  (view h f P <-> exists d, split_heap f h = Some d /\ P d).
Proof.
  intros I. split.
  - intros [d [R A]].
    assert (H : Permutation h (f ++ d)).
    { eapply Permutation_trans; [exact R|apply Permutation_app_comm]. }
    destruct (split_complete _ _ H) as [k [S K]].
    exists k. split; [exact S|exact (I d k K A)].
  - intros [d [R A]]. exists d. split; [exact (complement _ _ R)|exact A].
Qed.

Theorem shared_complement h f P Q : invariant P -> invariant Q ->
  (view h f P /\ view h f Q <->
   exists d, split_heap f h = Some d /\ P d /\ Q d).
Proof.
  intros I J. rewrite (view_exact h f I), (view_exact h f J).
  split.
  - intros [[d [D A]] [e [E B]]]. rewrite D in E. inversion E; subst.
    exists e. auto.
  - intros [d [D [A B]]]. split; exists d; auto.
Qed.

(* The relation can allow writes. This decides exactly when doing no
   writes is one permitted outcome on this split. The region and the
   returned resource need not be equivalent. *)
Theorem borrow_exact {X B} n (c : contract X B) h f b v :
  invariant (region c) -> invariant (resources c b v) -> pure (facts c b) ->
  ((exists d, matches n c h d f /\ permits n c d f b v h) <->
   legal n h /\ frame c f /\ view h f (region c) /\
   view h f (resources c b v) /\ post_vc n c b v).
Proof.
  intros I J A. rewrite (@empty_context X B n c b v h A).
  split.
  - intros [d [[L [D [R F]]] [[p [_ [P [_ Q]]]] S]]].
    unfold view. repeat split; eauto.
  - intros [L [F [M [N S]]]].
    destruct (proj1 (shared_complement h f I J) (conj M N)) as [d [D [R Q]]].
    pose proof (complement _ _ D) as E.
    exists d. split; [unfold matches; tauto|].
    split; [|exact S]. exists d. repeat split; try assumption.
    pose proof (self_compatible n _ (legal_perm n E L)) as T.
    intros x y U V. apply T; apply in_or_app; now left.
Qed.

Theorem changing_the_frame_breaks_join :
  exists (h f g : heap) (P Q : heap -> Prop),
    legal 32 h /\ invariant P /\ invariant Q /\ view h f P /\ view h g Q /\
    ~ exists d, P d /\ Q d.
Proof.
  exists [Checks.datum 4 1], [], [Checks.datum 4 1],
    (fun d => Permutation [Checks.datum 4 1] d), (fun d => Permutation [] d).
  split; [apply valid_exact; reflexivity|].
  split; [intros a b E F; exact (Permutation_trans F E)|].
  split; [intros a b E F; exact (Permutation_trans F E)|].
  split; [exists [Checks.datum 4 1]; split; reflexivity|].
  split; [exists []; split; reflexivity|].
  intros [d [H K]]. apply Permutation_length in H. apply Permutation_length in K.
  simpl in H, K. congruence.
Qed.

(* Each request retains its own equality, even when two different
   expressions reach the same lookup key. *)
Section Requests.
  Context {E W : Type} (denote : E -> W) (ask : E -> option W).

  Fixpoint collect (es : list E) : option (list W * list Prop) :=
    match es with
    | [] => Some ([], [])
    | e :: tail =>
        match ask e, collect tail with
        | Some v, Some (vs, gs) => Some (v :: vs, (denote e = v) :: gs)
        | _, _ => None
        end
    end.

  Theorem collected_exact es vs gs :
    collect es = Some (vs, gs) -> (discharged gs <-> map denote es = vs).
  Proof.
    revert vs gs. induction es as [|e es IH]; intros vs gs H; simpl in H.
    - inversion H; subst. split; [reflexivity|constructor].
    - destruct (ask e) as [w|]; [|discriminate].
      destruct (collect es) as [[ws checks]|]; [|discriminate].
      inversion H; subst. specialize (IH ws checks eq_refl).
      unfold discharged in *. rewrite Forall_cons_iff, IH. simpl.
      split; [intros [-> ->]; reflexivity|intros K; inversion K; auto].
  Qed.

  Corollary key_collision e e' v vs gs :
    ask e = Some v -> ask e' = Some v -> denote e <> denote e' ->
    collect [e; e'] = Some (vs, gs) -> ~ discharged gs.
  Proof.
    intros H K N R G. apply (collected_exact _ R) in G.
    simpl in R, G. rewrite H, K in R. congruence.
  Qed.

  (* The same word may occur in a guard, a demand, the returned cells
     and a continuation. No injectivity or extensionality axiom is needed. *)
  Theorem checked_context es vs gs (C : list W -> Prop) :
    collect es = Some (vs, gs) ->
    (discharged gs /\ C vs <-> map denote es = vs /\ C (map denote es)).
  Proof.
    intro H. rewrite (collected_exact _ H).
    split; intros [A B]; split; try assumption; congruence.
  Qed.
End Requests.

(* All logical inputs are fixed in pre. Universal quantification over
   permitted results in winning is untouched by narrowing the entry. *)
Section Anchored.
  Context {X B : Type} (n : Z) (t : @tree X B) (pre : heap -> Prop).

  Definition tested_at h f :=
    legal n h /\ view h f pre /\
    forall d, Permutation h (d ++ f) -> pre d -> winning n t d.

  Theorem replay_exact h f : invariant pre ->
    (tested_at h f <->
     legal n h /\ exists d, split_heap f h = Some d /\ pre d /\
       forall k, Permutation d k -> winning n t k).
  Proof.
    intro I. unfold tested_at. rewrite (view_exact h f I).
    split.
    - intros [L [[d [S P]] U]]. split; [assumption|].
      exists d. repeat split; try assumption.
      intros k E. apply U.
      + eapply Permutation_trans; [exact (complement _ _ S)|].
        now apply Permutation_app_tail.
      + exact (I _ _ E P).
    - intros [L [d [S [P U]]]]. split; [assumption|].
      split; [eauto|]. intros k K _. apply U.
      exact (@cancel_frame h f d k (complement _ _ S) K).
  Qed.

  Corollary replay_nonvacuous h f :
    tested_at h f -> exists d es a,
      Permutation h (d ++ f) /\ pre d /\ follows n t d es a /\ satisfies n a.
  Proof.
    intros [_ [[d [D A]] U]]. destruct (@winning_has_run X B n t d (U d D A)) as [es [a H]].
    exists d, es, a. tauto.
  Qed.
End Anchored.

(* Parametric in the finite split checker. Its specification is the
   interface used by the proof emitted for a concrete guard. *)
Section PermutationGuards.
  Context {A : Type}.
  Variable cuts : list A -> (list A -> list A -> Prop) -> Prop.
  Hypothesis all_cuts : forall xs R,
    cuts xs R <-> forall l r, l ++ r = xs -> R l r.

  Fixpoint arrangements (xs : list A) (G : list A -> Prop) : Prop :=
    match xs with
    | [] => G []
    | x :: tail =>
        arrangements tail (fun ys => cuts ys (fun l r => G (l ++ x :: r)))
    end.

  Theorem arrangements_exact xs G :
    arrangements xs G <-> forall ys, Permutation ys xs -> G ys.
  Proof.
    revert G. induction xs as [|x xs IH]; intro G; cbn [arrangements].
    - split.
      + intros H ys E. symmetry in E. now apply Permutation_nil in E; subst.
      + intro H. apply H. reflexivity.
    - rewrite IH. split.
      + intros H ys E.
        destruct (Permutation_vs_cons_inv E) as [l [r ->]].
        symmetry in E. apply Permutation_cons_app_inv in E. symmetry in E.
        exact (proj1 (all_cuts _ _) (H _ E) l r eq_refl).
      + intros H ys E. apply (proj2 (all_cuts _ _)). intros l r L.
        apply H. symmetry. apply Permutation_cons_app. rewrite L. now symmetry.
  Qed.

  (* The modular result may remain symbolic. Enumerating just one
     arrangement is safe only if every allowed result is represented. *)
  Corollary guarded_arrangements xs (R C : list A -> Prop) :
    arrangements xs (fun y => R y -> C y) <->
    forall y, Permutation xs y -> R y -> C y.
  Proof.
    rewrite arrangements_exact. split; intros H y E; apply H; now symmetry.
  Qed.
End PermutationGuards.

End Replay.
