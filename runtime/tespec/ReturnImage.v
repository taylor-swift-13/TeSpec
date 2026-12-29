(* Uniqueness at a known legal return under a client observation.
   The full exit (with a private heap and local choices) may vary. *)
From Coq Require Import List Permutation ZArith Lia.
Require Import GroundIntervals GroundRelations OutputWitnesses.
Local Open Scope Z_scope.

Section Projection.
  Context {Exit Key : Type} (legal : Exit -> Prop) (value : Exit -> Z)
          (observe : Z -> Key) (P : Z -> Prop).
  Definition stable (a : Z) :=
    P a -> forall z, P z -> observe z = observe a.
  Definition collision (a : Z) :=
    exists e, legal e /\ observe (value e) <> observe a.

  Hypothesis necessary : forall e, legal e -> P (value e).
  Variable anchor : Exit.
  Hypothesis admitted : legal anchor.

  Theorem lift_stable :
    stable (value anchor) -> forall e, legal e -> observe (value e) = observe (value anchor).
  Proof. intros H e L. apply H; auto. Qed.

  Theorem unique_image :
    (forall e, legal e -> observe (value e) = observe (value anchor)) <->
    (forall e f, legal e -> legal f -> observe (value e) = observe (value f)).
  Proof. split; intros H; [intros e f E F; rewrite (H e E), (H f F)|]; auto. Qed.

  Theorem refute_image : collision (value anchor) ->
    ~ (forall e f, legal e -> legal f -> observe (value e) = observe (value f)).
  Proof. intros [e [L D]] H. apply D. auto. Qed.

  Theorem exact_image :
    (forall z, P z -> exists e, legal e /\ value e = z) ->
    (stable (value anchor) <->
     forall e f, legal e -> legal f -> observe (value e) = observe (value f)).
  Proof.
    intros exact. rewrite <- unique_image. split; [apply lift_stable|].
    intros H _ z G. destruct (exact z G) as [e [L <-]]. auto.
  Qed.

  Theorem finite_exclusion (xs : list Z) :
    (forall z, P z -> In z xs) ->
    (forall z, In z xs -> observe z <> observe (value anchor) ->
       forall e, legal e -> value e <> z) ->
    ~ collision (value anchor).
  Proof. intros cover test [e [L D]]. apply (test _ (cover _ (necessary e L)) D e L); auto. Qed.
End Projection.

Definition identity_at (P : Z -> Prop) (a : Z) := stable (fun x => x) P a.
Definition truth_at (P : Z -> Prop) (a : Z) := stable (fun x => x =? 0) P a.

Lemma coarsen {A B} (f : Z -> A) (g : A -> B) P a :
  stable f P a -> stable (fun z => g (f z)) P a.
Proof. intros H L z R. now rewrite (H L z R). Qed.

Lemma separate_truth x y : (x <> 0 <-> y <> 0) -> (x =? 0) = (y =? 0).
Proof.
  intros H. destruct (x =? 0) eqn:E, (y =? 0) eqn:F; auto;
    rewrite ?Z.eqb_eq, ?Z.eqb_neq in E,F; intuition lia.
Qed.

(* Two independent witnesses may use different orders or derivations. *)
Ltac components :=
  repeat match goal with H : _ /\ _ |- _ => destruct H end.

Ltac unpack_image :=
  repeat match goal with
  | H : _ /\ _ |- _ => destruct H
  | H : exists _, _ |- _ => destruct H
  end.

Ltac equal_counts :=
  match goal with
  | L : NoDup ?xs, R : NoDup ?ys |- _ =>
    let E := fresh in assert (E : length xs = length ys) by
      (apply Permutation_length, NoDup_Permutation; [assumption|assumption|];
       intro; unpack_products; split; intro;
       match goal with H : In ?x ?l, K : forall y, In y ?l -> _ |- _ =>
         specialize (K x H); cbn beta iota in K; eauto
       end); lia
  end.

Ltac functional_image :=
  match goal with
  | L : ?R ?x ?a, K : ?R ?x ?b |- _ =>
    let U := fresh in
    assert (U : forall u v, R u v -> forall w, R u w -> v = w) by
      (let H := fresh in let H' := fresh in
       intros ? ? H; induction H; intros ? H'; inversion H'; subst;
       first [solve [lia] | solve [congruence] | solve [f_equal; auto]]);
    pose proof (U _ _ L _ K); congruence
  end.

Ltac cross_bounds :=
  first [solve [apply Z.le_antisymm; eauto] |
    match goal with
    | H : ?f ?xs = ?x, K : ?f ?ys = ?y |- _ =>
      let F := fresh in let G := fresh in
      assert (F : x <= f ys) by eauto;
      assert (G : y <= f xs) by eauto; lia
    end].

Ltac compare_extrema :=
  first [congruence | lia | solve [exfalso; eauto 7] | cross_bounds |
    match goal with
    | H : forall i, ~ ?P i, K : ?P ?x |- _ => exfalso; exact (H x K)
    | H : forall i, _ -> ~ ?P i, K : ?P ?x |- _ =>
      exfalso; eapply (H x); eassumption
    | x : Z, y : Z |- _ =>
      let E := fresh in assert (E : x = y) by (apply Z.le_antisymm; eauto);
      subst x; first [congruence | cross_bounds | functional_image]
    end |
    match goal with H : ~ (exists _ _, _), L : ?x < ?y |- _ =>
      exfalso; apply H; exists x,y; split; [assumption|]; split; [assumption|lia]
    end].

Ltac apply_bound :=
  match goal with
  | H : forall _, _ |- _ =>
      apply H; first [assumption | apply Z.mod_1_r | lia]
  end.

Ltac bounded_maximum x y :=
  first [
    let F := fresh in
    assert (F : 1 <= x) by apply_bound;
    apply Z.le_antisymm; apply_bound |
    let F := fresh in let G := fresh in
    assert (F : (0 < Z.to_nat x)%nat) by
      (destruct (Z.to_nat x) eqn:E; [discriminate|lia]);
    assert (G : Z.to_nat x = Z.to_nat y) by
      (apply Nat.le_antisymm; apply_bound); lia |
    let D := fresh in destruct (Z.lt_trichotomy x y) as [D|[D|D]]; [|assumption|];
    match goal with K : forall i : Z, _ -> ?f i = ?v, T : ?f ?n = _ |- _ =>
      let C := fresh in assert (C : f n = v) by (apply K; lia); congruence
    end].

Ltac compare_gates :=
  match goal with
  | H : ?p -> ?q, K : ?q -> ?r |- _ =>
    lazymatch p with @eq bool _ _ => idtac end;
    let C := fresh in assert (C : p) by reflexivity;
    let N := fresh in pose proof (K (H C)) as N; discriminate N
  end.

Ltac split_pins A B :=
  lazymatch type of B with
  | (?x = _ \/ ?x = _) /\ _ =>
      destruct B as [D B]; destruct A as [_ A]; destruct D; subst x;
      first [reflexivity |
        hnf in A,B; components; compare_gates |
        let C := type of B in let N := fresh in
        is_ground C; assert (N : ~ C) by deny_observation; contradiction]
  end.

Ltac compare_outputs a z A B :=
  first [split_pins A B | congruence |
    hnf in A,B; cbn beta iota zeta in A,B;
    first [congruence | lia | split_pins A B |
      solve [apply separate_truth; tauto] |
      solve [destruct (Z.eq_dec z 0); [lia|exfalso; tauto]] |
      lazymatch type of B with
      | _ \/ _ => destruct A; destruct B; unpack_image; compare_extrema
      end |
      components;
      first [compare_extrema | bounded_maximum z a |
        match goal with
        | H : ?p -> _, K : ?p -> _ |- _ =>
          let E := fresh in assert (E : p) by (first [exists a; repeat split; reflexivity || lia | prove_observation]);
          specialize (H E); specialize (K E); components;
          first [compare_extrema | bounded_maximum z a]
        end |
        match goal with
        | H : ?F (Z.to_nat z), K : ?F (Z.to_nat a) |- _ =>
          hnf in H,K; unpack_image; first [lia | equal_counts]
        end |
        match goal with H : exists _, _, K : exists _, _ |- _ =>
          destruct H; destruct K; components; cross_bounds
        end |
        solve [intuition lia]]]].

Ltac check_image :=
  unfold identity_at, truth_at, stable;
  let A := fresh "left" in let B := fresh "right" in let z := fresh "candidate" in
  intros A z B; cbn beta in A,B |- *;
  lazymatch goal with
  | |- _ = ?a => solve [compare_outputs a z A B]
  end.

(* An arm may forget its local witnesses and all of its heap conjuncts.
   The disjunction must still cover every legal exit, including arms that
   were inactive at the anchor. *)
Section Arms.
  Context {Exit Key Arm : Type} (value : Exit -> Z) (observe : Z -> Key)
          (arms : list Arm) (holds : Arm -> Exit -> Prop)
          (common : Z -> Prop) (rest : Arm -> Z -> Prop).
  Definition accepted e := exists b, In b arms /\ holds b e.
  Definition projected z := common z /\ exists b, In b arms /\ rest b z.
  Hypothesis weaken : forall b e, In b arms -> holds b e ->
    common (value e) /\ rest b (value e).

  Lemma project_arms e : accepted e -> projected (value e).
  Proof.
    intros [b [member sat]]. destruct (weaken b e member sat); split; eauto.
  Qed.

  Theorem arm_exclusion a : accepted a ->
    stable observe projected (value a) ->
    forall e f, accepted e -> accepted f -> observe (value e) = observe (value f).
  Proof.
    intros L H. apply (proj1 (unique_image accepted value observe a L)).
    exact (lift_stable accepted value observe projected project_arms a L H).
  Qed.
End Arms.

(* Search is incomplete. Its only logical obligation is the positive replay
   of a candidate under the same input. Coverage is required for absence. *)
Section Search.
  Context {Exit Key : Type} (legal : Exit -> Prop) (value : Exit -> Z)
          (observe : Z -> Key) (a : Z) (replay : Z -> bool).
  Hypothesis checked : forall z, replay z = true ->
    exists e, legal e /\ value e = z /\ observe z <> observe a.

  Theorem found_collision xs z :
    find replay xs = Some z -> collision legal value observe a.
  Proof.
    intro H. apply find_some in H. destruct (checked z (proj2 H)) as [e [L [E D]]].
    exists e. split; [exact L|now rewrite E].
  Qed.

  Theorem complete_search xs :
    (forall e, legal e -> observe (value e) <> observe a ->
      In (value e) xs /\ replay (value e) = true) ->
    (find replay xs = None <-> ~ collision legal value observe a).
  Proof.
    intros cover. split.
    - intros H [e [L D]]. destruct (cover e L D) as [I T].
      apply (find_none _ _ H) in I. congruence.
    - intro H. destruct (find replay xs) eqn:E; auto.
      exfalso. apply H. eapply found_collision; eauto.
  Qed.
End Search.
