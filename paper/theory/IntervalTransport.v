(* Reindexing logical words and retaining the actual caller frame.
   Positions are integers. The frontend supplies the slots and the data
   representation. None denotes permission without initialized contents.
   A legal initial heap rules out overlap, even for irregular slot layouts. *)
From Coq Require Import List ZArith Lia Sorting.Permutation.
Require Import CallEffects ObservationFrames GroundIntervals.
Import ListNotations.
Local Open Scope Z_scope.
Set Implicit Arguments.
Module IntervalVC.
(* Reading an owned slot is unambiguous, including the case of None. *)
Definition observes (h : heap) a v := In (Cell a v) h.
Lemma exact_observation n h a v :
    legal n h -> observes h a v -> forall u, observes h a u <-> u = v.
Proof.
  intros L V u. split; [|now intros ->].
  destruct (in_split _ _ V) as (l & r & E).
  apply (@observed_owned_value n h a v (l ++ r) u L).
  rewrite E. apply Permutation_sym, Permutation_middle.
Qed.
(* Slot identities include layout, alignment and byte bounds. Replacing data
   alone therefore preserves legality against an arbitrary unchanged frame. *)
Lemma loc_legal n (h k : heap) :
    map loc h = map loc k -> legal n h -> legal n k.
Proof.
  revert k. induction h as [|c h IH]; intros [|d k] E L; simpl in *; try discriminate; auto.
  injection E as E F. destruct L as (A & D & L).
  split; [unfold address_ok, stop, start in *; now rewrite <- E|].
  split; [|now apply IH].
  intros y I. pose proof (in_map loc k y I) as Y. rewrite <- F in Y.
  apply in_map_iff in Y as [x [B X]]. specialize (D _ X).
  unfold apart, stop, start in *. now rewrite <- E, <- B.
Qed.
Lemma rewrite_compatible n (h k f : heap) :
    legal n (h ++ f) -> map loc h = map loc k -> compatible h k.
Proof.
  intros L E x y X Y. pose proof (in_map loc k y Y) as H.
  rewrite <- E in H. apply in_map_iff in H as [z [B I]].
  destruct (self_compatible n _ L x z (in_or_app _ _ _ (or_introl X))
                                     (in_or_app _ _ _ (or_introl I))) as [K|K].
  - left. congruence.
  - right. unfold apart, stop, start in *. now rewrite <- B.
Qed.
Section Positions.
Context {A : Type}.
Definition finish (i : Z) (xs : list A) := i + Z.of_nat (length xs).
Definition across (i : Z) (xs : list A) (P : Z -> A -> Prop) :=
  forall k x, nth_error xs k = Some x -> P (i + Z.of_nat k) x.
(* The range check precedes conversion to nat. A negative offset must not
   silently select the empty prefix. Both endpoint cuts are permitted. *)
Theorem signed_cut i j xs :
    i <= j <= finish i xs <->
    exists l r, xs = l ++ r /\ finish i l = j.
Proof.
  unfold finish. split.
  - intro H. exists (firstn (Z.to_nat (j-i)) xs), (skipn (Z.to_nat (j-i)) xs).
    split; [symmetry; apply firstn_skipn|].
    rewrite length_firstn, Nat.min_l by lia. lia.
  - intros (l & r & -> & E). rewrite length_app. lia.
Qed.
Theorem across_join i l r P :
    across i (l ++ r) P <-> across i l P /\ across (finish i l) r P.
Proof.
  unfold across, finish. split.
  - intro H. split; intros k x K.
    + apply H. rewrite nth_error_app1; auto. apply nth_error_Some. congruence.
    + replace (i + Z.of_nat (length l) + Z.of_nat k)
        with (i + Z.of_nat (length l + k)) by lia.
      apply H. rewrite nth_error_app2 by lia.
      now replace (length l + k - length l)%nat with k by lia.
  - intros [L R] k x K. destruct (Nat.lt_ge_cases k (length l)).
    + rewrite nth_error_app1 in K by lia. now apply L.
    + rewrite nth_error_app2 in K by lia. specialize (R _ _ K).
      replace (i + Z.of_nat k) with
        (i + Z.of_nat (length l) + Z.of_nat (k - length l)) by lia. assumption.
Qed.
(* Use exactly the point checker for the guarded integer interval, with
   no default element for failed reads. *)
Theorem across_checked i xs P :
    across i xs P <->
    check_points (length xs) i
      (fun j => exists x, nth_error xs (Z.to_nat (j-i)) = Some x /\ P j x).
Proof.
  unfold across. rewrite check_point_range. split.
  - intros H j J. assert (K : nth_error xs (Z.to_nat (j-i)) <> None)
      by (apply nth_error_Some; lia).
    destruct (nth_error xs (Z.to_nat (j-i))) as [x|] eqn:E; [|contradiction].
    exists x. split; [reflexivity|]. specialize (H _ _ E).
    now replace (i + Z.of_nat (Z.to_nat (j-i))) with j in H by lia.
  - intros H k x K. assert (B : (k < length xs)%nat)
      by (apply nth_error_Some; congruence).
    destruct (H (i + Z.of_nat k) ltac:(lia)) as [y [E Y]].
    replace (Z.to_nat (i + Z.of_nat k - i)) with k in E by lia. congruence.
Qed.
Variable position : Z -> slot.
Variable encode : A -> option Z.
Fixpoint cells (i : Z) (xs : list A) : heap :=
  match xs with
  | [] => []
  | x :: tail => Cell (position i) (encode x) :: cells (i+1) tail
  end.
Lemma cells_join i l r :
    cells i (l ++ r) = cells i l ++ cells (finish i l) r.
Proof.
  unfold finish. revert i. induction l as [|x l IH]; intros i; cbn [cells length app].
  - now rewrite Z.add_0_r.
  - rewrite IH. replace (i + 1 + Z.of_nat (length l))
       with (i + Z.of_nat (S (length l))) by lia. reflexivity.
Qed.
Lemma slots_same i l u :
    length l = length u -> map loc (cells i l) = map loc (cells i u).
Proof.
  revert i u. induction l as [|x l IH]; intros i [|y u] E; try discriminate; [reflexivity|].
  cbn [cells map loc]. f_equal. apply IH. now injection E.
Qed.
Lemma cell_position i xs :
    across i xs (fun j x => observes (cells i xs) (position j) (encode x)).
Proof.
  unfold across, observes. revert i. induction xs as [|x xs IH].
  - intros i [|k] y E; discriminate.
  - intros i [|k] y E; cbn [cells In nth_error] in *.
    + injection E as <-. left. now rewrite Z.add_0_r.
    + right. replace (i + Z.of_nat (S k)) with (i+1 + Z.of_nat k) by lia.
      now apply IH.
Qed.
Definition owns n h i xs f :=
  legal n h /\ Permutation h (cells i xs ++ f).
Definition visible h i xs :=
  across i xs (fun j x => forall v, observes h (position j) v <-> v = encode x).
Theorem ownership_reads n h i xs f : owns n h i xs f -> visible h i xs.
Proof.
  intros [L B] k x E. apply (@exact_observation n h _ _ L).
  unfold observes. eapply Permutation_in; [exact (Permutation_sym B)|].
  apply in_or_app. left. exact (@cell_position i xs k x E).
Qed.
Theorem cut_rejoin n h i l r f :
    owns n h i (l ++ r) f <->
    owns n h i l (cells (finish i l) r ++ f).
Proof. unfold owns. now rewrite cells_join, app_assoc. Qed.
(* A verified local rule is allowed to change the entire prefix. Its
   preservation obligation concerns all its admitted input/output pairs. *)
Definition local_rule (step : Z -> list A -> list A -> Prop) (P Q : Z -> A -> Prop) :=
  forall i l u, step i l u -> across i l P ->
    length l = length u /\ across i u Q.
Theorem lift_rule step P Q i l u r :
    local_rule step P Q -> step i l u ->
    (forall j x, finish i l <= j -> P j x -> Q j x) ->
    across i (l ++ r) P ->
    length l = length u /\ across i (u ++ r) Q.
Proof.
  intros Rule Step Keep H. apply across_join in H as [H K].
  destruct (Rule i l u Step H) as [Len U]. split; [exact Len|].
  apply across_join. split; [exact U|].
  unfold finish. rewrite <- Len. intros k x X. apply Keep; [unfold finish; lia|].
  exact (K k x X).
Qed.
Section Call.
Context {W R : Type} (s : summary W R) (w : W).
Theorem update_prefix n h i l u r f step P Q :
    owns n h i (l ++ r) f ->
    guard s w = true -> demand s w = cells i l -> produce s w = cells i u ->
    local_rule step P Q -> step i l u ->
    (forall j x, finish i l <= j -> P j x -> Q j x) ->
    across i (l ++ r) P ->
    exists g, probe n s h w = Some g /\
      Permutation g (cells (finish i l) r ++ f) /\
      owns n (resume s w g) i (u ++ r) f /\
      Permutation (map loc h) (map loc (resume s w g)) /\
      (forall a v, ~ In a (map loc (demand s w)) ->
          (observes h a v <-> observes (resume s w g) a v)) /\
      visible h i (l ++ r) /\ visible (resume s w g) i (u ++ r) /\
      across i (u ++ r) Q.
Proof.
  intros Before G D U Rule S K H.
  destruct (@lift_rule step P Q i l u r Rule S K H) as [Len Post].
  pose proof (proj1 (cut_rejoin n h i l r f) Before) as [L E].
  set (rest := cells (finish i l) r ++ f) in *.
  assert (Slot : map loc (demand s w) = map loc (produce s w)).
  { rewrite D, U. now apply slots_same. }
  rewrite <- D in E.
  pose proof (legal_perm n E L) as Entry.
  assert (Ready : realizes n s h w rest).
  { split; [exact G|]. split; [exact L|]. split; [exact E|].
    split; [exact (@rewrite_compatible n _ _ rest Entry Slot)|].
    unfold resume. eapply loc_legal; [|exact Entry]. now rewrite !map_app, Slot. }
  destruct (@probe_complete _ _ n s h w rest Ready) as [g [Probe F]].
  pose proof (@probe_sound _ _ n s h w g Probe) as [_ [_ [Split [_ Exit]]]].
  assert (After : owns n (resume s w g) i (u ++ r) f).
  { apply cut_rejoin. split; [exact Exit|]. unfold resume, finish. rewrite U, <- Len.
    apply Permutation_app_head. exact (Permutation_sym F). }
  exists g. split; [exact Probe|]. split; [exact (Permutation_sym F)|].
  split; [exact After|]. split.
  - eapply Permutation_trans; [exact (Permutation_map loc Split)|].
    unfold resume. now rewrite !map_app, Slot.
  - split.
    + intros a v N. unfold observes, resume. split; intro I.
      * apply (Permutation_in _ Split) in I. apply in_app_or in I as [B|B].
        -- exfalso. apply N. exact (in_map loc _ _ B).
        -- apply in_or_app. now right.
      * apply (Permutation_in _ (Permutation_sym Split)).
        apply in_app_or in I as [B|B].
        -- exfalso. apply N. rewrite Slot. exact (in_map loc _ _ B).
        -- apply in_or_app. now right.
    + split; [eapply ownership_reads; exact Before|].
      split; [eapply ownership_reads; exact After|exact Post].
Qed.
End Call.
End Positions.
End IntervalVC.
