From Coq Require Import List Bool PeanoNat Lia.
Require Import ContractBounds PredicateAnalysis.
Import ListNotations.
Set Implicit Arguments.

(* A candidate may be an indexed predicate or a proposed dependency.
   Local checks range over all source constructors, including those
   omitted from witness search. The dependency graph may contain cycles. *)
Section Elimination.
  Context {Id : Type}.
  Variable eq_id : forall x y : Id, {x = y} + {x <> y}.
  Variable local : Id -> bool.
  Variable needs : Id -> list Id.

  Definition member (xs : list Id) (p : Id) :=
    if in_dec eq_id p xs then true else false.

  Definition round (xs : list Id) :=
    filter (fun p => local p && forallb (member xs) (needs p)) xs.

  Fixpoint eliminate (fuel : nat) (xs : list Id) :=
    match fuel with
    | 0 => xs
    | S n => let ys := round xs in
             if length ys =? length xs then ys else eliminate n ys
    end.

  Definition solve xs := eliminate (length xs) xs.

  Definition consistent (live : Id -> Prop) :=
    forall p, live p -> local p = true /\ forall q, In q (needs p) -> live q.

  Lemma round_spec xs p :
    In p (round xs) <->
    In p xs /\ local p = true /\ forall q, In q (needs p) -> In q xs.
  Proof.
    unfold round. rewrite filter_In, andb_true_iff, forallb_forall.
    unfold member. split; intros [Hin [Hl H]]; repeat split; auto.
    - intros q Hq. specialize (H q Hq). destruct (in_dec eq_id q xs); congruence.
    - intros q Hq. specialize (H q Hq). destruct (in_dec eq_id q xs); congruence.
  Qed.

  Lemma filter_equal_length (f : Id -> bool) xs :
    length (filter f xs) = length xs -> filter f xs = xs.
  Proof.
    induction xs as [|p xs IH]; simpl; [auto|].
    destruct (f p); simpl.
    - intro H. f_equal. apply IH. lia.
    - pose proof (filter_length_le f xs). lia.
  Qed.

  Lemma elimination_stable n xs :
    length xs <= n -> round (eliminate n xs) = eliminate n xs.
  Proof.
    revert xs. induction n as [|n IH]; intros xs H.
    - destruct xs; [reflexivity|simpl in H; lia].
    - simpl. destruct (length (round xs) =? length xs) eqn:E.
      + apply Nat.eqb_eq in E.
        assert (Eq : round xs = xs) by (unfold round in *; now apply filter_equal_length).
        now rewrite !Eq.
      + apply Nat.eqb_neq in E. apply IH.
        assert (length (round xs) <= length xs) by apply filter_length_le. lia.
  Qed.

  Lemma elimination_bounds n xs (live : Id -> Prop) :
    consistent live -> (forall p, live p -> In p xs) ->
    incl (eliminate n xs) xs /\ forall p, live p -> In p (eliminate n xs).
  Proof.
    revert xs. induction n as [|n IH]; intros xs Hlive Hin.
    - split; [apply incl_refl|exact Hin].
    - assert (Hsub : incl (round xs) xs).
      { intros p Hp. now apply round_spec in Hp as [Hp _]. }
      assert (Hkeep : forall p, live p -> In p (round xs)).
      { intros p Hp. destruct (Hlive p Hp) as [Hlocal Hneeds].
        apply round_spec. repeat split; auto. }
      simpl. destruct (length (round xs) =? length xs).
      + auto.
      + destruct (IH _ Hlive Hkeep) as [Hsmaller Hlarger].
        split; [eapply incl_tran; eassumption|exact Hlarger].
  Qed.

  (* At most |xs| strict eliminations suffice, even with duplicate IDs.
     Greatest is relative to the selected tests, not semantic completeness. *)
  Theorem greatest_consistent xs :
    incl (solve xs) xs /\
    consistent (fun p => In p (solve xs)) /\
    forall live, consistent live -> (forall p, live p -> In p xs) ->
                 forall p, live p -> In p (solve xs).
  Proof.
    unfold solve. split.
    - apply (proj1 (elimination_bounds (length xs) xs (live:=fun _ => False)
               (fun _ h => False_rect _ h) (fun _ h => False_rect _ h))).
    - split.
      + intros p Hp. rewrite <- (elimination_stable (n:=length xs) xs (le_n _)) in Hp.
        now apply round_spec in Hp as [_ Hp].
      + intros live Hlive Hin. exact (proj2 (elimination_bounds _ _ Hlive Hin)).
  Qed.

  Inductive reachable (p : Id) : Id -> Prop :=
  | start : reachable p p
  | follow : forall q r, reachable p q -> In r (needs q) -> reachable p r.

  Theorem solve_spec xs p :
    In p (solve xs) <->
    forall q, reachable p q -> In q xs /\ local q = true.
  Proof.
    destruct (greatest_consistent xs) as [Hsub [Hclosed Hmax]]. split.
    - intros Hp q Hr. assert (Hq : In q (solve xs)).
      { induction Hr; [assumption|]. now apply (proj2 (Hclosed _ IHHr)). }
      split; [now apply Hsub|exact (proj1 (Hclosed q Hq))].
    - intro H. apply (Hmax (reachable p)).
      + intros q Hq. split; [exact (proj2 (H q Hq))|].
        intros r Hr. eapply follow; eassumption.
      + intros q Hq. exact (proj1 (H q Hq)).
      + constructor.
  Qed.
End Elimination.

(* Structural trees contain only recursive fields. A label records the
   predicate at the call site and the constructor of its structural argument.
   All other fields and witnesses are carried by the ground judgment. *)
Inductive tree (L : Type) : Type :=
  | node : L -> list (tree L) -> tree L.
Arguments node {L} _ _.

Definition label {L} (t : tree L) := match t with node l _ => l end.
Definition children {L} (t : tree L) := match t with node _ cs => cs end.

Definition weight {A} (cs : list A) :=
  match cs with [] => 0 | _ :: _ => 1 end.

Fixpoint rank {L} (t : tree L) : nat :=
  match t with
  | node _ cs => weight cs + total rank cs
  end.

Lemma total_map {A B} (f : B -> nat) (g : A -> B) xs :
  total f (map g xs) = total (fun x => f (g x)) xs.
Proof. induction xs; simpl; congruence. Qed.

Lemma weight_map {A B} (g : A -> B) xs : weight (map g xs) = weight xs.
Proof. destruct xs; reflexivity. Qed.

Lemma rank_descends {L} (t s : tree L) :
  In s (children t) -> rank s < rank t.
Proof.
  destruct t as [c [|u cs]]; simpl; [contradiction|].
  assert (tail : In s cs -> rank s <= total rank cs).
  { induction cs as [|x cs IH]; [contradiction|].
    intros [H|H]; simpl; [subst; lia|specialize (IH H); lia]. }
  intros [H|H]; [subst; lia|specialize (tail H); lia].
Qed.

(* Finite infimum with bottom for an absent summary. An arm whose local
   width is unknown contributes zero and must still occur in the list. *)
Definition minimum {A} (f : A -> nat) (xs : list A) : nat :=
  match xs with
  | [] => 0
  | x :: tail => fold_right Nat.min (f x) (map f tail)
  end.

Lemma minimum_bound {A} (f : A -> nat) xs a :
  In a xs -> minimum f xs <= f a.
Proof.
  destruct xs as [|x xs]; [contradiction|]. unfold minimum.
  induction xs as [|y xs IH].
  - intros [H|H]; [subst; simpl; lia|contradiction].
  - simpl. intros [H|[H|H]].
    + specialize (IH (or_introl H)). lia.
    + subst. lia.
    + specialize (IH (or_intror H)). lia.
Qed.

Lemma minimum_mono {A} (f g : A -> nat) xs :
  (forall x, f x <= g x) -> minimum f xs <= minimum g xs.
Proof.
  intro H. destruct xs as [|x xs]; [reflexivity|]. unfold minimum.
  induction xs; simpl; [apply H|apply Nat.min_le_compat; auto].
Qed.

Section Definitions.
  Context {Sort Pred Ctor : Type}.
  Variable args : Pred -> Type.
  Local Notation Index := (Pred * Ctor)%type.

  Record call := {
    spine : tree Index;
    valuation : args (fst (label spine))
  }.
  Definition symbol (x : call) := fst (label (spine x)).
  Definition tag (x : call) := snd (label (spine x)).
  Definition size (x : call) := rank (spine x).

  Variable domain : Pred -> Sort.
  Variable result_sort : Ctor -> Sort.
  Variable field_sorts : Ctor -> list Sort.
  Variable arms : Pred -> list Ctor.
  Variable targets : Pred -> Ctor -> list Pred.
  Variable guard : call -> list call -> Prop.

  (* arms is the full source signature. targets lists precisely the calls
     on the corresponding direct subterms, in structural field order.
     The guard interprets all nonrecursive constraints of the chosen arm. *)
  Definition rule (x : call) (cs : list call) :=
    In (tag x) (arms (symbol x)) /\
    result_sort (tag x) = domain (symbol x) /\
    field_sorts (tag x) = map domain (map symbol cs) /\
    children (spine x) = map spine cs /\
    map symbol cs = targets (symbol x) (tag x) /\
    guard x cs.

  Definition typed_node (t : tree Index) ts :=
    let '(p,c) := label t in
    result_sort c = domain p /\
    field_sorts c = map (fun s => domain (fst (label s))) ts /\
    children t = ts.

  Theorem all_calls_typed x :
    derives rule x -> derives typed_node (spine x).
  Proof.
    induction 1 as [x cs [_ [Hsort [Hfields [Hcs _]]]] _ IH].
    apply unfolding. exists (map spine cs). split.
    - unfold typed_node, symbol, tag in *. rewrite map_map in *.
      destruct (label (spine x)). simpl in *. auto.
    - intros s Hs. apply in_map_iff in Hs as [y [<- Hy]]. now apply IH.
  Qed.

  Lemma structural_descent : decreases rule size.
  Proof.
    intros x cs [_ [_ [_ [Hcs _]]]] y Hy.
    apply rank_descends. rewrite Hcs. now apply in_map.
  Qed.

  Theorem structural_cutoff x :
    derives rule x <-> within rule (S (size x)) x.
  Proof.
    split.
    - intro H. eapply complete_depth; [exact structural_descent|exact H|lia].
    - intro H. apply finite_complete. eauto.
  Qed.

  Lemma size_sum :
    additive rule size (fun x _ => weight (targets (symbol x) (tag x))).
  Proof.
    intros x cs [_ [_ [_ [Hcs [Hcalls _]]]]].
    rewrite <- Hcalls, weight_map. unfold size in *.
    destruct (spine x) as [c ts]. simpl in Hcs. subst ts.
    simpl. now rewrite total_map, weight_map.
  Qed.

  (* A ground fact need not determine a unique constructor derivation.
     The label can distinguish two source clauses with the same outer
     constructor. Erasing the tree relates this presentation to any
     positive ground relation admitting the following local simulation. *)
  Section GroundRelation.
    Context {Fact : Type}.
    Variable source : Fact -> list Fact -> Prop.
    Variable erase : call -> Fact.
    Hypothesis projects :
      forall x cs, rule x cs -> source (erase x) (map erase cs).
    Hypothesis lifts :
      forall f cs, source f (map erase cs) ->
        exists x, erase x = f /\ rule x cs.

    Lemma erase_derivation x :
      derives rule x -> derives source (erase x).
    Proof.
      induction 1 as [x cs H _ IH].
      apply unfolding. exists (map erase cs). split; [now apply projects|].
      intros y Hy. apply in_map_iff in Hy as [c [<- Hin]]. now apply IH.
    Qed.

    Lemma lift_derivation f :
      derives source f -> exists x, erase x = f /\ derives rule x.
    Proof.
      induction 1 as [f fs H _ IH].
      assert (Hlist : exists cs, map erase cs = fs /\
                       forall y, In y cs -> derives rule y).
      { clear H. induction fs as [|a fs I].
        - exists []. split; [reflexivity|contradiction].
        - destruct (IH a (or_introl eq_refl)) as [x [He Hx]].
          destruct (I (fun y Hy => IH y (or_intror Hy))) as [cs [Hmap Hcs]].
          exists (x :: cs). split.
          + simpl. now rewrite He, Hmap.
          + intros c [E|Hin]; [now subst c|now apply Hcs]. }
      destruct Hlist as [cs [<- Hcs]].
      destruct (lifts cs H) as [x [He Hr]]. exists x.
      split; [exact He|]. apply unfolding. now exists cs.
    Qed.

    Theorem ground_equivalence f :
      derives source f <-> exists x, erase x = f /\ derives rule x.
    Proof.
      split; [apply lift_derivation|]. intros [x [<- H]]. now apply erase_derivation.
    Qed.
  End GroundRelation.

  Variable eq_pred : forall p q : Pred, {p = q} + {p <> q}.
  Variable universe : list Pred.
  Definition dependencies p := flat_map (targets p) (arms p).
  Definition retained (check : Pred -> Ctor -> bool) p :=
    In p (solve eq_pred (fun q => forallb (check q) (arms q)) dependencies universe).

  Lemma retained_arm check x cs :
    rule x cs -> retained check (symbol x) ->
    check (symbol x) (tag x) = true /\
    forall y, In y cs -> retained check (symbol y).
  Proof.
    intros [Hc [_ [_ [_ [Htargets _]]]]] Hlive.
    pose proof (greatest_consistent eq_pred (fun q => forallb (check q) (arms q))
                 dependencies universe) as [_ [Hclosed _]].
    destruct (Hclosed _ Hlive) as [Hlocal Hnext]. split.
    - exact (proj1 (forallb_forall _ _) Hlocal _ Hc).
    - intros y Hy. apply Hnext. unfold dependencies. apply in_flat_map.
      exists (tag x). split; [exact Hc|rewrite <- Htargets; now apply in_map].
  Qed.

  (* One induction handles the entire family. Calls between different
     symbols require exactly the same premise as calls to the same symbol. *)
  Theorem simultaneous check (I : Pred -> call -> Prop) :
    (forall x cs, rule x cs -> check (symbol x) (tag x) = true ->
        (forall y, In y cs -> I (symbol y) y) -> I (symbol x) x) ->
    forall x, derives rule x -> retained check (symbol x) -> I (symbol x) x.
  Proof.
    intros H x Hx. induction Hx as [x cs Hr _ IH]. intro Hlive.
    destruct (retained_arm check Hr Hlive) as [Hlocal Hchildren].
    apply (H x cs Hr Hlocal). intros y Hy. apply (IH y Hy). now apply Hchildren.
  Qed.

  (* Use the same graph propagation for the product of several domains. *)
  Lemma retained_weaken (a b : Pred -> Ctor -> bool) p :
    (forall q c, a q c = true -> b q c = true) ->
    retained a p -> retained b p.
  Proof.
    intros H. unfold retained. rewrite !solve_spec. intros Ha q Hq.
    destruct (Ha q Hq) as [Hin Hall]. split; [exact Hin|].
    rewrite forallb_forall in *. auto.
  Qed.

  Theorem retained_product (a b : Pred -> Ctor -> bool) p :
    retained (fun q c => a q c && b q c) p <-> retained a p /\ retained b p.
  Proof.
    split.
    - intro H. split; eapply retained_weaken; [|exact H| |exact H];
        intros q c; rewrite andb_true_iff; tauto.
    - unfold retained. rewrite !solve_spec. intros [Ha Hb] q Hq.
      destruct (Ha q Hq) as [Hin Hx]. destruct (Hb q Hq) as [_ Hy].
      split; [exact Hin|]. rewrite forallb_forall in *.
      intros c Hc. now rewrite andb_true_iff; auto.
  Qed.

  Section Metrics.
    (* A mode selects an equality or a lower bound. Examples of a metric
       are number of nonleaf constructors, bytes owned, and bytes known
       initialized. Different predicates may have different offsets. *)
    Variable exact : bool.
    Variables contribution : Pred -> Ctor -> nat.
    Variable base : Pred -> nat.
    Variable rate : nat.
    Variable measure : call -> nat.

    Definition fits (a b : nat) := if exact then a = b else a <= b.
    Definition predicted x := base (symbol x) + rate * size x.

    Definition balance p c :=
      let cs := targets p c in
      let lhs := base p + rate * weight cs in
      let rhs := contribution p c + total base cs in
      if exact then lhs =? rhs else lhs <=? rhs.

    Lemma balance_spec p c :
      balance p c = true <->
      fits (base p + rate * weight (targets p c))
           (contribution p c + total base (targets p c)).
    Proof. unfold balance, fits. destruct exact; [apply Nat.eqb_eq|apply Nat.leb_le]. Qed.

    Lemma predictions_sum cs :
      total predicted cs =
        total base (map symbol cs) + rate * total size cs.
    Proof.
      induction cs; simpl; unfold predicted in *; nia.
    Qed.

    Lemma metrics_combine cs :
      (forall y, In y cs -> fits (predicted y) (measure y)) ->
      fits (total predicted cs) (total measure cs).
    Proof.
      apply combine_children; unfold fits; destruct exact; intros; lia.
    Qed.

    (* For an exact metric every local contribution is accounted for.
       In lower mode an opaque residual is allowed to contribute more. *)
    Hypothesis local_sound :
      forall x cs, rule x cs ->
        fits (contribution (symbol x) (tag x) + total measure cs) (measure x).

    Theorem checked_affine x :
      derives rule x -> retained balance (symbol x) -> fits (predicted x) (measure x).
    Proof.
      apply (simultaneous balance
        (fun _ t => fits (predicted t) (measure t))).
      intros y cs Hr Hcheck IH.
      apply balance_spec in Hcheck.
      pose proof (local_sound Hr) as Hvalue.
      pose proof (metrics_combine cs IH) as Hchildren.
      pose proof (size_sum Hr) as Hsz.
      destruct Hr as [_ [_ [_ [_ [Hcalls _]]]]].
      rewrite predictions_sum, Hcalls in Hchildren.
      unfold predicted. rewrite Hsz.
      unfold fits in *. destruct exact; nia.
    Qed.

    Theorem branch_bound x cs :
      rule x cs -> (forall y, In y cs -> derives rule y) ->
      retained balance (symbol x) ->
      fits (contribution (symbol x) (tag x) + total predicted cs) (measure x).
    Proof.
      intros Hr Hder Hlive.
      destruct (retained_arm balance Hr Hlive) as [_ Hkeep].
      assert (Hpred : forall y, In y cs -> fits (predicted y) (measure y)).
      { intros y Hy. eapply checked_affine; auto. }
      pose proof (metrics_combine cs Hpred). pose proof (local_sound Hr).
      unfold fits in *. destruct exact; lia.
    Qed.
  End Metrics.

  Section LowerPropagation.
    Variable width : Pred -> Ctor -> nat.
    Variable measure : call -> nat.
    Hypothesis local_lower :
      forall x cs, rule x cs ->
        width (symbol x) (tag x) + total measure cs <= measure x.

    Definition propagate (d : Pred -> nat) p c :=
      width p c + total d (targets p c).

    Fixpoint bounds n : Pred -> nat :=
      match n with
      | 0 => fun _ => 0
      | S m => fun p => minimum (propagate (bounds m) p) (arms p)
      end.

    Lemma bounds_increase n : forall p, bounds n p <= bounds (S n) p.
    Proof.
      induction n as [|n IH]; intro p.
      - simpl. lia.
      - change (minimum (propagate (bounds n) p) (arms p) <=
                minimum (propagate (bounds (S n)) p) (arms p)).
        apply minimum_mono. intro c. unfold propagate.
        apply Nat.add_le_mono_l.
        induction (targets p c) as [|q cs I]; simpl total; [lia|].
        now apply Nat.add_le_mono.
    Qed.

    Theorem branch_lower d x cs :
      rule x cs -> (forall y, In y cs -> d (symbol y) <= measure y) ->
      propagate d (symbol x) (tag x) <= measure x.
    Proof.
      intros Hr IH. pose proof (local_lower Hr) as H.
      destruct Hr as [_ [_ [_ [_ [Hcalls _]]]]].
      unfold propagate. rewrite <- Hcalls, total_map.
      eapply Nat.le_trans; [|exact H]. apply Nat.add_le_mono_l.
      apply combine_children; try exact IH; intros; lia.
    Qed.

    (* No convergence test is needed to use the result. Even the first
       round, or any early return under a budget, gives a lower bound. *)
    Theorem bounds_sound n x :
      derives rule x -> bounds n (symbol x) <= measure x.
    Proof.
      revert x. induction n as [|n IH]; intros x Hx; [simpl; lia|].
      destruct (proj1 (unfolding _ _) Hx) as [cs [Hr Hchildren]].
      change (minimum (propagate (bounds n) (symbol x)) (arms (symbol x))
              <= measure x).
      eapply Nat.le_trans; [apply minimum_bound; exact (proj1 Hr)|].
      eapply branch_lower; [exact Hr|]. intros y Hy. now apply IH, Hchildren.
    Qed.
  End LowerPropagation.

  Section Dependencies.
    Context {Key Value : Type}.
    Variable determinant : call -> Key.
    Variable value : call -> Value.
    Definition call_key x := (symbol x, determinant x).

    (* A pair of distinct constructors may be excluded by input equality
       or by incompatible guards. Otherwise it also needs a certificate. *)
    Variable compatible : Pred -> Ctor -> Ctor -> bool.
    Definition checked_pairs p c := forallb (compatible p c) (arms p).

    Definition supported x cs := rule x cs /\ retained checked_pairs (symbol x).

    Lemma supported_derives x :
      derives rule x -> retained checked_pairs (symbol x) -> derives supported x.
    Proof.
      intros H. induction H as [x cs Hr _ IH]. intro Hx.
      destruct (retained_arm checked_pairs Hr Hx) as [_ Hchildren].
      apply unfolding. exists cs. split; [now split|].
      intros y Hy. apply (IH y Hy). now apply Hchildren.
    Qed.

    Variable I : call -> Prop.
    Hypothesis unary : closed supported I.
    Hypothesis compatible_sound :
      forall x cs y ds, rule x cs -> rule y ds -> I x -> I y ->
      compatible (symbol x) (tag x) (tag y) = true ->
      call_key x = call_key y ->
      Forall2 (same call_key) cs ds /\
      (Forall2 (same value) cs ds -> value x = value y).

    Lemma checked_pairs_closed : pair_closed supported call_key value I.
    Proof.
      apply constructor_certificate.
      intros x cs y ds [Hx Hp] [Hy _] Ix Iy Hkey.
      eapply compatible_sound; try eassumption.
      destruct (retained_arm checked_pairs Hx Hp) as [Hlocal _].
      unfold checked_pairs in Hlocal. apply (proj1 (forallb_forall _ _) Hlocal).
      assert (He : symbol x = symbol y) by (now injection Hkey).
      rewrite He. exact (proj1 Hy).
    Qed.

    Theorem checked_dependency x y :
      derives rule x -> derives rule y -> retained checked_pairs (symbol x) ->
      call_key x = call_key y -> value x = value y.
    Proof.
      intros Hx Hy Hp Heq.
      assert (Hq : retained checked_pairs (symbol y)).
      { assert (H : symbol x = symbol y) by (now injection Heq). now rewrite <- H. }
      exact (functional unary checked_pairs_closed
               (supported_derives Hx Hp) (supported_derives Hy Hq) Heq).
    Qed.
  End Dependencies.

  Section Search.
    (* The source relation does not depend on which arms the finite
       search has selected. A failed reduction can exclude an entire arm
       from the search without removing that arm from the source. *)
    Variable keep : Index -> bool.

    Fixpoint visited (n : nat) (t : tree Index) : bool :=
      match n with
      | 0 => false
      | S m => keep (label t) && forallb (visited m) (children t)
      end.

    Definition fragment x cs := rule x cs /\ keep (label (spine x)) = true.

    Lemma visited_children n x cs :
      rule x cs ->
      (visited (S n) (spine x) = true <->
       keep (label (spine x)) = true /\
       forall y, In y cs -> visited n (spine y) = true).
    Proof.
      intros [_ [_ [_ [Htree _]]]]. simpl. rewrite Htree, andb_true_iff, forallb_forall.
      split; intros [Hk H]; split; auto.
      - intros y Hy. apply H. now apply in_map.
      - intros s Hs. apply in_map_iff in Hs as [y [<- Hy]]. now apply H.
    Qed.

    Theorem search_exact n x :
      within fragment n x <-> derives rule x /\ visited n (spine x) = true.
    Proof.
      revert x. induction n as [|n IH]; intro x.
      - simpl. split; [contradiction|intros [_ H]; discriminate].
      - split.
        + intros [cs [[Hr Hk] Hcs]]. split.
          * apply unfolding. exists cs. split; [assumption|].
            intros y Hy. exact (proj1 (proj1 (IH y) (Hcs y Hy))).
          * apply (proj2 (visited_children n Hr)). split; [assumption|].
            intros y Hy. exact (proj2 (proj1 (IH y) (Hcs y Hy))).
        + intros [Hx Hvisit].
          destruct (proj1 (unfolding _ _) Hx) as [cs [Hr Hcs]].
          destruct (proj1 (visited_children n Hr) Hvisit) as [Hk Hchildren].
          exists cs. split; [now split|]. intros y Hy.
          apply IH. split; auto.
    Qed.

    (* A computable failed visit identifies either the first excluded
       constructor on a path or exhaustion of the depth budget. *)
    Inductive frontier : nat -> tree Index -> Prop :=
    | exhausted : forall t, frontier 0 t
    | omitted : forall n t, keep (label t) = false -> frontier (S n) t
    | deeper : forall n t u, keep (label t) = true ->
               In u (children t) -> frontier n u -> frontier (S n) t.

    Lemma failed_visit n t :
      visited n t = false <-> frontier n t.
    Proof.
      split.
      - revert t. induction n as [|n IH]; intros t H; [constructor|].
        simpl in H. destruct (keep (label t)) eqn:Hk; [|now apply omitted].
        simpl in H.
        assert (witness : forall ts, forallb (visited n) ts = false ->
                            exists u, In u ts /\ visited n u = false).
        { induction ts as [|u ts I]; [discriminate|]. simpl.
          destruct (visited n u) eqn:E.
          - intro Hf. destruct (I Hf) as [s [Hin Hs]]. exists s. auto.
          - intro. exists u. auto. }
        destruct (witness _ H) as [u [Hu Hv]]. eapply deeper; eauto.
      - induction 1 as [t|n t H|n t u Hk Hin Hf IH]; simpl; auto.
        + now rewrite H.
        + rewrite Hk. simpl. destruct (forallb (visited n) (children t)) eqn:Hv;
            [|reflexivity]. rewrite forallb_forall in Hv. specialize (Hv u Hin).
          congruence.
    Qed.

    Theorem search_or_residual n x :
      derives rule x -> within fragment n x \/ frontier n (spine x).
    Proof.
      intro H. rewrite search_exact, <- failed_visit.
      destruct (visited n (spine x)); auto.
    Qed.

    (* Each exit chooses its own finite derivation. Retaining the union
       of the two frontiers covers mixed visited/unvisited pairs. *)
    Theorem pair_residual n x y (necessary : call -> call -> Prop) :
      (forall a b, derives rule a -> derives rule b -> necessary a b) ->
      derives rule x -> derives rule y ->
      (within fragment n x /\ within fragment n y) \/
      ((frontier n (spine x) \/ frontier n (spine y)) /\ necessary x y).
    Proof.
      intros H Hx Hy. specialize (H x y Hx Hy).
      destruct (search_or_residual n Hx), (search_or_residual n Hy); tauto.
    Qed.
  End Search.
End Definitions.
