From Coq Require Import List Bool.
Require Import ContractBounds OutcomeCardinality EntrySynthesis Realizability.
Set Implicit Arguments.

(* The client supplies two sets of events. A required event must be
   possible. A permitted event need not be realized. No consistency or
   uniqueness assumption about the client is necessary to report a fault. *)
Record obligation (E : Type) := {
  required : E -> Prop;
  permitted : E -> Prop
}.

Section Expectations.
  Context {E : Type}.
  Variable T : obligation E.

  Definition meets (A : E -> Prop) :=
    (forall e, required T e -> A e) /\ (forall e, A e -> permitted T e).
  Definition fault (A : E -> Prop) e :=
    (required T e /\ ~ A e) \/ (A e /\ ~ permitted T e).

  Theorem fault_refutes A e : fault A e -> ~ meets A.
  Proof. intros [[H N]|[H N]] [L U]; [exact (N (L e H))|exact (N (U e H))]. Qed.

  Theorem no_fault_iff A :
    (forall e, A e \/ ~ A e) -> (forall e, permitted T e \/ ~ permitted T e) ->
    (meets A <-> forall e, ~ fault A e).
  Proof.
    intros D P. split.
    - intros M e F. exact (fault_refutes F M).
    - intros F. split; intros e H; specialize (F e); unfold fault in F.
      + destruct (D e); tauto.
      + destruct (P e); tauto.
  Qed.

  Theorem consistency A :
    meets A -> forall e, required T e -> permitted T e.
  Proof. intros [L U] e H. now apply U, L. Qed.
End Expectations.

Definition exact_obligation {E : Type} (P : E -> Prop) : obligation E :=
  {| required := P; permitted := P |}.

Theorem exact_behavior {E : Type} (P A : E -> Prop) :
  meets (exact_obligation P) A <-> forall e, A e <-> P e.
Proof.
  split.
  - intros [L U] e. split; [exact (U e)|exact (L e)].
  - intro H. split; intro e; apply H.
Qed.

(* Two different singletons pass precisely the same cardinality test,
   while witnessing both directions of a behavioral discrepancy. *)
Theorem singleton_disagreement {O : Type} (A D : O -> Prop) y z :
  singleton A -> singleton D -> A y -> D z -> y <> z ->
  has_count A One /\ has_count D One /\
  (A y /\ ~ D y) /\ (D z /\ ~ A z) /\ ~ meets (exact_obligation D) A.
Proof.
  intros S T Y Z N.
  pose proof (proj2 (proj1 (singleton_iff A) S)) as F.
  pose proof (proj2 (proj1 (singleton_iff D) T)) as G.
  assert (B : ~ D y) by (intro H; exact (N (G _ _ H Z))).
  assert (M : ~ A z) by (intro H; exact (N (F _ _ Y H))).
  split; [exact S|]. split; [exact T|]. split; [now split|].
  split; [now split|]. intros [_ U]. exact (B (U _ Y)).
Qed.

(* Events distinguish refusal from an accepted input lacking an exit.
   A demand is scoped to an expected input. Setting demand = allow tests
   every permitted alternative, while the empty demand checks safety. *)
Inductive event (X O : Type) :=
| call : X -> event X O
| answer : X -> O -> event X O.
Arguments call {X O} _.
Arguments answer {X O} _ _.

Section Interface.
  Context {X O : Type}.
  Variable accepts : X -> Prop.
  Variable outputs : X -> O -> Prop.
  Variable expected : X -> Prop.
  Variable demand allow : X -> O -> Prop.

  Definition behavior (e : event X O) :=
    match e with
    | call x => accepts x
    | answer x o => accepts x /\ outputs x o
    end.

  Definition interface : obligation (event X O) :=
    {| required := fun e => match e with
         | call x => expected x
         | answer x o => expected x /\ demand x o
         end;
       permitted := fun e => match e with
         | call _ => True
         | answer x o => expected x -> allow x o
         end |}.

  Theorem interface_rules :
    meets interface behavior <->
    (forall x, expected x -> accepts x) /\
    (forall x o, expected x -> demand x o -> outputs x o) /\
    (forall x o, expected x -> accepts x -> outputs x o -> allow x o).
  Proof.
    split.
    - intros [L U]. split; [intro x; exact (L (call x))|]. split.
      + intros x o X' D. exact (proj2 (L (answer x o) (conj X' D))).
      + intros x o X' A Y. exact (U (answer x o) (conj A Y) X').
    - intros [I [D P]]. split; intros [x|x o]; cbn.
      + apply I.
      + intros [H Y]. split; [now apply I|now apply D].
      + now constructor.
      + intros [A Y] H. now apply P.
  Qed.

  Theorem refused x :
    expected x -> ~ accepts x -> fault interface behavior (call x).
  Proof. intros E N. left. now split. Qed.

  Theorem forbidden x o :
    expected x -> accepts x -> outputs x o -> ~ allow x o ->
    fault interface behavior (answer x o).
  Proof.
    intros E A Y N. right. split; [now split|]. intro P. exact (N (P E)).
  Qed.

  Theorem excluded x o :
    expected x -> demand x o -> ~ outputs x o ->
    fault interface behavior (answer x o).
  Proof.
    intros E D N. left. split; [now split|]. intros [_ Y]. contradiction.
  Qed.
End Interface.

(* Membership uses the inner approximation. Absence uses the outer one.
   Interchanging the two bounds yields a necessary test for any fault. *)
Section Bounds.
  Context {E : Type}.

  Definition encloses (L A U : E -> Prop) :=
    (forall e, L e -> A e) /\ (forall e, A e -> U e).
  Definition tighter (L U L' U' : E -> Prop) :=
    (forall e, L e -> L' e) /\ (forall e, U' e -> U e).

  Variable T : obligation E.
  Definition discrepancy (L U : E -> Prop) e :=
    (required T e /\ ~ U e) \/ (L e /\ ~ permitted T e).
  Definition certified (L U : E -> Prop) :=
    (forall e, required T e -> L e) /\ (forall e, U e -> permitted T e).

  Theorem discrepancy_stable L U L' U' e :
    tighter L U L' U' -> discrepancy L U e -> discrepancy L' U' e.
  Proof.
    intros [P Q] [[R N]|[H N]].
    - left. split; [exact R|]. intro Y. exact (N (Q e Y)).
    - right. split; [now apply P|exact N].
  Qed.

  Theorem certified_stable L U L' U' :
    tighter L U L' U' -> certified L U -> certified L' U'.
  Proof.
    intros [P Q] [R S]. split; intros e H; [now apply P, R|now apply S, Q].
  Qed.

  Theorem discrepancy_bounds L A U e :
    encloses L A U ->
    (discrepancy L U e -> fault T A e) /\
    (fault T A e -> discrepancy U L e).
  Proof.
    intros [P Q]. split; apply discrepancy_stable; now split.
  Qed.

  Theorem acceptance_bounds L A U :
    encloses L A U ->
    (certified L U -> meets T A) /\ (meets T A -> certified U L).
  Proof.
    intros [P Q]. split; apply certified_stable; now split.
  Qed.
End Bounds.

Definition all_observations {O : Type} (A P : O -> Prop) :=
  forall o, A o -> P o.
Definition some_observation {O : Type} (A P : O -> Prop) :=
  exists o, A o /\ P o.

(* The guard is fixed before inspecting the outcome. D contains all
   the selected logical entries. An all test needs an actual transition,
   whereas a some test needs a witness separately for each input. *)
Section LogicalTests.
  Context {I O : Type}.
  Definition entry_law (D : I -> Prop) := exists i, D i.
  Definition transition (D : I -> Prop) (R : I -> O -> Prop) (p : I * O) :=
    D (fst p) /\ R (fst p) (snd p).
  Definition all_law (T : I * O -> Prop) (P : I * O -> Prop) :=
    (exists e, T e) /\ all_observations T P.
  Definition some_law (D : I -> Prop) (R P : I -> O -> Prop) :=
    entry_law D /\ forall i, D i -> some_observation (R i) (P i).

  Theorem entry_bounds L D U :
    encloses L D U ->
    (entry_law L -> entry_law D) /\ (~ entry_law U -> ~ entry_law D).
  Proof.
    intros [A B]. split.
    - intros [i H]. exists i. auto.
    - intros N [i H]. apply N. exists i. auto.
  Qed.

  Theorem all_bounds L T U P :
    encloses L T U ->
    (((exists e, L e) /\ all_observations U P) -> all_law T P) /\
    (forall e, L e -> ~ P e -> ~ all_law T P).
  Proof.
    intros [A B]. split.
    - intros [[e H] F]. split; [exists e; auto|].
      intros d D. now apply F, B.
    - intros e H N [_ F]. exact (N (F e (A e H))).
  Qed.

  Theorem some_bounds L D U R T S P :
    encloses L D U -> (forall i, encloses (R i) (T i) (S i)) ->
    ((entry_law L /\ (forall i, U i -> some_observation (R i) (P i))) ->
      some_law D T P) /\
    (forall i, L i -> ~ some_observation (S i) (P i) -> ~ some_law D T P).
  Proof.
    intros [A B] C. split.
    - intros [[i H] F]. split; [exists i; auto|].
      intros j J. destruct (F j (B j J)) as [o [K V]].
      exists o. split; [now apply (proj1 (C j))|exact V].
    - intros i H N [_ F]. destruct (F i (A i H)) as [o [K V]].
      apply N. exists o. split; [now apply (proj2 (C i))|exact V].
  Qed.
End LogicalTests.

(* A view may forget locations or identify many physical outputs.
   First intersect the binding-specific output sets, then observe a
   single physical output in that intersection. *)
Section Declaration.
  Context {Args Logic Before Raw X Y O : Type}.
  Local Notation I := (entry Args Logic Before).
  Local Notation Ctr := (@contract Args Logic Before Raw).
  Variable B : I -> Prop.
  Variable visible : I -> X.
  Variable projects : I -> Raw -> Y -> Prop.
  Variable read : X -> Y -> O -> Prop.

  Definition observable (D E : Ctr) x o :=
    exists y, common B visible projects D E x y /\ read x y o.
  Definition surface (D G E : Ctr) :=
    behavior (active B visible D) (observable G E).

  (* A row fixes all the logical witnesses in the input. Testing a
     row does not require enumerating the other explanations of x. *)
  Definition row_view (C : Ctr) i o :=
    exists y, admits_output C projects i y /\ read (visible i) y o.

  Theorem row_entry (C : Ctr) x i :
    binding B visible C x i -> legal B C i /\ active B visible C x.
  Proof. intro H. split; [exact (proj1 H)|now exists i]. Qed.

  Theorem guarded_entry (C : Ctr) (when : X -> Prop) :
    entry_law (fun i => legal B C i /\ when (visible i)) <->
    exists x, active B visible C x /\ when x.
  Proof.
    split.
    - intros [i [L W]]. exists (visible i). split; [exists i; now split|exact W].
    - intros [x [[i [L <-]] W]]. now exists i.
  Qed.

  Theorem entry_refusal (C : Ctr) x :
    ~ active B visible C x <->
    forall i, B i -> visible i = x -> ~ requires C i.
  Proof.
    split.
    - intros N i G E H. apply N. exists i. now repeat split.
    - intros N [i [[G H] E]]. exact (N i G E H).
  Qed.

  Theorem common_in_row C x i :
    binding B visible C x i ->
    forall o, observable C C x o -> row_view C i o.
  Proof.
    intros H o [y [K V]]. exists y. split; [exact (K i H)|].
    now rewrite (proj2 H).
  Qed.

  Theorem row_evidence C x i P :
    binding B visible C x i ->
    (all_observations (row_view C i) P -> all_observations (observable C C x) P) /\
    (some_observation (observable C C x) P -> some_observation (row_view C i) P) /\
    (~ some_observation (row_view C i) P -> ~ some_observation (observable C C x) P).
  Proof.
    intro H. pose proof (common_in_row H) as sub.
    assert (S : some_observation (observable C C x) P -> some_observation (row_view C i) P).
    { intros [o [A V]]. exists o. auto. }
    split; [intros F o A; now apply F, sub|tauto].
  Qed.

  Theorem unique_explanation C x i :
    binding B visible C x i ->
    (forall j, binding B visible C x j -> j = i) ->
    forall o, row_view C i o <-> observable C C x o.
  Proof.
    intros H U o. split; [|exact (common_in_row (o:=o) H)].
    intros [y [A V]]. exists y. split.
    - intros j J. now rewrite (U j J).
    - now rewrite <- (proj2 H).
  Qed.

  Theorem unique_evidence C x i P :
    binding B visible C x i ->
    (forall j, binding B visible C x j -> j = i) ->
    (all_observations (row_view C i) P <-> all_observations (observable C C x) P) /\
    (some_observation (row_view C i) P <-> some_observation (observable C C x) P).
  Proof.
    intros H U. unfold all_observations, some_observation.
    now setoid_rewrite (unique_explanation H U).
  Qed.

  Theorem nonvacuous_row C x i P :
    binding B visible C x i ->
    (exists y, common B visible projects C C x y) ->
    (forall y, common B visible projects C C x y -> exists o, read x y o) ->
    all_observations (row_view C i) P ->
    some_observation (observable C C x) P.
  Proof.
    intros H [y K] T A. destruct (T y K) as [o V].
    assert (W : observable C C x o) by now exists y.
    exists o. split; [exact W|]. apply A. exact (common_in_row H W).
  Qed.

  Theorem implementation_free C :
    realizable B visible projects C ->
    forall x o, surface C C C (answer x o) <->
      active B visible C x /\
      exists run, nonblocking B visible C run /\ conforms B C visible projects run /\
                  exists y, run x y /\ read x y o.
  Proof.
    intros R x o. split.
    - intros [A W]. split; [exact A|].
      exists (common B visible projects C C). split; [exact R|].
      split; [now apply greatest_relation|exact W].
    - intros [A [run [_ [S [y [H P]]]]]]. split; [exact A|].
      exists y. split; [|exact P].
      exact (proj1 (greatest_relation B visible projects C run) S x y H).
  Qed.

  (* The universal quantifier over hidden entries reverses the
     approximation used for its guard. The active-input check and the
     existential postcondition both retain the original polarity. *)
  Theorem surface_bounds L C U :
    (forall i, legal B L i -> legal B C i) ->
    (forall i, legal B C i -> legal B U i) ->
    (forall i, legal B C i -> forall y,
       admits_output L projects i y -> admits_output C projects i y) ->
    (forall i, legal B C i -> forall y,
       admits_output C projects i y -> admits_output U projects i y) ->
    encloses (surface L U L) (surface C C C) (surface U L U).
  Proof.
    intros LC CU low high.
    assert (AL : forall x, active B visible L x -> active B visible C x).
    { intros x [i [H E]]. exists i. split; [now apply LC|exact E]. }
    assert (AU : forall x, active B visible C x -> active B visible U x).
    { intros x [i [H E]]. exists i. split; [now apply CU|exact E]. }
    split; intros [x|x o] H; [now apply AL| |now apply AU|].
    - destruct H as [A [y [K V]]]. split; [now apply AL|].
      exists y. split; [|exact V]. intros i [C' E]. apply (low i C'), K.
      split; [now apply CU|exact E].
    - destruct H as [A [y [K V]]]. split; [now apply AU|].
      exists y. split; [|exact V]. intros i [L' E]. apply (high i (LC i L')), K.
      split; [now apply LC|exact E].
  Qed.

  (* A negative observation test must rule out all physical witnesses.
     Different witnesses may be refuted by different hidden bindings. *)
  Theorem exclude_by_bindings C x o :
    (forall y, read x y o -> exists i, binding B visible C x i /\
      ~ admits_output C projects i y) ->
    ~ observable C C x o.
  Proof.
    intros H [y [K V]]. destruct (H y V) as [i [L N]]. exact (N (K i L)).
  Qed.
End Declaration.

(* Descent is equality of observation sets, including the empty set.
   Representations may be relational and a single abstract input may
   name many concrete inputs. The proof chooses no representative. *)
Section Representations.
  Context {A X O : Type}.
  Variable represents : A -> X -> Prop.

  Definition invariant (R : X -> O -> Prop) :=
    forall a x z, represents a x -> represents a z ->
      forall o, R x o -> R z o.

  Theorem representation_factorization R :
    invariant R <->
    exists abstract : A -> O -> Prop,
      forall a x, represents a x -> forall o, R x o <-> abstract a o.
  Proof.
    split.
    - intros H. exists (fun a o => exists x, represents a x /\ R x o).
      intros a x X' o. split; [intro V; now exists x|].
      intros [z [Z V]]. exact (H _ _ _ Z X' _ V).
    - intros [M H] a x z L K o V. apply (H a z K). now apply (H a x L).
  Qed.

  Theorem representation_witness (L R U : X -> O -> Prop) a x z o :
    (forall w, encloses (L w) (R w) (U w)) ->
    represents a x -> represents a z -> L x o -> ~ U z o -> ~ invariant R.
  Proof.
    intros B X' Z H N I. apply N, (proj2 (B z)).
    apply (I a x z X' Z). now apply (proj1 (B x)).
  Qed.
End Representations.

(* Universal pair checks and matching checks have different polarities.
   The former examines every pair of feasible events. The latter lets
   each event be matched by a possibly different event on the right. *)
Section TwoTests.
  Context {E F : Type}.
  Variable relation : E -> F -> Prop.

  Definition paired (A : E -> Prop) (B : F -> Prop) (p : E * F) :=
    A (fst p) /\ B (snd p).
  Definition pair_rule : obligation (E * F) :=
    {| required := fun _ => False;
       permitted := fun p => relation (fst p) (snd p) |}.

  Theorem pair_test A B :
    meets pair_rule (paired A B) <->
    forall x y, A x -> B y -> relation x y.
  Proof.
    split.
    - intros [_ H] x y X Y. exact (H (x,y) (conj X Y)).
    - intros H. split; [intros p []|].
      intros [x y] [X Y]. exact (H x y X Y).
  Qed.

  Theorem pair_bounds L A U M B V :
    encloses L A U -> encloses M B V ->
    encloses (paired L M) (paired A B) (paired U V).
  Proof.
    intros [H K] [D Q]. split; intros p [X Y]; split; auto.
  Qed.

  Theorem pair_witness L A U M B V x y :
    encloses L A U -> encloses M B V ->
    L x -> M y -> ~ relation x y -> fault pair_rule (paired A B) (x,y).
  Proof.
    intros [H _] [K _] X Y N. right. split; [split; auto|exact N].
  Qed.

  Definition matches (A : E -> Prop) (B : F -> Prop) :=
    forall x, A x -> exists y, B y /\ relation x y.

  Theorem matching_bounds L A U M B V :
    encloses L A U -> encloses M B V ->
    (matches U M -> matches A B) /\ (matches A B -> matches L V).
  Proof.
    intros [LA AU] [MB BV]. split; intros H x X.
    - destruct (H x (AU x X)) as [y [Y R]]. exists y. auto.
    - destruct (H x (LA x X)) as [y [Y R]]. exists y. auto.
  Qed.

  Theorem unmatched_witness L A U M B V x :
    encloses L A U -> encloses M B V ->
    L x -> (forall y, V y -> ~ relation x y) -> ~ matches A B.
  Proof.
    intros [H _] [_ K] X N S. destruct (S x (H x X)) as [y [Y R]].
    exact (N y (K y Y) R).
  Qed.
End TwoTests.

(* Projection and intersection need not commute. Every row permits
   a shared exit and a private exit tagged by its hidden parameter.
   The observer forgets the tag. The shared exit keeps the example
   nonblocking even when the tags differ. *)
Section ForgetfulRead.
  Context {H O : Type}.
  Variable stable tagged : O.
  Local Notation I := (entry unit H unit).
  Definition open_row (_ : I) := True.
  Definition hide (_ : I) := tt.
  Definition retain (_ : I) (w y : option H) := w = y.
  Definition forget_tag (_ : unit) (y : option H) o :=
    match y with None => stable = o | Some _ => tagged = o end.
  Definition family : @contract unit H unit (option H) :=
    {| requires := open_row;
       ensures := fun i y => y = None \/ y = Some (logical i) |}.
  Local Notation shared := (observable open_row hide retain forget_tag family family tt).
  Local Notation row := (row_view hide retain forget_tag family).

  Theorem strict_projection (a b : H) :
    a <> b -> stable <> tagged ->
    shared stable /\ all_observations shared (eq stable) /\
    ~ some_observation shared (eq tagged) /\
    forall i, binding open_row hide family tt i /\
      some_observation (row i) (eq tagged) /\ ~ all_observations (row i) (eq stable).
  Proof.
    intros D N.
    assert (entry_ok : forall i, binding open_row hide family tt i) by now repeat split.
    assert (K : all_observations shared (eq stable)).
    { intros o [[h|] [F V]]; [|exact V].
      destruct (F _ (entry_ok (@Build_entry unit H unit tt a tt))) as [x [X E]].
      destruct (F _ (entry_ok (@Build_entry unit H unit tt b tt))) as [y [Y J]].
      unfold retain in *. cbn in X, Y. destruct X, Y; congruence. }
    split.
    - exists None. split; [|reflexivity].
      intros i _. exists None. split; [now left|reflexivity].
    - split; [exact K|]. split.
      + intros [o [V <-]]. exact (N (K _ V)).
      + intro i. split; [apply entry_ok|].
        assert (T : row i tagged).
        { exists (Some (logical i)). split; [|reflexivity].
          exists (Some (logical i)). split; [now right|reflexivity]. }
        split; [now exists tagged|]. intro F. exact (N (F _ T)).
  Qed.
End ForgetfulRead.

(* Search for a conclusive counterexample before inspecting any
   unresolved event. Exhaustiveness is required only to certify a pass. *)
Inductive verdict (E : Type) :=
| Pass : verdict E
| Fail : E -> verdict E
| Pending : E -> verdict E.
Arguments Pass {E}.
Arguments Fail {E} _.
Arguments Pending {E} _.

Section FiniteTests.
  Context {E : Type}.
  Variable need allow : E -> bool.

  Definition yes (f : E -> bool) e := f e = true.
  Definition client : obligation E := {| required := yes need; permitted := yes allow |}.
  Definition flag (lo hi : E -> bool) e :=
    (need e && negb (hi e)) || (lo e && negb (allow e)).

  Lemma flag_spec lo hi e :
    flag lo hi e = true <-> discrepancy client (yes lo) (yes hi) e.
  Proof.
    unfold flag, discrepancy, client, yes. cbn.
    rewrite Bool.orb_true_iff, !Bool.andb_true_iff, !Bool.negb_true_iff.
    now rewrite !Bool.not_true_iff_false.
  Qed.

  Variable lo hi : E -> bool.
  Variable tests : list E.

  Definition diagnose :=
    match find (flag lo hi) tests with
    | Some e => Fail e
    | None => match find (flag hi lo) tests with
              | Some e => Pending e
              | None => Pass
              end
    end.

  Definition exhaustive := forall e, yes need e \/ yes hi e -> In e tests.

  Theorem failure_sound A e :
    encloses (yes lo) A (yes hi) -> diagnose = Fail e ->
    In e tests /\ fault client A e.
  Proof.
    intros B. unfold diagnose.
    destruct (find (flag lo hi) tests) as [d|] eqn:F.
    - intro H. injection H as ->. apply find_some in F as [I W].
      split; [exact I|]. apply (proj1 (discrepancy_bounds client e B)). now apply flag_spec.
    - destruct (find (flag hi lo) tests); discriminate.
  Qed.

  Theorem pass_sound A :
    encloses (yes lo) A (yes hi) -> exhaustive -> diagnose = Pass -> meets client A.
  Proof.
    intros B C H. unfold diagnose in H.
    destruct (find (flag lo hi) tests); [discriminate|].
    destruct (find (flag hi lo) tests) eqn:F; [discriminate|].
    assert (clear : forall e, In e tests -> ~ discrepancy client (yes hi) (yes lo) e).
    { intros e I W. apply flag_spec in W.
      rewrite (find_none _ _ F e I) in W. discriminate. }
    apply (proj1 (acceptance_bounds client B)). split.
    - intros e E'. destruct (lo e) eqn:L; [exact L|].
      exfalso. apply (clear e (C e (or_introl E'))). left. split; [exact E'|].
      unfold yes. congruence.
    - intros e E'. destruct (allow e) eqn:P; [exact P|].
      exfalso. apply (clear e (C e (or_intror E'))). right. split; [exact E'|].
      change (allow e <> true). congruence.
  Qed.

  Theorem pending_gap e :
    diagnose = Pending e ->
    In e tests /\ hi e = true /\ lo e = false /\
    (forall d, In d tests -> ~ discrepancy client (yes lo) (yes hi) d).
  Proof.
    unfold diagnose. destruct (find (flag lo hi) tests) eqn:F; [discriminate|].
    destruct (find (flag hi lo) tests) eqn:P; [|discriminate].
    intro H. injection H as ->. apply find_some in P as [I V].
    pose proof (find_none _ _ F e I) as W. split; [exact I|].
    assert (G : hi e = true /\ lo e = false).
    { unfold flag in V, W. destruct (hi e), (lo e), (need e), (allow e);
        cbn in *; intuition discriminate. }
    split; [exact (proj1 G)|]. split; [exact (proj2 G)|].
    intros d J K. apply flag_spec in K. rewrite (find_none _ _ F d J) in K. discriminate.
  Qed.
End FiniteTests.

(* Closing the interval on the tested support suffices. Agreement at
   unrelated points of an infinite event type is unnecessary. *)
Section ExactTests.
  Context {E : Type}.
  Variable need allow lo hi : E -> bool.
  Variable tests : list E.
  Variable A : E -> Prop.
  Hypothesis bounds : encloses (yes lo) A (yes hi).
  Hypothesis cover : exhaustive need hi tests.
  Hypothesis closed : forall e, In e tests -> lo e = hi e.

  Theorem finite_diagnosis :
    (diagnose need allow lo hi tests = Pass /\ meets (client need allow) A) \/
    exists e, diagnose need allow lo hi tests = Fail e /\
      In e tests /\ fault (client need allow) A e.
  Proof.
    destruct (diagnose need allow lo hi tests) as [|e|e] eqn:H.
    - left. split; [reflexivity|exact (pass_sound allow bounds cover H)].
    - right. exists e. split; [reflexivity|exact (failure_sound need allow tests bounds H)].
    - destruct (pending_gap _ _ _ _ _ H) as [I [U [L _]]].
      specialize (closed e I). congruence.
  Qed.

  Theorem finite_complete :
    (diagnose need allow lo hi tests = Pass <-> meets (client need allow) A) /\
    ((exists e, diagnose need allow lo hi tests = Fail e) <->
        exists e, fault (client need allow) A e).
  Proof.
    destruct finite_diagnosis as [[P M]|[e [F [_ W]]]].
    - split; [tauto|]. split.
      + intros [e H]. congruence.
      + intros [e H]. exact (False_rect _ (fault_refutes H M)).
    - split.
      + split; [congruence|]. intro M. exact (False_rect _ (fault_refutes W M)).
      + split; intros _; now exists e.
  Qed.

  Theorem decide_test :
    {meets (client need allow) A} + {exists e, In e tests /\ fault (client need allow) A e}.
  Proof.
    destruct (diagnose need allow lo hi tests) as [|e|e] eqn:H.
    - left. exact (pass_sound allow bounds cover H).
    - right. exists e. exact (failure_sound need allow tests bounds H).
    - exfalso. destruct (pending_gap _ _ _ _ _ H) as [I [U [L _]]].
      specialize (closed e I). congruence.
  Defined.
End ExactTests.
