From Coq Require Import List Bool Sorting.Permutation.
Require Import ContractBounds.
Import ListNotations.
Set Implicit Arguments.

(* A fiber contains observations only. Raw postcondition witnesses are
   projected before counting. Saturation at two is enough for all three
   questions and requires just one comparison with the first observation
   per remaining element. *)
Inductive count := Zero | One | Many.
Inductive test := Existence | Uniqueness | Both.

Section Fibers.
  Context {Y : Type}.

  Definition inhabited_by (P : Y -> Prop) := exists y, P y.
  Definition functional (P : Y -> Prop) := forall y z, P y -> P z -> y = z.
  Definition singleton (P : Y -> Prop) := exists y, P y /\ forall z, P z -> y = z.
  Definition multiple (P : Y -> Prop) := exists y z, P y /\ P z /\ y <> z.

  Definition has_count (P : Y -> Prop) c :=
    match c with
    | Zero => ~ inhabited_by P
    | One => singleton P
    | Many => multiple P
    end.

  Definition satisfies t (P : Y -> Prop) :=
    match t with
    | Existence => inhabited_by P
    | Uniqueness => functional P
    | Both => singleton P
    end.

  Definition violates t (P : Y -> Prop) :=
    match t with
    | Existence => ~ inhabited_by P
    | Uniqueness => multiple P
    | Both => ~ inhabited_by P \/ multiple P
    end.

  Lemma singleton_iff P : singleton P <-> inhabited_by P /\ functional P.
  Proof.
    split.
    - intros [y [H U]]. split; [now exists y|].
      intros a b A B. now rewrite <- (U a A), <- (U b B).
    - intros [[y H] F]. exists y. split; [exact H|]. exact (fun z => F y z H).
  Qed.

  Lemma multiple_inhabited P : multiple P -> inhabited_by P.
  Proof. intros [x [y [H _]]]. now exists x. Qed.

  Lemma multiple_conflict P : functional P -> multiple P -> False.
  Proof. intros F [x [y [H [K N]]]]. exact (N (F x y H K)). Qed.

  Lemma empty_functional P : ~ inhabited_by P -> functional P.
  Proof. intros E x y X _. exfalso. apply E. now exists x. Qed.

  Lemma excludes t P : satisfies t P -> violates t P -> False.
  Proof.
    destruct t; cbn [satisfies violates]; [tauto|apply multiple_conflict|].
    rewrite singleton_iff. intros [I F] [E|M]; [contradiction|].
    exact (multiple_conflict F M).
  Qed.

  Lemma count_unique P c d : has_count P c -> has_count P d -> c = d.
  Proof.
    destruct c,d; cbn [has_count]; intros A B; try reflexivity; exfalso;
      try rewrite singleton_iff in A; try rewrite singleton_iff in B;
      intuition eauto using multiple_conflict, multiple_inhabited.
  Qed.

  (* A representative may have more observations than a represented input.
     Each represented fiber is the image of its representative under a
     total map on observations. The map may depend on the whole input. *)
  Definition image_of (P Q : Y -> Prop) :=
    exists f : Y -> Y, (forall y, P y -> Q (f y)) /\
                       (forall z, Q z -> exists y, P y /\ f y = z).

  Lemma image_refl P : image_of P P.
  Proof.
    exists (fun y => y). split; [auto|]. intros z H. now exists z.
  Qed.

  Lemma transport_test t P Q : image_of P Q -> satisfies t P -> satisfies t Q.
  Proof.
    intros [f [A B]].
    assert (I : inhabited_by P -> inhabited_by Q)
      by (intros [y H]; exists (f y); now apply A).
    assert (F : functional P -> functional Q).
    { intros U z w H K. destruct (B z H) as [x [X <-]].
      destruct (B w K) as [y [Y' <-]]. now rewrite (U x y X Y'). }
    destruct t; cbn [satisfies]; [exact I|exact F|]. rewrite !singleton_iff. tauto.
  Qed.

  Variable eq_dec : forall x y : Y, {x = y} + {x <> y}.
  Definition different x y := if eq_dec x y then false else true.
  Definition classify (ys : list Y) :=
    match ys with
    | [] => Zero
    | x :: xs => match find (different x) xs with Some _ => Many | None => One end
    end.

  Definition enumerates (P : Y -> Prop) ys := forall y, In y ys <-> P y.

  Lemma classify_enumeration P ys : enumerates P ys -> has_count P (classify ys).
  Proof.
    intros H. destruct ys as [|x xs].
    - intros [y Hy]. apply H in Hy. contradiction.
    - assert (X : P x) by (apply H; left; reflexivity).
      cbn [classify]. destruct (find (different x) xs) as [y|] eqn:E.
      + apply find_some in E as [Hin D]. exists x,y. split; [exact X|].
        split; [apply H; now right|]. unfold different in D.
        destruct (eq_dec x y); [discriminate|assumption].
      + exists x. split; [exact X|]. intros y Y'. apply H in Y' as [D|D]; [exact D|].
        pose proof (find_none _ _ E y D) as N. unfold different in N.
        destruct (eq_dec x y); [assumption|discriminate].
  Qed.

  (* Complete enumeration is unnecessary when two distinct outcomes
     have already been found. This includes infinite fibers. *)
  Definition summarizes (P : Y -> Prop) ys :=
    enumerates P ys \/
    ((forall y, In y ys -> P y) /\ multiple (fun y => In y ys)).

  Lemma classify_sound P ys : summarizes P ys -> has_count P (classify ys).
  Proof.
    intros [H|[S M]]; [now apply classify_enumeration|].
    assert (E : enumerates (fun y => In y ys) ys) by (intro; reflexivity).
    pose proof (classify_enumeration E) as C.
    replace (classify ys) with Many.
    - destruct M as [x [y [X [Y' N]]]]. exists x,y. auto.
    - exact (count_unique _ Many _ M C).
  Qed.

  (* A selector returns one visible witness, optionally excluding one
     observation. The second call blocks the entire equivalence class of
     the first witness. At most two calls suffice for a complete profile. *)
  Definition eligible (k : option Y) y :=
    match k with None => True | Some x => x <> y end.

  Definition selects (P : Y -> Prop) (pick : option Y -> option Y) :=
    forall k, match pick k with
      | Some y => P y /\ eligible k y
      | None => forall y, P y -> ~ eligible k y
      end.

  Definition sample (pick : option Y -> option Y) :=
    match pick None with
    | None => []
    | Some x =>
        match pick (Some x) with None => [x] | Some y => [x;y] end
    end.

  Lemma sample_size pick : length (sample pick) <= 2.
  Proof.
    unfold sample. destruct (pick None) as [x|]; [destruct (pick (Some x))|];
      simpl; repeat constructor.
  Qed.

  Theorem sample_spec P pick : selects P pick -> summarizes P (sample pick).
  Proof.
    intro F. unfold sample. pose proof (F None) as A.
    destruct (pick None) as [x|] eqn:E.
    - destruct A as [X _]. pose proof (F (Some x)) as B.
      destruct (pick (Some x)) as [y|].
      + destruct B as [V D]. right. split.
        * intros z [<-|[<-|[]]]; assumption.
        * exists x,y. simpl. auto.
      + left. intro y. split.
        * intros [<-|[]]. exact X.
        * intro H. left. destruct (eq_dec x y); [assumption|].
          exfalso. now apply (B y H).
    - left. intro y. split; [contradiction|].
      intro H. exfalso. exact (A y H I).
  Qed.

  Definition select_list (ys : list Y) (k : option Y) :=
    match k with None => hd_error ys | Some x => find (different x) ys end.

  Theorem select_list_spec P ys :
    enumerates P ys -> selects P (select_list ys).
  Proof.
    intros H [x|]; cbn [select_list].
    - destruct (find (different x) ys) as [y|] eqn:F.
      + apply find_some in F as [A B]. split; [now apply H|].
        unfold different in B. destruct (eq_dec x y); [discriminate|assumption].
      + intros y A. apply H in A. pose proof (find_none _ _ F y A) as N.
        unfold different in N. destruct (eq_dec x y); [now intro K; apply K|discriminate].
    - destruct ys as [|x xs]; cbn [hd_error].
      + intros y A. apply H in A. contradiction.
      + split; [apply H; now left|exact I].
  Qed.

  Theorem classify_iff P ys c :
    summarizes P ys -> (classify ys = c <-> has_count P c).
  Proof.
    intro H. pose proof (classify_sound H) as S.
    split; [now intros <-|exact (count_unique P _ _ S)].
  Qed.

  Definition fails t c :=
    match t,c with
    | Existence, Zero | Uniqueness, Many | Both, Zero | Both, Many => true
    | _,_ => false
    end.

  Lemma classify_test t P ys :
    summarizes P ys ->
    if fails t (classify ys) then violates t P else satisfies t P.
  Proof.
    intro H. pose proof (classify_sound H) as C.
    destruct t, (classify ys); cbn [has_count satisfies violates fails] in *;
      try rewrite singleton_iff in C; intuition eauto using multiple_inhabited, empty_functional.
    now apply singleton_iff.
  Qed.

  Theorem fails_spec t P ys :
    summarizes P ys ->
    (fails t (classify ys) = true <-> violates t P) /\
    (fails t (classify ys) = false <-> satisfies t P).
  Proof.
    intro H. pose proof (classify_test t H) as K.
    destruct (fails t (classify ys)); split; split; intros H1; try discriminate;
      auto; exfalso; eapply excludes; eassumption.
  Qed.
End Fibers.

Section Contracts.
  Context {Args WithValues Before Raw Y : Type}.
  Local Notation I := (entry Args WithValues Before).
  Local Notation Ctr := (@contract Args WithValues Before Raw).
  Variable B : I -> Prop.
  Variable view : I -> Raw -> Y.

  (* B restricts a family of complete entries. The same i, including its
     With values and pre-heap, indexes both independent post witnesses. *)
  Definition legal (D : Ctr) i := B i /\ requires D i.
  Definition fiber (E : Ctr) i y :=
    exists w, ensures E i w /\ view i w = y.
  Definition universal t D E := forall i, legal D i -> satisfies t (fiber E i).
  Definition counter t D E := exists i, legal D i /\ violates t (fiber E i).
  Definition total C := universal Existence C C.
  Definition deterministic C := universal Uniqueness C C.
  Definition exactly_one C := universal Both C C.

  Lemma inhabited_fiber E i :
    inhabited_by (fiber E i) <-> exists w, ensures E i w.
  Proof.
    split.
    - intros [y [w [H _]]]. now exists w.
    - intros [w H]. exists (view i w),w. auto.
  Qed.

  Lemma multiple_fiber E i :
    multiple (fiber E i) <->
    exists u v, ensures E i u /\ ensures E i v /\ view i u <> view i v.
  Proof.
    split.
    - intros [x [y [[u [U <-]] [[v [V <-]] N]]]]. now exists u,v.
    - intros [u [v [U [V N]]]]. exists (view i u), (view i v).
      split; [now exists u|]. split; [now exists v|exact N].
  Qed.

  Theorem total_iff C :
    total C <-> forall i, B i -> requires C i -> exists w, ensures C i w.
  Proof.
    unfold total, universal. cbn [satisfies]. split.
    - intros H i A R. apply inhabited_fiber. exact (H i (conj A R)).
    - intros H i [A R]. apply inhabited_fiber. auto.
  Qed.

  (* A binding can fix every input read by the postcondition while
     leaving the initial heap unbounded. One pair then covers the binding. *)
  Theorem fixed_projection_total {Key : Type} (shared : I -> Key) C :
    (forall i j, legal C i -> legal C j -> shared i = shared j) ->
    (forall i j, legal C i -> legal C j -> shared i = shared j ->
       forall w, ensures C i w -> ensures C j w) ->
    holds B (Member (fun _ _ => True)) C -> total C.
  Proof.
    intros fixed transfer [i [A [R [w [W _]]]]]. apply total_iff.
    intros j D S. exists w. pose proof (conj A R) as L. pose proof (conj D S) as M.
    exact (transfer i j L M (fixed i j L M) w W).
  Qed.

  Theorem deterministic_iff C :
    deterministic C <->
    forall i, B i -> requires C i -> forall u v,
      ensures C i u -> ensures C i v -> view i u = view i v.
  Proof.
    split.
    - intros H i A R u v U V. apply (H i (conj A R)); [now exists u|now exists v].
    - intros H i [A R] x y [u [U <-]] [v [V <-]]. now apply H.
  Qed.

  Theorem exactly_one_iff C : exactly_one C <-> total C /\ deterministic C.
  Proof.
    unfold exactly_one, total, deterministic, universal. cbn [satisfies]. split.
    - intro H. split; intros i L; specialize (H i L); apply singleton_iff in H; tauto.
    - intros [A D] i L. apply singleton_iff. auto.
  Qed.

  Theorem zero_query D E :
    counter Existence D E <->
    exists i, B i /\ requires D i /\ ~ (exists w, ensures E i w).
  Proof.
    unfold counter, legal. cbn [violates]. split.
    - intros [i [[A R] H]]. exists i. now rewrite <- inhabited_fiber.
    - intros [i [A [R H]]]. exists i. now rewrite inhabited_fiber.
  Qed.

  Theorem many_query C :
    counter Uniqueness C C <->
      holds B (Two (fun i x y => view i x <> view i y)) C.
  Proof.
    split.
    - intros [i [[A R] M]]. apply multiple_fiber in M as [u [v P]].
      exists i. split; [exact A|]. split; [exact R|]. now exists (u,v).
    - intros [i [A [R [[u v] M]]]]. exists i. split; [now split|].
      apply multiple_fiber. now exists u,v.
  Qed.

  Lemma both_counter D E :
    counter Both D E <-> counter Existence D E \/ counter Uniqueness D E.
  Proof.
    split.
    - intros [i [L [Z|M]]]; [left|right]; now exists i.
    - intros [[i [L Z]]|[i [L M]]]; exists i; split; [exact L|now left|exact L|now right].
  Qed.

  Lemma universal_excludes t D E : universal t D E -> ~ counter t D E.
  Proof. intros H [i [A V]]. exact (excludes t _ (H i A) V). Qed.

  (* The domain and fiber orders are independent. In particular, if the
     lower domain omits i, an alleged lower exit still has to be justified
     there before it can prove totality. Only legal concrete inputs matter. *)
  Record bounds (L C U : Ctr) : Prop := {
    lower_domain : forall i, legal L i -> legal C i;
    upper_domain : forall i, legal C i -> legal U i;
    lower_exit : forall i, legal C i -> forall y, fiber L i y -> fiber C i y;
    upper_exit : forall i, legal C i -> forall y, fiber C i y -> fiber U i y
  }.

  Theorem extend_brackets L C U :
    brackets L C U ->
    (forall i, legal C i -> forall w, ensures L i w -> ensures C i w) ->
    bounds L C U.
  Proof.
    intros [[A _] [D E]] F. constructor.
    - intros i [G R]. split; auto.
    - intros i [G R]. split; auto.
    - intros i H y [w [W V]]. exists w. split; [now apply F|assumption].
    - intros i [_ R] y [w [W V]]. exists w. split; [now apply E|assumption].
  Qed.

  (* If just the original guarded inclusion is available, an exit
     outside the lower domain has no justification. Mask it out. *)
  Definition mask (L : Ctr) : Ctr :=
    {| requires := requires L;
       ensures := fun i w => requires L i /\ ensures L i w |}.

  Theorem guarded_bounds L C U :
    brackets L C U -> bounds (mask L) C U.
  Proof.
    intros [[A F] H]. apply extend_brackets.
    - split; [split|exact H].
      + exact A.
      + intros i w _ [R W]. exact (F i w R W).
    - intros i _ w [R W]. exact (F i w R W).
  Qed.

  Lemma reflexive_bounds C : bounds C C C.
  Proof. constructor; auto. Qed.

  (* Negative occurrence of the existential reverses the exit order.
     Both conclusions preserve the same offending input. *)
  Theorem zero_bounds L C U :
    bounds L C U -> forall i,
    (legal L i /\ ~ inhabited_by (fiber U i) ->
       legal C i /\ ~ inhabited_by (fiber C i)) /\
    (legal C i /\ ~ inhabited_by (fiber C i) ->
       legal U i /\ ~ inhabited_by (fiber L i)).
  Proof.
    intros [DL DU EL EU] i. split.
    - intros [A N]. apply DL in A. split; [exact A|].
      intros [y Y']. apply N. exists y. now apply EU.
    - intros [A N]. split; [now apply DU|].
      intros [y Y']. apply N. exists y. now apply EL.
  Qed.

  Lemma lift_many (P Q : Y -> Prop) :
    (forall y, P y -> Q y) -> multiple P -> multiple Q.
  Proof.
    intros H [x [y [A [D N]]]]. exists x,y. auto.
  Qed.

  Theorem many_bounds L C U :
    bounds L C U -> forall i,
    (legal L i /\ multiple (fiber L i) -> legal C i /\ multiple (fiber C i)) /\
    (legal C i /\ multiple (fiber C i) -> legal U i /\ multiple (fiber U i)).
  Proof.
    intros [DL DU EL EU] i. split.
    - intros [A M]. apply DL in A. split; [exact A|now apply (lift_many _ (EL i A))].
    - intros [A M]. split; [now apply DU|now apply (lift_many _ (EU i A))].
  Qed.

  Theorem counter_bounds L C U :
    bounds L C U ->
    (counter Existence L U -> counter Existence C C) /\
    (counter Existence C C -> counter Existence U L) /\
    (counter Uniqueness L L -> counter Uniqueness C C) /\
    (counter Uniqueness C C -> counter Uniqueness U U).
  Proof.
    intro H. repeat split; intros [i P]; exists i.
    - now apply (proj1 (zero_bounds H i)).
    - now apply (proj2 (zero_bounds H i)).
    - now apply (proj1 (many_bounds H i)).
    - now apply (proj2 (many_bounds H i)).
  Qed.

  (* Positive proofs are constructive. In particular we do not infer
     existence from the negation of a failed existential. *)
  Theorem prove_bounds L C U :
    bounds L C U ->
    (universal Existence U L -> total C) /\
    (universal Uniqueness U U -> deterministic C) /\
    (universal Existence U L -> universal Uniqueness U U -> exactly_one C).
  Proof.
    intros [DL DU EL EU].
    assert (T : universal Existence U L -> total C).
    { intros H i A. destruct (H i (DU i A)) as [y Y']. exists y. now apply EL. }
    assert (D : universal Uniqueness U U -> deterministic C).
    { intros H i A x y X Z. apply (H i (DU i A)); now apply EU. }
    split; [exact T|]. split; [exact D|].
    intros A H. apply exactly_one_iff. auto.
  Qed.

  (* Finite representatives suffice even for infinite domains. A row lists
     visible outcomes, possibly with repetition. Sound representatives give
     real failures. Exhaustion additionally needs a covering map. *)
  Record plan := Plan {
    inputs : list I;
    outputs : I -> list Y
  }.

  Definition accurate D E p :=
    forall i, In i (inputs p) ->
      legal D i /\ summarizes (fiber E i) (outputs p i).

  Definition complete D E p :=
    forall i, legal D i -> exists j, In j (inputs p) /\ image_of (fiber E j) (fiber E i).

  Definition certified D E p := accurate D E p /\ complete D E p.

  Variable eq_dec : forall x y : Y, {x = y} + {x <> y}.

  Definition selected_plan reps (pick : I -> option Y -> option Y) :=
    Plan reps (fun i => sample (pick i)).

  Theorem selected_certified D E reps pick :
    (forall i, In i reps -> legal D i /\ selects (fiber E i) (pick i)) ->
    (forall i, legal D i -> exists j, In j reps /\ image_of (fiber E j) (fiber E i)) ->
    certified D E (selected_plan reps pick).
  Proof.
    intros F K. split; [|exact K]. intros i M.
    destruct (F i M) as [H S]. split; [exact H|].
    exact (sample_spec eq_dec S).
  Qed.

  (* Connect the selector to ordinary Member queries. Pinning the whole
     entry prevents another binding or another initial heap from satisfying
     the second call. The exclusion is on the view, never on a raw witness. *)
  Definition member_at (C : Ctr) i (k : option Y) :=
    holds (fun j => j = i)
      (Member (fun j w => eligible k (view j w))) C.

  Theorem member_at_iff C i k :
    member_at C i k <->
    requires C i /\ exists y, fiber C i y /\ eligible k y.
  Proof.
    split.
    - intros [j [-> [R [w [W H]]]]]. split; [exact R|].
      exists (view i w). split; [now exists w|exact H].
    - intros [R [y [[w [W <-]] H]]]. exists i.
      split; [reflexivity|]. split; [exact R|]. now exists w.
  Qed.

  Theorem dead_entry_iff C :
    counter Existence C C <->
      exists i, legal C i /\ ~ member_at C i None.
  Proof.
    split.
    - intros [i [L Z]]. exists i. split; [exact L|].
      rewrite member_at_iff. intros [_ [y [H _]]]. apply Z. now exists y.
    - intros [i [L N]]. exists i. split; [exact L|].
      intros [y H]. apply N, member_at_iff. split; [exact (proj2 L)|].
      exists y. split; [exact H|constructor].
  Qed.

  Definition replies (C : Ctr) i (answer : option Y -> option Raw) :=
    forall k, match answer k with
      | Some w => ensures C i w /\ eligible k (view i w)
      | None => ~ member_at C i k
    end.

  Definition project_reply i answer (k : option Y) := option_map (view i) (answer k).

  Theorem projected_selector C i answer :
    requires C i -> replies C i answer ->
    selects (fiber C i) (project_reply i answer).
  Proof.
    intros R A k. specialize (A k). unfold project_reply.
    destruct (answer k) as [w|].
    - destruct A as [W K]. split; [now exists w|exact K].
    - intros y H T. apply A, member_at_iff. split; [exact R|]. now exists y.
  Qed.

  Theorem member_plan C reps answer :
    (forall i, In i reps -> legal C i /\ replies C i (answer i)) ->
    (forall i, legal C i -> exists j, In j reps /\ image_of (fiber C j) (fiber C i)) ->
    certified C C (selected_plan reps (fun i => project_reply i (answer i))).
  Proof.
    intros A K. apply selected_certified; [|exact K].
    intros i H. destruct (A i H) as [L R]. split; [exact L|].
    exact (projected_selector (proj2 L) R).
  Qed.

  (* This construction accepts a pool of candidate inputs, legal-input
     tests, and independent exit pools and tests. The exit pool can omit
     arbitrarily many witnesses for the same visible result. *)
  Definition compile (pool : list I) (accept : I -> bool)
      (choices : I -> list Raw) (allow : I -> Raw -> bool) :=
    Plan (filter accept pool) (fun i => map (view i) (filter (allow i) (choices i))).

  Theorem compile_certified D E pool accept choices allow :
    (forall i, In i pool -> (accept i = true <-> legal D i)) ->
    (forall i, legal D i -> exists j, In j pool /\ legal D j /\ image_of (fiber E j) (fiber E i)) ->
    (forall i, legal D i -> forall w, In w (choices i) ->
       (allow i w = true <-> ensures E i w)) ->
    (forall i, legal D i -> forall w, ensures E i w ->
       exists v, In v (choices i) /\ ensures E i v /\ view i v = view i w) ->
    certified D E (compile pool accept choices allow).
  Proof.
    intros A K S W. split.
    - intros i Hin. apply filter_In in Hin as [Hin T]. apply (A i Hin) in T.
      split; [exact T|]. left. intro y. cbn [compile outputs]. rewrite in_map_iff. split.
      + intros [w [V F]]. apply filter_In in F as [F G]. exists w.
        split; [now apply (S i T w F)|assumption].
      + intros [w [P <-]]. destruct (W i T w P) as [v [V [H J]]].
        exists v. split; [exact J|]. apply filter_In. split; [exact V|now apply (S i T v V)].
    - intros i H. destruct (K i H) as [j [J [R M]]]. exists j.
      split; [apply filter_In; split; [exact J|now apply (A j J)]|exact M].
  Qed.

  Corollary compile_finite D E pool accept choices allow :
    (forall i, accept i = true <-> legal D i) ->
    (forall i, legal D i -> In i pool) ->
    (forall i w, allow i w = true <-> ensures E i w) ->
    (forall i w, ensures E i w -> In w (choices i)) ->
    certified D E (compile pool accept choices allow).
  Proof.
    intros A K S W. apply compile_certified; auto.
    - intros i H. exists i. split; [auto|]. split; [exact H|apply image_refl].
    - intros i _ w H. exists w. auto.
  Qed.

  Definition rank p i := classify eq_dec (outputs p i).
  Definition scan t p := find (fun i => fails t (rank p i)) (inputs p).

  Theorem rank_iff D E p :
    accurate D E p -> forall i, In i (inputs p) ->
      forall c, rank p i = c <-> has_count (fiber E i) c.
  Proof.
    intros A i H c. exact (classify_iff eq_dec c (proj2 (A i H))).
  Qed.

  (* Agreement of the two saturated counts is a precise per-input
     certificate, even when the two approximations have different fibers. *)
  Theorem rank_agreement L C U p q i c :
    bounds L C U -> legal C i ->
    summarizes (fiber L i) (outputs p i) ->
    summarizes (fiber U i) (outputs q i) ->
    rank p i = c -> rank q i = c -> has_count (fiber C i) c.
  Proof.
    intros [_ _ EL EU] A P Q X Y'.
    apply (classify_iff eq_dec c P) in X. apply (classify_iff eq_dec c Q) in Y'.
    destruct c.
    - intros [y H]. apply Y'. exists y. now apply EU.
    - destruct X as [y [H _]]. exists y. split; [now apply EL|].
      apply singleton_iff in Y' as [_ F]. intros z Z.
      apply F; [apply EU; [exact A|now apply EL]|now apply EU].
    - exact (lift_many _ (EL i A) X).
  Qed.

  Theorem scan_witness t D E p :
    accurate D E p -> forall i, scan t p = Some i ->
    legal D i /\ violates t (fiber E i).
  Proof.
    intros A i H. apply find_some in H as [H F]. destruct (A i H) as [L K].
    split; [exact L|]. now apply (proj1 (fails_spec eq_dec t K)).
  Qed.

  Theorem scan_none t D E p :
    certified D E p -> (scan t p = None <-> universal t D E).
  Proof.
    intros [A K]. split.
    - intros H i L. destruct (K i L) as [j [J M]]. apply (transport_test t M).
      apply (proj2 (fails_spec eq_dec t (proj2 (A j J)))).
      exact (find_none _ _ H j J).
    - intro H. destruct (scan t p) as [i|] eqn:R; [|reflexivity].
      destruct (scan_witness t A R) as [L V]. exfalso. exact (excludes t _ (H i L) V).
  Qed.

  Theorem scan_some t D E p :
    certified D E p -> ((exists i, scan t p = Some i) <-> counter t D E).
  Proof.
    intro K. split.
    - intros [i R]. exists i. now apply (scan_witness t (proj1 K)).
    - intro V. destruct (scan t p) as [i|] eqn:R; [now exists i|].
      apply (scan_none t K) in R. exfalso. exact (universal_excludes R V).
  Qed.

  (* Existence alone needs one unrestricted call per visited input.
     There is no need to compute a blocking clause or compare outcomes. *)
  Definition first_missing reps (one : I -> option Raw) :=
    find (fun i => match one i with None => true | Some _ => false end) reps.

  Lemma first_missing_scan reps answer :
    first_missing reps (fun i => answer i None) = scan Existence
      (selected_plan reps (fun i => project_reply i (answer i))).
  Proof.
    unfold first_missing, scan, rank, selected_plan. cbn [inputs outputs].
    induction reps as [|i rest IH]; [reflexivity|]. cbn [find].
    unfold sample, project_reply in *. destruct (answer i None) as [x|];
      cbn [option_map classify fails]; [|reflexivity].
    destruct (answer i (Some (view i x))) as [y|]; [|exact IH].
    cbn [option_map classify find]. destruct (different eq_dec (view i x) (view i y));
      exact IH.
  Qed.

  Definition answers_one (E : Ctr) i (a : option Raw) :=
    match a with
    | Some w => ensures E i w
    | None => ~ (exists w, ensures E i w)
    end.

  Theorem first_missing_witness D E reps one :
    (forall i, In i reps -> legal D i /\ answers_one E i (one i)) ->
    forall i, first_missing reps one = Some i ->
    B i /\ requires D i /\ ~ (exists w, ensures E i w).
  Proof.
    intros A i H. apply find_some in H as [M F].
    destruct (A i M) as [[T R] S]. split; [exact T|]. split; [exact R|].
    destruct (one i); [discriminate|exact S].
  Qed.

  Theorem first_missing_spec D E reps one :
    (forall i, In i reps -> legal D i /\ answers_one E i (one i)) ->
    (forall i, legal D i -> exists j, In j reps /\
       ((exists v, ensures E j v) -> exists w, ensures E i w)) ->
    (first_missing reps one = None <->
     forall i, legal D i -> exists w, ensures E i w).
  Proof.
    intros A K. split.
    - intros N i L. destruct (K i L) as [j [J F]]. apply F.
      pose proof (find_none _ _ N j J) as M. pose proof (proj2 (A j J)) as H.
      cbn beta in M.
      destruct (one j) as [w|]; [now exists w|discriminate].
    - intro T. destruct (first_missing reps one) as [i|] eqn:H; [|reflexivity].
      destruct (first_missing_witness E reps one A H) as [A' [R N]].
      exfalso. exact (N (T i (conj A' R))).
  Qed.

  (* Constructive equivalence. Without the representation hypothesis,
     excluding a zero fiber generally gives only double-negated existence. *)
  Theorem no_counter_iff t D E p :
    certified D E p -> (~ counter t D E <-> universal t D E).
  Proof.
    intro K. split; [|apply universal_excludes].
    intro H. apply (scan_none t K). destruct (scan t p) as [i|] eqn:R; [|reflexivity].
    exfalso. apply H. now apply (scan_some t K); exists i.
  Qed.

  Theorem global_criteria C p :
    certified C C p ->
    (total C <->
      ~ (exists i, B i /\ requires C i /\ ~ (exists w, ensures C i w))) /\
    (deterministic C <->
      ~ holds B (Two (fun i x y => view i x <> view i y)) C) /\
    (exactly_one C <-> ~ counter Both C C).
  Proof.
    intro K. rewrite <- (zero_query C C), <- (many_query C).
    rewrite (no_counter_iff Existence K), (no_counter_iff Uniqueness K),
            (no_counter_iff Both K). repeat split; auto.
  Qed.

  Theorem decide_universal t D E p :
    certified D E p ->
    {i : I | legal D i /\ violates t (fiber E i)} + {universal t D E}.
  Proof.
    intro K. destruct (scan t p) as [i|] eqn:R.
    - left. exists i. exact (scan_witness t (proj1 K) R).
    - right. now apply (scan_none t K).
  Defined.

  (* A witness identifies a complete input and the failing obligation.
     Two lists can have quite different representatives. A gap in an
     approximate postcondition must never be read as a concrete failure. *)
  Inductive witness :=
  | NoExit (i : I)
  | Disagreement (i : I).

  Definition evidence D X Y' w :=
    match w with
    | NoExit i => legal D i /\ ~ inhabited_by (fiber X i)
    | Disagreement i => legal D i /\ multiple (fiber Y' i)
    end.

  Theorem raw_evidence D X Y' w :
    evidence D X Y' w <->
    match w with
    | NoExit i => B i /\ requires D i /\ ~ (exists u, ensures X i u)
    | Disagreement i =>
        B i /\ requires D i /\ exists u v,
          ensures Y' i u /\ ensures Y' i v /\ view i u <> view i v
    end.
  Proof.
    destruct w; cbn [evidence]; unfold legal;
      [rewrite inhabited_fiber|rewrite multiple_fiber]; tauto.
  Qed.

  Theorem evidence_bounds L C U :
    bounds L C U -> forall w,
      (evidence L U L w -> evidence C C C w) /\
      (evidence C C C w -> evidence U L U w).
  Proof.
    intros H [i|i]; [exact (zero_bounds H i)|exact (many_bounds H i)].
  Qed.

  Lemma evidence_counter C :
    (exists w, evidence C C C w) <-> counter Both C C.
  Proof.
    rewrite both_counter. split.
    - intros [[i|i] H]; [left|right]; now exists i.
    - intros [[i H]|[i H]]; [now exists (NoExit i)|now exists (Disagreement i)].
  Qed.

  Definition probe (p q : plan) :=
    match scan Existence p with
    | Some i => Some (NoExit i)
    | None => option_map Disagreement (scan Uniqueness q)
    end.

  Lemma probe_witness D X Y' p q :
    accurate D X p -> accurate D Y' q ->
    forall w, probe p q = Some w -> evidence D X Y' w.
  Proof.
    intros P Q w. unfold probe. destruct (scan Existence p) as [i|] eqn:A.
    - intro E. inversion E; subst. exact (scan_witness Existence P A).
    - destruct (scan Uniqueness q) as [j|] eqn:R; [|discriminate].
      intro E. inversion E; subst. exact (scan_witness Uniqueness Q R).
  Qed.

  Lemma probe_none D X Y' p q :
    certified D X p -> certified D Y' q ->
    (probe p q = None <-> universal Existence D X /\ universal Uniqueness D Y').
  Proof.
    intros P Q. rewrite <- (scan_none Existence P), <- (scan_none Uniqueness Q).
    unfold probe. destruct (scan Existence p), (scan Uniqueness q);
      cbn [option_map]; intuition discriminate.
  Qed.

  Inductive verdict :=
  | Refuted (w : witness)
  | Established
  | Pending (w : witness).

  (* The first probe can be incomplete. Its positive answers are already
     sound. Only the second probe needs to cover the upper domain. *)
  Definition inspect p q r s :=
    match probe p q with
    | Some w => Refuted w
    | None =>
        match probe r s with
        | Some w => Pending w
        | None => Established
        end
    end.

  Definition justified L C U v :=
    match v with
    | Refuted w => evidence C C C w
    | Established => exactly_one C
    | Pending w => evidence U L U w
    end.

  Theorem inspect_sound L C U p q r s :
    bounds L C U ->
    accurate L U p -> accurate L L q ->
    certified U L r -> certified U U s ->
    justified L C U (inspect p q r s).
  Proof.
    intros H P Q R S. unfold inspect. destruct (probe p q) as [w|] eqn:A.
    - apply (proj1 (evidence_bounds H w)). exact (probe_witness P Q A).
    - destruct (probe r s) as [w|] eqn:F.
      + exact (probe_witness (proj1 R) (proj1 S) F).
      + apply (probe_none R S) in F as [T D].
        exact (proj2 (proj2 (prove_bounds H)) T D).
  Qed.

  (* On an exact representation, fuse both tests. There is one pass
     through the inputs, stopping at the first zero or multiple fiber. *)
  Fixpoint first_issue (p : plan) (is : list I) : option witness :=
    match is with
    | [] => None
    | i :: rest =>
        match rank p i with
        | Zero => Some (NoExit i)
        | One => first_issue p rest
        | Many => Some (Disagreement i)
        end
    end.

  Definition decide_both p := first_issue p (inputs p).

  Lemma first_issue_none p is :
    first_issue p is = None <->
    find (fun i => fails Both (rank p i)) is = None.
  Proof.
    induction is as [|i is IH]; [cbn; tauto|]. cbn [first_issue find].
    destruct (rank p i); cbn [fails]; intuition discriminate.
  Qed.

  Lemma first_issue_witness C p :
    accurate C C p -> forall is, incl is (inputs p) ->
    forall w, first_issue p is = Some w -> evidence C C C w.
  Proof.
    intros A is. induction is as [|i is IH]; [discriminate|].
    intros H w. cbn [first_issue]. pose proof (H i (or_introl eq_refl)) as M.
    destruct (A i M) as [L S]. pose proof (classify_sound eq_dec S) as F.
    change (has_count (fiber C i) (rank p i)) in F.
    destruct (rank p i).
    - intro E. inversion E; subst. exact (conj L F).
    - apply IH. intros j J. apply H. now right.
    - intro E. inversion E; subst. exact (conj L F).
  Qed.

  Theorem decide_both_spec C p :
    certified C C p ->
    (decide_both p = None <-> exactly_one C) /\
    ((exists w, decide_both p = Some w) <-> counter Both C C) /\
    (forall w, decide_both p = Some w -> evidence C C C w).
  Proof.
    intro K.
    assert (N : decide_both p = None <-> exactly_one C).
    { unfold decide_both. rewrite first_issue_none. exact (scan_none Both K). }
    assert (W : forall w, decide_both p = Some w -> evidence C C C w)
      by exact (first_issue_witness (proj1 K) (incl_refl _)).
    split; [exact N|]. split; [|exact W]. split.
    - intros [w H]. apply evidence_counter. exists w. now apply W.
    - intro H. destruct (decide_both p) as [w|] eqn:E; [now exists w|].
      exfalso. exact (universal_excludes (proj1 N eq_refl) H).
  Qed.

  Theorem decide_both_total C p :
    certified C C p ->
    {w : witness | evidence C C C w} + {exactly_one C}.
  Proof.
    intro K. destruct (decide_both_spec K) as [N [_ W]].
    destruct (decide_both p) as [w|] eqn:E.
    - left. exists w. now apply W.
    - right. now apply N.
  Defined.
End Contracts.

(* Reusing a spatial precondition. The retained cells can be in any order
   and multiplicities matter. No property of the individual atoms is used.
   A frame is split off the entry heap, never silently included in an
   exact postcondition. *)
Definition submultiset {A : Type} (small large : list A) :=
  exists frame, Permutation large (small ++ frame).

(* Consume a single occurrence at each step. A successful run computes
   the frame as well as checking containment. *)
Section SpatialMatch.
  Context {A : Type}.
  Variable eq_atom : forall x y : A, {x = y} + {x <> y}.

  Fixpoint take_one x (ys : list A) : option (list A) :=
    match ys with
    | [] => None
    | y :: rest =>
        if eq_atom x y then Some rest else option_map (cons y) (take_one x rest)
    end.

  Lemma take_one_spec x ys :
    match take_one x ys with
    | Some rest => Permutation ys (x :: rest)
    | None => ~ In x ys
    end.
  Proof.
    induction ys as [|y ys IH]; [now simpl|].
    cbn [take_one]. destruct (eq_atom x y) as [->|N]; [reflexivity|].
    destruct (take_one x ys) as [zs|].
    - eapply Permutation_trans; [apply perm_skip; exact IH|apply perm_swap].
    - intros [E|H]; [exact (N (eq_sym E))|exact (IH H)].
  Qed.

  Fixpoint subtract (xs ys : list A) : option (list A) :=
    match xs with
    | [] => Some ys
    | x :: rest =>
        match take_one x ys with None => None | Some zs => subtract rest zs end
    end.

  Theorem subtract_sound xs ys frame :
    subtract xs ys = Some frame -> Permutation ys (xs ++ frame).
  Proof.
    revert ys. induction xs as [|x xs IH]; intros ys; cbn [subtract].
    - intro E. inversion E. reflexivity.
    - pose proof (take_one_spec x ys) as T. destruct (take_one x ys) as [zs|];
        [|discriminate]. intro R.
      eapply Permutation_trans; [exact T|]. apply perm_skip. now apply IH.
  Qed.

  Theorem subtract_spec xs ys :
    (exists frame, subtract xs ys = Some frame) <-> submultiset xs ys.
  Proof.
    split.
    - intros [frame H]. exists frame. now apply subtract_sound.
    - revert ys. induction xs as [|x xs IH]; intros ys [frame H].
      + now exists ys.
      + cbn [subtract]. pose proof (take_one_spec x ys) as T.
        destruct (take_one x ys) as [zs|].
        * apply IH. exists frame. apply (Permutation_cons_inv (a := x)).
          eapply Permutation_trans; [exact (Permutation_sym T)|exact H].
        * exfalso. apply T. eapply Permutation_in; [exact (Permutation_sym H)|now left].
  Qed.
End SpatialMatch.

Section Separation.
  Context {Atom Heap : Type}.
  Variable unit_heap : Heap.
  Variable join : Heap -> Heap -> Heap -> Prop.
  Hypothesis join_unit : forall h, join unit_heap h h.
  Hypothesis join_comm : forall h k u, join h k u -> join k h u.
  Hypothesis join_assoc : forall a b ab c h,
    join a b ab -> join ab c h -> exists bc, join b c bc /\ join a bc h.

  Definition subheap k h := exists frame, join k frame h.

  Fixpoint separating (atom : Atom -> Heap -> Prop) xs h :=
    match xs with
    | [] => h = unit_heap
    | x :: rest =>
        exists u v, join u v h /\ atom x u /\ separating atom rest v
    end.

  Lemma separating_perm atom xs ys :
    Permutation xs ys -> forall h, separating atom xs h -> separating atom ys h.
  Proof.
    induction 1 as [|x xs ys P IH|x y xs|xs ys zs P IH Q JH]; intros h H.
    - exact H.
    - destruct H as [u [v [J [A B]]]]. exists u,v. auto.
    - destruct H as [u [v [J [Y [w [t [K [X R]]]]]]]].
      destruct (join_assoc K (join_comm J)) as [m [M N]].
      exists w,m. split; [exact N|]. split; [exact X|].
      exists u,t. split; [now apply join_comm|auto].
    - now apply JH, IH.
  Qed.

  Lemma separating_split atom xs ys h :
    separating atom (xs ++ ys) h ->
    exists k f, join k f h /\ separating atom xs k /\ separating atom ys f.
  Proof.
    revert h. induction xs as [|x xs IH]; intros h H.
    - exists unit_heap,h. split; [apply join_unit|]. now split.
    - destruct H as [u [v [J [X R]]]].
      destruct (IH v R) as [k [f [K [P Q]]]].
      destruct (join_assoc (join_comm K) (join_comm J)) as [m [M N]].
      exists m,f. split; [now apply join_comm|]. split; [|exact Q].
      exists u,k. split; [now apply join_comm|auto].
  Qed.

  Theorem subtract_frame eq_atom atom small large frame h :
    subtract eq_atom small large = Some frame -> separating atom large h ->
    exists k f, join k f h /\ separating atom small k /\ separating atom frame f.
  Proof.
    intros H S. apply separating_split.
    exact (separating_perm atom (subtract_sound eq_atom small large H) h S).
  Qed.

  Theorem separating_restrict atom small large h :
    submultiset small large -> separating atom large h ->
    exists k, subheap k h /\ separating atom small k.
  Proof.
    intros [frame P] S.
    destruct (separating_split atom small frame h (separating_perm atom P h S))
      as [k [f [J [K _]]]].
    exists k. split; [now exists f|exact K].
  Qed.

  Context {Args WithValues Result Raw Y : Type}.
  Local Notation I := (entry Args WithValues Heap).
  Variable B : I -> Prop.
  Variable view : I -> Raw -> Y.
  Variable C : @contract Args WithValues Heap Raw.
  Variable atom : I -> Atom -> Heap -> Prop.
  Variable pre : I -> list Atom.
  Variable post : I -> Result -> list Atom.
  Variable premise : I -> Prop.
  Variable conclusion : I -> Result -> Prop.
  Variable choose : I -> Result.
  Variable pack : I -> Result -> Heap -> Raw.

  (* choose is a typed return term, such as a same-typed argument. If
     the result is unused, any inhabitant of its type suffices. All
     substitution, including into spatial atoms, precedes matching. *)
  Theorem reuse_extension :
    (forall i, legal B C i ->
      premise i /\ separating (atom i) (pre i) (initial i)) ->
    (forall i, premise i -> conclusion i (choose i)) ->
    (forall i, premise i -> submultiset (post i (choose i)) (pre i)) ->
    (forall i r h, legal B C i -> conclusion i r ->
       separating (atom i) (post i r) h -> ensures C i (pack i r h)) ->
    forall i, legal B C i ->
      exists h, subheap h (initial i) /\ ensures C i (pack i (choose i) h).
  Proof.
    intros H P S E i L. destruct (H i L) as [T X].
    destruct (separating_restrict (atom i) (initial i) (S i T) X) as [h [J Y']].
    exists h. split; [exact J|]. apply E; [exact L|now apply P|exact Y'].
  Qed.

  Theorem reuse_total :
    (forall i, legal B C i ->
      premise i /\ separating (atom i) (pre i) (initial i)) ->
    (forall i, premise i -> conclusion i (choose i)) ->
    (forall i, premise i -> submultiset (post i (choose i)) (pre i)) ->
    (forall i r h, legal B C i -> conclusion i r ->
       separating (atom i) (post i r) h -> ensures C i (pack i r h)) ->
    total B view C.
  Proof.
    intros H P S E. apply total_iff. intros i A R.
    destruct (reuse_extension H P S E (conj A R)) as [h [_ W]].
    now exists (pack i (choose i) h).
  Qed.
End Separation.

(* Instantiate the finite alternatives before naming repeated expressions.
   An observation key denotes the same subterm throughout the disjunction.
   The abstract valuation need not be realizable by an input. *)
Section ObservationCover.
  Context {X Y K V : Type}.
  Variable values : list Y.
  Variable accept : X -> Y -> Prop.
  Variable eval_key : X -> K -> V.
  Variable guard : X -> (K -> V) -> Y -> Prop.

  Theorem observation_cover :
    (forall x y, In y values -> guard x (eval_key x) y -> accept x y) ->
    (forall x valuation, Exists (guard x valuation) values) ->
    forall x, exists y, In y values /\ accept x y.
  Proof.
    intros sound cover x.
    specialize (cover x (eval_key x)).
    apply Exists_exists in cover as [y [member holds]].
    exists y. split; [exact member | now apply sound].
  Qed.
End ObservationCover.
