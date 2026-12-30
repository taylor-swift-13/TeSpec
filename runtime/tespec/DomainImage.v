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

Ltac refute_cases :=
  match goal with
  | H : ?P -> _, K : (~ ?P) -> _ |- _ =>
    let N := fresh in assert (N : ~ P) by (intro; intuition congruence);
    intuition congruence
  end.

(* A source model has its own semantics. The elaborator may weaken this
   relation to a necessary law, but testing a few outputs cannot establish
   the inclusion. In particular a failed positive control vetoes the law. *)
Section IndependentModel.
  Context {I A : Type} (task law admits : I -> A -> Prop).

  Theorem falsified_law i y : task i y -> ~ law i y ->
    ~ (forall x r, task x r -> law x r).
  Proof. firstorder. Qed.

  Theorem wrong_answer i y : (forall x r, task x r -> law x r) ->
    admits i y -> ~ law i y -> admits i y /\ ~task i y.
  Proof. firstorder. Qed.

  Theorem unique_error i y : admits i y -> ~law i y ->
    (forall z, admits i z -> z = y) ->
    (forall x r, task x r -> law x r) ->
    ~ exists z, admits i z /\ task i z.
  Proof. intros A1 N U L [z [B T]]. apply N. rewrite <- (U z B). auto. Qed.
End IndependentModel.

Section Invariants.
  Context {A S : Type} (step : S -> A -> S) (inv : S -> Prop).
  Theorem fold_invariant
      (preserves : forall s x, inv s -> inv (step s x)) xs s :
    inv s -> inv (fold_left step xs s).
  Proof. revert s. induction xs; cbn; auto. Qed.
End Invariants.

Lemma nonnegative_sum xs :
  Forall (fun x => 0 <= x) xs -> 0 <= fold_right Z.add 0 xs.
Proof. induction 1; cbn; lia. Qed.

Lemma nonnegative_product xs :
  Forall (fun x => 0 <= x) xs -> 0 <= fold_right Z.mul 1 xs.
Proof. induction 1; cbn; nia. Qed.

Lemma residue_interval a p : p <= 0 \/ 0 <= a mod p < p.
Proof. destruct (Z_le_gt_dec p 0); auto. right; apply Z.mod_pos_bound; lia. Qed.

Lemma range_or_default (P : Prop) (lo hi r missing : Z) :
  (P -> lo <= r <= hi) -> (~P -> r = missing) ->
  r = missing \/ lo <= r <= hi.
Proof.
  intros Y N. destruct (Z.eq_dec r missing); [now left|right].
  destruct (Z_le_dec lo r), (Z_le_dec r hi); try lia;
  exfalso; apply n; apply N; intro H; specialize (Y H); lia.
Qed.

(* A separator outside an alphabet determines the consumed prefix.
   The two derivations may use unrelated existential witnesses. *)
Lemma prefix_determined {A} (P : A -> Prop) (d : A) (xs ys l r : list A) :
  ~P d ->
  (forall x, In x xs -> P x) ->
  (forall y, In y ys -> P y) ->
  xs ++ d :: l = ys ++ d :: r -> xs = ys /\ l = r.
Proof.
  intro sep. revert ys. induction xs as [|a xs IH]; intros [|b ys] L R E;
    simpl in E; inversion E; subst; auto.
  - exfalso; apply sep; apply R; now left.
  - exfalso; apply sep; apply L; now left.
  - destruct (IH ys) as [-> ->]; auto.
    + intros; apply L; now right.
    + intros; apply R; now right.
Qed.

Ltac align_fields :=
  repeat match goal with
  | L : ?xs ++ (?sep ++ ?l) = ?ys ++ (?sep ++ ?r),
    X : ?valid ?xs, Y : ?valid ?ys |- _ =>
      is_var xs; is_var ys;
      let s := eval hnf in sep in
      lazymatch s with
      | ?d :: ?tail =>
          let T := type of X in let F := eval hnf in T in
          lazymatch F with
          | forall x, In x _ -> ?P x =>
            let Q := fresh in
            pose proof (prefix_determined P d xs ys (tail ++ l) (tail ++ r)
                         ltac:(unfold P; lia) X Y L) as Q;
            clear L; destruct Q as [Q L]; subst ys;
            apply app_inv_head in L
          end
      end
  | L : ?xs ++ ?sep = ?ys ++ ?sep |- _ =>
      is_var xs; is_var ys; apply app_inv_tail in L; subst ys
  end.

Ltac align_derivations :=
  match goal with
  | L : ?s = ?x ++ _, R : ?s = ?y ++ _ |- _ =>
      is_var x; is_var y; rewrite L in R; align_fields; lia
  end.

(* A product state may have arbitrarily nested integer components. *)
Class Cone (A : Type) := { inside : A -> Prop }.
Global Instance cone_integer : Cone Z := {| inside x := 0 <= x |}.
Global Instance cone_pair A B {a : Cone A} {b : Cone B} : Cone (A*B) :=
  {| inside p := inside (fst p) /\ inside (snd p) |}.

Ltac reflect_guard H :=
  first [apply Z.leb_le in H | apply Z.leb_gt in H |
         apply Z.ltb_lt in H | apply Z.ltb_ge in H |
         apply Z.eqb_eq in H | apply Z.eqb_neq in H |
         apply Bool.andb_true_iff in H;
           let L := fresh in let R := fresh in destruct H as [L R];
           try reflect_guard L; try reflect_guard R].

Ltac split_condition b :=
  let E := fresh "guard" in destruct b eqn:E;
  try reflect_guard E.

(* Build a bound for a curried function. All arguments are universally
   quantified. Try the unrestricted domain first, then the positive cone.
   The structural argument can occur at any position. *)
Ltac output_bound f restrict floor :=
  let ty := type of f in
  lazymatch ty with
  | Z => constr:(floor <= f)
  | ?a -> _ =>
    let x := fresh "coord" in
    let P := constr:(forall x : a, ltac:(
      let t := constr:(f x) in let rest := output_bound t restrict floor in
      lazymatch restrict with
      | true => lazymatch a with
        | Z => exact (floor <= x -> rest)
        | _ => exact rest
        end
      | _ => exact rest
      end)) in P
  end.

Ltac root_of term :=
  lazymatch term with
  | ?f _ => root_of f
  | _ => term
  end.

Ltac generalize_except index :=
  repeat match goal with
  | x : _ |- _ => tryif constr_eq x index then fail else revert x
  end.

Ltac induct_bound f restrict floor step :=
  let goal := output_bound f restrict floor in
  let H := fresh "bounded" in
  assert (H : goal) by
    (clear; intros;
     match goal with
     | index : nat |- _ => generalize_except index; induction index; intros; cbn [f]; step ()
     | xs : list _ |- _ => generalize_except xs; induction xs; intros; cbn [f]; step ()
     end);
  apply H; try lia.

Ltac bound_step :=
  first [solve [lia] | solve [nia] |
    match goal with
    | |- 0 <= ?a + ?b => apply Z.add_nonneg_nonneg; bound_step
    | |- 0 <= ?a * ?b => apply Z.mul_nonneg_nonneg; bound_step
    | |- 0 <= Z.rem _ _ => apply Z.rem_nonneg; lia
    | |- 0 <= Z.quot _ _ => apply Z.quot_pos; lia
    | |- context [if ?b then _ else _] =>
       split_condition b; bound_step
    | IH : forall _, _ |- _ => apply IH; bound_step
    | |- 0 <= ?e =>
      let f := root_of e in is_const f;
      match e with
      | context [Z.to_nat _] =>
         induct_bound f false 0%Z ltac:(fun _ => bound_step)
      end
    | |- 0 <= ?f _ _ => is_const f; progress unfold f at 1; bound_step
    | |- 0 <= ?f _ => is_const f; progress unfold f at 1; bound_step
    end].

Ltac reduce_cone :=
  cbn beta iota zeta delta [inside cone_integer cone_pair fst snd] in *.

Ltac tuple_cases :=
  repeat match goal with
  | x : (_ * _)%type |- _ => destruct x
  | H : _ /\ _ |- _ => destruct H
  end.

Ltac fold_state B :=
  match type of B with
  | context [match ?f ?l ?s with _ => _ end] =>
    let S := type of s in
    let stable := fresh "stable" in
    assert (stable : forall xs st, @inside S _ st -> inside (f xs st)) by
      (clear; let IH := fresh in intro; match goal with q:list _ |- _ => induction q as [|x xs IH] end; intros st V;
       [exact V|cbn [f]; apply IH; tuple_cases; match goal with |- inside (?step _ _) => unfold step end; reduce_cone; tuple_cases;
        repeat split; bound_step]);
    specialize (stable l s ltac:(reduce_cone; repeat split; lia));
    destruct (f l s); tuple_cases; reduce_cone; tuple_cases; lia
  end.

Ltac induct_measure :=
  match goal with |- 0 <= ?e =>
    let f := root_of e in is_const f;
    first [induct_bound f false 0%Z ltac:(fun _ => bound_step)
          |induct_bound f true 0%Z ltac:(fun _ => bound_step)]
  end.

Ltac selection_bound z B :=
  match goal with
  | |- z = ?d \/ _ =>
    first [
      solve [destruct B; normalize_outputs; first [lia |
        match goal with H : ?p _ _ |- _ =>
          is_const p; hnf in H; intuition lia end]] |
      solve [subst z;
        match goal with |- ?f ?l = _ \/ _ =>
          is_const f; unfold f; destruct l; cbn beta iota zeta;
          first [lia |
          match goal with |- context [if ?b then _ else ?e] =>
            destruct b; [lia|];
            let H := fresh in let g := root_of e in
            assert (H : d <= e) by
              (induct_bound g true d ltac:(fun _ => bound_step));
            lia end]
        end]]
  end.

Ltac prove_bound z B :=
  first [
    solve [fold_state B] | solve [selection_bound z B] |
    solve [match goal with E : ?pred _ _ |- _ =>
      is_const pred; progress hnf in E; normalize_outputs; align_derivations end] |
    solve [match goal with
      | H : context [Zlength ?xs] |- ?n <> 0 \/ _ =>
        rewrite Zlength_correct in H; destruct xs; cbn in *; lia end] |
    solve [match goal with H : nth_error ?xs _ = Some z |- _ =>
      apply nth_error_In in H; let V := fresh in
      assert (V : Forall (fun v => 0 <= v) xs) by (repeat constructor; lia);
      rewrite Forall_forall in V; specialize (V _ H); lia end] |
    solve [match goal with H : Znumtheory.prime z |- _ => inversion H; lia end] |
    solve [match goal with H : ?P -> _, K : (~ ?P) -> _ |- _ =>
      eapply range_or_default; [|exact K]; [intro; specialize (H ltac:(assumption)); intuition lia] end] |
    solve [match type of B with ?P -> _ =>
      let H := fresh in assert (H : P) by (intuition lia); specialize (B H); subst z;
      apply residue_interval end] |
    solve [subst z; try apply Z.le_ge;
      let rec infer fuel :=
        first [solve [lia] | solve [rewrite Zlength_correct; lia] |
          solve [induct_measure] |
          solve [apply Z.add_nonneg_nonneg; infer fuel] |
          lazymatch fuel with
          | S ?k => match goal with |- 0 <= ?e =>
            let f := root_of e in is_const f; progress unfold f at 1; infer k
            end
          end] in infer 2%nat]].

Ltac model_proof :=
  unfold models; let G := fresh in let z := fresh in let B := fresh in
  intros G z B; cbn beta in B |- *;
  first [domain_arith |
    hnf in B; normalize_outputs;
    first [domain_arith | solve [prove_bound z B] |
      solve [lift_nat; nia] |
      solve [match goal with H : forall x:Z, _ |- _ =>
        specialize (H 1); repeat rewrite Z.mod_1_r in H; intuition lia end] |
      solve [subst z; repeat match goal with |- context [?x mod ?y] =>
        let D := fresh in pose proof (Z.mod_pos_bound x y ltac:(lia)) as D;
        generalize dependent (x mod y); intros end; nia] |
      solve [match goal with |- ?x = ?y \/ _ =>
        destruct (Z.eq_dec x y); [left; auto | right; refute_cases] end] |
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
    solve [unfold identity_at, stable; intros; cbn beta in *;
       match goal with L : ?p _ _ _, R : ?p _ _ _ |- _ =>
         hnf in L, R; normalize_outputs; align_derivations end] |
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

(* The right hand side of a series is a structurally recursive function
   generated from a complete initial segment and strictly positive lags. *)
Fixpoint prefix_product (f : nat -> Z) (n : nat) : Z :=
  match n with O => 1 | S m => prefix_product f m * f n end.

Ltac split_depth n k :=
  lazymatch k with
  | O => idtac
  | S ?j => let m := fresh in destruct n as [|m]; [idtac|split_depth m j]
  end.

Ltac reduce_tests :=
  repeat match goal with
    | |- context [if ?b then _ else _] =>
      let E := fresh in destruct b eqn:E; reflect_guard E; try lia
    end.

(* The specification may unfold on an extra fuel argument. Keep the
   mathematical index independent of that fuel in the induction hypothesis. *)
Ltac relate_fuel f g k x :=
  let H := fresh "series" in
  assert (H : forall (fuel n : nat), (n <= fuel)%nat ->
    f fuel (Z.of_nat n) = g n) by
   (let t := fresh in let ih := fresh in let n := fresh in
    let b := fresh in let bound := fresh "smaller" in
    intro b; induction b as [|t ih]; intros n bound;
    [assert (n = O) by lia; subst n; reflexivity|
     split_depth n k; try reflexivity;
     cbn [f]; reduce_tests;
     repeat match goal with
       | |- context [f t (Z.of_nat ?index - ?delta)] =>
         let d := eval vm_compute in (Z.to_nat delta) in
         let j := constr:((index - d)%nat) in
         replace (Z.of_nat index - delta) with (Z.of_nat j) by lia;
         rewrite (ih j ltac:(lia)); cbn [Nat.sub]; try rewrite Nat.sub_0_r
       end;
     first [reflexivity|lia|rewrite Z.mul_comm; reflexivity |
       match goal with |- _ * (?h (Z.to_nat ?y) ?y) = prefix_product ?op (S ?m) =>
         replace (h (Z.to_nat y) y) with (op (S m));
           [reflexivity|symmetry; rewrite <- (Nat2Z.id (S m)) at 2;
             relate_fuel h op 2%nat y]
       end]]);
  rewrite <- (H (Z.to_nat x)) by lia; now rewrite Z2Nat.id by lia.

Ltac compare_nat ih index :=
  let rec use_previous j :=
    lazymatch j with
    | S ?m => first [exact (ih m ltac:(lia)) | use_previous m]
    end in
  first [reflexivity | use_previous index |
    lazymatch goal with |- _ + _ = _ + _ => f_equal; compare_nat ih index end].

Ltac compare_series k :=
  match goal with
  | |- ?lhs = ?g (Z.to_nat ?x) =>
    let f := root_of lhs in unfold f;
    lazymatch goal with
    | |- Z.of_nat (?body (Z.to_nat x)) = _ =>
      generalize (Z.to_nat x); let n := fresh in intro n;
      induction n as [n ih] using lt_wf_ind;
      split_depth n k; try reflexivity;
      match goal with |- Z.of_nat (body ?index) = _ => cbn [body];
      repeat rewrite Nat2Z.inj_add;
      compare_nat ih index end
    | |- ?body (Z.to_nat x) x = _ => relate_fuel body g k x
    end
  end.

Ltac graph_proof depth :=
  repeat match goal with |- forall _, _ => intro end;
  unfold models; let G := fresh in let z := fresh in let B := fresh in
  intros G z B; cbn beta in B |- *; hnf in B; normalize_outputs;
  first [solve [intro; match type of B with ?P -> _ =>
                      specialize (B ltac:(intuition lia)) end; exact B] |
    solve [intro; subst z; compare_series depth] |
    solve [match goal with
    | Y : ?P -> _, N : (~ ?P) -> _ |-
        ((?lo <= _ /\ _ <= ?hi /\ ?test _ = true) /\ _) \/ _ =>
      destruct (Z_le_dec lo z), (Z_le_dec z hi), (test z) eqn:?;
      try solve [right; split; [apply N|]; let X := fresh in intro X; specialize (Y X);
                 intuition (first [congruence|lia])];
      left; split; [repeat split; auto|]; let a := fresh in let K := fresh in intros a [L [R V]];
      assert (K:P) by (exists a; repeat split; auto);
      specialize (Y K); decompose [and] Y;
      match goal with H : forall _ : Z, _ |- _ =>
        specialize (H a);
        first [destruct (Z_le_dec a z); [lia|specialize (H ltac:(lia)); congruence]
              |destruct (Z_le_dec z a); [lia|specialize (H ltac:(lia)); congruence]] end
    end]].
