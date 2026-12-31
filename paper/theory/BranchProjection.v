(* Finite observations, reusable contradictions and original VC roots.
   A filter can retain undecided candidates. Only a proof of exclusion
   can remove a possible observation or discharge a path. *)
From Coq Require Import List Sorting.Permutation Bool ZArith Lia.
Require Import CallEffects GuardedChoices FootprintReplay.
Import ListNotations.
Set Implicit Arguments.
Local Open Scope nat_scope.

(* Inserting into every gap keeps multiplicities. Equal elements can give
   the same arrangement several times, even without decidable equality. *)
Section Arrangements.
  Context {A : Type}.

  Fixpoint insertions (x : A) (xs : list A) : list (list A) :=
    (x :: xs) ::
    match xs with
    | [] => []
    | y :: ys => map (cons y) (insertions x ys)
    end.

  Fixpoint arrangements (xs : list A) : list (list A) :=
    match xs with
    | [] => [[]]
    | x :: tail => flat_map (insertions x) (arrangements tail)
    end.

  Lemma insertion_decomposition x xs zs :
      In zs (insertions x xs) ->
      exists l r, xs = l ++ r /\ zs = l ++ x :: r.
  Proof.
    revert zs. induction xs as [|y ys IH]; intros zs H.
    - destruct H as [<-|[]]. now exists [], [].
    - destruct H as [<-|H].
      + now exists [], (y :: ys).
      + apply in_map_iff in H as [us [<- U]].
        destruct (IH us U) as [l [r [-> ->]]]. now exists (y :: l), r.
  Qed.

  Lemma insertion_at x l r : In (l ++ x :: r) (insertions x (l ++ r)).
  Proof.
    induction l as [|a l IH]; simpl; [destruct r; now left|].
    right. apply in_map. exact IH.
  Qed.

  Theorem enumeration_exact xs ys :
      In ys (arrangements xs) <-> Permutation ys xs.
  Proof.
    revert ys. induction xs as [|x xs IH]; intro ys.
    - split.
      + intros [<-|[]]. reflexivity.
      + intro H. symmetry in H. apply Permutation_nil in H. subst. now left.
    - cbn [arrangements]. rewrite in_flat_map. split.
      + intros [us [P I]]. apply IH in P.
        destruct (insertion_decomposition _ _ _ I) as [l [r [-> ->]]].
        symmetry. apply Permutation_cons_app. now symmetry.
      + intro P. destruct (Permutation_vs_cons_inv P) as [l [r ->]].
        symmetry in P. apply Permutation_cons_app_inv in P.
        exists (l ++ r). split; [apply IH; now symmetry|apply insertion_at].
  Qed.

  (* The list used for observation agreement enumerates exactly the
     alternatives checked by the continuation-based guard evaluator. *)
  Theorem arrangement_bridge
      (cuts : list A -> (list A -> list A -> Prop) -> Prop)
      (covers : forall xs R, cuts xs R <-> forall l r, l ++ r = xs -> R l r)
      xs P :
      Replay.arrangements cuts xs P <-> Forall P (arrangements xs).
  Proof.
    rewrite (@Replay.arrangements_exact A cuts covers xs P), Forall_forall.
    now setoid_rewrite enumeration_exact.
  Qed.
End Arrangements.

Definition incompatible {B : Type} (relation test : B -> Prop) :=
  forall b, relation b -> test b -> False.

(* A counterexample to a universal needs just one legal index. Refuting
   an existential requires a cover of every legal index. *)
Lemma guarded_counterexample {I : Type} (guard body : I -> Prop) i :
    guard i -> ~ body i -> ~ (forall j, guard j -> body j).
Proof. intros H N E. exact (N (E i H)). Qed.

Lemma negative_cover {I : Type} (P : I -> Prop) indices :
    (forall i, P i -> In i indices) ->
    (Forall (fun i => ~ P i) indices <-> ~ exists i, P i).
Proof.
  intro C. rewrite Forall_forall. split.
  - intros H [i P_i]. exact (H i (C i P_i) P_i).
  - intros H i _ P_i. apply H. now exists i.
Qed.

(* The equality test is on observations. The hidden derivations can
   disagree, and several can project to the same visible value. *)
Section Agreement.
  Context {B : Type} (eqd : forall x y : B, {x = y} + {x <> y}).

  Definition agree_image (ys : list B) : option B :=
    match ys with
    | [] => None
    | y :: tail =>
        if forallb (fun z => if eqd z y then true else false) tail
        then Some y else None
    end.

  Lemma agreement_exact ys b :
      agree_image ys = Some b <-> In b ys /\ forall y, In y ys -> y = b.
  Proof.
    destruct ys as [|y tail]; [simpl; split; [discriminate|tauto]|].
    unfold agree_image. split.
    - destruct (forallb _ tail) eqn:H; [|discriminate].
      intro E. inversion E; subst b. split; [now left|].
      intros z [<-|I]; [reflexivity|]. rewrite forallb_forall in H.
      specialize (H z I). destruct (eqd z y); congruence.
    - intros [_ H]. assert (E : y = b) by (apply H; now left). subst b.
      assert (C : forallb (fun z => if eqd z y then true else false) tail = true).
      { rewrite forallb_forall. intros z I. destruct (eqd z y); [reflexivity|].
        exfalso. apply n, H. now right. }
      now rewrite C.
  Qed.
End Agreement.

Section Projection.
  Context {A B : Type}.
  Variable R : A -> Prop.
  Variable candidates : list A.
  Variable keep : A -> bool.
  Variable observe : A -> B.

  Definition supports :=
    forall x, R x -> In x candidates /\ keep x = true.
  Definition observations := map observe (filter keep candidates).
  Definition visible (b : B) := exists x, R x /\ observe x = b.

  Lemma observation_cover :
      supports -> forall b, visible b -> In b observations.
  Proof.
    intros C b [x [H <-]]. apply in_map. apply filter_In. exact (C x H).
  Qed.

  Theorem refute_projection test :
      supports -> Forall (fun b => ~ test b) observations ->
      incompatible visible test.
  Proof.
    intros C F b H. rewrite Forall_forall in F. apply F. now apply observation_cover.
  Qed.

  (* A continuation may inspect all of x. Quantifying over all such
     continuations still characterizes agreement on just the projection.
     No finiteness or decidability assumption is needed here. *)
  Definition interchangeable (b : B) :=
    forall (W : Type) (post : A -> B -> W -> Prop),
      (forall x, R x -> exists w, post x (observe x) w) <->
      (forall x, R x -> exists w, post x b w).

  Theorem substitution_exact b :
      interchangeable b <-> forall x, R x -> observe x = b.
  Proof.
    split.
    - intros K x H.
      specialize (K unit (fun _ v _ => v = b)).
      destruct (proj2 K (fun _ _ => ex_intro _ tt eq_refl) x H) as [_ E].
      exact E.
    - intros E W post. split; intros K x H; specialize (K x H);
        now rewrite (E x H) in *.
  Qed.

  (* The observed values alone may admit a finite cover even when the
     states, heaps, and hidden witnesses have no such enumeration. *)
  Theorem finite_observation_substitution (bs : list B) b :
      (forall v, visible v -> In v bs) ->
      (forall v, In v bs -> v = b) -> interchangeable b.
  Proof.
    intros C U. apply substitution_exact. intros x H.
    apply U, C. now exists x.
  Qed.

  Context (eqd : forall x y : B, {x = y} + {x <> y}).

  (* A common value suffices for substitution even if some retained
     candidates are infeasible. Local witnesses still depend on x. *)
  Theorem shared_witness {W : Type} b (post : A -> B -> W -> Prop) :
      supports -> agree_image eqd observations = Some b ->
      ((forall x, R x -> exists w, post x (observe x) w) <->
       (forall x, R x -> exists w, post x b w)).
  Proof.
    intros C U. apply agreement_exact in U as [_ U].
    pose proof (@finite_observation_substitution observations b (observation_cover C) U)
      as K. exact (K W post).
  Qed.

  (* Exactness of the retained support adds existence. *)
  Theorem singleton_projection b :
      supports -> (forall x, In x candidates -> keep x = true -> R x) ->
      (agree_image eqd observations = Some b <->
       visible b /\ forall y, visible y -> y = b).
  Proof.
    intros C S. rewrite agreement_exact.
    assert (E : forall y, In y observations <-> visible y).
    { intro y. split; [|apply observation_cover; assumption].
      intros H. apply in_map_iff in H as [x [V K]].
      apply filter_In in K as [I K]. exists x. split; auto. }
    setoid_rewrite E. reflexivity.
  Qed.

  Corollary exact_cover_decision b :
      supports -> (forall x, In x candidates -> keep x = true -> R x) ->
      (agree_image eqd observations = Some b <->
       (exists x, R x) /\ interchangeable b).
  Proof.
    intros C S. rewrite (@singleton_projection b C S), substitution_exact.
    split.
    - intros [[x [H E]] U]. split; [now exists x|].
      intros t T. apply U. now exists t.
    - intros [[x H] U]. split; [exists x; auto|].
      intros v [t [T <-]]. now apply U.
  Qed.
End Projection.

(* Only the branch selector is projected. The original continuation
   still receives every permitted return value and its own resumed heap. *)
Module NullObservation.
  Local Open Scope Z_scope.

  Definition bit (x : Z) := negb (x =? 0).
  Definition checked (R : Z -> Prop) (answer : option bool) : Prop :=
    match answer with
    | Some true => ~ R 0
    | Some false => forall x, R x -> x = 0
    | None => True
    end.

  Theorem guard_exact R b :
      checked R (Some b) <-> interchangeable R bit b.
  Proof.
    rewrite substitution_exact. unfold bit. destruct b; simpl.
    - split.
      + intros N x H. apply negb_true_iff, Z.eqb_neq. intros ->. contradiction.
      + intros H R0. discriminate (H 0 R0).
    - setoid_rewrite negb_false_iff. now setoid_rewrite Z.eqb_eq.
  Qed.

  Section Continuation.
    Context {X B : Type} (n : Z) (c : contract X B) (h : heap).
    Variable next : bool -> Z -> heap -> @tree X B.
    Definition branch (o : option bool) v :=
      match o with Some b => b | None => bit v end.
    Definition call o := Invoke c (fun v k => next (branch o v) v k).

    (* R may overapproximate the values in permits. A guard gives no
       evidence for the separate nonemptiness condition in winning. *)
    Theorem continuation_exact (R : Z -> Prop) o :
        (forall d f w v k, matches n c h d f -> permits n c d f w v k -> R v) ->
        checked R o ->
        (winning n (call o) h <-> winning n (call None) h) /\
        (forall es a, follows n (call o) h es a <-> follows n (call None) h es a).
    Proof.
      intros C G.
      assert (E : forall d f w v k, matches n c h d f -> permits n c d f w v k ->
                    branch o v = branch None v).
      { intros d f w v k M P. destruct o as [b|]; [|reflexivity].
        rewrite guard_exact, substitution_exact in G. symmetry. apply G. eauto. }
      split.
      - cbn [call winning]. split; intros [A [F [d [f [M [H U]]]]]];
          do 2 (split; [assumption|]); exists d, f;
          do 2 (split; [assumption|]); intros w v k P;
          specialize (U w v k P); now rewrite (E d f w v k M P) in *.
      - intros es a. split; intro T; inversion T; subst;
          eapply CallRun; eauto;
          match goal with
          | M : matches _ _ _ ?d ?f, P : permits _ _ ?d ?f ?w ?v ?k |- _ =>
            now rewrite (E d f w v k M P) in *
          end.
    Qed.
  End Continuation.

  (* Membership is constant outside a finite support. Combination
     needs to inspect only the union of the two exception sets. *)
  Record image := Image { outside : bool; points : list Z }.
  Definition member s x :=
    if in_dec Z.eq_dec x (points s) then negb (outside s) else outside s.
  Definition admits s x := member s x = true.
  Definition complement s := Image (negb (outside s)) (points s).
  Definition combine (op : bool -> bool -> bool) s t :=
    let d := op (outside s) (outside t) in
    Image d (filter (fun x => xorb d (op (member s x) (member t x)))
                    (nodup Z.eq_dec (points s ++ points t))).

  Lemma complement_exact s x :
      member (complement s) x = negb (member s x).
  Proof. unfold member, complement. simpl. now destruct in_dec. Qed.

  Theorem combine_exact op s t x :
      member (combine op s t) x = op (member s x) (member t x).
  Proof.
    unfold member at 1. cbn [combine points outside].
    destruct in_dec as [I|N].
    - apply filter_In in I as [_ D].
      destruct (op (outside s) (outside t)), (op (member s x) (member t x));
        simpl in *; congruence.
    - destruct (in_dec Z.eq_dec x (points s ++ points t)) as [I|A].
      + rewrite filter_In, nodup_In in N.
        destruct (op (outside s) (outside t)), (op (member s x) (member t x));
          simpl in *; intuition congruence.
      + rewrite in_app_iff in A. unfold member. destruct in_dec, in_dec; tauto.
  Qed.

  (* Taking (andb,true) or (orb,false) yields guarded universal or
     existential quantification over the supplied finite domain. *)
  Corollary fold_exact {I} op d (body : I -> image) indices x :
      member (fold_right (fun i => combine op (body i)) (Image d []) indices) x =
      fold_right (fun i => op (member (body i) x)) d indices.
  Proof.
    induction indices; [reflexivity|]. cbn [fold_right].
    now rewrite combine_exact, IHindices.
  Qed.

  Definition other s := outside s || existsb bit (points s).
  Definition bits s :=
    (if member s 0 then [false] else []) ++ (if other s then [true] else []).
  Definition propose s := agree_image Bool.bool_dec (bits s).

  Lemma other_exact s :
      other s = true <-> exists x, admits s x /\ x <> 0.
  Proof.
    unfold other, admits. rewrite orb_true_iff, existsb_exists. split.
    - destruct (outside s) eqn:D.
      + intros _. assert (F : forall xs : list Z,
            exists z, 0 < z /\ forall y, In y xs -> y < z).
        { induction xs as [|a xs [z [P H]]].
          - exists 1. split; [lia|contradiction].
          - exists (Z.max a z + 1). split; [lia|].
            intros y [<-|I]; [lia|specialize (H y I); lia]. }
        destruct (F (points s)) as [x [P H]]. exists x. split; [|lia].
        unfold member. destruct in_dec as [I|]; [specialize (H x I); lia|assumption].
      + intros [H|[x [I E]]]; [discriminate|].
        unfold bit in E. apply negb_true_iff, Z.eqb_neq in E.
        exists x. split; [|exact E]. unfold member. rewrite D. now destruct in_dec.
    - intros [x [H N]]. unfold member in H. destruct in_dec as [I|].
      + right. exists x. split; [assumption|]. now apply negb_true_iff, Z.eqb_neq.
      + now left.
  Qed.

  Lemma bits_exact s b :
      In b (bits s) <-> visible (admits s) bit b.
  Proof.
    unfold bits, visible, bit. rewrite in_app_iff. destruct b.
    - setoid_rewrite negb_true_iff. setoid_rewrite Z.eqb_neq.
      rewrite <- other_exact. destruct (member s 0), (other s); simpl; intuition congruence.
    - setoid_rewrite negb_false_iff. setoid_rewrite Z.eqb_eq.
      assert (E : (exists x, admits s x /\ x = 0) <-> member s 0 = true).
      { split; [intros [x [H ->]]; exact H|intro H; now exists 0]. }
      rewrite E. destruct (member s 0), (other s); simpl; intuition congruence.
  Qed.

  Theorem proposal_exact s b :
      propose s = Some b <-> visible (admits s) bit b /\ checked (admits s) (Some b).
  Proof.
    unfold propose. rewrite agreement_exact, guard_exact, substitution_exact.
    setoid_rewrite bits_exact. split.
    - intros [H U]. split; [assumption|]. intros x I. apply U. now exists x.
    - intros [H U]. split; [assumption|]. intros y [x [I <-]]. now apply U.
  Qed.

  (* An overapproximation suffices for the guard. Inhabitation of
     the image need not imply inhabitation of the actual relation. *)
  Corollary checked_from_cover (R : Z -> Prop) s :
      (forall x, R x -> admits s x) -> checked R (propose s).
  Proof.
    intro C. destruct (propose s) as [b|] eqn:E; [|exact I].
    apply proposal_exact in E as [_ G].
    rewrite guard_exact, substitution_exact in G |- *.
    intros x H. now apply G, C.
  Qed.

  Example same_bit_distinct_values :
      propose (Image true [0]) = Some true /\
      ~ exists v, interchangeable (admits (Image true [0])) (fun x => x) v.
  Proof.
    split; [reflexivity|]. intros [v H]. rewrite substitution_exact in H.
    pose proof (H 1 eq_refl). pose proof (H 2 eq_refl). congruence.
  Qed.

  Theorem undecided_exact s :
      propose s = None <->
      (forall x, ~ admits s x) \/ (admits s 0 /\ exists x, admits s x /\ x <> 0).
  Proof.
    assert (E : (forall x, ~ admits s x) <-> ~ admits s 0 /\ other s <> true).
    { rewrite other_exact. split.
      - intro N. split; [apply N|intros [x [I _]]; exact (N x I)].
      - intros [N M] x I. destruct (Z.eq_dec x 0); subst; [contradiction|].
        apply M. now exists x. }
    rewrite E, <- other_exact. unfold admits, propose, bits.
    destruct (member s 0), (other s); simpl; intuition congruence.
  Qed.
End NullObservation.

Lemma arrangement_support {A : Type} (xs : list A)
    (guard : list A -> Prop) (keep : list A -> bool) :
    (forall ys, Permutation ys xs -> keep ys = false -> ~ guard ys) ->
    supports (fun ys => Permutation ys xs /\ guard ys) (arrangements xs) keep.
Proof.
  intros E ys [P G]. split; [now apply enumeration_exact|].
  destruct (keep ys) eqn:K; [reflexivity|]. exfalso. exact (E ys P K G).
Qed.

Theorem arrangement_conflict {A B : Type} (xs : list A)
    (guard : list A -> Prop) (keep : list A -> bool)
    (view : list A -> B) (test : B -> Prop) :
    (forall ys, Permutation ys xs -> keep ys = false -> ~ guard ys) ->
    Forall (fun b => ~ test b) (observations (arrangements xs) keep view) ->
    incompatible (visible (fun ys => Permutation ys xs /\ guard ys) view) test.
Proof.
  intros E F. eapply refute_projection; [apply arrangement_support; exact E|exact F].
Qed.

Theorem guarded_projection {A B W : Type} (xs : list A)
    (guard : list A -> Prop) (keep : list A -> bool)
    (view : list A -> B) (eqd : forall x y : B, {x = y} + {x <> y})
    b (post : list A -> B -> W -> Prop) :
    (forall ys, Permutation ys xs -> keep ys = false -> ~ guard ys) ->
    agree_image eqd (observations (arrangements xs) keep view) = Some b ->
    ((forall ys, Permutation ys xs /\ guard ys -> exists w, post ys (view ys) w) <->
     (forall ys, Permutation ys xs /\ guard ys -> exists w, post ys b w)).
Proof.
  intros E H. eapply shared_witness; [|exact H]. now apply arrangement_support.
Qed.

(* Root indices name propositions in one fixed context. A cache key
   names a relation and a branch test on the same result. A use in a
   particular root must supply both facts from that root's premises. *)
Section Sharing.
  Context {State Value Witness : Type}.
  Variable relation test : nat -> Value -> Prop.
  Variable premise : nat -> State -> Prop.
  Variable post : nat -> State -> Witness -> Prop.
  Variable uses : nat -> list nat.
  Variable cache : list nat.

  Definition root_valid (i : nat) :=
    forall s, premise i s -> exists w, post i s w.

  Definition listed (ids : list nat) i :=
    if in_dec Nat.eq_dec i ids then true else false.

  Definition pruned i := existsb (listed cache) (uses i).
  Definition residual (ids : list nat) :=
    filter (fun i => negb (pruned i)) (nodup Nat.eq_dec ids).

  Lemma residual_membership ids i :
      In i (residual ids) <-> In i ids /\ pruned i = false.
  Proof. unfold residual. now rewrite filter_In, nodup_In, negb_true_iff. Qed.

  Hypothesis cache_valid : forall k,
    In k cache -> incompatible (relation k) (test k).
  Hypothesis local_use : forall i k, In k cache -> In k (uses i) ->
    forall s, premise i s -> exists v, relation k v /\ test k v.

  Theorem feasible_retained ids i s :
      In i ids -> premise i s -> In i (residual ids).
  Proof.
    intros I H. apply residual_membership. split; [assumption|].
    destruct (pruned i) eqn:E; [|reflexivity].
    apply existsb_exists in E as [k [U K]].
    unfold listed in K. destruct (in_dec Nat.eq_dec k cache) as [C|N]; [|discriminate].
    destruct (@local_use i k C U s H) as [v [R T]].
    exfalso. exact (@cache_valid k C v R T).
  Qed.

  Theorem shared_contradictions ids :
      Forall root_valid ids <-> Forall root_valid (residual ids).
  Proof.
    rewrite !Forall_forall. split.
    - intros H i I. apply H. now apply residual_membership in I as [I _].
    - intros H i I s P. apply (H i (@feasible_retained ids i s I P) s P).
  Qed.

  (* One proof of a surviving root can serve multiple requests. The
     ledger below still has one position per original VC occurrence. *)
  Variable proved : list nat.
  Definition covered (ids : list nat) :=
    match ids with
    | [] => false
    | _ :: _ => forallb (listed proved) (residual ids)
    end.

  Theorem coverage_exact ids :
      covered ids = true <->
      ids <> [] /\ forall i, In i ids -> pruned i = true \/ In i proved.
  Proof.
    destruct ids as [|a ids].
    - split; [discriminate|intros [N _]; contradiction].
    - unfold covered. rewrite forallb_forall. split.
      + intro H. split; [discriminate|]. intros i I.
        destruct (pruned i) eqn:P; [now left|right].
        specialize (H i (proj2 (residual_membership _ _) (conj I P))).
        unfold listed in H. destruct (in_dec Nat.eq_dec i proved); [assumption|discriminate].
      + intros [_ H] i I. apply residual_membership in I as [I P].
        specialize (H i I). unfold listed.
        destruct (in_dec Nat.eq_dec i proved) as [Y|N]; [reflexivity|].
        destruct H as [T|T]; [rewrite T in P; discriminate|contradiction].
  Qed.

  Hypothesis direct_valid : forall i, In i proved -> root_valid i.

  Theorem covered_roots ids :
      covered ids = true -> Forall root_valid ids.
  Proof.
    rewrite coverage_exact. intros [_ H]. apply shared_contradictions.
    rewrite Forall_forall. intros i I. apply residual_membership in I as [I P].
    apply direct_valid. destruct (H i I); congruence.
  Qed.

  Record request := Request {
    required : list nat;
    original_goal : Prop;
    assemble : Forall root_valid required -> original_goal
  }.

  Definition certify (r : request) :=
    GuardChecks.GoalAt (original_goal r) (covered (required r)).
  Definition root_ledger (rows : list (option request)) : GuardChecks.ledger :=
    map (option_map certify) rows.

  Theorem ledger_coverage rows plan :
      GuardChecks.sound_on (root_ledger rows) plan.
  Proof.
    intros i G _ H. unfold root_ledger in H. rewrite nth_error_map in H.
    destruct (nth_error rows i) as [[r|]|]; try discriminate.
    cbn [option_map certify] in H. inversion H; subst.
    apply assemble, covered_roots. assumption.
  Qed.

  (* Composition with the two guard checks of each call event. *)
  Theorem projected_trace {X B : Type} (n : Z) (gen : @generator X B)
      rows plan t h es gs a :
      draft n gen t h es gs a ->
      GuardChecks.aligned (root_ledger rows) plan gs ->
      GuardChecks.check (root_ledger rows) plan = true ->
      passes n a -> follows n t h es a /\ satisfies n a.
  Proof.
    intros D A C. apply (@GuardChecks.audit_pass X B n gen
      (root_ledger rows) plan t h es gs a).
    exact (conj D (conj A (conj (ledger_coverage rows plan) C))).
  Qed.
End Sharing.

(* Across several VCs the cost counted here is the number of distinct
   residual roots requested, for one fixed cache of contradictions. *)
Section Scheduling.
  Context (uses : nat -> list nat) (cache : list nat).
  Definition schedule (groups : list (list nat)) :=
    residual uses cache (concat groups).

  Theorem schedule_covers groups :
      Forall (fun ids => ids <> []) groups ->
      Forall (fun ids => covered uses cache (schedule groups) ids = true) groups.
  Proof.
    rewrite !Forall_forall. intros H ids I. apply coverage_exact.
    split; [now apply H|]. intros i K.
    destruct (pruned uses cache i) eqn:E; [now left|right].
    apply residual_membership. split; [apply in_concat; now exists ids|assumption].
  Qed.

  Theorem minimum_schedule groups done :
      Forall (fun ids => covered uses cache done ids = true) groups ->
      length (schedule groups) <= length done.
  Proof.
    intro H. apply NoDup_incl_length.
    - apply NoDup_filter, NoDup_nodup.
    - intros i I. apply residual_membership in I as [I P].
      apply in_concat in I as [ids [K I]]. rewrite Forall_forall in H.
      specialize (H _ K). apply coverage_exact in H as [_ H].
      destruct (H i I) as [E|D]; [rewrite E in P; discriminate|exact D].
  Qed.
End Scheduling.
