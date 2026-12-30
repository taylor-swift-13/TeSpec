(* Construct and refute witnesses at a fixed observation. *)
From Coq Require Import List Permutation ZArith Znumtheory Lia.
Require Import GroundIntervals GroundRelations.
Local Open Scope Z_scope.

Section Alternatives.
  Context {A : Type}.
  Fixpoint some_member (xs : list A) (P : A -> Prop) : Prop :=
    match xs with
    | nil => False
    | x :: tail => P x \/ some_member tail P
    end.

  Lemma member_exists xs P :
    some_member xs P <-> exists x, In x xs /\ P x.
  Proof.
    induction xs as [|a xs IH]; simpl.
    - firstorder.
    - rewrite IH. split.
      + intros [H|[x [I H]]]; [exists a|exists x]; auto.
      + intros [x [[<-|I] H]]; [left|right; exists x]; auto.
  Qed.

  Lemma refute_member xs (P : A -> Prop) :
    check_list (fun x => ~ P x) xs <-> ~ (exists x, In x xs /\ P x).
  Proof. rewrite check_members. firstorder. Qed.

  Lemma counter_member xs (P : A -> Prop) :
    some_member xs (fun x => ~ P x) -> ~ (forall x, In x xs -> P x).
  Proof. rewrite member_exists. firstorder. Qed.

  Lemma delayed_result (R : A -> Prop) x :
    (exists y, R y /\ y = x) -> R x.
  Proof. intros [y [H <-]]; assumption. Qed.
End Alternatives.

Section Decomposition.
  Context {A : Type}.
  Definition cuts (xs : list A) :=
    map (fun i => (firstn i xs, skipn i xs)) (seq 0 (S (length xs))).

  Lemma cuts_exact xs l r : In (l,r) (cuts xs) <-> xs = (l ++ r)%list.
  Proof.
    unfold cuts. rewrite in_map_iff. split.
    - intros [i [E _]]. inversion E. symmetry. apply firstn_skipn.
    - intros ->. exists (length l). split.
      + rewrite firstn_app, skipn_app, firstn_all, skipn_all, Nat.sub_diag.
        simpl. now rewrite app_nil_r.
      + rewrite in_seq, length_app. lia.
  Qed.

  Definition segments (xs : list A) :=
    flat_map (fun p => map (@fst _ _) (cuts (snd p))) (cuts xs).

  Lemma segments_exact xs v :
    In v (segments xs) <-> exists l r, xs = (l ++ v ++ r)%list.
  Proof.
    unfold segments. rewrite in_flat_map. split.
    - intros [[l t] [I J]]. apply cuts_exact in I. cbn [snd] in J.
      apply in_map_iff in J as [[a r] [E J]]. simpl in E. subst a.
      apply cuts_exact in J. exists l, r. now rewrite I,J.
    - intros [l [r ->]]. exists (l,(v ++ r)%list). split.
      + apply cuts_exact. reflexivity.
      + cbn [snd]. apply in_map_iff. exists (v,r). split; [auto|apply cuts_exact; auto].
  Qed.

  Lemma project_cut {B} xs (f : list A -> list A -> B) (P : B -> Prop) :
    (exists v, (exists l r, xs = (l ++ r)%list /\ v = f l r) /\ P v) <->
    (exists p, In p (cuts xs) /\ P (f (fst p) (snd p))).
  Proof.
    split.
    - intros [v [[l [r [E ->]]] H]]. exists (l,r). split; [now apply cuts_exact|auto].
    - intros [[l r] [I H]]. exists (f l r). split; [exists l, r; now rewrite <- cuts_exact|auto].
  Qed.

  Lemma guarded_segment xs (P Q : list A -> Prop) :
    (exists v, P v /\ (exists l r, xs = (l ++ v ++ r)%list) /\ Q v) <->
    (exists v, In v (segments xs) /\ P v /\ Q v).
  Proof. setoid_rewrite segments_exact. firstorder. Qed.

  Lemma all_segments xs (P Q : list A -> Prop) :
    (forall v, P v -> (exists l r, xs = (l ++ v ++ r)%list) -> Q v) <->
    (forall v, In v (segments xs) -> P v -> Q v).
  Proof. setoid_rewrite segments_exact. firstorder. Qed.
End Decomposition.

Lemma both_false (P Q : Prop) : ~ P -> ~ Q -> (P <-> Q).
Proof. tauto. Qed.
Lemma both_true (P Q : Prop) : P -> Q -> (P <-> Q).
Proof. tauto. Qed.
Lemma imply_false (P Q : Prop) : ~ P -> P -> Q.
Proof. tauto. Qed.

(* A predicate over an interval may be reflected into Booleans to keep
   large conjunctions out of proof terms. *)
Fixpoint every (n : nat) (lo : Z) (f : Z -> bool) : bool :=
  match n with
  | O => true
  | S k => if f lo then every k (lo+1) f else false
  end.

Lemma every_exact n lo f :
  every n lo f = true <-> check_points n lo (fun i => f i = true).
Proof.
  revert lo; induction n as [|n IH]; intro lo; simpl; [easy|].
  destruct (f lo); [rewrite IH; tauto | intuition discriminate].
Qed.

Lemma reflect_interval lo hi f (P : Z -> Prop) :
  (forall i, lo <= i < hi -> (f i = true <-> P i)) ->
  (every (Z.to_nat (hi-lo)) lo f = true <-> forall i, lo <= i < hi -> P i).
Proof.
  intro H. rewrite every_exact, interval_points. split; intros E i B;
    apply (H i B); auto.
Qed.

Definition no_divisor (n : Z) :=
  andb (1 <? n) (every (Z.to_nat (n-2)) 2 (fun i => negb (n mod i =? 0))).

Lemma no_divisor_exact n : no_divisor n = true <-> prime n.
Proof.
  unfold no_divisor. rewrite Bool.andb_true_iff, Z.ltb_lt, <- prime_alt.
  unfold prime'. rewrite every_exact, interval_points.
  split; intros [H K]; split; try assumption.
  - intros i B. specialize (K i ltac:(lia)).
    rewrite Bool.negb_true_iff, Z.eqb_neq in K.
    intro D. apply K, Z.mod_divide; [lia|assumption].
  - intros i B. rewrite Bool.negb_true_iff, Z.eqb_neq.
    intro E. apply (K i ltac:(lia)), Z.mod_divide; [lia|assumption].
Qed.

Lemma nat_divisors n :
  ((1 < n)%nat /\ forall d, (n mod d = 0)%nat -> d = 1%nat \/ d = n)
  <-> prime (Z.of_nat n).
Proof.
  rewrite <- prime_alt. unfold prime'. split.
  - intros [H K]. split; [lia|]. intros i B D.
    assert (M : (n mod (Z.to_nat i) = 0)%nat).
    { apply Nat2Z.inj. rewrite Nat2Z.inj_mod, Z2Nat.id by lia.
      apply Z.mod_divide; [lia|assumption]. }
    specialize (K _ M). lia.
  - intros [H K]. split; [lia|]. intros d M.
    destruct (Nat.eq_dec d 0); [subst; rewrite Nat.mod_0_r in M; lia|].
    apply (f_equal Z.of_nat) in M. rewrite Nat2Z.inj_mod in M.
    assert (D : (Z.of_nat d | Z.of_nat n)) by (apply Z.mod_divide; [lia|exact M]).
    pose proof (Z.divide_pos_le (Z.of_nat d) (Z.of_nat n) ltac:(lia) D).
    destruct (Nat.eq_dec d n); [auto|].
    destruct (Nat.eq_dec d 1); [auto|].
    exfalso. apply (K (Z.of_nat d) ltac:(lia)) in D. contradiction.
Qed.

(* Reflect the residual, not a named arithmetic relation. Divisibility by
   an unknown integer provides a finite cover as soon as n is nonzero. *)
Definition decide_and P Q : {P} + {~P} -> {Q} + {~Q} -> {P /\ Q} + {~(P /\ Q)}.
Proof. intros [H|H] [K|K]; [left|right|right|right]; tauto. Defined.

Definition decide_arrow P Q : {P}+{~P} -> {Q}+{~Q} -> {P -> Q}+{~(P -> Q)}.
Proof. intros [H|H] [K|K]; [left|right|left|left]; tauto. Defined.

Definition decide_prime n : {prime n}+{~prime n}.
Proof.
  destruct (no_divisor n) eqn:E.
  - left. now apply no_divisor_exact.
  - right. rewrite <- no_divisor_exact, E. discriminate.
Defined.

Ltac decide_guard :=
  first [apply le_dec | apply lt_dec | apply Nat.eq_dec | apply Z.eq_dec |
    apply Z_le_dec | apply Z_lt_dec | apply Z_gt_dec | apply decide_prime |
    apply decide_and; decide_guard | apply decide_arrow; decide_guard |
    progress hnf; decide_guard].

(* A symbolic output is replaceable only after a proof of equality.
   A mere Permutation, an arbitrary comparison or a failed candidate
   leaves the original list untouched. *)
Ltac settle_order A source ys perm :=
  is_var ys; is_ground source;
  let ok := eval vm_compute in (Nat.leb (List.length source) 64) in constr_eq ok true;
  match goal with
  | H : ?rel ys |- _ =>
    let ord := eval hnf in (rel ys) in
    let settle R :=
      let cmp := constr:(ltac:(intros; decide_guard) : forall x y, {R x y}+{~R x y}) in
      let image := eval vm_compute in (@TeSpecOrder.arrange A R cmp source) in
      let E := fresh "canonical" in
      assert (E : ys = image) by
        (refine (@TeSpecOrder.unique A R _ ys image _ _ _);
         [intros; lia |
          first [exact H | apply Coq.Sorting.Sorted.Sorted_StronglySorted;
                  [unfold Relations_1.Transitive; intros; lia | exact H]] |
          ordered_spine ltac:(ground_leaf) |
          eapply Permutation_trans; [exact perm | vm_compute; permute_closed]]);
      subst ys in
    lazymatch ord with
    | Coq.Sorting.Sorted.Sorted ?R ys => settle R
    | Coq.Sorting.Sorted.StronglySorted ?R ys => settle R
    end
  end.

Ltac normalize_order :=
  repeat match goal with
  | E : @Permutation ?A ?xs ?ys |- _ =>
      first [settle_order A xs ys (Permutation_sym E) | settle_order A ys xs E]
  end.

Lemma cover_divisors n (P : Z -> Prop) (D : forall x, {P x}+{~P x}) :
  n <> 0 ->
  every (Z.to_nat (Z.abs n + 1 - - Z.abs n)) (- Z.abs n)
    (fun x => if n mod x =? 0 then if D x then true else false else true) = true ->
  forall x, (x | n) -> P x.
Proof.
  rewrite every_exact, interval_points. intros N H x X.
  assert (B : Z.abs x <= Z.abs n).
  { apply Z.divide_pos_le; [lia|now rewrite Z.divide_abs_l, Z.divide_abs_r]. }
  assert (M : (n mod x =? 0) = true).
  { apply Z.eqb_eq, Z.mod_divide; [intro E; subst; apply N, Z.divide_0_l|]; auto. }
  specialize (H x ltac:(lia)). rewrite M in H. destruct (D x); [auto|discriminate].
Qed.

Lemma guard_mod n (P : Z -> Prop) :
  n <> 0 -> (forall x, (x | n) -> P x) -> forall x, n mod x = 0 -> P x.
Proof.
  intros N H x M. apply H. destruct (Z.eq_dec x 0).
  - subst. destruct n; [contradiction|discriminate|discriminate].
  - now apply Z.mod_divide.
Qed.

Lemma skip_guard (A P : Z -> Prop) :
  (forall x, P x) -> forall x, A x -> P x.
Proof. firstorder. Qed.

Lemma guard_factor n (A P : Z -> Prop) :
  (forall x, (x | n) -> A x -> P x) -> forall x, A x /\ (x | n) -> P x.
Proof. firstorder. Qed.

Lemma no_larger_power b x k :
  1 < b -> 0 <= k -> b ^ k < x -> x < b ^ (k+1) ->
  ~ (exists m : nat, x = b ^ Z.of_nat m).
Proof.
  intros B K L H [m ->].
  destruct (Z_le_gt_dec (Z.of_nat m) k).
  - pose proof (Z.pow_le_mono_r b (Z.of_nat m) k ltac:(lia) ltac:(lia)). lia.
  - pose proof (Z.pow_le_mono_r b (k+1) (Z.of_nat m) ltac:(lia) ltac:(lia)). lia.
Qed.

Lemma pair_counter {A B} (xs : list (A * B)) (P : A -> B -> Prop) :
  some_member xs (fun p => ~ P (fst p) (snd p)) ->
  ~ (forall x y, In (x,y) xs -> P x y).
Proof. rewrite member_exists. intros [[a b] [M H]] K. exact (H (K a b M)). Qed.

Lemma not_forall_point lo hi P :
  some_member (map (fun k => lo + Z.of_nat k) (seq 0 (Z.to_nat (hi-lo))))
    (fun x => ~ P x) -> ~ (forall i, lo <= i < hi -> P i).
Proof.
  rewrite member_exists. intros [x [M D]] H.
  apply in_map_iff in M as [k [<- K]]. apply in_seq in K. apply D, H; lia.
Qed.

Lemma counter_forall {A} (P : A -> Prop) x :
  ~ P x -> ~ (forall y, P y).
Proof. firstorder. Qed.

Lemma neg_member_equiv {A} (xs ys : list A) :
  (some_member xs (fun x => ~ In x ys) \/ some_member ys (fun x => ~ In x xs)) ->
  ~ (forall x, In x xs <-> In x ys).
Proof. rewrite !member_exists. firstorder. Qed.

Ltac closed_integer n :=
  let v := eval vm_compute in n in
  let ok := eval vm_compute in (Z.leb (Z.abs v) 100000) in
  constr_eq ok true.

(* Bounded candidate search is used only for positive existentials and
   negative universals. Each branch must discharge the entire residual. *)
Ltac try_numbers k limit action :=
  let ok := eval vm_compute in (Z.leb k limit) in
  lazymatch ok with
  | true =>
    first [ solve [action k] |
      let next := eval vm_compute in (k+1) in try_numbers next limit action ]
  end.

Ltac observed_arithmetic :=
  lazymatch goal with
  | |- prime ?n =>
      closed_integer n; apply (proj1 (no_divisor_exact n)); vm_compute; reflexivity
  | |- ~ prime ?n =>
      closed_integer n; let H := fresh in intro H; apply no_divisor_exact in H; vm_compute in H; discriminate
  | |- (1 < ?n)%nat /\ (forall d, (?n mod d = 0)%nat -> d = 1%nat \/ d = ?n) =>
      apply (proj2 (nat_divisors n)); observed_arithmetic
  | |- ~ ((1 < ?n)%nat /\ (forall d, (?n mod d = 0)%nat -> d = 1%nat \/ d = ?n)) =>
      let H := fresh in intro H; apply nat_divisors in H; revert H; change (~prime (Z.of_nat n)); observed_arithmetic
  | |- forall x, @?A x /\ (x | ?n) -> @?P x =>
      apply (guard_factor n A P); observed_arithmetic
  | |- forall x, ?n mod x = 0 -> @?P x =>
      first [apply (guard_mod n P); [discriminate|observed_arithmetic] |
             apply (skip_guard _ P); observed_arithmetic]
  | |- forall x, (x | ?n) -> @?P x =>
      closed_integer n;
      let D := constr:(ltac:(intro; cbn beta; decide_guard) : forall x, {P x}+{~ P x}) in
      apply (cover_divisors n P D); [discriminate | vm_compute; reflexivity]
  | |- (?a | ?b) => apply Z.mod_divide; [discriminate|vm_compute; reflexivity]
  | |- ~ (exists k : nat, ?x = ?b ^ Z.of_nat k) =>
      try_numbers 0 12 ltac:(fun k => apply (no_larger_power b x k); ground_leaf)
  | |- forall i : nat, (0 < i /\ i < ?n)%nat -> _ =>
      let k := eval vm_compute in n in
      let ok := eval vm_compute in (Nat.leb k 128) in constr_eq ok true;
      let i := fresh in intro i; let B := fresh in intro B; destruct B;
      interval_cases_nat i k
  end
with interval_cases_nat i k :=
  lazymatch k with
  | O => lia
  | S ?k' => destruct (Nat.eq_dec i k') as [->|];
      [first [solve [lia] | solve [vm_compute; intuition discriminate] |
        intros; lia] | interval_cases_nat i k']
  end.

Ltac build_derivation depth :=
  first [solve [ground_leaf | observed_arithmetic] |
    lazymatch depth with
    | S ?k =>
        lazymatch goal with
        | |- ?f ?n ?r =>
            is_evar r; is_ground n;
            solve [econstructor; build_derivation k]
        end
    end].

Ltac delayed_derivation :=
  lazymatch goal with
  | |- ?r ?x =>
      let t := type of x in
      refine (@delayed_result t r x _); eexists;
      split; [build_derivation 16%nat | vm_compute; reflexivity]
  end.

(* A different result is conclusive only with a uniqueness derivation.
   The same relation may instead admit several outputs. *)
Lemma reject_result {A B} (R : A -> B -> Prop) x y :
  (forall a b, R a b -> forall c, R a c -> b = c) ->
  (exists z, R x z /\ z <> y) -> ~R x y.
Proof. intros unique [z [H D]] K. apply D. now apply (unique _ _ H). Qed.

Ltac reject_derivation :=
  lazymatch goal with
  | |- ~ (?R ?x ?y) =>
    apply (reject_result R x y);
    [ let H := fresh "path" in let K := fresh "other" in
      intros ? ? H; induction H; intros ? K; inversion K; subst;
      first [solve [lia] | solve [congruence] | solve [f_equal; auto]]
    | eexists; split; [build_derivation 16%nat | vm_compute; discriminate] ]
  end.

Lemma membership_ext {A} (xs ys : list A) :
  (forall x, In x xs -> In x ys) -> (forall x, In x ys -> In x xs) ->
  forall x, In x xs <-> In x ys.
Proof. firstorder. Qed.

Lemma pinned_choice {A} (a : A) (P : A -> Prop) :
  (exists x, a = x /\ P x) <-> P a.
Proof. split; [intros [x [-> H]]|intro H; exists a]; auto. Qed.

Lemma shifted_range lo hi k P :
  (exists i, lo <= i /\ i+k < hi /\ P i) <->
  (exists i, (lo <= i < hi-k) /\ P i).
Proof. split; intros [i H]; exists i; intuition lia. Qed.

Lemma no_point lo hi P :
  check_points (Z.to_nat (hi-lo)) lo (fun x => ~ P x) ->
  ~ (exists x, (lo <= x < hi) /\ P x).
Proof. rewrite interval_points. firstorder. Qed.

Lemma reject_sum (P Q : Prop) : ~P -> ~Q -> ~(P \/ Q).
Proof. tauto. Qed.

Lemma reject_left (P Q : Prop) : ~P -> ~(P /\ Q).
Proof. tauto. Qed.
Lemma reject_right (P Q : Prop) : ~Q -> ~(P /\ Q).
Proof. tauto. Qed.

Lemma refute_arrow (P Q : Prop) : P -> ~Q -> ~(P -> Q).
Proof. tauto. Qed.

Lemma distribute_choice {A B} (p : A -> Prop) (q : A -> B -> Prop) :
  (exists x, p x /\ exists y, q x y) -> exists x y, p x /\ q x y.
Proof. firstorder. Qed.

Lemma pull_choice {A} (P : Prop) (Q : A -> Prop) :
  (P /\ exists x, Q x) -> exists x, P /\ Q x.
Proof. firstorder. Qed.

Lemma guard_square lo n P :
  0 <= n ->
  check_points (Z.to_nat (n+1-lo)) lo (fun i => i*i <= n -> P i) ->
  forall i, lo <= i /\ i*i <= n -> P i.
Proof. rewrite interval_points. intros N H i B. apply H; nia. Qed.

Lemma deny_all {A} (xs : list A) (P : A -> Prop) :
  some_member xs (fun x => ~ P x) -> ~ Forall P xs.
Proof. rewrite Forall_forall. apply counter_member. Qed.

Ltac natural_witnesses :=
  first [solve [ground_leaf] |
    lazymatch goal with
    | |- exists _, _ => eexists; natural_witnesses
    | |- _ /\ _ => split; natural_witnesses
    | |- @eq _ _ _ => vm_compute; reflexivity
    end].

(* Invert conjunctions first. Bound the remaining symbolic coordinates
   before normalizing functions that depend on them. *)
Ltac eliminate_coordinates :=
  first [solve [lia | congruence | nia] |
    match goal with
    | H : ?lo < ?x, K : ?x < ?hi |- False =>
        is_var x; is_ground lo; is_ground hi; small_width lo hi;
        let a := eval vm_compute in lo in let b := eval vm_compute in hi in
        change lo with a in H; change hi with b in K;
        finite_cases x (a+1) b; first [solve [discriminate] | eliminate_coordinates]
    end | solve [discriminate]].

Ltac contradict_data :=
  let H := fresh in intro H;
  repeat match goal with
  | K : exists _, _ |- _ => destruct K
  | K : _ /\ _ |- _ => destruct K
  | K : _ = Some ?x |- _ => is_var x; vm_compute in K; injection K; clear K; intro; subst
  | K : ?x = _ |- _ => is_var x; subst x
  | K : _ = ?x |- _ => is_var x; subst x
  | K : ?R ?x |- _ =>
      let T := type of K in let B := eval hnf in T in
      lazymatch B with _ /\ _ => change B in K; destruct K end
  end; eliminate_coordinates.

(* Generate a small partition only when arithmetic elimination needs it. *)
Ltac partition_integer :=
  let x := fresh in let K := fresh "Body" in intros [x K];
  destruct (Z_lt_ge_dec x 0); [nia|];
  destruct (Z_lt_ge_dec x 2); [destruct (Z.eq_dec x 0);
    [subst; nia|assert (x = 1) by lia; subst; nia]|nia].

Ltac cut_image :=
  lazymatch goal with
  | |- exists v, (exists l r, ?xs = (l ++ r)%list /\ v = @?F l r) /\ @?P v =>
      apply (proj2 (project_cut xs F P))
  | |- ~ (exists v, (exists l r, ?xs = (l ++ r)%list /\ v = @?F l r) /\ @?P v) =>
      rewrite (project_cut xs F P)
  end.

Ltac unfold_head :=
  lazymatch goal with
  | |- ~ ?P => let Q := eval hnf in P in progress change (~Q)
  | _ => progress hnf
  end.

Ltac integer_residual :=
  first [solve [intros; lia] |
    solve [intros; match goal with
    | |- context [Z.rem ?x ?m] =>
        let H := fresh in pose proof (Z.rem_bound_abs x m ltac:(discriminate)) as H; lia
    end] |
    solve [finite_closure] |
    intros; repeat match goal with H : _ /\ _ |- _ => destruct H end; dependent_box].

(* A proposal for the support of a finite comprehension is allowed to
   overapproximate. Completeness of this support is a separate obligation. *)
Definition extension {A} (eqd : forall x y : A, {x=y}+{x<>y})
    (xs : list A) (P : A -> Prop) (D : forall x, {P x}+{~P x}) :=
  nodup eqd (filter (fun x => if D x then true else false) xs).

Lemma extension_exact {A} eqd (xs : list A) (P : A -> Prop) D :
  (forall x, P x -> In x xs) ->
  forall x, In x (extension eqd xs P D) <-> P x.
Proof.
  intros cover x. unfold extension. rewrite nodup_In, filter_In.
  destruct (D x); [intuition|intuition discriminate].
Qed.

Lemma realize_table {A} eqd (xs : list A) (P : A -> Prop) D (Q : list A -> Prop) :
  (forall x, P x -> In x xs) ->
  (forall ys, (forall x, In x ys <-> P x) -> NoDup ys ->
      length ys = length (extension eqd xs P D) -> Q ys) ->
  exists ys, (forall x, In x ys -> P x) /\ Q ys.
Proof.
  intros cover K. pose proof (extension_exact eqd xs P D cover) as H.
  exists (extension eqd xs P D). split; [intros; now apply H|].
  apply K; [assumption|apply NoDup_nodup|reflexivity].
Qed.

Lemma reject_table {A} eqd (xs : list A) (P : A -> Prop) D (Q : list A -> Prop) :
  (forall x, P x -> In x xs) ->
  (forall ys, Q ys -> NoDup ys /\ (forall x, P x -> In x ys) /\
      length ys <> length (extension eqd xs P D)) ->
  ~ (exists ys, (forall x, In x ys -> P x) /\ Q ys).
Proof.
  intros cover K [ys [incl H]].
  destruct (K ys H) as [U [back N]].
  apply N, Permutation_length, NoDup_Permutation; [auto|apply NoDup_nodup|].
  intro x. rewrite extension_exact by assumption. firstorder.
Qed.

Ltac product_candidates T n :=
  lazymatch T with
  | nat => constr:(seq 0 (S n))
  | (?A * ?B)%type =>
      let xs := product_candidates A n in let ys := product_candidates B n in
      constr:(list_prod xs ys)
  end.

Ltac unpack_products :=
  repeat match goal with p : (_ * _)%type |- _ => destruct p end.

Ltac synthesize_support A P Q rule :=
  let eqd := constr:(ltac:(repeat decide equality) : forall x y : A, {x=y}+{x<>y}) in
  let test := constr:(ltac:(intro; unpack_products; cbn beta iota; hnf; decide_guard) :
                       forall x, {P x}+{~P x}) in
  let xs := product_candidates A 8%nat in
  apply (rule eqd xs P test Q);
  [ intro; unpack_products; cbn beta iota; let H := fresh in intro H; hnf in H;
    repeat match goal with H : _ /\ _ |- _ => destruct H end;
    repeat first [apply in_prod | apply in_seq; lia]
  | idtac ].

Ltac finite_extension :=
  lazymatch goal with
  | |- exists ys : list ?A, (forall x, In x ys -> @?P x) /\ @?Q ys =>
    synthesize_support A P Q (@realize_table A);
    let ys := fresh in let E := fresh in let U := fresh in let N := fresh in
    intros ys E U N;
    repeat split; first [assumption | intros; apply E; assumption |
      rewrite N; vm_compute; reflexivity]
  | |- ~ (exists ys : list ?A, (forall x, In x ys -> @?P x) /\ @?Q ys) =>
    synthesize_support A P Q (@reject_table A);
    intros ? ?; repeat match goal with H : _ /\ _ |- _ => destruct H end;
    split; [assumption|]; split;
    [ intro; unpack_products; cbn beta iota; intro; eauto
    | match goal with H : ?n = length ?ys |- _ => rewrite <- H; vm_compute; discriminate end ]
  end.

Ltac prove_observation :=
  first [solve [ground_leaf | observed_arithmetic] |
  solve [ordered_spine ltac:(prove_observation)] |
  lazymatch goal with
  | |- prime _ => fail
  | |- _ = _ => vm_compute; reflexivity
  | |- _ <= _ => lia
  | |- _ < _ => lia
  | |- False => fail
  | |- _ <-> _ =>
      first [apply both_true; prove_observation | apply both_false; deny_observation]
  | |- _ /\ _ => split; prove_observation
  | |- _ \/ _ => first [left; prove_observation | right; prove_observation]
  | |- ~ _ => deny_observation
  | |- exists x, In x ?xs /\ _ =>
      let ys := eval vm_compute in xs in
      refine (proj1 (member_exists ys _) _); cbn [some_member]; prove_observation
  | |- forall x y, In (x,y) ?xs -> _ =>
      let ys := eval vm_compute in xs in
      refine (proj1 (check_pairs ys _) _); cbn [check_list fst snd]; prove_observation
  | |- @Permutation _ _ _ => vm_compute; permute_closed
  | |- @Forall _ ?P ?xs =>
      let ys := eval vm_compute in xs in
      refine (proj1 (check_list_exact P ys) _); cbn [check_list]; prove_observation
  | |- forall x, In x ?xs <-> In x ?ys =>
      apply membership_ext; prove_observation
  | |- forall x, In x ?xs -> _ =>
      let ys := eval vm_compute in xs in
      refine (proj1 (check_members _ ys) _); cbn [check_list]; prove_observation
  | |- forall i : Z, ?lo <= i /\ i * i <= ?n -> _ =>
      small_width lo n; refine (guard_square lo n _ _ _);
      [ground_leaf | expose_points lo (n+1); prove_observation]
  | |- forall i : Z, ?lo < i <= ?hi -> _ =>
      let a := eval vm_compute in (lo+1) in
      let b := eval vm_compute in hi in
      small_width a b; let i := fresh in intro i; intros; finite_cases i a (b+1); prove_observation
  | |- forall i : Z, ~ ((?lo <= i < ?hi) /\ _) =>
      small_width lo hi; let i := fresh in intro i; intros [[? ?] ?];
      let upper := eval vm_compute in hi in change hi with upper in *;
      finite_cases i lo hi; vm_compute in *; intuition discriminate
  | |- forall i : Z, (?lo <= i < ?hi) /\ _ -> _ =>
      small_width lo hi; let i := fresh in intro i; intros [[? ?] ?];
      let upper := eval vm_compute in hi in change hi with upper in *;
      finite_cases i lo hi; first [ground_leaf | vm_compute in *; intuition discriminate]
  | |- forall i : Z, ?G ?x i -> _ => first [unfold G; prove_observation | integer_residual]
  | |- forall i : Z, ~ ?G ?x i => unfold G; prove_observation
  | |- forall i : Z, _ => integer_residual
  | |- exists l r, ?xs = (l ++ ?v ++ r)%list =>
      apply (proj1 (segments_exact xs v)); vm_compute; intuition congruence
  | |- exists v, @?P v /\ (exists l r, ?xs = (l ++ v ++ r)%list) /\ @?Q v =>
      apply (proj2 (guarded_segment xs P Q)); prove_observation
  | |- forall v, @?P v -> (exists l r, ?xs = (l ++ v ++ r)%list) -> @?Q v =>
      apply (proj2 (all_segments xs P Q)); prove_observation
  | |- exists v, (exists l r, _) /\ _ => cut_image; prove_observation
  | |- exists ys : list _, (forall x, In x ys -> _) /\ _ => finite_extension
  | |- exists v : list _, ?G v ?xs /\ _ => unfold G; prove_observation
  | |- exists x y, @?P x /\ @?Q x y =>
      apply (distribute_choice P Q); prove_observation
  | |- exists x, ?n = x /\ _ => exists n; split; [reflexivity|prove_observation]
  | |- exists x : Z, _ =>
      first [apply pull_choice; split; prove_observation |
        try_numbers (-4) 12 ltac:(fun k => exists k; prove_observation)]
  | |- exists x : nat, _ =>
      first [natural_witnesses | try_numbers 0 12 ltac:(fun k => exists (Z.to_nat k); prove_observation)]
  | |- _ -> _ =>
      first [intro; prove_observation | apply imply_false; deny_observation]
  | |- In _ _ => vm_compute; intuition congruence
  | _ => first [unfold_head; prove_observation | solve [delayed_derivation] |
          solve [vm_compute; intuition discriminate] | solve [lia]]
  end]
with deny_observation :=
  first [solve [observed_arithmetic] |
  lazymatch goal with
  | |- ~ prime _ => fail
  | |- ~ (_ /\ _) => first [apply reject_left; deny_observation | apply reject_right; deny_observation]
  | |- ~ (_ \/ _) => apply reject_sum; deny_observation
  | |- ~ (~ ?P) => let H := fresh in intro H; apply H; prove_observation
  | |- ~ (_ = _) => first [discriminate | vm_compute; discriminate]
  | |- ~ (forall i : Z, ?lo <= i < ?hi -> _) =>
      small_width lo hi; refine (not_forall_point lo hi _ _);
      let n := eval vm_compute in (Z.to_nat (hi-lo)) in
      change (Z.to_nat (hi-lo)) with n; cbn [seq map some_member]; prove_observation
  | |- ~ (forall x, In x ?xs <-> In x ?ys) =>
      let l := eval vm_compute in xs in let r := eval vm_compute in ys in
      apply (neg_member_equiv l r); cbn [some_member]; prove_observation
  | |- ~ (@Forall _ ?P ?xs) =>
      let ys := eval vm_compute in xs in
      refine (deny_all ys P _); cbn [some_member]; prove_observation
  | |- ~ (forall x y, In (x,y) ?xs -> _) =>
      let ys := eval vm_compute in xs in
      refine (pair_counter ys _ _); cbn [some_member fst snd]; prove_observation
  | |- ~ (forall x, In x ?xs -> _) =>
      let ys := eval vm_compute in xs in
      refine (counter_member ys _ _); cbn [some_member]; prove_observation
  | |- ~ (forall i : Z, _) =>
      try_numbers 0 12 ltac:(fun k => refine (counter_forall _ k _); deny_observation)
  | |- ~ (_ <-> _) =>
      unfold iff; deny_observation
  | |- ~ (exists i, ?lo <= i /\ i+?k < ?hi /\ @?P i) =>
      rewrite (shifted_range lo hi k P); deny_observation
  | |- ~ (exists i, (?lo <= i < ?hi) /\ @?P i) =>
      small_width lo hi; apply (no_point lo hi P); expose_points lo hi; prove_observation
  | |- ~ (exists x, ?a = x /\ @?P x) =>
      rewrite (pinned_choice a P); deny_observation
  | |- ~ (forall v, @?P v -> (exists l r, ?xs = (l ++ v ++ r)%list) -> @?Q v) =>
      rewrite (all_segments xs P Q); deny_observation
  | |- ~ (exists v, @?P v /\ (exists l r, ?xs = (l ++ v ++ r)%list) /\ @?Q v) =>
      rewrite (guarded_segment xs P Q); deny_observation
  | |- ~ (exists x, In x ?xs /\ _) =>
      let ys := eval vm_compute in xs in
      refine (proj1 (refute_member ys _) _); cbn [check_list]; prove_observation
  | |- ~ (exists l r, ?xs = (l ++ ?v ++ r)%list) =>
      rewrite <- (segments_exact xs v); vm_compute; intuition congruence
  | |- ~ (exists v, (exists l r, _) /\ _) => cut_image; deny_observation
  | |- ~ (exists v : list _, ?G v ?xs /\ _) => unfold G; deny_observation
  | |- ~ (exists ys : list _, (forall x, In x ys -> _) /\ _) => finite_extension
  | |- ~ (exists _, _) => first [contradict_data | partition_integer]
  | |- ~ (_ -> _) => apply refute_arrow; [prove_observation|deny_observation]
  | |- ~ In _ _ => vm_compute; intuition congruence
  | _ => first [solve [lia] | unfold_head; deny_observation | solve [reject_derivation] | solve [vm_compute; intuition discriminate]]
  end].
