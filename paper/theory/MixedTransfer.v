(* The local update consumes only the exposed cells of a call's region.
   Its residual heap contains both the borrowed resource and the caller's
   frame. The two spatial entailments below may use different predicates. *)
From Coq Require Import List ZArith Sorting.Permutation.
Require Import CallEffects.
Import ListNotations.
Set Implicit Arguments.

Lemma lift_compatible n d p r u :
    compatible d p -> legal n (d ++ r) -> legal n (p ++ r) ->
    incl u r -> compatible (d ++ u) (p ++ u).
Proof.
  intros C D P I x y X Y.
  pose proof (self_compatible _ _ D) as Before.
  pose proof (self_compatible _ _ P) as After.
  destruct (in_app_or _ _ _ X) as [A|A], (in_app_or _ _ _ Y) as [B|B].
  - exact (C x y A B).
  - apply Before; apply in_or_app; [now left|right; now apply I].
  - apply After; apply in_or_app; [right; now apply I|now left].
  - apply Before; apply in_or_app; right; now apply I.
Qed.

Section Transfer.
  Context {X B W : Type} (n : Z) (c : contract X B) (s : summary W Z).
  Context (h rest : heap) (w : W) (b : B) (borrowed : heap -> Prop).
  Let old := demand s w.
  Let new := produce s w.
  Let v := result s w.
  Let k := resume s w rest.

  (* This is one entailment. The decompositions supporting two separate
     existentials for the region and the retained heap need not agree. *)
  Definition selected d f := matches n c h d f /\
    exists u, Permutation d (old ++ u) /\ borrowed u.
  Hypothesis restore : forall u, borrowed u -> resources c b v (new ++ u).
  Hypothesis update : probe n s h w = Some rest.

  Theorem mixed_return d f : selected d f ->
      exists u, Permutation d (old ++ u) /\ borrowed u /\
                Permutation rest (u ++ f) /\ returns n c d f b v k.
  Proof.
    intros [M [u [T U]]].
    destruct M as [L [D _]].
    destruct (probe_sound _ _ _ _ update) as [_ [_ [P [C K]]]].
    assert (E : Permutation rest (u ++ f)).
    { refine (@fixed_frame old h rest (u ++ f) P _).
      rewrite app_assoc. eapply Permutation_trans; [exact D|].
      now apply Permutation_app_tail. }
    exists u. split; [exact T|]. split; [exact U|]. split; [exact E|].
    exists (new ++ u). split; [exact K|]. split.
    - unfold k, resume, new. rewrite <- app_assoc. now apply Permutation_app_head.
    - split; [|now apply restore]. intros x y A Bx.
      apply (Permutation_in _ T) in A.
      refine (@lift_compatible n old new rest u C (legal_perm n P L) K _ x y A Bx).
      intros z I. eapply Permutation_in; [exact (Permutation_sym E)|].
      apply in_or_app. now left.
  Qed.

  (* Both interpretations commit to a split before the response.
     The concrete response proves productivity. Modular checking still
     ranges over every permitted response. The next call can choose its
     own split of the heap handed to the continuation. *)
  Theorem mixed_call (next : Z -> heap -> @tree X B) :
      (caller c h -> pre_fact c /\ exists d f, selected d f) ->
      caller c h -> pure (facts c b) -> post_vc n c b v ->
      exists d f, matches n c h d f /\ permits n c d f b v k /\
        (forall es a, follows n (next v k) k es a ->
           follows n (Invoke c next) h ((b,v,k) :: es) a) /\
        ((forall b' v' k', permits n c d f b' v' k' ->
            winning n (next v' k') k') -> winning n (Invoke c next) h).
  Proof.
    intros Req H Pure Post. destruct (Req H) as [Pre [d [f M]]].
    destruct (mixed_return M) as [u [_ [_ [_ R]]]].
    destruct M as [M _].
    assert (P : permits n c d f b v k).
    { split; [exact R|]. now apply empty_context. }
    exists d, f. split; [exact M|]. split; [exact P|]. split.
    - intros es a Tail. eapply CallRun; eauto.
    - intro All. cbn [winning]. split; [exact H|]. split; [exact Pre|].
      exists d, f. split; [exact M|]. split; [now exists b,v,k|exact All].
  Qed.
End Transfer.
