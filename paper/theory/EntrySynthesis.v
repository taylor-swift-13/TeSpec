From Coq Require Import List Bool ZArith Lia.
Require Import PredicateAnalysis DecisionCore QCPSpatial QCPDomain
  ContractBounds OutcomeCardinality ExitSynthesis.
Import ListNotations.
Set Implicit Arguments.

(* A fact carries its predicate tag, all instantiated arguments and the
   resource it claims.  A proposal fixes a constructor and its existential
   witnesses.  The local test checks that instance alone.  Only facts
   already proved may discharge its ordered recursive obligations. *)
Section Tables.
  Context {Fact Instance : Type}.
  Variable eq_fact : forall x y : Fact, {x=y}+{x<>y}.
  Variable head : Instance -> Fact.
  Variable body : Instance -> list Fact.
  Variable check : Instance -> bool.

  Definition instance_of x ys r :=
    head r = x /\ body r = ys /\ check r = true.
  Definition ground_clause x ys := exists r, instance_of x ys r.
  Definition known (t : list Instance) x := In x (map head t).
  Definition lookup t x :=
    if in_dec eq_fact x (map head t) then true else false.
  Definition ready t r := check r && forallb (lookup t) (body r).

  (* A certificate is a finite derivation DAG in reverse topological
     order.  Replay sees only the strict suffix at each step. *)
  Fixpoint replay (t : list Instance) : bool :=
    match t with
    | [] => true
    | r :: rs => ready rs r && replay rs
    end.

  Lemma lookup_spec t x : lookup t x = true <-> known t x.
  Proof.
    unfold lookup, known. destruct (in_dec _ _ _); intuition discriminate.
  Qed.

  Lemma ready_spec t r :
    ready t r = true <->
    check r = true /\ (forall y, In y (body r) -> known t y).
  Proof.
    unfold ready. rewrite andb_true_iff, forallb_forall.
    now setoid_rewrite lookup_spec.
  Qed.

  Theorem replay_sound t : replay t = true ->
    forall x, known t x -> derives ground_clause x.
  Proof.
    induction t as [|r t IH]; [intros _ _ []|].
    cbn [replay]. rewrite andb_true_iff, ready_spec.
    intros [[C P] R] x [<-|K]; [|now apply IH].
    apply (@introduce Fact ground_clause (head r) (body r)).
    - exists r. now unfold instance_of.
    - intros y Y. apply IH; [exact R|now apply P].
  Qed.

  (* All instances added in a round read the old table.  Scheduling can
     be demand driven.  A round can be empty or contain duplicates. *)
  Variable candidates : nat -> list Instance.
  Fixpoint table (n : nat) :=
    match n with
    | O => []
    | S k => let t := table k in filter (ready t) (candidates k) ++ t
    end.

  Lemma replay_extend rs t : replay t = true ->
    (forall r, In r rs -> ready t r = true) -> replay (rs ++ t) = true.
  Proof.
    intros T. induction rs as [|r rs IH]; intro A; [exact T|].
    cbn [app replay]. apply andb_true_iff. split.
    - apply ready_spec. destruct (proj1 (ready_spec t r) (A r (or_introl eq_refl))) as [C H].
      split; [exact C|]. intros y Y. unfold known. rewrite map_app, in_app_iff.
      right. exact (H y Y).
    - apply IH. intros r' H. apply A. now right.
  Qed.

  Theorem table_replays n : replay (table n) = true.
  Proof.
    induction n as [|n IH]; [reflexivity|]. apply replay_extend; [exact IH|].
    intros r H. now apply filter_In in H as [_ H].
  Qed.

  Theorem table_sound n x : known (table n) x -> derives ground_clause x.
  Proof. exact (replay_sound (table n) (table_replays n) x). Qed.

  Fixpoint work (n : nat) : nat :=
    match n with O => O | S k => length (candidates k) + work k end.

  Theorem table_bound n : length (table n) <= work n.
  Proof.
    induction n as [|n IH]; [apply Nat.le_refl|].
    cbn [table work]. rewrite length_app. apply Nat.add_le_mono; [|exact IH].
    induction (candidates n) as [|r rs I]; [constructor|].
    cbn [length filter]. destruct (ready (table n) r); cbn [length]; lia.
  Qed.

  Lemma retained n m : n <= m -> forall x, known (table n) x -> known (table m) x.
  Proof.
    induction 1 as [|m H IH]; [auto|]. intros x X.
    unfold known. cbn [table]. rewrite map_app, in_app_iff. right. now apply IH.
  Qed.

  Lemma joint_round ys :
    (forall y, In y ys -> exists n, known (table n) y) ->
    exists n, forall y, In y ys -> known (table n) y.
  Proof.
    induction ys as [|x ys IH]; intro H.
    - exists O. contradiction.
    - destruct (H x (or_introl eq_refl)) as [n N].
      destruct (IH (fun y Y => H y (or_intror Y))) as [m M].
      exists (Nat.max n m). intros y [<-|Y].
      + eapply retained; [apply Nat.le_max_l|exact N].
      + eapply retained; [apply Nat.le_max_r|now apply M].
  Qed.

  (* Each legal ground instance must be offered again after its premises
     are ready.  There is no upper bound on the depth or values needed. *)
  Definition fair := forall x ys, ground_clause x ys -> forall n,
    exists k r, n <= k /\ In r (candidates k) /\ instance_of x ys r.

  Theorem fair_complete : fair -> forall x,
    derives ground_clause x <-> exists n, known (table n) x.
  Proof.
    intro F. split; [|intros [n H]; now apply (table_sound n)].
    induction 1 as [x ys C _ IH]. destruct (joint_round ys IH) as [n P].
    destruct (F x ys C n) as [k [r [L [R [E [D A]]]]]].
    exists (S k). unfold known. cbn [table]. rewrite map_app, in_app_iff.
    left. apply in_map_iff. exists r. split; [exact E|].
    apply filter_In. split; [exact R|]. apply ready_spec. split; [exact A|].
    rewrite D. intros y Y. apply (retained L y), P, Y.
  Qed.

  Variable goal : Fact -> bool.
  Definition search n := find (fun r => goal (head r)) (table n).

  Theorem search_sound n r : search n = Some r ->
    derives ground_clause (head r) /\ goal (head r) = true.
  Proof.
    intro E. apply find_some in E as [R G]. split; [|exact G].
    apply (table_sound n). unfold known. now apply in_map.
  Qed.

  Theorem bounded_search n :
    (exists r, search n = Some r) <->
    exists x, known (table n) x /\ goal x = true.
  Proof.
    split.
    - intros [r H]. apply find_some in H as [R G]. exists (head r).
      split; [unfold known; now apply in_map|exact G].
    - intros [x [K G]]. unfold known in K. apply in_map_iff in K as [r [<- R]].
      unfold search. destruct (find _ _) as [s|] eqn:E; [now exists s|].
      rewrite (find_none _ _ E r R) in G. discriminate.
  Qed.

  Theorem search_complete : fair ->
    ((exists x, derives ground_clause x /\ goal x = true) <->
     exists n r, search n = Some r).
  Proof.
    intro F. split.
    - intros [x [H G]]. apply (fair_complete F x) in H as [n K].
      exists n. apply bounded_search. now exists x.
    - intros [n [r E]]. exists (head r). now apply (search_sound n).
  Qed.

  (* Failure at finite fuel can be conclusive only with an independent
     closure argument.  For a finite ground universe a single extra
     round detecting no new conclusions supplies precisely that argument. *)
  Definition stable t rs :=
    forallb (fun r => negb (ready t r) || lookup t (head r)) rs.

  Theorem finite_closure n rs :
    (forall x ys, ground_clause x ys ->
       exists r, In r rs /\ instance_of x ys r) ->
    stable (table n) rs = true ->
    forall x, derives ground_clause x <-> known (table n) x.
  Proof.
    intros all quiet x. split; [|apply table_sound].
    revert x. apply least_fixed_point. intros x [ys [C P]].
    destruct (all x ys C) as [r [R [<- [D A]]]].
    assert (T : ready (table n) r = true).
    { apply ready_spec. rewrite D. tauto. }
    unfold stable in quiet. rewrite forallb_forall in quiet.
    specialize (quiet _ R). rewrite T in quiet. now apply lookup_spec.
  Qed.
End Tables.

(* Each fact is finite data. In particular, it stores a byte graph rather
   than a heap function. One graph per occurrence retains multiplicity.
   The following compilation checks every pair of different pieces. *)
Definition bytes := graph Z.

Fixpoint compatible (gs : list bytes) : Prop :=
  match gs with
  | [] => True
  | g :: rest => separate g (concat rest) /\ compatible rest
  end.

Fixpoint packable (gs : list bytes) : formula :=
  match gs with
  | [] => Constant true
  | g :: rest => And (QCPSpatial.distinct (constants g) (constants (concat rest))) (packable rest)
  end.

Lemma distinct_ok a b : admissible (QCPSpatial.distinct a b) = true.
Proof. unfold distinct. apply every_ok. intro. apply every_ok. reflexivity. Qed.

Lemma packable_ok gs : admissible (packable gs) = true.
Proof.
  induction gs; [reflexivity|]. cbn [admissible packable]. now rewrite distinct_ok, IHgs.
Qed.

Lemma packable_exact rho vs gs :
  eval rho vs (packable gs) = true <-> compatible gs.
Proof.
  induction gs; [simpl; tauto|]. cbn [packable compatible].
  now rewrite eval_and, QCPSpatial.distinct_spec, !constants_spec, IHgs.
Qed.

Fixpoint partition (gs : list bytes) (h : heap) : Prop :=
  match gs with
  | [] => h = vacant
  | g :: rest => exists a b, exact a g /\ partition rest b /\ split_heap a b h
  end.

Lemma exact_split a b h g f :
  exact a g -> exact b f -> split_heap a b h ->
  separate g f /\ exact h (g ++ f).
Proof.
  intros A B [D U]. split.
  - intros p x y X Y. apply (D p x y); [now apply A|now apply B].
  - intros p x. now rewrite (U p x), in_app_iff, (A p x), (B p x).
Qed.

Lemma graph_disjoint a b g f :
  exact a g -> exact b f -> separate g f -> disjoint a b.
Proof.
  intros A B S p x y X Y. apply (S p x y); [now apply A|now apply B].
Qed.

Lemma partition_sound gs h :
  partition gs h -> exact h (concat gs) /\ compatible gs.
Proof.
  revert h. induction gs as [|g gs IH]; intros h P.
  - cbn [partition] in P. subst h. split; [intros p x; split; [discriminate|contradiction]|exact I].
  - destruct P as [a [b [A [B S]]]]. destruct (IH b B) as [E C].
    destruct (exact_split A E S) as [D R]. split; [exact R|exact (conj D C)].
Qed.

Lemma partition_exists gs :
  (forall g, In g gs -> exists h, exact h g) ->
  compatible gs -> exists h, partition gs h.
Proof.
  induction gs as [|g gs IH]; intros X C.
  - now exists vacant.
  - destruct C as [D C]. destruct (X g (or_introl eq_refl)) as [a A].
    destruct (IH (fun f F => X f (or_intror F)) C) as [b B].
    destruct (partition_sound gs b B) as [E _].
    exists (overlay a b),a,b. split; [exact A|]. split; [exact B|].
    apply overlay_split. exact (graph_disjoint A E D).
Qed.

(* Instantiate one constructor of a possibly mutual definition. Only
   constructors of the selected program can be used. The shared vector
   contains arguments, logic bindings, local existentials and layout
   witnesses. A caller can constrain any of them by the same guard.
   Projections to each child depend on that one vector. *)
Section Constructors.
  Context {Tag Constructor : Type}.
  Record pattern := Pattern { symbol : Tag; params : list linear }.
  Record arm := Arm {
    conclusion : pattern;
    premises : list pattern;
    guard : formula;
    local : spatial;
    operands : list linear
  }.
  Variable program : Constructor -> arm.

  Record fact := Fact {
    predicate : Tag;
    actuals : list Z;
    footprint : bytes
  }.
  Record choice := Choice {
    branch : Constructor;
    coordinates : list Z;
    pieces : list bytes
  }.

  Definition apply_pattern vs (a : pattern) g :=
    Fact (symbol a) (QCPSpatial.values vs (params a)) g.
  Definition clause_of proposal := program (branch proposal).
  Definition own_image a vs := image (local a) (QCPSpatial.values vs (operands a)).
  Definition conclusion_of r :=
    apply_pattern (coordinates r) (conclusion (clause_of r))
      (own_image (clause_of r) (coordinates r) ++ concat (pieces r)).
  Definition calls_of r :=
    map (fun p => apply_pattern (coordinates r) (fst p) (snd p))
      (combine (premises (clause_of r)) (pieces r)).

  Lemma calls_exact r :
    length (premises (clause_of r)) = length (pieces r) ->
    map footprint (calls_of r) = pieces r.
  Proof.
    unfold calls_of. rewrite map_map. generalize (pieces r).
    induction (premises (clause_of r)); intros [|g gs] E; try discriminate.
    - reflexivity.
    - cbn [combine map]. f_equal. apply IHl. now inversion E.
  Qed.

  Definition condition a gs :=
    And (Constant (Nat.eqb (length (premises a)) (length gs)))
    (And (guard a)
      (And (check_heap (local a) (operands a))
        (And (QCPSpatial.distinct (terms (local a) (operands a)) (constants (concat gs)))
             (packable gs)))).

  Definition viable rho a gs vs :=
    length (premises a) = length gs /\
    eval rho vs (guard a) = true /\
    (exists h, denotes (local a) (QCPSpatial.values vs (operands a)) h) /\
    separate (own_image a vs) (concat gs) /\ compatible gs.

  Theorem condition_exact rho a gs vs :
    eval rho vs (condition a gs) = true <-> viable rho a gs vs.
  Proof.
    unfold condition, viable, own_image. rewrite !eval_and, eval_const, Nat.eqb_eq,
      check_heap_spec, QCPSpatial.distinct_spec, terms_spec, constants_spec, packable_exact.
    reflexivity.
  Qed.

  Theorem condition_ok a gs :
    admissible (condition a gs) = admissible (guard a).
  Proof.
    unfold condition. cbn [admissible].
    now rewrite heap_ok, distinct_ok, packable_ok, !andb_true_r.
  Qed.

  (* Fix any known prefix. All remaining local choices are quantified
     together, including the bytes that witness values and alignment. *)
  Theorem solve_instance rho a gs prefix :
    admissible (guard a) = true ->
    (run (specialize prefix (condition a gs)) = Some true <->
       exists suffix, viable rho a gs (prefix ++ suffix)) /\
    (run (specialize prefix (condition a gs)) = Some false <->
       ~ exists suffix, viable rho a gs (prefix ++ suffix)).
  Proof.
    intro A. rewrite <- (condition_ok a gs) in A.
    pose proof (specialized_decision rho prefix _ A) as R.
    now setoid_rewrite condition_exact in R.
  Qed.

  Theorem solve_terminates a gs prefix :
    admissible (guard a) = true <->
    exists b, run (specialize prefix (condition a gs)) = Some b.
  Proof. now rewrite <- run_total, specialize_closed, condition_ok. Qed.

  (* Source semantics uses genuine separating splits. Admissibility is
     an explicit premise on the selected constructor; a missing operation
     can never become a true atom by selecting an interpretation. *)
  Variable rho : interpretation.
  Definition local_test r :=
    let a := clause_of r in
    admissible (guard a) && eval rho (coordinates r) (condition a (pieces r)).

  Definition source_clause x ys :=
    exists r, conclusion_of r = x /\ calls_of r = ys /\
      let a := clause_of r in let vs := coordinates r in
      length (premises a) = length (pieces r) /\
      admissible (guard a) = true /\ eval rho vs (guard a) = true /\
      exists l k h, denotes (local a) (QCPSpatial.values vs (operands a)) l /\
        partition (pieces r) k /\ split_heap l k h /\ exact h (footprint x).

  Definition direct_clause := ground_clause conclusion_of calls_of local_test.

  Theorem flatten_clause x ys : source_clause x ys -> direct_clause x ys.
  Proof.
    intros [r [<- [<- [N [A [G [l [k [h [L [K [S _]]]]]]]]]]]].
    exists r. unfold instance_of, local_test. split; [reflexivity|].
    split; [reflexivity|]. rewrite andb_true_iff, condition_exact.
    destruct (partition_sound _ _ K) as [E C].
    destruct (exact_split (denotes_exact _ _ _ L) E S) as [D _].
    split; [exact A|]. unfold viable. eauto 6.
  Qed.

  Theorem assemble_clause x ys :
    direct_clause x ys ->
    (forall y, In y ys -> exists h, exact h (footprint y)) ->
    source_clause x ys.
  Proof.
    intros [r [<- [<- T]]] R. unfold local_test in T.
    rewrite andb_true_iff, condition_exact in T.
    destruct T as [A [N [G [[l L] [D C]]]]].
    assert (all : forall g, In g (pieces r) -> exists h, exact h g).
    { rewrite <- (calls_exact r N). intros g H.
      apply in_map_iff in H as [y [<- Y]]. now apply R. }
    destruct (partition_exists _ all C) as [k K].
    pose proof (denotes_exact _ _ _ L) as E.
    destruct (partition_sound _ _ K) as [F _].
    pose proof (overlay_split (graph_disjoint E F D)) as S.
    exists r. split; [reflexivity|]. split; [reflexivity|].
    split; [exact N|]. split; [exact A|]. split; [exact G|].
    exists l,k,(overlay l k). split; [exact L|]. split; [exact K|].
    split; [exact S|]. exact (proj2 (exact_split E F S)).
  Qed.

  Theorem source_heap x :
    derives source_clause x -> exists h, exact h (footprint x).
  Proof.
    intro R. apply unfolding in R.
    destruct R as [ys [[r [_ [_ [_ [_ [_ [l [k [h [_ [_ [_ E]]]]]]]]]]]] _]].
    now exists h.
  Qed.

  Theorem constructive_correspondence x :
    derives direct_clause x <-> derives source_clause x.
  Proof.
    split.
    - induction 1 as [x ys C _ IH]. eapply introduce with (cs:=ys); [|exact IH].
      apply assemble_clause; [exact C|]. intros y Y. now apply source_heap, IH.
    - induction 1 as [x ys C _ IH]. eapply introduce with (cs:=ys); [|exact IH].
      now apply flatten_clause.
  Qed.
End Constructors.

(* A reference fair schedule for the affine grammar. Practical heuristics
   can skip almost all these candidates: only the converse of soundness
   uses fairness. All ranges are finite at every individual stage. *)
Definition exhausts {A} (e : nat -> list A) :=
  forall x, exists k, forall n, k <= n -> In x (e n).

Definition integers n := map (fun k => (Z.of_nat k - Z.of_nat n)%Z)
                             (seq O (S (n + n))).

Lemma integers_exhaust : exhausts integers.
Proof.
  intro z. exists (Z.to_nat (Z.abs z)). intros n N.
  unfold integers. apply in_map_iff.
  exists (Z.to_nat (z + Z.of_nat n)). split; [lia|apply in_seq; lia].
Qed.

Fixpoint words {A : Type} k (letters : list A) : list (list A) :=
  match k with
  | O => [[]]
  | S m => [] :: flat_map (fun x => map (cons x) (words m letters)) letters
  end.

Lemma words_include {A} k (letters xs : list A) :
  length xs <= k -> incl xs letters -> In xs (words k letters).
Proof.
  revert xs. induction k as [|k IH]; intros [|x xs] L I;
    try solve [now left|inversion L].
  right. apply in_flat_map. exists x. split; [apply I; now left|].
  apply in_map, IH; [simpl in L; lia|]. intros y Y. apply I. now right.
Qed.

Lemma finite_batch {A} (e : nat -> list A) : exhausts e ->
  forall xs, exists k, forall n, k <= n -> incl xs (e n).
Proof.
  intros E xs. induction xs as [|x xs [m M]].
  - exists O. intros n _ y [].
  - destruct (E x) as [k K]. exists (Nat.max k m). intros n N y [<-|Y].
    + apply K. lia.
    + apply M; [lia|exact Y].
Qed.

Definition sequences {A} (e : nat -> list A) n := words n (e n).

Lemma sequences_exhaust {A} (e : nat -> list A) :
  exhausts e -> exhausts (sequences e).
Proof.
  intros E xs. destruct (finite_batch E xs) as [m M].
  exists (Nat.max m (length xs)). intros n N.
  apply words_include; [lia|apply M; lia].
Qed.

Definition pairs {A B} (e : nat -> list A) (f : nat -> list B) n :=
  list_prod (e n) (f n).

Lemma pairs_exhaust {A B} (e : nat -> list A) (f : nat -> list B) :
  exhausts e -> exhausts f -> exhausts (pairs e f).
Proof.
  intros E F [x y]. destruct (E x) as [k K]. destruct (F y) as [m M].
  exists (Nat.max k m). intros n N. apply in_prod; [apply K|apply M]; lia.
Qed.

Section Enumeration.
  Context {Tag Constructor : Type}.
  Variable program : Constructor -> @arm Tag.
  Variable rho : interpretation.
  Variable constructors : list Constructor.
  Hypothesis all_constructors : forall c, In c constructors.

  Definition proposals n : list (@choice Constructor) :=
    map (fun p => Choice (fst p) (fst (snd p)) (snd (snd p)))
      (pairs (fun _ => constructors)
        (pairs (sequences integers)
          (sequences (sequences (pairs integers integers)))) n).

  Theorem proposals_exhaust : exhausts proposals.
  Proof.
    assert (E : exhausts (fun _ => constructors)).
    { intro c. exists O. auto. }
    pose proof (pairs_exhaust integers_exhaust integers_exhaust) as P.
    pose proof (pairs_exhaust E
      (pairs_exhaust (sequences_exhaust integers_exhaust)
        (sequences_exhaust (sequences_exhaust P)))) as L.
    intros [c vs gs]. destruct (L (c, (vs,gs))) as [k K].
    exists k. intros n N. apply in_map_iff. exists (c,(vs,gs)). auto.
  Qed.

  Theorem proposals_fair :
    fair (conclusion_of program) (calls_of program) (local_test program rho) proposals.
  Proof.
    intros x ys [r R] n. destruct (proposals_exhaust r) as [k K].
    exists (Nat.max n k),r. split; [apply Nat.le_max_l|].
    split; [apply K; apply Nat.le_max_r|exact R].
  Qed.

  Variable eq_tag : forall x y : Tag, {x=y}+{x<>y}.

  Definition compare_facts (x y : @fact Tag) : {x=y}+{x<>y}.
  Proof.
    decide equality.
    - apply list_eq_dec. decide equality; apply Z.eq_dec.
    - apply list_eq_dec, Z.eq_dec.
  Defined.

  Variable goal : @fact Tag -> bool.
  Definition scan := search compare_facts (conclusion_of program)
    (calls_of program) (local_test program rho) proposals goal.

  Theorem scan_sound n r : scan n = Some r ->
    let x := conclusion_of program r in
    derives (source_clause program rho) x /\ goal x = true /\
    exists h, exact h (footprint x).
  Proof.
    unfold scan. intro E. apply search_sound in E as [D G].
    apply constructive_correspondence in D. split; [exact D|].
    split; [exact G|]. exact (source_heap D).
  Qed.

  Theorem scan_complete :
    (exists x, derives (source_clause program rho) x /\ goal x = true) <->
    exists n r, scan n = Some r.
  Proof.
    unfold scan. rewrite <- (search_complete compare_facts goal proposals_fair).
    change ((exists x, derives (source_clause program rho) x /\ goal x = true) <->
            exists x, derives (direct_clause program rho) x /\ goal x = true).
    now setoid_rewrite constructive_correspondence.
  Qed.
End Enumeration.

(* Admission of a structural instance and the original affine binding
   share the exact same entry vector. Local post parameters are absent.
   A missing-output report reopens the entire exit disjunction. *)
Section EntryIR.
  Context {Op : Type} (ops : QCPTranslation.operations Op).
  Context {na nw np nq : nat}.
  Variable bs : list (QCPTranslation.binding na nw).
  Variable c : @QCPTranslation.contract Op na nw np nq.

  Definition accept_vector (xs : list Z) :=
    Nat.eqb (length xs) (@QCPDomain.width na nw np) &&
    eval (fun _ _ => false) xs (entry_formula ops bs c).

  Theorem vector_exact xs : accept_vector xs = true <->
    length xs = @QCPDomain.width na nw np /\ enabled ops bs c (read_input xs).
  Proof.
    unfold accept_vector. now rewrite andb_true_iff, Nat.eqb_eq,
      (entry_spec ops bs c _ _ _ (read_agrees xs)).
  Qed.

  Theorem vector_complete i :
    accept_vector (prefix i) = true <-> enabled ops bs c i.
  Proof.
    unfold accept_vector. rewrite prefix_size, Nat.eqb_refl.
    exact (entry_spec ops bs c _ _ _ (prefix_alone i)).
  Qed.

  Theorem vector_refutation xs :
    accept_vector xs = true ->
    (recheck ops bs c xs = Excluded <->
      ~ exists out, returns ops c (read_input xs) out).
  Proof.
    rewrite vector_exact, recheck_excluded. unfold empty_fiber. tauto.
  Qed.
End EntryIR.

(* A certified underapproximation establishes feasibility or a concrete
   violation. A positive universal answer additionally requires a cover
   of the original domain. *)
Section Contracts.
  Context {Args Logic Before Raw Obs : Type}.
  Local Notation I := (entry Args Logic Before).
  Variable B : I -> Prop.
  Variable C : @contract Args Logic Before Raw.
  Variable view : I -> Raw -> Obs.
  Variable accepted : I -> Prop.
  Hypothesis lower_bound : forall i, accepted i -> legal B C i.

  Theorem feasible_entry i : accepted i -> holds B Entry C.
  Proof.
    intro H. destruct (lower_bound H) as [b r].
    exists i. split; [exact b|]. split; [exact r|]. now exists tt.
  Qed.

  Theorem missing_outcome i :
    accepted i -> (forall w, ~ ensures C i w) -> counter B view Existence C C.
  Proof.
    intros A E. exists i. split; [now apply lower_bound|].
    cbn [violates]. rewrite inhabited_fiber. intros [w W]. exact (E w W).
  Qed.

  Theorem distinct_outcomes i u v :
    accepted i -> ensures C i u -> ensures C i v -> view i u <> view i v ->
    counter B view Uniqueness C C.
  Proof.
    intros A U V D. exists i. split; [now apply lower_bound|].
    cbn [violates]. apply multiple_fiber. now exists u,v.
  Qed.

  Theorem inhabited_total i gs :
    accepted i ->
    (forall j, legal B C j -> gap gs j) ->
    (forall g, In g gs -> produces (fun j => legal B C j /\ g j) (ensures C)) ->
    holds B Entry C /\ total B view C.
  Proof.
    intros A H W. split; [exact (feasible_entry A)|].
    exact (@cover_total Args Logic Before Raw Obs B view C gs H W).
  Qed.
End Contracts.

(* Even perfect output coverage of every accepted input at one budget
   can coexist with a genuine hole at an unvisited input. *)
Theorem incomplete_sample :
  exists (D K : bool -> Prop) (E : bool -> unit -> Prop),
    (forall i, K i -> D i) /\ (exists i, K i) /\
    produces K E /\ exists i, D i /\ ~ exists w, E i w.
Proof.
  exists (fun _ => True), (fun i => i = true), (fun i _ => i = true).
  split; [auto|]. split; [now exists true|].
  split; [intros i H; now exists tt|].
  exists false. split; [exact I|]. intros [_ H]. discriminate.
Qed.

(* Existentially choosing a post-relation is permissible only if the
   same choice can satisfy every occurrence. The weakest liberal rule
   below quantifies over all transitions and makes no progress claim. *)
Section Liberal.
  Context {S A : Type}.
  Definition rel_program := S -> A -> S -> Prop.
  Definition liberal (P : S -> Prop) (c : rel_program) (Q : A -> S -> Prop) :=
    exists s, P s /\ forall a t, c s a t -> Q a t.

  Theorem greatest_post (P : S -> Prop) c :
    liberal P c (fun _ _ => True) <-> exists s, P s.
  Proof.
    split; [intros [s [H _]]; now exists s|].
    intros [s H]. exists s. auto.
  Qed.

  Theorem image_post (P : S -> Prop) (c : rel_program) s :
    P s -> liberal P c (fun a t => c s a t).
  Proof. intro H. exists s. auto. Qed.

  Theorem common_post {Index} (P : Index -> S -> Prop) (c : Index -> rel_program) :
    (exists Q, forall i, liberal (P i) (c i) Q) <->
    forall i, exists s, P i s.
  Proof.
    split.
    - intros [Q H] i. destruct (H i) as [s [S0 _]]. now exists s.
    - intro H. exists (fun _ _ => True). intro i. apply greatest_post, H.
  Qed.
End Liberal.

Section FoldInversion.
  Context {A B V : Type}.
  Variable ok : A -> Prop.
  Variable allowed : B -> Prop.
  Variable f : B -> list A -> V.
  Variable Inv : B -> V -> Prop.
  Hypothesis zero : forall b, ~ allowed b -> Inv b (f b []).
  Hypothesis step : forall b x xs,
    ~ allowed b -> ok x -> Inv b (f b xs) -> Inv b (f b (x :: xs)).

  Theorem excludes_bad b xs :
    Forall ok xs -> ~ allowed b -> Inv b (f b xs).
  Proof. induction 1; auto. Qed.

  Theorem legal_witness (P : B -> list A -> Prop) xs :
    (forall b, {allowed b}+{~ allowed b}) ->
    (forall b, ~ allowed b -> Inv b (f b xs) -> ~ P b xs) ->
    Forall ok xs ->
    (exists b, P b xs) -> exists b, allowed b /\ P b xs.
  Proof.
    intros D E H [b K]. destruct (D b) as [G|G].
    - now exists b.
    - exfalso. exact (E b G (excludes_bad H G) K).
  Qed.
End FoldInversion.

(* A typed observation of a subheap also constrains the enclosing heap.
   Using the encoded bytes avoids assuming that two representations can
   be distinguished by the source language's value equality. *)
Definition load_block (h : heap) p n bs :=
  length bs = n /\ forall i b, In (i,b) (block p bs) -> h i = Some b.

Lemma load_block_functional h p n : functional (load_block h p n).
Proof.
  intros xs ys [L X] [M Y]. assert (E : length xs = length ys) by congruence.
  clear n L M. revert p ys X E Y.
  induction xs as [|x xs IH]; intros p [|y ys] X E Y;
    try discriminate; [reflexivity|].
  assert (A : h p = Some x) by (apply X; now left).
  assert (B : h p = Some y) by (apply Y; now left).
  f_equal; [congruence|]. apply (IH (p+1)%Z).
  - intros i b V. apply X. now right.
  - now inversion E.
  - intros i b V. apply Y. now right.
Qed.

(* A shared physical entry may carry several admissible logical bindings.
   The implementation is a relation on visible states. Each actual exit
   must meet the specification at every applicable logical binding, with
   independent existential witnesses. One disagreement about a functional
   load at the same address suffices to rule out every normal exit. *)
Section Uniformity.
  Context {Args Logic Before Raw Input Output Address Value : Type}.
  Local Notation I := (entry Args Logic Before).
  Variable B : I -> Prop.
  Variable C : @contract Args Logic Before Raw.
  Variable visible : I -> Input.
  Variable projects : I -> Raw -> Output -> Prop.
  Variable load : Output -> Address -> Value -> Prop.

  Definition admits_output i y :=
    exists w, ensures C i w /\ projects i w y.
  Definition forces i p v :=
    forall y, admits_output i y -> load y p v.
  Definition conforms (execute : Input -> Output -> Prop) :=
    forall i, legal B C i -> forall y, execute (visible i) y -> admits_output i y.

  Theorem incompatible_ghosts i j p x y :
    (forall o, functional (load o p)) ->
    legal B C i -> legal B C j -> visible i = visible j ->
    forces i p x -> forces j p y -> x <> y ->
    (~ exists o, admits_output i o /\ admits_output j o) /\
    (forall execute, conforms execute -> ~ exists o, execute (visible i) o).
  Proof.
    intros F I0 J0 V X Y N.
    assert (D : ~ exists o, admits_output i o /\ admits_output j o).
    { intros [o [L R]]. apply N. exact (F o x y (X o L) (Y o R)). }
    split; [exact D|]. intros execute K [o O]. apply D. exists o.
    split; [exact (K i I0 o O)|]. rewrite V in O. exact (K j J0 o O).
  Qed.
End Uniformity.
