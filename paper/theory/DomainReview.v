(* Split Array Largest Sum. The published input domain allows every
   segment count from 1 to n. The annotation also bounds the optimum. *)
From Coq Require Import List ZArith Lia.
From AUXLib Require Import ListLib.
From MaxMinLib Require Import MaxMin.
From SimpleC.EE.LLM_bench.Algorithms.split_array_largest_sum
  Require Import split_array_largest_sum_lib.
Import ListNotations.
Local Open Scope Z_scope.
Local Open Scope list_scope.

Definition problem (xs : list Z) (n m : Z) :=
  1 <= n <= 100000 /\ 1 <= m <= n /\ Zlength xs = n /\
  forall i, 0 <= i < n -> 0 <= Znth i xs 0 < 100000000.

(* The full array assertion is the same on both sides. Its satisfaction
   is a parameter here, so exclusion applies to every representation. *)
Definition entry (full : Prop) (xs : list Z) (n m : Z) :=
  exists ans, problem xs n m /\ full /\
              MinimizedMaxSegmentSum xs m ans /\ 0 <= ans <= 1000000000.

Lemma one_partition xs v :
  PartitionMaxSegmentSum xs 1 v <-> xs <> [] /\ v = sum xs.
Proof.
  split.
  - intros [parts [[E [C H]] [L [seg [[I _] S]]]]].
    destruct parts as [|p [|q rest]].
    + contradiction.
    + simpl in C, I. rewrite app_nil_r in C. subst xs.
      destruct I as [<-|[]]. inversion H. split; auto.
    + rewrite !Zlength_cons in L. pose proof (Zlength_nonneg rest). lia.
  - intros [H ->]. exists [xs]. split.
    + split; [discriminate|]. split; [simpl; apply app_nil_r|auto].
    + split; [reflexivity|]. exists xs. split; [split; [left; reflexivity|]|reflexivity].
      intros y [<-|[]]. lia.
Qed.

Theorem one_segment xs ans :
  MinimizedMaxSegmentSum xs 1 ans <-> xs <> [] /\ ans = sum xs.
Proof.
  split.
  - intro H. apply one_partition. now apply minimized_partition_witness.
  - intros [H ->]. exists (sum xs). split; [split|]; try reflexivity.
    + now apply one_partition.
    + intros v P. apply one_partition in P. lia.
Qed.

Lemma total_bounds xs :
  (forall i, 0 <= i < Zlength xs -> 0 <= Znth i xs 0 < 100000000) ->
  0 <= sum xs <= 99999999 * Zlength xs.
Proof.
  induction xs as [|x rest IH]; intros H.
  - rewrite Zlength_nil. simpl. lia.
  - pose proof (Zlength_nonneg rest). rewrite Zlength_cons in H |- *.
    pose proof (H 0 ltac:(lia)) as B. rewrite Znth0_cons in B.
    assert (T : 0 <= sum rest <= 99999999 * Zlength rest).
    { apply IH. intros i I. specialize (H (i + 1) ltac:(lia)).
      rewrite Znth_cons in H by lia. now replace (i+1-1) with i in H by lia. }
    change (sum (x :: rest)) with (x + sum rest). lia.
Qed.

Lemma partition_nonnegative xs m v :
  (forall i, 0 <= i < Zlength xs -> 0 <= Znth i xs 0) ->
  PartitionMaxSegmentSum xs m v -> 0 <= v.
Proof.
  intros H [parts [[_ [C _]] [_ [seg [[I _] <-]]]]].
  apply sum_nonnegative. intros x J.
  apply (in_list_nonnegative xs x); [|exact H].
  rewrite <- C. apply in_concat. now exists seg.
Qed.

(* Finite prefixes of the supplied inductive relation either reach a
   state or contain an element outside the capacity. *)
Lemma split_decidable xs m cap :
  0 <= cap -> CanSplit xs m cap \/ ~ CanSplit xs m cap.
Proof.
  intro H.
  assert (prefix : forall k : nat, Z.of_nat k <= Zlength xs ->
    (exists c t, PrefixSplitState xs cap (Z.of_nat k) c t) \/
    (exists j, 0 <= j < Z.of_nat k /\ ~ (0 <= Znth j xs 0 <= cap))).
  { induction k as [|k IH]; intro L.
    - left. exists 1, 0. now constructor.
    - rewrite Nat2Z.inj_succ in L |- *. pose proof (Nat2Z.is_nonneg k).
      destruct (IH ltac:(lia)) as [[c [t S]]|[j [J B]]].
      + destruct (Z_le_dec 0 (Znth (Z.of_nat k) xs 0));
          destruct (Z_le_dec (Znth (Z.of_nat k) xs 0) cap);
          try (right; exists (Z.of_nat k); lia).
        left. destruct (Z_le_dec (t + Znth (Z.of_nat k) xs 0) cap).
        * do 2 eexists. eapply (PrefixSplitState_extend xs cap (Z.of_nat k) c t); [lia|lia|lia|exact S].
        * do 2 eexists. eapply (PrefixSplitState_new_segment xs cap (Z.of_nat k) c t); [lia|lia|lia|exact S].
      + right. exists j. lia. }
  specialize (prefix (Z.to_nat (Zlength xs))).
  rewrite Z2Nat.id in prefix by apply Zlength_nonneg.
  destruct (prefix ltac:(lia)) as [[c [t S]]|[j [J B]]].
  - destruct (Z_le_dec c m).
    + left. now exists c,t.
    + right. intros [u [w [T U]]].
      pose proof (PrefixSplitState_unique _ _ _ _ _ _ _ S T). lia.
  - right. intros [u [w [T _]]]. apply B.
    eapply PrefixSplitState_items_bound; eassumption.
Qed.

(* Descend to the least feasible capacity. The library connects a prefix
   with at most m segments to a partition with exactly m nonempty parts. *)
Lemma optimum_below xs m cap :
  1 <= m <= Zlength xs ->
  (forall i, 0 <= i < Zlength xs -> 0 <= Znth i xs 0) ->
  0 <= cap -> CanSplit xs m cap ->
  exists v, MinimizedMaxSegmentSum xs m v /\ 0 <= v <= cap.
Proof.
  intros M H C F.
  enough (least : exists b, 0 <= b <= cap /\ CanSplit xs m b /\
             (b = 0 \/ ~ CanSplit xs m (b - 1))).
  { destruct least as [b [B [S D]]].
    destruct (can_split_to_partition_max xs m b ltac:(lia) ltac:(lia)
              ltac:(lia) S) as [v [P V]].
    pose proof (partition_nonnegative _ _ _ H P).
    exists v. split; [|lia]. exists v. split; [split|]; try assumption; try reflexivity.
    intros w Q. pose proof (partition_nonnegative _ _ _ H Q).
    destruct D as [D|D]; [lia|]. destruct (Z_le_dec v w); [assumption|].
    exfalso. apply D. eapply partition_max_to_can_split; [lia|exact H|exact Q|lia]. }
  remember (Z.to_nat cap) as fuel.
  revert cap C F Heqfuel.
  induction fuel as [|k IH]; intros cap C F E.
  - assert (cap = 0) by lia. exists cap. auto with zarith.
  - destruct (split_decidable xs m (cap - 1) ltac:(lia)) as [G|G].
    + destruct (IH (cap-1) ltac:(lia) G ltac:(lia)) as [b [B R]].
      exists b. split; [lia|exact R].
    + exists cap. split; [lia|auto].
Qed.

Theorem short_inputs xs n m :
  problem xs n m -> n <= 10 -> forall full : Prop, full -> entry full xs n m.
Proof.
  intros P N full F. destruct P as [L [M [<- H]]].
  pose proof (total_bounds xs H) as B.
  assert (G : forall i, 0 <= i < Zlength xs -> 0 <= Znth i xs 0).
  { intros i I. exact (proj1 (H i I)). }
  assert (P : PartitionMaxSegmentSum xs 1 (sum xs)).
  { apply one_partition. split; [|reflexivity].
    intro E. rewrite E, Zlength_nil in L. lia. }
  destruct (partition_max_to_can_split xs 1 _ (sum xs) ltac:(lia) G P ltac:(lia))
    as [c [t [S D]]].
  assert (R : CanSplit xs m (sum xs)) by (exists c,t; split; [exact S|lia]).
  destruct (optimum_below xs m (sum xs) M G ltac:(lia) R) as [v [V W]].
  exists v. split; [unfold problem; auto|]. split; [exact F|]. split; [exact V|lia].
Qed.

Definition sample := repeat 99999999 10 ++ [11].

Theorem sample_input :
  problem sample 11 1 /\
  (forall i, 0 <= i < 11 -> -2147483648 <= Znth i sample 0 <= 2147483647).
Proof.
  assert (B : forall i, 0 <= i < 11 -> 0 <= Znth i sample 0 < 100000000).
  { intros i I. split.
    - apply lowerbound_Znth; [vm_compute; repeat split; discriminate|exact I].
    - assert (Znth i sample 0 <= 99999999).
      { apply upperbound_Znth; [vm_compute; repeat split; discriminate|exact I]. }
      lia. }
  split; [unfold problem; repeat split; try lia; try reflexivity; apply B; lia|].
  intros i I. specialize (B i I). lia.
Qed.

Theorem sample_answer ans :
  MinimizedMaxSegmentSum sample 1 ans <-> ans = 1000000001.
Proof.
  rewrite one_segment. split.
  - intros [_ ->]. reflexivity.
  - intros ->. split; [discriminate|reflexivity].
Qed.

Theorem domain_gap :
  problem sample 11 1 /\
  MinimizedMaxSegmentSum sample 1 1000000001 /\
  -2147483648 <= 1000000001 <= 2147483647 /\
  forall full : Prop, ~ entry full sample 11 1.
Proof.
  split; [exact (proj1 sample_input)|]. split; [now apply sample_answer|].
  split; [lia|]. intros full [ans [_ [_ [H B]]]]. apply sample_answer in H. lia.
Qed.
