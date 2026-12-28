From Coq Require Import List Bool ZArith Lia Sorting.Sorted Sorting.Permutation.
Require Import ContractBounds OutcomeCardinality EntrySynthesis.
Import ListNotations.
Set Implicit Arguments.

(* A machine input carries arguments, global locations and the exact
   initial footprint. Missing bytes, uninitialized bytes and initialized
   bytes have different readings. Encoding the footprint as readings
   avoids both a choice of list order for witnesses and function equality. *)
Section Bytes.
  Context {Args Globals Logic : Type}.
  Local Notation I := (entry (Args * Globals) Logic QCPSpatial.heap).
  Variable addresses : list Z.

  Definition physical (i : I) := (arguments i, map (initial i) addresses).
  Definition supported (i : I) :=
    forall p, ~ In p addresses -> initial i p = None.

  Theorem physical_exact i j : supported i -> supported j ->
    (physical i = physical j <->
     arguments i = arguments j /\ forall p, initial i p = initial j p).
  Proof.
    intros L R. unfold physical. split.
    - intro E. injection E as A M. split; [exact A|].
      intros p. destruct (in_dec Z.eq_dec p addresses) as [H|H].
      + now apply (proj1 map_ext_in_iff M p H).
      + now rewrite (L p H), (R p H).
    - intros [A M]. rewrite A. f_equal. now apply map_ext.
  Qed.
End Bytes.

(* The same physical output must work for every admissible explanation
   of the machine input. The private postcondition witness stays inside
   admits_output and may depend on that explanation. *)
Section Common.
  Context {Args Logic Before Raw X Y : Type}.
  Local Notation I := (entry Args Logic Before).
  Local Notation Ctr := (@contract Args Logic Before Raw).
  Variable B : I -> Prop.
  Variable visible : I -> X.
  Variable projects : I -> Raw -> Y -> Prop.

  Definition binding (D : Ctr) x i := legal B D i /\ visible i = x.
  Definition active D x := exists i, binding D x i.
  Definition common D E x y :=
    forall i, binding D x i -> admits_output E projects i y.
  Definition uniform D E := forall x, active D x -> exists y, common D E x y.
  Definition realizable C := uniform C C.
  Definition obstruction D E x :=
    active D x /\ ~ (exists y, common D E x y).

  (* As with outcome counting, a client tests domain nonemptiness
     separately. An empty domain cannot certify a successful test. *)
  Theorem entry_active C : holds B Entry C <-> exists x, active C x.
  Proof.
    split.
    - intros [i [b [r _]]]. exists (visible i),i. now repeat split.
    - intros [x [i [[b r] _]]]. exists i. split; auto. split; auto. now exists tt.
  Qed.

  Definition nonblocking D (exec : X -> Y -> Prop) :=
    forall x, active D x -> exists y, exec x y.

  Theorem greatest_relation C exec :
    conforms B C visible projects exec <->
    forall x y, exec x y -> common C C x y.
  Proof.
    split.
    - intros H x y E i [L <-]. exact (H i L y E).
    - intros H i L y E. apply (H (visible i) y E i). now split.
  Qed.

  Theorem normal_execution C :
    realizable C <->
    exists exec, nonblocking C exec /\ conforms B C visible projects exec.
  Proof.
    split.
    - intro R. exists (common C C). split; [exact R|]. now apply greatest_relation.
    - intros [exec [N S]] x A. destruct (N x A) as [y E]. exists y.
      exact (proj1 (greatest_relation C exec) S x y E).
  Qed.

  Theorem obstruction_refutes C x :
    obstruction C C x -> ~ realizable C.
  Proof. intros [A N] R. exact (N (R x A)). Qed.

  (* One query for the intersection reuses the ordinary existence
     checker. The guard B is also present in every hidden binding. *)
  Definition intersect D E : @contract Args Logic Before Y :=
    {| requires := requires D; ensures := fun i => common D E (visible i) |}.

  Theorem intersection_total D E :
    uniform D E <-> total B (fun _ y => y) (intersect D E).
  Proof.
    rewrite total_iff. split.
    - intros H i b r. apply H. exists i. now repeat split.
    - intros H x [i [[b r] <-]]. exact (H i b r).
  Qed.

  Theorem intersection_missing D E :
    (exists x, obstruction D E x) <->
    counter B (fun _ y => y) Existence (intersect D E) (intersect D E).
  Proof.
    rewrite zero_query. split.
    - intros [x [[i [[b r] <-]] N]]. exists i. now repeat split.
    - intros [i [b [r N]]]. exists (visible i). split; [|exact N].
      exists i. now repeat split.
  Qed.

  Theorem realized_total {O : Type} (view : I -> Raw -> O) C :
    realizable C -> total B view C.
  Proof.
    rewrite total_iff. intros H i b r.
    assert (K : binding C (visible i) i) by now repeat split.
    destruct (H (visible i) (ex_intro _ i K)) as [y F].
    destruct (F i K) as [w [E _]]. now exists w.
  Qed.

  Theorem empty_obstructs C i :
    legal B C i -> ~ (exists w, ensures C i w) ->
    obstruction C C (visible i).
  Proof.
    intros L N. assert (K : binding C (visible i) i) by now split.
    split; [now exists i|]. intros [y H]. destruct (H i K) as [w [E _]].
    apply N. now exists w.
  Qed.

  Theorem disjoint_pair C i j :
    legal B C i -> legal B C j -> visible i = visible j ->
    (~ exists y, admits_output C projects i y /\ admits_output C projects j y) ->
    obstruction C C (visible i).
  Proof.
    intros L R V N. split; [exists i; now split|].
    intros [y H]. apply N. exists y. split; [apply (H i)|apply (H j)]; now split.
  Qed.

  Theorem forced_read C i j {Addr Value : Type}
      (read : Y -> Addr -> Value -> Prop) p v w :
    (forall y, functional (read y p)) ->
    legal B C i -> legal B C j -> visible i = visible j ->
    forces C projects read i p v -> forces C projects read j p w -> v <> w ->
    obstruction C C (visible i).
  Proof.
    intros F L R H A D N. apply (disjoint_pair L R H).
    intros [y [U V]]. exact (N (F y v w (A y U) (D y V))).
  Qed.

  (* Refining the domain can only enlarge an intersection, since it
     drops obligations. Refining the postcondition shrinks it. *)
  Theorem weaken D E D' E' :
    (forall i, legal B D' i -> legal B D i) ->
    (forall i, legal B D' i -> forall y,
       admits_output E projects i y -> admits_output E' projects i y) ->
    uniform D E -> uniform D' E'.
  Proof.
    intros H A F x [i [L V]].
    assert (X' : active D x) by (exists i; split; auto).
    destruct (F x X') as [y T]. exists y.
    intros j [K M]. apply (A j K). apply (T j). split; auto.
  Qed.

  Theorem strengthen_conflict D E D' E' x :
    (forall i, legal B D i -> legal B D' i) ->
    (forall i, legal B D i -> forall y,
       admits_output E' projects i y -> admits_output E projects i y) ->
    obstruction D E x -> obstruction D' E' x.
  Proof.
    intros H A [[i [L V]] N]. split.
    - exists i. split; auto.
    - intros [y F]. apply N. exists y. intros j [K M].
      apply (A j K). apply (F j). split; auto.
  Qed.

  Theorem intersection_bounds L C U :
    (forall i, legal B L i -> legal B C i) ->
    (forall i, legal B C i -> legal B U i) ->
    (forall i, legal B C i -> forall y,
       admits_output L projects i y -> admits_output C projects i y) ->
    (forall i, legal B C i -> forall y,
       admits_output C projects i y -> admits_output U projects i y) ->
    (uniform U L -> realizable C) /\
    (forall x, obstruction L U x -> obstruction C C x).
  Proof.
    intros A H T V. split; [exact (weaken H T)|].
    intro x. apply strengthen_conflict; [exact A|].
    intros i J. exact (V i (A i J)).
  Qed.

  (* Only those coordinates on which the visible outcome depends
     need to agree. Transfer can change any private post witnesses. *)
  Theorem determined_support {Key : Type} (key : I -> Key) C :
    (forall i j, legal B C i -> legal B C j ->
       visible i = visible j -> key i = key j) ->
    (forall i j, legal B C i -> legal B C j ->
       visible i = visible j -> key i = key j ->
       forall y, admits_output C projects i y -> admits_output C projects j y) ->
    (forall i, legal B C i -> exists y, admits_output C projects i y) ->
    realizable C.
  Proof.
    intros det move inhabit x [i [L V]]. destruct (inhabit i L) as [y H].
    exists y. intros j [R W]. assert (E : visible i = visible j) by congruence.
    exact (move i j L R E (det i j L R E) y H).
  Qed.

  Theorem total_on_keys {Key : Type} (key : I -> Key) C (view : I -> Raw -> Y) :
    (forall i w y, projects i w y <-> view i w = y) ->
    (forall i j, legal B C i -> legal B C j ->
       visible i = visible j -> key i = key j) ->
    (forall i j, legal B C i -> legal B C j ->
       visible i = visible j -> key i = key j ->
       forall y, fiber view C i y -> fiber view C j y) ->
    (realizable C <-> total B view C).
  Proof.
    intros exact_view det move. split; [apply realized_total|].
    intro T.
    assert (F : forall i y, admits_output C projects i y <-> fiber view C i y).
    { intros i y. unfold admits_output, fiber. now setoid_rewrite exact_view. }
    apply (determined_support key det).
    - intros i j L R V E y. rewrite !F. now apply move.
    - intros i L. destruct (T i L) as [y G]. exists y. now apply F.
  Qed.

  (* A family of constructors can depend on the concrete entry so
     long as one choice at the representative transfers to every
     binding of that same physical input. *)
  Theorem uniform_cover {Plan : Type} (plans : list Plan)
      (guard : Plan -> I -> Prop) (makes : Plan -> I -> Y -> Prop) C :
    (forall i, legal B C i -> exists p, In p plans /\ guard p i) ->
    (forall p i, In p plans -> legal B C i -> guard p i -> exists y, makes p i y) ->
    (forall p i j y, In p plans -> legal B C i -> legal B C j ->
       guard p i -> visible i = visible j -> makes p i y ->
       admits_output C projects j y) ->
    realizable C.
  Proof.
    intros H M T x [i [L V]]. destruct (H i L) as [p [P G]].
    destruct (M p i P L G) as [y W]. exists y. intros j [R U].
    apply (T p i j y P L R G); congruence.
  Qed.

  (* All bindings may choose different plans and local witnesses, if
     the produced output only depends on the shared visible input. *)
  Theorem common_strategy C (choose : X -> Y) :
    (forall i, legal B C i -> admits_output C projects i (choose (visible i))) ->
    realizable C.
  Proof.
    intros H x _. exists (choose x). intros i [L <-]. now apply H.
  Qed.

  Definition pairwise C :=
    forall i j, legal B C i -> legal B C j -> visible i = visible j ->
      exists y, admits_output C projects i y /\ admits_output C projects j y.

  Theorem common_pairwise C : realizable C -> pairwise C.
  Proof.
    intros R i j L M E. assert (K : binding C (visible j) i) by now split.
    destruct (R _ (ex_intro _ i K)) as [y H]. exists y.
    split; [now apply (H i)|apply (H j); now split].
  Qed.

  (* One singleton in each visible class suffices for the converse.
     Pointwise uniqueness alone still needs the overlap test. *)
  Theorem singleton_anchor C :
    (forall x, active C x ->
       exists i, binding C x i /\ functional (admits_output C projects i)) ->
    (pairwise C <-> realizable C).
  Proof.
    intros A. split; [|apply common_pairwise].
    intros H x X'. destruct (A x X') as [i [[L V] F]].
    destruct (H i i L L eq_refl) as [y [U _]]. exists y.
    intros j [R W]. destruct (H i j L R (eq_trans V (eq_sym W))) as [z [T G]].
    now rewrite (F y z U T).
  Qed.
End Common.

(* At a fixed machine input, each validation failure supplies a legal
   binding. Retain it in the certificate and eliminate every candidate
   that violates its postcondition. The binding space can be infinite.
   Termination depends only on the number of proposed outputs. *)
Section Elimination.
  Context {I Y : Type}.
  Variable accepts : I -> Y -> bool.
  Variable validate : Y -> option I.

  Fixpoint refine (fuel : nat) (ys : list Y) : option Y * list I :=
    match fuel, ys with
    | S n, y :: rest =>
        match validate y with
        | None => (Some y, [])
        | Some i =>
            let '(answer, bad) := refine n (filter (accepts i) rest) in
            (answer, i :: bad)
        end
    | _, _ => (None, [])
    end.
  Definition solve ys := refine (length ys) ys.

  Variable row : I -> Prop.
  Variable allows : I -> Y -> Prop.
  Definition passes y := forall i, row i -> allows i y.
  Definition valid_checker :=
    forall y, match validate y with
    | None => passes y
    | Some i => row i /\ ~ allows i y
    end.
  Definition prunes_soundly :=
    forall i y, row i -> allows i y -> accepts i y = true.
  Definition rejects (bad : list I) y :=
    exists i, In i bad /\ ~ allows i y.
  Definition explains (ys : list Y) (out : option Y * list I) :=
    let '(answer, bad) := out in
    length bad <= length ys /\ (forall i, In i bad -> row i) /\
    match answer with
    | Some y => In y ys /\ passes y
    | None => forall y, In y ys -> rejects bad y
    end.

  Lemma refine_spec :
    valid_checker -> prunes_soundly ->
    forall n ys, length ys <= n -> explains ys (refine n ys).
  Proof.
    intros V P. induction n as [|n IH]; intros [|y ys] H;
      cbn [length] in H; try lia; try (cbn; intuition auto).
    cbn [refine]. specialize (V y). destruct (validate y) as [i|].
    2: { cbn [explains]. split; [apply Nat.le_0_l|].
         split; [intros j H0; inversion H0|]. split; [now left|exact V]. }
    destruct V as [L N].
    pose proof (filter_length_le (accepts i) ys) as S.
    specialize (IH (filter (accepts i) ys) ltac:(lia)).
    destruct (refine n (filter (accepts i) ys)) as [answer bad].
    destruct IH as [size [bound cert]].
    cbn [explains]. split; [simpl; lia|]. split.
    - intros j [<-|M]; auto.
    - destruct answer as [a|].
      + destruct cert as [A G]. apply filter_In in A as [A _]. split; auto. now right.
      + intros z [<-|M]; [exists i; split; [now left|exact N]|].
        destruct (accepts i z) eqn:E.
        * destruct (cert z) as [j [J K]]; [apply filter_In; now split|].
          exists j. split; [now right|exact K].
        * exists i. split; [now left|]. intro T. now rewrite (P i z L T) in E.
  Qed.

  Theorem solve_spec ys :
    valid_checker -> prunes_soundly -> explains ys (solve ys).
  Proof. intros V P. exact (refine_spec V P ys (le_n _)). Qed.

  Definition exhaustive (ys : list Y) := forall y, passes y -> In y ys.

  Theorem anchor_complete ys i :
    row i -> (forall y, allows i y -> In y ys) -> exhaustive ys.
  Proof. intros L A y U. apply A, U, L. Qed.

  (* A finite core is enough for refutation. It may be smaller than
     the cases visited by the checker and need not contain all rows. *)
  Theorem replay_eliminations ys bad :
    exhaustive ys ->
    (forall i, In i bad -> row i) ->
    (forall y, In y ys -> rejects bad y) ->
    ~ exists y, passes y.
  Proof.
    intros A K R [y H]. destruct (R y (A y H)) as [i [M N]].
    exact (N (H i (K i M))).
  Qed.

  Theorem elimination_decides ys :
    valid_checker -> prunes_soundly -> exhaustive ys ->
    match fst (solve ys) with
    | Some y => passes y
    | None => ~ exists y, passes y
    end.
  Proof.
    intros V P A. pose proof (solve_spec ys V P) as H.
    destruct (solve ys) as [[y|] bad]; cbn [fst] in *; destruct H as [_ [K R]].
    - exact (proj2 R).
    - exact (replay_eliminations A K R).
  Qed.

  Theorem finite_core ys :
    valid_checker -> prunes_soundly -> exhaustive ys ->
    (~ exists y, passes y) <->
    exists bad, length bad <= length ys /\
      (forall i, In i bad -> row i) /\ (forall y, In y ys -> rejects bad y).
  Proof.
    intros V P A. split.
    - intro N. pose proof (solve_spec ys V P) as H.
      destruct (solve ys) as [[y|] bad].
      + exfalso. apply N. exists y. exact (proj2 (proj2 (proj2 H))).
      + now exists bad.
    - intros [bad [_ [K R]]]. exact (replay_eliminations A K R).
  Qed.
End Elimination.

(* An executable universal checker when the hidden rows are finite.
   It suffices to enumerate a subset with the same intersection. *)
Section Validation.
  Context {I Y : Type}.
  Variable accepts : I -> Y -> bool.
  Variable row : I -> Prop.
  Variable allows : I -> Y -> Prop.
  Variable rows : list I.

  Definition challenge y := find (fun i => negb (accepts i y)) rows.

  Theorem challenge_correct :
    (forall i, In i rows -> row i) ->
    (forall y, (forall i, In i rows -> allows i y) -> passes row allows y) ->
    (forall i y, row i -> (accepts i y = true <-> allows i y)) ->
    valid_checker challenge row allows /\ prunes_soundly accepts row allows.
  Proof.
    intros L T A. split.
    - intro y. unfold challenge. destruct (find _ rows) as [i|] eqn:F.
      + apply find_some in F as [M N]. split; [auto|].
        intro H. now rewrite (proj2 (A i y (L i M)) H) in N.
      + apply T. intros i M. apply (A i y (L i M)).
        pose proof (find_none _ _ F i M) as N. now apply negb_false_iff.
    - intros i y R. now apply A.
  Qed.
End Validation.

(* Scan representatives of visible inputs. On failure extract a finite
   obstruction at the returned input. A successful scan additionally
   requires coverage of all active classes. *)
Section Decision.
  Context {Args Logic Before Raw X Y : Type}.
  Local Notation I := (entry Args Logic Before).
  Variable B : I -> Prop.
  Variable visible : I -> X.
  Variable projects : I -> Raw -> Y -> Prop.
  Variable C : @contract Args Logic Before Raw.
  Local Notation accepted := (admits_output C projects).
  Local Notation rows := (binding B visible C).
  Local Notation meet := (intersect B visible projects C C).
  Variable reps : list I.
  Variable candidates : X -> list Y.
  Variable accepts : I -> Y -> bool.
  Variable validate : X -> Y -> option I.
  Definition run_class x := solve accepts (validate x) (candidates x).
  Definition answer i := fst (run_class (visible i)).
  Definition scan_classes := first_missing reps answer.

  Hypothesis accurate : forall i, In i reps -> legal B C i /\
    valid_checker (validate (visible i)) (rows (visible i)) accepted /\
    prunes_soundly accepts (rows (visible i)) accepted /\
    exhaustive (rows (visible i)) accepted (candidates (visible i)).

  Lemma intersection_answers i : In i reps ->
    legal B meet i /\ answers_one meet i (answer i).
  Proof.
    intro H. destruct (accurate i H) as [L [V [P A]]]. split; [exact L|].
    unfold answer, run_class, answers_one.
    pose proof (elimination_decides V P A) as E.
    destruct (fst (solve _ _ _)); exact E.
  Qed.

  Theorem scan_conflict i : scan_classes = Some i ->
    let x := visible i in let bad := snd (run_class x) in
    obstruction B visible projects C C x /\
    length bad <= length (candidates x) /\
    (forall j, In j bad -> rows x j) /\
    (forall y, In y (candidates x) -> rejects accepted bad y).
  Proof.
    intro H. unfold scan_classes, first_missing in H.
    apply find_some in H as [M F]. destruct (accurate i M) as [L [V [P A]]].
    pose proof (solve_spec (candidates (visible i)) V P) as E.
    change (explains (rows (visible i)) accepted
             (candidates (visible i)) (run_class (visible i))) in E.
    unfold answer in F.
    destruct (run_class (visible i)) as [[y|] bad] eqn:R; [discriminate|].
    cbn [snd]. rewrite R. split; [|exact E]. split.
    - exists i. now split.
    - destruct E as [_ [K D]]. exact (replay_eliminations A K D).
  Qed.

  Hypothesis coverage : forall i, legal B C i ->
      exists j, In j reps /\ visible j = visible i.

  Theorem scan_success :
    scan_classes = None <-> realizable B visible projects C.
  Proof.
    unfold realizable. rewrite intersection_total, total_iff.
    assert (H : forall i, legal B meet i ->
       exists j, In j reps /\
       ((exists y, ensures meet j y) -> exists y, ensures meet i y)).
    { intros i L. destruct (coverage L) as [j [M E]]. exists j.
      split; [exact M|]. cbn [intersect ensures]. now rewrite E. }
    unfold scan_classes.
    rewrite (first_missing_spec meet reps answer intersection_answers H).
    split; [intros R i b r; now apply R|intros R i [b r]; auto].
  Qed.

  Theorem scan_failure :
    (exists i, scan_classes = Some i) <->
    exists x, obstruction B visible projects C C x.
  Proof.
    split.
    - intros [i H]. exists (visible i). exact (proj1 (scan_conflict H)).
    - intros [x N]. destruct scan_classes as [i|] eqn:H; [now exists i|].
      exfalso. exact (obstruction_refutes N (proj1 scan_success H)).
  Qed.

  Theorem decide_realizability :
    {i : I | obstruction B visible projects C C (visible i)} +
    {realizable B visible projects C}.
  Proof.
    destruct scan_classes as [i|] eqn:H.
    - left. exists i. exact (proj1 (scan_conflict H)).
    - right. now apply scan_success.
  Defined.
End Decision.

(* Pointwise existence, even paired with uniqueness, is insufficient.
   The private post witness in the second example varies by binding.
   A common observation need not have a common witness. *)
Module Examples.
Section Singleton.
  Local Notation I := (entry unit bool unit).
  Local Notation Ctr := (@contract unit bool unit bool).
  Definition hidden b := @Build_entry unit bool unit tt b tt.
  Definition any_input (_ : I) := True.
  Definition erased (_ : I) := tt.
  Definition echo : Ctr :=
    {| requires := any_input; ensures := fun i w => w = logical i |}.
  Definition reveal (_ : I) (w y : bool) := w = y.

  Theorem pointwise_singletons :
    exactly_one any_input (fun _ y => y) echo /\
    ~ realizable any_input erased reveal echo.
  Proof.
    split.
    - apply exactly_one_iff. split.
      + apply total_iff. intros i _ _. now exists (logical i).
      + apply deterministic_iff. intros i _ _ u v. cbn [echo ensures]. congruence.
    - apply (obstruction_refutes (x:=tt)).
      apply (@disjoint_pair unit bool unit bool unit bool any_input erased
               reveal echo (hidden true) (hidden false));
        try now repeat split.
      intros [y [[u [U V]] [v [W Z']]]].
      cbn [ensures echo hidden logical reveal] in *. congruence.
  Qed.

  Theorem private_witnesses :
    realizable any_input erased (fun _ _ y => y = false) echo /\
    ~ (exists w, forall i, legal any_input echo i -> ensures echo i w).
  Proof.
    split.
    - intros x _. exists false. intros i _. now exists (logical i).
    - intros [w H].
      assert (L : w = true) by exact (H (hidden true) (conj Logic.I Logic.I)).
      assert (R : w = false) by exact (H (hidden false) (conj Logic.I Logic.I)).
      congruence.
  Qed.
End Singleton.

(* Every pair of these three output sets overlaps. Their intersection
   is empty, so checking only pairs cannot decide realizability. *)
Section Triangle.
  Inductive tag := A | B | C.
  Local Notation E := (entry unit tag unit).
  Definition row_of t := @Build_entry unit tag unit tt t tt.
  Definition full (_ : E) := True.
  Definition forget (_ : E) := tt.
  Definition see (_ : E) (w y : tag) := w = y.
  Definition omit : @contract unit tag unit tag :=
    {| requires := full; ensures := fun i w => w <> logical i |}.

  Lemma another a b : exists c : tag, c <> a /\ c <> b.
  Proof.
    destruct a,b; first [exists A; split; discriminate
                        |exists B; split; discriminate
                        |exists C; split; discriminate].
  Qed.

  Theorem pairwise_insufficient :
    pairwise full forget see omit /\ ~ realizable full forget see omit.
  Proof.
    split.
    - intros i j _ _ _. destruct (another (logical i) (logical j)) as [c [U V]].
      exists c. split; now exists c.
    - intros R. assert (H : active full forget omit tt).
      { exists (row_of A). now repeat split. }
      destruct (R tt H) as [y G].
      assert (K : binding full forget omit tt (row_of y)) by now repeat split.
      destruct (G _ K) as [w [M N]]. exact (M N).
  Qed.

  Definition differs i (z : tag) :=
    match logical (i : E), z with
    | A,A | B,B | C,C => false
    | _,_ => true
    end.

  Theorem three_eliminations :
    solve differs (fun y => Some (row_of y)) [A;B;C] =
    (None, [row_of A;row_of B;row_of C]).
  Proof. reflexivity. Qed.
End Triangle.
End Examples.

(* A physical sequence admits a common output under a weaker condition
   than a total preorder. Ties may fail to be transitive. The comparator
   only needs to obey these laws on the valid elements of this input. *)
Section Comparison.
  Context {Elt : Type}.
  Variable valid : Elt -> Prop.
  Variable cmp : Elt -> Elt -> Z.
  Definition before x y := (cmp x y <= 0)%Z.
  Hypothesis flip : forall x y, valid x -> valid y ->
    (cmp x y > 0)%Z -> (cmp y x < 0)%Z.

  Theorem pivot_witness p xs :
    valid p -> Forall valid xs ->
    exists ls rs, Permutation (p :: xs) (ls ++ p :: rs) /\
      Forall (fun x => before x p) ls /\
      Forall (fun x => (cmp x p > 0 /\ cmp p x < 0)%Z) rs.
  Proof.
    intros V H.
    assert (S : exists ls rs, Permutation xs (ls ++ rs) /\
      Forall (fun x => before x p) ls /\
      Forall (fun x => (cmp x p > 0 /\ cmp p x < 0)%Z) rs).
    { induction H as [|x xs U R [ls [rs [P [L G]]]]].
      - exists [],[]. repeat split; constructor.
      - destruct (Z_le_gt_dec (cmp x p) 0) as [A|A].
        + exists (x :: ls),rs. split; [now apply perm_skip|].
          split; [now constructor|exact G].
        + exists ls,(x :: rs). split; [now apply Permutation_cons_app|].
          split; [exact L|]. constructor; [now split; auto|exact G]. }
    destruct S as [ls [rs [P F]]]. exists ls,rs.
    split; [now apply Permutation_cons_app|exact F].
  Qed.

  Hypothesis right_strict : forall x y z,
    valid x -> valid y -> valid z ->
    before x y -> (cmp y z < 0)%Z -> before x z.

  Lemma front_comparison x a xs :
    valid x -> valid a -> Forall valid xs -> Forall (before a) xs ->
    before a x \/ Forall (before x) (a :: xs).
  Proof.
    intros X A V R.
    destruct (Z_le_gt_dec (cmp a x) 0) as [L|L]; [now left|right].
    assert (T : (cmp x a < 0)%Z) by now apply flip.
    constructor; [unfold before; lia|]. apply Forall_forall. intros z M.
    destruct (Z_le_gt_dec (cmp x z) 0) as [E|E]; [exact E|].
    assert (D : valid z) by exact (proj1 (Forall_forall _ _) V z M).
    pose proof (right_strict A D X (proj1 (Forall_forall _ _) R z M)
      (flip X D E)) as K. unfold before in *. lia.
  Qed.

  Lemma insert_valid x xs :
    valid x -> Forall valid xs -> StronglySorted before xs ->
    exists ys, Permutation (x :: xs) ys /\ StronglySorted before ys.
  Proof.
    intros X V H. induction H as [|a xs S IH R].
    - exists [x]. split; [reflexivity|repeat constructor].
    - inversion V as [|? ? A W]; subst.
      destruct (front_comparison X A W R) as [G|G].
      + destruct (IH W) as [ys [P K]]. exists (a :: ys). split.
        * eapply Permutation_trans; [apply perm_swap|now apply perm_skip].
        * constructor; [exact K|]. eapply Permutation_Forall; [exact P|].
          now constructor.
      + exists (x :: a :: xs). split; [reflexivity|].
        constructor; [now constructor|exact G].
  Qed.

  Theorem sorted_witness xs :
    Forall valid xs ->
    exists ys, Permutation xs ys /\ StronglySorted before ys.
  Proof.
    induction 1 as [|x xs X V [ys [P H]]].
    - exists []. split; constructor.
    - destruct (insert_valid X (Permutation_Forall P V) H) as [zs [Q S]].
      exists zs. split; [|exact S]. eapply Permutation_trans; [|exact Q].
      now apply perm_skip.
  Qed.
End Comparison.

(* Normalize the solution of a linear relation before packing scalar
   output cells. The coefficient proof uses a bound on the inputs only.
   It does not assume an implementation of the extended Euclidean algorithm. *)
From Coq Require Import Znumtheory.
Section Linear.
  Local Open Scope Z_scope.

  Lemma positive_coefficients a b :
    0 < a -> 0 < b ->
    exists x y, a*x + b*y = Z.gcd a b /\
      Z.abs x <= b / Z.gcd a b /\ Z.abs y <= a / Z.gcd a b.
  Proof.
    intros A B. set (d := Z.gcd a b).
    assert (D : 0 < d).
    { pose proof (Z.gcd_nonneg a b).
      assert (Z.gcd a b <> 0) by (rewrite Z.gcd_eq_0; lia).
      unfold d. lia. }
    set (m := a/d). set (n := b/d).
    assert (M : a = d*m).
    { destruct (Z.gcd_divide_l a b) as [k K]. fold d in K.
      unfold m. rewrite K, Z.div_mul by lia. ring. }
    assert (N : b = d*n).
    { destruct (Z.gcd_divide_r a b) as [k K]. fold d in K.
      unfold n. rewrite K, Z.div_mul by lia. ring. }
    assert (M' : 0 < m) by nia. assert (N' : 0 < n) by nia.
    destruct (Zis_gcd_bezout _ _ _ (Zgcd_is_gcd a b)) as [u v E].
    fold d in E.
    assert (K : m*u + n*v = 1).
    { apply (Z.mul_reg_l _ _ d); [lia|]. rewrite M,N in E. nia. }
    pose proof (Z.mod_pos_bound u n N') as R.
    set (x := u mod n) in *.
    set (y := v + (u/n)*m).
    assert (F : m*x + n*y = 1).
    { unfold x, y. rewrite (Z.div_mod u n ltac:(lia)) in K at 1. nia. }
    exists x,y. split.
    - rewrite M,N. nia.
    - rewrite !Z.abs_le. split; nia.
  Qed.

  Lemma sign_bound a : Z.abs (Z.sgn a) <= 1.
  Proof. destruct a; cbn; lia. Qed.

  Theorem bounded_bezout a b :
    b <> 0 -> Z.rem a b <> 0 ->
    exists x y, a*x + b*y = Z.gcd a b /\
      Z.abs x <= Z.abs b / Z.gcd a b /\
      Z.abs y <= Z.abs a / Z.gcd a b.
  Proof.
    intros B R.
    assert (A : a <> 0) by (intro H; subst; now apply R, Z.rem_0_l).
    destruct (@positive_coefficients (Z.abs a) (Z.abs b)
      (proj2 (Z.abs_pos _) A) (proj2 (Z.abs_pos _) B)) as [x [y E]].
    rewrite Z.gcd_abs_l, Z.gcd_abs_r in E. destruct E as [K [X' Y']].
    exists (Z.sgn a * x),(Z.sgn b * y). split.
    - now rewrite !Z.mul_assoc, !Z.sgn_abs.
    - rewrite !Z.abs_mul.
      pose proof (sign_bound a). pose proof (sign_bound b).
      pose proof (Z.abs_nonneg x). pose proof (Z.abs_nonneg y). split; nia.
  Qed.

  Lemma gcd_divisible a b :
    b <> 0 -> Z.rem a b = 0 -> Z.gcd a b = Z.abs b.
  Proof.
    intros B H. apply (Z.rem_divide _ _ B) in H. apply Z.gcd_unique.
    - apply Z.abs_nonneg.
    - now apply Z.divide_abs_l.
    - apply Z.divide_abs_l. apply Z.divide_refl.
    - intros q _ G. now apply Z.divide_abs_r.
  Qed.

  Theorem coefficient_branches a b :
    exists x y, a*x + b*y = Z.gcd a b /\
      ((b = 0 /\ Z.abs x <= 1 /\ y = 0) \/
       (b <> 0 /\ Z.rem a b = 0 /\ x = 0 /\ Z.abs y <= 1) \/
       (b <> 0 /\ Z.rem a b <> 0 /\
        Z.abs x <= Z.abs b / Z.gcd a b /\ Z.abs y <= Z.abs a / Z.gcd a b)).
  Proof.
    destruct (Z.eq_dec b 0) as [->|B].
    - exists (Z.sgn a),0. split.
      + rewrite Z.sgn_abs, Z.gcd_0_r. lia.
      + left. repeat split. apply sign_bound.
    - destruct (Z.eq_dec (Z.rem a b) 0) as [R|R].
      + exists 0,(Z.sgn b). split.
        * rewrite Z.sgn_abs, (@gcd_divisible a b B R). lia.
        * right. left. repeat split; auto using sign_bound.
      + destruct (@bounded_bezout a b B R) as [x [y [E D]]].
        exists x,y. split; [exact E|]. right. right. auto.
  Qed.

  (* On this branch both quotient conventions coincide. *)
  Lemma positive_division n d limit :
    0 < d -> Z.abs n <= limit ->
    Z.abs n ÷ d = Z.abs n / d /\ Z.abs n / d <= limit.
  Proof.
    intros D N. pose proof (Z.abs_nonneg n). split.
    - now apply Z.quot_div_nonneg.
    - apply Z.div_le_upper_bound; nia.
  Qed.

  Theorem representable_coefficients a b limit :
    1 <= limit -> Z.abs a <= limit -> Z.abs b <= limit ->
    0 <= Z.gcd a b <= limit /\
    exists x y, a*x + b*y = Z.gcd a b /\
      Z.abs x <= limit /\ Z.abs y <= limit /\
      ((b = 0 /\ Z.abs x <= 1 /\ y = 0) \/
       (b <> 0 /\ Z.rem a b = 0 /\ x = 0 /\ Z.abs y <= 1) \/
       (b <> 0 /\ Z.rem a b <> 0 /\
        Z.abs x <= Z.abs b ÷ Z.gcd a b /\ Z.abs y <= Z.abs a ÷ Z.gcd a b)).
  Proof.
    intros K A B. pose proof (Z.gcd_nonneg a b) as D.
    split.
    - split; [exact D|]. destruct (Z.eq_dec b 0) as [->|N].
      + now rewrite Z.gcd_0_r.
      + eapply Z.le_trans; [|exact B].
        apply Z.divide_pos_le; [now apply Z.abs_pos|].
        apply Z.divide_abs_r. apply Z.gcd_divide_r.
    - destruct (coefficient_branches a b) as [x [y [E F]]].
      exists x,y. split; [exact E|].
      destruct F as [[H [X Y]]|[[H [R [X Y]]]|[H [R [X Y]]]]].
      + subst. cbn. intuition lia.
      + subst. cbn. intuition lia.
      + assert (P : 0 < Z.gcd a b).
        { assert (Z.gcd a b <> 0) by (rewrite Z.gcd_eq_0; tauto). lia. }
        destruct (@positive_division b _ limit P B) as [U V].
        destruct (@positive_division a _ limit P A) as [W T].
        rewrite U,W. intuition lia.
  Qed.
End Linear.

(* The graph test reads every source address in a proposed vector of
   equal length. -2 marks absence, a value excluded for source bytes.
   The target has no validity hypothesis other than distinct addresses. *)
Section Graphs.
  Local Open Scope Z_scope.
  Local Notation Graph := (QCPSpatial.graph Z).

  Fixpoint read_graph (g : Graph) p default :=
    match g with
    | [] => default
    | (q,b)::rest => read_graph rest p (if Z.eq_dec q p then b else default)
    end.

  Lemma read_graph_spec g p b d :
    NoDup (map fst g) ->
    (read_graph g p d = b <->
      In (p,b) g \/ (~ In p (map fst g) /\ d = b)).
  Proof.
    revert d. induction g as [|[q v] rest IH]; intros d D.
    - cbn. tauto.
    - cbn [map fst] in D. inversion D as [|? ? N F]; subst.
      cbn [read_graph In map fst]. rewrite IH by exact F.
      destruct (Z.eq_dec q p) as [->|E].
      + split.
        * intros [H|[_ R]]; [now left; right|]. left. left. now subst.
        * intros [[H|H]|[H _]]; [right; split; congruence|now left|].
          exfalso. apply H. now left.
      + assert ((q,v) <> (p,b)) by congruence. tauto.
  Qed.

  Definition graph_test (g f : Graph) :=
    length g = length f /\ NoDup (map fst f) /\
    forall p b, In (p,b) g -> read_graph f p (-2) = b.

  Theorem graph_permutation g f :
    NoDup (map fst g) -> (forall p b, In (p,b) g -> b <> -2) ->
    (graph_test g f <-> Permutation g f).
  Proof.
    intros D K. split.
    - intros [E [N H]]. apply NoDup_Permutation_bis.
      + exact (NoDup_map_inv _ _ D).
      + lia.
      + intros [p b] M. destruct (proj1 (read_graph_spec f p b (-2) N) (H p b M))
          as [A|[_ T]]; [exact A|]. exfalso. apply (K p b M). now symmetry.
    - intro P. assert (F : NoDup (map fst f)).
      { eapply Permutation_NoDup; [exact (Permutation_map fst P)|exact D]. }
      split; [now apply Permutation_length|]. split; [exact F|].
      intros p b H. apply read_graph_spec; [exact F|]. left.
      exact (Permutation_in _ P H).
  Qed.

  Theorem graph_physical g f h k :
    QCPSpatial.exact h g -> QCPSpatial.exact k f ->
    NoDup (map fst g) -> NoDup (map fst f) ->
    (forall p b, In (p,b) g -> b <> -2) ->
    (graph_test g f <-> forall p, h p = k p).
  Proof.
    intros H K D F V. rewrite (graph_permutation g f D V). split.
    - intros P p. destruct (h p) as [v|] eqn:E.
      + symmetry. apply K. exact (Permutation_in _ P (proj1 (H p v) E)).
      + destruct (k p) as [v|] eqn:T; [|reflexivity].
        assert (h p = Some v).
        { apply H. exact (Permutation_in _ (Permutation_sym P) (proj1 (K p v) T)). }
        congruence.
    - intro A. apply NoDup_Permutation.
      + exact (NoDup_map_inv _ _ D).
      + exact (NoDup_map_inv _ _ F).
      + intros [p b]. now rewrite <- (H p b), <- (K p b), A.
  Qed.
End Graphs.

(* A link observation is the value of the single successor slot owned
   at a node. All other resources are in the untouched frame. A payload
   interpretation can depend on that frame and the node's address. It
   cannot inspect changed links. The same rewiring works for every such
   interpretation, even if the payload at a node is not unique. *)
Section Spine.
  Local Notation Links := (Z -> option Z).
  Local Open Scope Z_scope.

  Fixpoint wired (h : Links) (ps : list Z) :=
    match ps with
    | [] => True
    | p :: rest => h p = Some (hd 0 rest) /\ wired h rest
    end.

  Definition route h p ps :=
    hd 0 ps = p /\ Forall (fun q => q <> 0) ps /\ NoDup ps /\ wired h ps.

  Lemma route_functional h p : functional (route h p).
  Proof.
    intros xs. revert p. induction xs as [|a xs IH];
      intros p [|b ys] [X [V [D W]]] [Y [F [N R]]]; cbn [hd wired] in *.
    - reflexivity.
    - inversion F; congruence.
    - inversion V; congruence.
    - subst p. subst b.
      destruct W as [U W]. destruct R as [T R]. f_equal.
      apply (IH (hd 0 xs)).
      + split; [reflexivity|]. inversion V. inversion D. auto.
      + split; [congruence|]. inversion F. inversion N. auto.
  Qed.

  Fixpoint rewire (h : Links) ps :=
    match ps with
    | [] => h
    | p :: rest => rewire
        (fun q => if Z.eq_dec q p then Some (hd 0 rest) else h q) rest
    end.

  Lemma outside_route h ps p : ~ In p ps -> rewire h ps p = h p.
  Proof.
    revert h. induction ps as [|a ps IH]; intros h N; [reflexivity|].
    cbn [rewire]. rewrite IH by (intro H; apply N; now right).
    destruct (Z.eq_dec p a); [exfalso; apply N; left; congruence|reflexivity].
  Qed.

  Lemma has_links h ps : NoDup ps -> wired (rewire h ps) ps.
  Proof.
    intros D. revert h. induction D as [|p ps N D IH]; intro h; [exact I|].
    cbn [wired rewire]. split; [|apply IH].
    rewrite outside_route by exact N. destruct (Z.eq_dec p p); congruence.
  Qed.

  Lemma reverse_payloads {A : Type} (P : Z -> A -> Prop) ps xs :
    Forall2 P ps xs -> Forall2 P (rev ps) (rev xs).
  Proof.
    induction 1; cbn [rev]; [constructor|].
    apply Forall2_app; [assumption|]. now repeat constructor.
  Qed.

  Theorem shared_reversal h p :
    (exists ps, route h p ps) ->
    exists q k, forall ps, route h p ps ->
      route k q (rev ps) /\
      (forall r, ~ In r ps -> k r = h r) /\
      (forall (A Frame : Type) (f : Frame) (payload : Frame -> Z -> A -> Prop) xs,
        Forall2 (payload f) ps xs -> Forall2 (payload f) (rev ps) (rev xs)).
  Proof.
    intros [ps H]. exists (hd 0 (rev ps)),(rewire h (rev ps)).
    intros rs R. rewrite <- (route_functional H R).
    destruct H as [_ [V [D _]]]. split.
    - split; [reflexivity|]. split; [now apply Forall_rev|].
      split; [now apply NoDup_rev|]. apply has_links. now apply NoDup_rev.
    - split.
      + intros r N. apply outside_route. now rewrite <- in_rev.
      + intros A Frame f payload xs. apply reverse_payloads.
  Qed.
End Spine.
