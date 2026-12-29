(* Universal refinement is separate from the existence of a transition.
   Both interpretations share the same projection of the postcondition. *)
From Coq Require Import List ZArith Lia.
Require Import ReturnImage.
Local Open Scope Z_scope.

Section Refinement.
  Context {I E : Type} (enter : I -> Prop) (exit : I -> E -> Prop)
          (result : E -> Z) (allowed : I -> Z -> Prop).
  Definition bad i e := enter i /\ exit i e /\ ~ allowed i (result e).
  Definition refines := forall i e, enter i -> exit i e -> allowed i (result e).

  Theorem replay i e : bad i e -> ~refines.
  Proof. intros [H [K D]] R. apply D; auto. Qed.

  Variables (G : I -> Prop) (P : I -> Z -> Prop).
  Hypothesis pre : forall i, enter i -> G i.
  Hypothesis post : forall i e, enter i -> exit i e -> P i (result e).

  Theorem lift_refinement :
    (forall i z, G i -> P i z -> allowed i z) -> refines.
  Proof. intros M i e A B. apply M; auto. Qed.

  Theorem exact_refinement :
    (forall i z, G i -> P i z -> enter i /\ exists e, exit i e /\ result e = z) ->
    (refines <-> forall i z, G i -> P i z -> allowed i z).
  Proof.
    intro exact. split; [|apply lift_refinement].
    intros R i z A B. destruct (exact _ _ A B) as [H [e [K <-]]]; auto.
  Qed.

  Context {Key : Type} (see : Z -> Key).
  Theorem lift_functionality :
    (forall i a, G i -> stable see (P i) a) ->
    forall i e f, enter i -> exit i e -> exit i f -> see (result e) = see (result f).
  Proof. intros H i e f A B C. apply (H i _ (pre _ A)); eauto. Qed.

  Theorem anchor_extension :
    (forall i e f, enter i -> exit i e -> exit i f -> see (result e) = see (result f)) ->
    (forall i z w, see z = see w -> allowed i z -> allowed i w) ->
    (forall i, enter i -> exists e, exit i e /\ allowed i (result e)) ->
    refines.
  Proof.
    intros U respect member i e A B. destruct (member _ A) as [f [C D]].
    exact (respect _ _ _ (U i f e A C B) D).
  Qed.

  (* A lossy adapter lets a bad value inherit an accepted model output.
     This implication needs a sufficient exit construction, not a projection. *)
  Theorem adapter_collision (T : I -> Key -> Prop)
    (realize : forall i z, enter i -> T i (see z) -> exists e, exit i e /\ result e = z)
    i z w : enter i -> T i (see z) -> see z = see w -> ~allowed i w ->
    exists e, bad i e.
  Proof.
    intros A B Eq D. rewrite Eq in B. destruct (realize _ w A B) as [e [C E']].
    exists e. unfold bad. rewrite E'; auto.
  Qed.
End Refinement.

Definition models (G : Prop) (P Q : Z -> Prop) := G -> forall r, P r -> Q r.
Definition determined (G : Prop) (P : Z -> Prop) := G -> forall a, identity_at P a.
Definition truth_determined (G : Prop) (P : Z -> Prop) := G -> forall a, truth_at P a.

Ltac domain_arith :=
  first [solve [congruence] | solve [lia] | solve [nia] | solve [intuition lia]].

Ltac normalize_outputs :=
  repeat match goal with
    | H : _ /\ _ |- _ => destruct H
    | H : exists _, _ |- _ => destruct H
    | H : ?R (Z.to_nat ?v) |- _ =>
      let T := type of H in
      lazymatch T with
      | @eq _ _ _ => fail
      | _ => progress hnf in H
      end
  end.

(* Compare both branches at a symbolic anchor. A branch may be taken
   only under the same guard for both exits. *)
Ltac shared_match A B :=
  match type of B with
  | context [match ?x with _ => _ end] =>
    lazymatch type of A with context [match x with _ => _ end] =>
      destruct x; cbn beta iota zeta in A,B
    end
  end.

Ltac finite_choice A B a z :=
  lazymatch type of B with
  | (?x = _ \/ ?x = _) /\ _ =>
    let L := fresh in let R := fresh in
    destruct A as [L A]; destruct B as [R B];
    destruct L; destruct R; subst a; subst z;
    first [reflexivity |
       hnf in A,B; repeat shared_match A B;
       first [solve [discriminate A] | solve [discriminate B] | solve [components; compare_gates] |
              solve [unfold iff in A,B; components; compare_gates] |
              solve [destruct A as [A0 A1]; destruct B as [B0 B1];
                     let D := fresh in first [pose proof (A1 (B0 eq_refl)) as D |
                            pose proof (B1 (A0 eq_refl)) as D]; discriminate D] |
              solve [unfold iff in A,B; intuition congruence] |
              solve [intuition congruence] |
              solve [intuition lia]]]
  end.

Ltac ordered_outputs a z :=
  first [
    let P := fresh in let Q := fresh in
    assert (P: 1 <= a) by apply_bound;
    assert (Q: 1 <= z) by apply_bound;
    apply Z.le_antisymm; apply_bound |
    let positive := ltac:(fun x =>
      let E := fresh in assert (E: (0 < Z.to_nat x)%nat) by
        (destruct (Z.to_nat x) eqn:?; [rewrite Nat.mod_0_r in *; lia|lia])) in
    positive a; positive z;
    let C := fresh in assert (C: Z.to_nat z = Z.to_nat a) by
      (apply Nat.le_antisymm; apply_bound); lia].

Ltac lift_nat :=
  repeat match goal with
  | H : @eq nat _ _ |- _ =>
    apply (f_equal Z.of_nat) in H;
    repeat rewrite Nat2Z.inj_mul in H; repeat rewrite Nat2Z.inj_add in H;
    repeat rewrite Z2Nat.id in H by lia
  end.

(* A nonnegative fold is certified by its base and step. Abstracting the
   index before induction also handles a measure computed from the input. *)
Ltac fold_step :=
  cbn beta iota zeta delta [List.fold_right List.length] in *;
  first [solve [lia] | solve [nia] |
    solve [match goal with |- 0 <= ?f _ => progress unfold f at 1; lia end] |
    solve [repeat match goal with |- context [if ?b then _ else _] => destruct b end; lia]].

Ltac fold_nonnegative :=
  clear; intros;
  first [
    solve [apply Nat2Z.is_nonneg] |
    solve [rewrite Zlength_correct; lia] |
    solve [match goal with |- 0 <= ?F ?n ?l ?r =>
        generalize n; intro; match goal with i : nat |- _ =>
        induction i; cbn [F]; fold_step end end] |
    solve [match goal with |- 0 <= ?F ?n ?l =>
        generalize n; intro; match goal with i : nat |- _ =>
        induction i; cbn [F]; fold_step end end] |
    solve [match goal with |- 0 <= ?F ?l =>
        induction l; cbn [F]; fold_step end] |
    solve [match goal with |- 0 <= ?F ?l ?n =>
        generalize n; induction l; intros; cbn [F]; fold_step end] |
    solve [match goal with |- 0 <= ?F ?n ?l =>
        generalize n; induction l; intros; cbn [F]; fold_step end]].

Ltac nonnegative :=
  first [fold_nonnegative |
    match goal with
    | |- 0 <= ?f _ => unfold f; fold_nonnegative
    | |- 0 <= ?f _ _ => unfold f; fold_nonnegative
    | |- 0 <= ?f _ _ _ => unfold f; fold_nonnegative
    end |
    solve [match goal with |- 0 <= ?f _ =>
      unfold f; repeat match goal with |- context [match ?t with _ => _ end] => destruct t end; lia end]].

Ltac refute_cases :=
  match goal with
  | H : ?P -> _, K : (~ ?P) -> _ |- _ =>
    let N := fresh in assert (N : ~ P) by (intro; intuition congruence);
    intuition congruence
  end.

Ltac model_proof :=
  unfold models; let G := fresh in let z := fresh in let B := fresh in
  intros G z B; cbn beta in B |- *;
  first [domain_arith |
    hnf in B; normalize_outputs;
    first [domain_arith |
      solve [lift_nat; nia] |
      solve [match goal with H : forall x:Z, _ |- _ =>
        specialize (H 1); repeat rewrite Z.mod_1_r in H; intuition lia end] |
      solve [subst z; repeat match goal with |- context [?x mod ?y] =>
        let D := fresh in pose proof (Z.mod_pos_bound x y ltac:(lia)) as D;
        generalize dependent (x mod y); intros end; nia] |
      solve [match goal with |- ?x = ?y \/ _ =>
        destruct (Z.eq_dec x y); [left; auto | right; refute_cases] end] |
      solve [subst z; try apply Z.le_ge;
        first [nonnegative | apply Z.add_nonneg_nonneg; nonnegative]] |
      solve [match goal with
        H : (_ mod Z.to_nat z = _)%nat |- _ =>
        destruct (Z.to_nat z) eqn:?; [rewrite Nat.mod_0_r in H; lia|lia]
        end] |
      solve [match type of B with ?P -> _ =>
        let F := fresh in assert (F:P) by lia; specialize (B F); destruct B;
        normalize_outputs; first [lia |
          match goal with H : context [Nat.pow ?x ?n] |- _ =>
          let N := fresh in assert (N : Nat.pow x n <> 0%nat) by (apply Nat.pow_nonzero;lia);
          generalize dependent (Nat.pow x n); intros; lia end] end] |
      solve [intuition nia]]].

Ltac uniform_proof :=
  unfold determined, truth_determined;
  let g := fresh "context" in let a := fresh "anchor" in intros g a;
  first [
    solve [unfold identity_at, truth_at, stable; let L := fresh in let R := fresh in
      let z := fresh in intros L z R; cbn beta in L,R |- *; hnf in L,R;
      first [apply separate_truth; eapply iff_trans; [exact R | apply iff_sym; exact L] |
        match type of L with (_ -> _) /\ (_ -> _) =>
          let D := fresh "different" in
          components; destruct (Z.eq_dec z a) as [D|D]; [now rewrite D|]; exfalso; refute_cases end]] |
    solve [check_image] |
    unfold identity_at, truth_at, stable;
    let A := fresh "left" in let z := fresh "other" in let B := fresh "right" in
    intros A z B; cbn beta in A,B |- *; hnf in A,B;
    let E := fresh "different" in first [solve [finite_choice A B a z] |
      solve [apply f_equal; symmetry; apply Z.le_antisymm; eauto] |
      solve [match goal with |- _ = _ =>
             let D := fresh in assert (D : z=a) by (apply Z.le_antisymm; eauto);
             rewrite D; reflexivity end] |
      solve [components; match goal with
        | H : ?P -> _, K : ~ ?P -> _ |- _ =>
          destruct (Z.eq_dec z a) as [E|E]; [rewrite E; reflexivity|];
          exfalso; assert (~ P) by (intro; repeat match goal with
              F : P -> _ |- _ => specialize (F ltac:(assumption)) end;
              components; apply E; bounded_maximum z a);
          intuition congruence
        end] | solve [functional_image] |
      solve [repeat shared_match A B; domain_arith] |
      solve [apply f_equal; congruence] |
      solve [components; ordered_outputs a z] |
      solve [components; match type of A with ?P -> _ =>
        let G := fresh in assert (G:P) by lia; specialize (A G); specialize (B G);
        destruct A; destruct B; components;
        repeat match goal with F : context [Nat.pow ?x ?n] |- _ =>
          let N := fresh in assert (N : (0 < Nat.pow x n)%nat) by
            (assert (Nat.pow x n <> 0%nat) by (apply Nat.pow_nonzero; lia); lia);
          generalize dependent (Nat.pow x n); intros; lia
        end; lia end] |
      normalize_outputs; first [domain_arith | equal_counts |
        match goal with H : ?p -> _, K : ~ ?p -> _ |- _ =>
          solve [intuition congruence]
        end]]].

Lemma determined_truth g p : determined g p -> truth_determined g p.
Proof.
  intros H G a A z B. cbn. now rewrite (H G a A z B).
Qed.

Ltac prove_domain :=
  lazymatch goal with
  | |- forall _, _ => intro; prove_domain
  | |- models _ _ _ => solve [model_proof]
  | |- truth_determined ?g ?p =>
      first [solve [uniform_proof] | solve [apply determined_truth; uniform_proof]]
  | _ => solve [uniform_proof]
  end.
