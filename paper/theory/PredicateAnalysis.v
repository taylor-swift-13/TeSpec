From Coq Require Import List PeanoNat Lia Permutation Sorted ZArith.
Require Import ContractBounds.
Import ListNotations.
Set Implicit Arguments.

(* A ground fact contains the predicate tag, its arguments and the resource
   being described. A ground clause records one constructor choice and all
   side conditions, including existential choices and separating splits.
   Recursive occurrences are positive and each clause has finitely many.
   All results below are conditional on the stated clause interpretation. *)
Section Derivations.
  Context {Fact : Type}.
  Variable clause : Fact -> list Fact -> Prop.

  Definition step (P : Fact -> Prop) x :=
    exists cs, clause x cs /\ forall y, In y cs -> P y.

  Inductive derives : Fact -> Prop :=
    | introduce : forall x cs, clause x cs ->
                  (forall y, In y cs -> derives y) -> derives x.

  Lemma step_monotone (P Q : Fact -> Prop) :
    (forall x, P x -> Q x) -> forall x, step P x -> step Q x.
  Proof.
    intros H x [cs [Hr Hcs]]. exists cs. split; auto.
  Qed.

  Lemma unfolding x : derives x <-> step derives x.
  Proof.
    split.
    - intros [root cs Hr Hcs]. now exists cs.
    - intros [cs [Hr Hcs]]. now apply (introduce Hr).
  Qed.

  Definition closed (P : Fact -> Prop) := forall x, step P x -> P x.

  Theorem least_fixed_point (P : Fact -> Prop) :
    closed P -> forall x, derives x -> P x.
  Proof.
    intros H x Hx. induction Hx as [x cs Hr _ IH]. apply H. now exists cs.
  Qed.

  (* Any descending or widening strategy may propose the final summary.
     Its closure, including all base clauses, justifies the result. *)
  Lemma product_closed (P Q : Fact -> Prop) :
    closed P -> closed Q -> closed (fun x => P x /\ Q x).
  Proof.
    intros HP HQ x H. split.
    - apply HP. eapply step_monotone; [|exact H]. firstorder.
    - apply HQ. eapply step_monotone; [|exact H]. firstorder.
  Qed.

  Fixpoint within (n : nat) : Fact -> Prop :=
    match n with 0 => fun _ => False | S m => step (within m) end.

  Lemma within_increases n m :
    n <= m -> forall x, within n x -> within m x.
  Proof.
    revert m. induction n as [|n IH]; intros [|m] H x Hx;
      try solve [inversion Hx | inversion H].
    simpl. eapply step_monotone; [apply IH; lia|exact Hx].
  Qed.

  Lemma finite_complete x : derives x <-> exists n, within n x.
  Proof.
    split.
    - induction 1 as [x cs Hr _ IH].
      assert (H : exists n, forall y, In y cs -> within n y).
      { clear Hr. induction cs as [|c cs I].
        - exists 0. contradiction.
        - destruct (IH c (or_introl eq_refl)) as [a Ha].
          destruct (I (fun y Hy => IH y (or_intror Hy))) as [b Hb].
          exists (Nat.max a b). intros y [Hy|Hy].
          + subst y. exact (within_increases (Nat.le_max_l a b) c Ha).
          + exact (within_increases (Nat.le_max_r a b) y (Hb y Hy)). }
      destruct H as [n Hn]. exists (S n). now exists cs.
    - intros [n H]. revert x H. induction n as [|n IH].
      + contradiction.
      + intros x H. apply unfolding. eapply step_monotone; eauto.
  Qed.

  (* An empty/positive shape split need only check the two local transfer
     conditions. The rank need not be the recursion depth. *)
  Variable rank : Fact -> nat.

  Theorem shape_split (empty positive : Fact -> Prop) :
    (forall x cs, clause x cs -> rank x = 0 -> empty x) ->
    (forall x cs, clause x cs -> 0 < rank x ->
       (forall y, In y cs -> if Nat.eqb (rank y) 0 then empty y else positive y) ->
       positive x) ->
    forall x, derives x -> if Nat.eqb (rank x) 0 then empty x else positive x.
  Proof.
    intros Hz Hs. apply least_fixed_point. intros x [cs [Hr IH]].
    destruct (rank x) eqn:Ex; simpl.
    - exact (Hz _ _ Hr Ex).
    - apply (Hs _ _ Hr); [lia|assumption].
  Qed.

  Definition decreases :=
    forall x cs, clause x cs -> forall y, In y cs -> rank y < rank x.

  Theorem complete_depth :
    decreases -> forall x, derives x -> forall n, rank x < n -> within n x.
  Proof.
    intros H x Hx. induction Hx as [x cs Hr _ IH]. intros [|n] Hn; [lia|].
    exists cs. split; [exact Hr|]. intros y Hy. apply (IH y Hy).
    pose proof (H x cs Hr y Hy). lia.
  Qed.
End Derivations.

(* A finite byte graph counts each owned address once. Its initialization
   count ignores uninitialized permissions. The permutation premise lets a
   separating split interleave bytes and choose any enumeration order. *)
Fixpoint total {A : Type} (f : A -> nat) (xs : list A) :=
  match xs with [] => 0 | x :: tail => f x + total f tail end.

Lemma total_permutation {A} (f : A -> nat) xs ys :
  Permutation xs ys -> total f xs = total f ys.
Proof. induction 1; simpl; lia. Qed.

Lemma total_append {A} (f : A -> nat) xs ys :
  total f (xs ++ ys) = total f xs + total f ys.
Proof. induction xs; simpl; lia. Qed.

Lemma total_parts {A B} (f : A -> nat) (g : B -> list A) cs :
  total f (flat_map g cs) = total (fun y => total f (g y)) cs.
Proof. induction cs; simpl; [reflexivity|now rewrite total_append, IHcs]. Qed.

Definition additive {Fact} (clause : Fact -> list Fact -> Prop)
    (measure : Fact -> nat) (local : Fact -> list Fact -> nat) :=
  forall x cs, clause x cs -> measure x = local x cs + total measure cs.

Section ByteGraphs.
  Context {Fact Addr Value : Type}.
  Variable clause : Fact -> list Fact -> Prop.
  Local Notation Cell := (Addr * option Value)%type.
  Variable cells : Fact -> list Cell.
  Variable own : Fact -> list Fact -> list Cell.

  Definition separated :=
    forall x cs, clause x cs ->
      NoDup (map fst (cells x)) /\
      Permutation (cells x) (own x cs ++ flat_map cells cs).

  Lemma byte_sum (weight : Cell -> nat) :
    separated ->
    additive clause (fun x => total weight (cells x))
                    (fun x cs => total weight (own x cs)).
  Proof.
    intros H x cs Hr. destruct (H x cs Hr) as [_ Hp].
    now rewrite (total_permutation weight Hp), total_append, total_parts.
  Qed.

  Definition owned (_ : Cell) := 1.
  Definition initialized (c : Cell) :=
    match snd c with Some _ => 1 | None => 0 end.

  Lemma valid_byte_counts (xs : list Cell) :
    total initialized xs <= total owned xs /\ total owned xs = length xs.
  Proof.
    induction xs as [|[p [v|]] xs IH]; simpl; lia.
  Qed.

  Theorem resource_transfer :
    separated ->
    additive clause (fun x => total owned (cells x))
                    (fun x cs => total owned (own x cs)) /\
    additive clause (fun x => total initialized (cells x))
                    (fun x cs => total initialized (own x cs)).
  Proof. intro H. split; now apply byte_sum. Qed.
End ByteGraphs.

(* The same transfer works for lower bounds, exact quantities and upper
   bounds by choosing le, eq or ge. No search procedure is assumed. *)
Section Transfer.
  Context {Fact : Type}.
  Variable clause : Fact -> list Fact -> Prop.
  Variables measure rank : Fact -> nat.
  Variables local cost : Fact -> list Fact -> nat.
  Hypothesis measure_step : additive clause measure local.
  Hypothesis rank_step : additive clause rank cost.

  Variable R : nat -> nat -> Prop.
  Hypothesis refl : forall n, R n n.
  Hypothesis trans : forall a b c, R a b -> R b c -> R a c.
  Hypothesis plus_compatible : forall a b c d, R a b -> R c d -> R (a+c) (b+d).

  Lemma combine_children f cs :
    (forall y, In y cs -> R (f y) (measure y)) ->
    R (total f cs) (total measure cs).
  Proof.
    induction cs as [|y cs IH]; intro H; simpl.
    - apply refl.
    - apply plus_compatible; [apply H; simpl; auto|].
      apply IH. intros z Hz. apply H. simpl. auto.
  Qed.

  Theorem transfer (bound : Fact -> nat) :
    (forall x cs, clause x cs ->
          R (bound x) (local x cs + total bound cs)) ->
    forall x, derives clause x -> R (bound x) (measure x).
  Proof.
    intro H. apply least_fixed_point. intros x [cs [Hr IH]].
    rewrite (measure_step Hr). eapply trans; [exact (H _ _ Hr)|].
    apply plus_compatible; [apply refl|now apply combine_children].
  Qed.

  Definition affine (base rate : nat) x := base + rate * rank x.

  Lemma total_affine base rate cs :
    total (affine base rate) cs = length cs * base + rate * total rank cs.
  Proof. induction cs; simpl; unfold affine in *; nia. Qed.

  (* Constants are counted once per child. A leaf has no recursive costs. *)
  Theorem affine_summary base rate :
    (forall x cs, clause x cs ->
      R (base + rate * cost x cs) (local x cs + length cs * base)) ->
    forall x, derives clause x -> R (affine base rate x) (measure x).
  Proof.
    intro H. apply transfer. intros x cs Hr. rewrite total_affine.
    unfold affine. rewrite (rank_step Hr), Nat.mul_add_distr_l.
    rewrite Nat.add_assoc, (Nat.add_assoc (local x cs)).
    apply plus_compatible; [now apply H|apply refl].
  Qed.
End Transfer.

(* With strictly decreasing shape and a positive byte cost per unit of
   shape, observing a bounded footprint gives an exact finite search. *)
Theorem footprint_cutoff {Fact} (clause : Fact -> list Fact -> Prop)
    (rank measure : Fact -> nat) base rate limit :
  decreases clause rank -> 0 < rate ->
  (forall x, derives clause x -> affine rank base rate x <= measure x) ->
  forall x, measure x <= limit ->
  (derives clause x <-> within clause (S ((limit - base) / rate)) x).
Proof.
  intros Hdec Hpos Hbound x Hlim. split.
  - intro Hx. apply (complete_depth Hdec Hx). apply le_n_S.
    apply Nat.div_le_lower_bound; [lia|].
    specialize (Hbound x Hx). unfold affine in Hbound. lia.
  - intro H. apply finite_complete. eauto.
Qed.

(* Functional dependencies are relational invariants. Compare all pairs
   of branches, including different constructors and overlapping guards.
   Unary summaries may be used to exclude infeasible combinations. *)
Section Dependencies.
  Context {Fact Key Value : Type}.
  Variable clause : Fact -> list Fact -> Prop.
  Variable key : Fact -> Key.
  Variable value : Fact -> Value.
  Variable invariant : Fact -> Prop.

  Definition agree x y := key x = key y -> value x = value y.

  Definition pair_closed :=
    forall x cs y ds, clause x cs -> clause y ds ->
      invariant x -> invariant y ->
      (forall a b, In a cs -> In b ds -> agree a b) ->
      agree x y.

  Theorem functional :
    closed clause invariant -> pair_closed ->
    forall x, derives clause x -> forall y, derives clause y -> agree x y.
  Proof.
    intros Hinv Hpair x Hx.
    induction Hx as [x cs Hc Hcs IH]. intros y Hy.
    pose proof (least_fixed_point Hinv Hy) as Iy.
    destruct (proj1 (unfolding _ _) Hy) as [ds [Hd Hds]].
    eapply Hpair; [exact Hc|exact Hd| |exact Iy|].
    - apply (least_fixed_point Hinv). eapply introduce; eassumption.
    - intros a b Ha Hb. exact (IH a Ha b (Hds b Hb)).
  Qed.

  (* When the key fixes the constructor and child keys, congruence of
     that constructor suffices. The output constructor need not be injective. *)
  Definition same (A : Type) (f : Fact -> A) := fun x y => f x = f y.

  Lemma aligned_children cs ds :
    (forall a b, In a cs -> In b ds -> agree a b) ->
    Forall2 (same key) cs ds -> Forall2 (same value) cs ds.
  Proof.
    intros H Hcs. induction Hcs as [|a b cs ds Hab Hal IH].
    - constructor.
    - constructor.
      + exact (H a b (or_introl eq_refl) (or_introl eq_refl) Hab).
      + apply IH. intros x y Hx Hy. apply H; simpl; auto.
  Qed.

  Theorem constructor_certificate :
    (forall x cs y ds, clause x cs -> clause y ds ->
       invariant x -> invariant y -> key x = key y ->
       Forall2 (same key) cs ds /\
       (Forall2 (same value) cs ds -> value x = value y)) ->
    pair_closed.
  Proof.
    intros H x cs y ds Hc Hd Ix Iy IH Heq.
    destruct (H x cs y ds Hc Hd Ix Iy Heq) as [Hkeys Hcombine].
    apply Hcombine. now apply aligned_children.
  Qed.

  (* Only the selected observation must be determined. The logical
     witnesses supplied by the two exits are existential and independent. *)
  Section ExitObservation.
    Context {Args WithValues Before Out : Type}.
    Local Notation Input := (entry Args WithValues Before).
    Variable C : @contract Args WithValues Before Out.
    Variable B : Input -> Prop.
    Variable determinant : Input -> Out -> Key.
    Variable fixed : Input -> Key.
    Variable observe : Input -> Out -> Value.
    Variable apart : Input -> Out -> Out -> Prop.

    Theorem no_second_observation :
      closed clause invariant -> pair_closed ->
      (forall i o, B i -> requires C i -> ensures C i o ->
                   determinant i o = fixed i) ->
      (forall i o, requires C i -> ensures C i o ->
                   exists x, derives clause x /\ key x = determinant i o /\
                             value x = observe i o) ->
      (forall i o p, observe i o = observe i p -> ~ apart i o p) ->
      ~ holds B (Two apart) C.
    Proof.
      intros Hinv Hpair Hfixed Hfact Hobs. eapply fixed_key; [exact Hfixed|].
      intros i o p HR Ho Hp Heq. apply Hobs.
      destruct (Hfact i o HR Ho) as [x [Hx [Kx Vx]]].
      destruct (Hfact i p HR Hp) as [y [Hy [Ky Vy]]].
      rewrite <- Vx, <- Vy. apply (functional Hinv Hpair Hx Hy).
      now rewrite Kx, Ky.
    Qed.
  End ExitObservation.
End Dependencies.

(* A pure relation can supply a dependency even when the exit is not
   given by an expression. Antisymmetry suffices on the compared values. *)
Section OrderKeys.
  Context {A : Type}.
  Variable order : A -> A -> Prop.
  Hypothesis antisymmetric : forall x y, order x y -> order y x -> x = y.

  Lemma first_is_least a xs :
    StronglySorted order (a :: xs) ->
    forall b, In b (a :: xs) -> a = b \/ order a b.
  Proof.
    intros H b [He|Hin]; [now left|right].
    destruct (StronglySorted_inv H) as [_ Hall].
    now apply (proj1 (Forall_forall _ _) Hall).
  Qed.

  Theorem ordered_permutation xs ys :
    StronglySorted order xs -> StronglySorted order ys ->
    Permutation xs ys -> xs = ys.
  Proof.
    revert ys. induction xs as [|a xs IH]; intros ys Hx Hy Hp.
    - symmetry. now apply Permutation_nil.
    - destruct ys as [|b ys].
      + apply Permutation_sym, Permutation_nil in Hp. discriminate.
      + assert (He : a = b).
        { destruct (first_is_least Hx
              (Permutation_in b (Permutation_sym Hp) (or_introl eq_refl))) as [He|Hab].
          - exact He.
          - destruct (first_is_least Hy
              (Permutation_in a Hp (or_introl eq_refl))) as [He|Hba].
            + now symmetry.
            + now apply antisymmetric. }
        subst b. f_equal. apply IH.
        * now apply StronglySorted_inv in Hx as [Hx _].
        * now apply StronglySorted_inv in Hy as [Hy _].
        * now apply Permutation_cons_inv in Hp.
  Qed.

  Fixpoint adjacent_from (a : A) (ys : list A) :=
    match ys with
    | [] => True
    | b :: tail => order a b /\ adjacent_from b tail
    end.

  Definition adjacent (xs : list A) :=
    match xs with [] => True | a :: ys => adjacent_from a ys end.

  Lemma adjacent_sorted xs : adjacent xs <-> Sorted order xs.
  Proof.
    rewrite Sorted_LocallySorted_iff. split.
    - destruct xs as [|a ys]; [constructor|]. revert a.
      induction ys as [|b ys IH]; intro a.
      + constructor.
      + intros [Hord Hrest]. constructor; [now apply IH|exact Hord].
    - induction 1; simpl in *; auto.
  Qed.

  Theorem ordered_fold_dependency xs ys :
    Relations_1.Transitive order ->
    adjacent xs -> adjacent ys -> Permutation xs ys -> xs = ys.
  Proof.
    intros Htrans Hx Hy Hp. apply ordered_permutation; [| |exact Hp].
    - apply Sorted_StronglySorted; [exact Htrans|now apply adjacent_sorted].
    - apply Sorted_StronglySorted; [exact Htrans|now apply adjacent_sorted].
  Qed.

  (* Extremal answers are unique if each is admissible and bounded by
     every other admissible answer under the same relation. *)
  Lemma extremum_unique (feasible : A -> Prop) x y :
    feasible x -> feasible y ->
    (forall z, feasible z -> order x z) ->
    (forall z, feasible z -> order y z) -> x = y.
  Proof. intros Hx Hy Fx Fy. apply antisymmetric; auto. Qed.
End OrderKeys.

Corollary integer_ordered_counts xs ys :
  Sorted Z.le xs -> Sorted Z.le ys ->
  (forall z, count_occ Z.eq_dec xs z = count_occ Z.eq_dec ys z) ->
  xs = ys.
Proof.
  intros Hx Hy Hcount. eapply (ordered_permutation Z.le_antisymm).
  - apply Sorted_StronglySorted; [exact Z.le_trans|exact Hx].
  - apply Sorted_StronglySorted; [exact Z.le_trans|exact Hy].
  - apply (proj2 (Permutation_count_occ Z.eq_dec _ _)). exact Hcount.
Qed.

(* An exact domain matters: a pointwise relation on a strict prefix
   imposes no constraint on the remainder of the output. *)
Theorem pointwise_dependency {A} (d : A) (P : nat -> A -> Prop) n :
  (forall i x y, i < n -> P i x -> P i y -> x = y) ->
  forall xs ys, length xs = n -> length ys = n ->
    (forall i, i < n -> P i (nth i xs d)) ->
    (forall i, i < n -> P i (nth i ys d)) -> xs = ys.
Proof.
  intros H xs ys Hx Hy Sx Sy. apply (nth_ext xs ys d d); [lia|].
  intros i Hi. apply (H i); [lia|apply Sx|apply Sy]; lia.
Qed.

(* Structural folds often pass the same strict suffix to several calls.
   Its length must be counted only once. The affine lower certificate may
   follow any one child and forget all other nonnegative contributions. *)
Section SuffixFolds.
  Context {Fact : Type}.
  Variable clause : Fact -> list Fact -> Prop.
  Variables measure rank : Fact -> nat.
  Variable local : Fact -> list Fact -> nat.
  Hypothesis additive_measure : additive clause measure local.

  Lemma child_contributes cs y :
    In y cs -> measure y <= total measure cs.
  Proof.
    induction cs as [|z cs IH]; [contradiction|].
    intros [He|Hin]; simpl; [subst; lia|specialize (IH Hin); lia].
  Qed.

  Theorem suffix_lower base rate :
    (forall x cs, clause x cs ->
      (base <= local x cs /\ (rank x = 0 \/ rate = 0)) \/
      (rate <= local x cs /\ exists y, In y cs /\ rank x = S (rank y))) ->
    forall x, derives clause x -> affine rank base rate x <= measure x.
  Proof.
    intros H x Hx. induction Hx as [x cs Hr _ IH].
    rewrite (additive_measure Hr). unfold affine in *.
    destruct (H _ _ Hr) as [[Hc [Hz|Hz]]|[Hc [y [Hin Heq]]]].
    - rewrite Hz. lia.
    - rewrite Hz. lia.
    - specialize (IH y Hin). pose proof (child_contributes cs y Hin).
      rewrite Heq, Nat.mul_succ_r. lia.
  Qed.

  Theorem suffix_exact base rate :
    (forall x cs, clause x cs ->
       (rank x = 0 /\ cs = [] /\ local x cs = base) \/
       (exists y, rank x = S (rank y) /\ cs = [y] /\ local x cs = rate)) ->
    forall x, derives clause x -> affine rank base rate x = measure x.
  Proof.
    intros H x Hx. induction Hx as [x cs Hr _ IH].
    rewrite (additive_measure Hr). unfold affine in *.
    destruct (H _ _ Hr) as [[Hz [Hcs Hc]]|[y [Heq [Hcs Hc]]]].
    - rewrite Hz, Hc, Hcs. simpl. lia.
    - subst cs. specialize (IH y (or_introl eq_refl)).
      rewrite Heq, Nat.mul_succ_r. simpl. lia.
  Qed.

  (* Instantiating measure with owned and known with initialized gives
     initialization of the entire footprint when all local atoms are stores. *)
  Theorem all_initialized (known : Fact -> nat) here :
    additive clause known here ->
    (forall x cs, clause x cs -> here x cs = local x cs) ->
    forall x, derives clause x -> known x = measure x.
  Proof.
    intros Hknown Hlocal x Hx. induction Hx as [x cs Hr _ IH].
    rewrite (Hknown x cs Hr), (additive_measure Hr), (Hlocal _ _ Hr).
    f_equal. clear Hr. induction cs as [|y cs I]; simpl; [reflexivity|].
    rewrite (IH y (or_introl eq_refl)). f_equal. apply I.
    intros z Hz. exact (IH z (or_intror Hz)).
  Qed.
End SuffixFolds.

(* The entry may mention the same unknown structural argument several
   times under separation. Sum the affine contributions before inverting. *)
Definition sum_cost (terms : list (nat * nat)) n :=
  total (fun p => fst p + snd p * n) terms.

Lemma shared_rank_sum terms n :
  sum_cost terms n = total fst terms + total snd terms * n.
Proof.
  unfold sum_cost. induction terms as [|[b k] terms IH]; simpl; [reflexivity|].
  rewrite IH, Nat.mul_add_distr_r. lia.
Qed.

Theorem inverse_footprint terms n fixed observed :
  0 < total snd terms ->
  observed = fixed + sum_cost terms n ->
  let base := fixed + total fst terms in
  let rate := total snd terms in
  base <= observed /\ (observed - base) mod rate = 0 /\
  (observed - base) / rate = n.
Proof.
  rewrite shared_rank_sum. intros H E base rate.
  assert (D : observed - base = n * rate) by (unfold base, rate; nia).
  assert (R : rate <> 0) by (unfold rate; lia).
  rewrite D, Nat.Div0.mod_mul, Nat.div_mul by assumption. unfold base. lia.
Qed.

(* A single existential selector chooses the same coordinate on both
   sides. Only equality of scalar observations needs to be decidable. *)
Theorem select_observation {A B : Type}
    (decide : forall a b : A, {a = b} + {a <> b}) (r s : A) (h k : B) :
  (r, h) <> (s, k) <->
    exists scalar : bool, if scalar then r <> s else h <> k.
Proof.
  split.
  - intros H. destruct (decide r s).
    + exists false. simpl. congruence.
    + exists true. assumption.
  - intros [[] H] E; simpl in H; congruence.
Qed.
