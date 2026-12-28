(* A finite witness against the common geometric postcondition.  Both
   mathematical scans in the same library satisfy a stronger invariant. *)
From Coq Require Import ZArith List Lia.
From SimpleC.EE.Applications_human.convex_hull Require Import
  Maximality Convexity convex_hull_lib.
From SimpleC.EE.Applications_human.convex_hull Require
  Graham_Scan Andrew_Monotone_Chain.
Import ListNotations.
Local Open Scope Z_scope.
Local Open Scope list_scope.

Definition origin := point_mk 0 0.
Definition unit_x := point_mk 1 0.
Definition corner := point_mk 1 1.
Definition outside := point_mk 2 0.
Definition input := [origin; unit_x; corner].
Definition inflated := [origin; outside; corner].

(* All geometric input conditions of the six declarations, taking the
   first point as pivot when the argument is supplied separately. *)
Theorem input_conditions :
  points_in_bound input /\ points_not_all_same input /\ point_xy_sorted input /\
  point_polar_sorted origin [unit_x; corner] /\
  leftmost origin (rev [unit_x; corner]) /\
  point_in_bound origin /\ points_in_bound [unit_x; corner].
Proof.
  split; [|split; [|split; [|split; [|split; [|split]]]]].
  - unfold input, points_in_bound. rewrite Forall_forall.
    intros p [<- | [<- | [<- | []]]]; vm_compute; intuition congruence.
  - exists 0, 1. vm_compute; intuition congruence.
  - intros i j Hi Hij Hj. change (j <= 2) in Hj.
    assert (i = 0 \/ i = 1 \/ i = 2) as [-> | [-> | ->]] by lia;
    assert (j = 0 \/ j = 1 \/ j = 2) as [-> | [-> | ->]] by lia;
    try lia; vm_compute; intuition congruence.
  - intros i j d Hi Hj. change (j < 2) in Hj.
    assert (i = 0) by lia. assert (j = 1) by lia.
    subst. vm_compute; intuition congruence.
  - unfold leftmost. rewrite Forall_forall.
    intros p [<- | [<- | []]]; vm_compute; intuition congruence.
  - vm_compute; intuition congruence.
  - unfold points_in_bound. rewrite Forall_forall.
    intros p [<- | [<- | []]]; vm_compute; intuition congruence.
Qed.

Lemma three_convex : forall a b c : point,
  rev_ccw_convex [a; b; c] <-> ccw c b a.
Proof.
  intros a b c. split.
  - intro H. exact (H [] a [] b [] c [] eq_refl).
  - intros Hccw l1 q l2 r l3 s l4 H.
    pose proof (f_equal (@length point) H) as Hlen.
    repeat (rewrite length_app in Hlen; simpl in Hlen).
    destruct l1, l2, l3, l4; simpl in Hlen; try lia.
    simpl in H. inversion H. subst. assumption.
Qed.

Theorem accepted_triangles :
  convex_hull_lib.is_convex_hull input input /\
  convex_hull_lib.is_convex_hull input inflated /\
  length input = length inflated.
Proof.
  split; [|split; [|reflexivity]]; right; split.
  - apply three_convex. vm_compute; intuition congruence.
  - unfold is_max_hull'_edges. rewrite Forall_forall.
    intros p [<- | [<- | [<- | []]]]; vm_compute; intuition congruence.
  - apply three_convex. vm_compute; intuition congruence.
  - unfold is_max_hull'_edges. rewrite Forall_forall.
    intros p [<- | [<- | [<- | []]]]; vm_compute; intuition congruence.
Qed.

Theorem rejected_control :
  ~ convex_hull_lib.is_convex_hull input [origin; origin; corner].
Proof.
  intros [[H _] | [H _]]; simpl in H; apply three_convex in H;
    vm_compute in H; discriminate.
Qed.

(* The half-plane x <= 1 is convex. *)
Theorem separating_half_plane :
  Forall (fun p => point_x p <= 1) input /\
  In outside inflated /\ point_x outside > 1.
Proof.
  split.
  - rewrite Forall_forall. intros p [<- | [<- | [<- | []]]];
      vm_compute; intuition congruence.
  - vm_compute; intuition congruence.
Qed.

Corollary missing_inclusion : ~ incl inflated input.
Proof.
  intros H. destruct separating_half_plane as [Hx [Hin Hgt]].
  rewrite Forall_forall in Hx. specialize (Hx _ (H _ Hin)). lia.
Qed.

(* These lemmas refer only to the two mathematical definitions. *)
Lemma graham_inclusion : forall xs, incl (Graham_Scan.graham_scan xs) xs.
Proof.
  induction xs as [|p xs IH]; [apply incl_refl|].
  destruct (Graham_Scan.succ_stack p (Graham_Scan.graham_scan xs))
    as [prefix [suffix [Hstack Hstep]]].
  intros x Hx. simpl in Hx. rewrite Hstep in Hx.
  destruct Hx as [-> | Hx]; [left; reflexivity | right].
  apply IH. rewrite Hstack. apply in_or_app. right. exact Hx.
Qed.

Lemma open_chain_inclusion : forall xs,
  incl (removelast (Andrew_Monotone_Chain.andrew_chain xs)) xs.
Proof.
  assert (Hdrop : forall l : list point, incl (removelast l) l).
  { induction l as [|p l IH]; [apply incl_refl | ].
    destruct l as [|q l]; [intros x []|].
    intros x [-> | Hx]; [left; reflexivity | right; apply IH; exact Hx]. }
  intros [|p xs] x Hx; [contradiction|].
  apply Hdrop in Hx. unfold Andrew_Monotone_Chain.andrew_chain,
    Andrew_Monotone_Chain.andrew_scan_stack in Hx.
  apply <- in_rev in Hx. simpl fold_left in Hx.
  rewrite Graham_Scan.fold_left_graham_scan_inc_cons in Hx.
  apply graham_inclusion in Hx. apply <- in_rev in Hx. exact Hx.
Qed.

Theorem andrew_inclusion : forall xs,
  incl (Andrew_Monotone_Chain.andrew_hull xs) xs.
Proof.
  intros xs p H. unfold Andrew_Monotone_Chain.andrew_hull,
    Andrew_Monotone_Chain.andrew_merge in H.
  apply <- in_rev in H.
  unfold Andrew_Monotone_Chain.andrew_ccw_merge,
    Andrew_Monotone_Chain.andrew_lower_chain,
    Andrew_Monotone_Chain.andrew_upper_chain in H.
  destruct xs as [|a [|b xs]]; try exact H.
  apply in_app_or in H. destruct H as [H | H].
  - apply open_chain_inclusion in H. exact H.
  - apply open_chain_inclusion in H. apply <- in_rev in H. exact H.
Qed.

(* Inclusion makes this independent of the order of either list. *)
Corollary outside_both_scans : forall xs, incl xs input ->
  ~ incl inflated (Graham_Scan.graham_scan xs) /\
  ~ incl inflated (Andrew_Monotone_Chain.andrew_hull xs).
Proof.
  intros xs Hin. split; intro H; apply missing_inclusion;
    intros p Hp; apply Hin.
  - exact (graham_inclusion xs p (H p Hp)).
  - exact (andrew_inclusion xs p (H p Hp)).
Qed.

(* At the other extreme, take a pivot and a one-element tail equal to it.
   The unrestricted Graham entry and both geometric helper contracts
   admit this input. The additional guard in the deduplicating entry and
   the Andrew entries excludes it. *)
Definition coincident := [origin; origin].

Theorem coincident_conditions :
  points_in_bound coincident /\ point_in_bound origin /\
  points_in_bound [origin] /\ point_polar_sorted origin [origin] /\
  leftmost origin (rev [origin]) /\ ~ points_not_all_same coincident.
Proof.
  split; [|split; [|split; [|split; [|split]]]].
  - unfold points_in_bound. rewrite Forall_forall.
    intros p [<- | [<- | []]]; vm_compute; intuition congruence.
  - vm_compute; intuition congruence.
  - unfold points_in_bound. rewrite Forall_forall.
    intros p [<- | []]; vm_compute; intuition congruence.
  - intros i j d Hi Hj. change (j < 1) in Hj. lia.
  - unfold leftmost. rewrite Forall_forall.
    intros p [<- | []]; vm_compute; intuition congruence.
  - intros [i [j [Hi [Hj [_ Hneq]]]]].
    change (0 <= i < 2) in Hi. change (0 <= j < 2) in Hj.
    apply Hneq. assert (i = 0 \/ i = 1) as [-> | ->] by lia;
      assert (j = 0 \/ j = 1) as [-> | ->] by lia;
      split; reflexivity.
Qed.

(* The edge test is false for every input point when the hull contains
   fewer than two vertices. Reversing the hull cannot change this. *)
Theorem rejected_singleton : forall p ps q,
  ~ convex_hull_lib.is_convex_hull (p :: ps) [q].
Proof.
  intros p ps q [[_ H] | [_ H]]; unfold is_max_hull'_edges in H;
    exact (Forall_inv H).
Qed.

(* The library supplies a separate relation that explicitly allows the
   singleton in this case. The geometric postcondition uses is_convex_hull. *)
Theorem coincident_answers :
  point_dedup_hull_result coincident [origin] /\
  convex_hull_lib.is_convex_hull coincident coincident /\
  convex_hull_lib.is_convex_hull coincident [origin; unit_x].
Proof.
  split.
  - right. exists origin. split; [reflexivity|].
    intros p [<- | [<- | []]]; split; reflexivity.
  - assert (H : forall q, convex_hull_lib.is_convex_hull coincident [origin; q]).
    { intro q. left. split.
      - intros l1 a l2 b l3 c l4 E.
        pose proof (f_equal (@length point) E) as Hlen.
        repeat (rewrite length_app in Hlen; simpl in Hlen). lia.
      - unfold is_max_hull'_edges. rewrite Forall_forall.
        intros p [<- | [<- | []]]; simpl; unfold colinear, at_mid,
          parallel, backward_or_perp, cross_prod, dot_prod, build_vec;
          simpl; lia. }
    split; apply H.
Qed.

(* Enforcing both distinct vertices and input membership would remove
   every answer unless the singleton case were added at the same time. *)
Theorem coincident_needs_repetition : forall hull,
  convex_hull_lib.is_convex_hull coincident hull ->
  incl hull coincident -> ~ NoDup hull.
Proof.
  intros [|a [|b tail]] H Hin Hnd.
  - destruct H as [[_ H] | [_ H]]; exact (Forall_inv H).
  - exact (rejected_singleton _ _ _ H).
  - assert (a = b).
    { specialize (Hin a (or_introl eq_refl)) as Ha.
      specialize (Hin b (or_intror (or_introl eq_refl))) as Hb.
      destruct Ha as [<- | [<- | []]], Hb as [<- | [<- | []]]; reflexivity. }
    subst b. inversion Hnd. firstorder.
Qed.

(* Both original mathematical algorithms actually keep two copies. *)
Theorem coincident_scans :
  rev (Graham_Scan.graham_scan (rev coincident)) = coincident /\
  Andrew_Monotone_Chain.andrew_hull coincident = coincident.
Proof. split; reflexivity. Qed.
