From Coq Require Import List Bool ZArith Lia.
Require Import AffineDecision DecisionCore.
Import ListNotations.
Local Open Scope Z_scope.

(* Slots are intrinsically scoped. *)
Inductive slot : nat -> Type :=
| First {n} : slot (S n)
| Next {n} (i : slot n) : slot (S n).

Fixpoint index {n} (i : slot n) : nat :=
  match i with First => O | Next j => S (index j) end.

Definition values n := slot n -> Z.

Fixpoint push {n} : values n -> list Z -> list Z :=
  match n return values n -> list Z -> list Z with
  | O => fun _ tail => tail
  | S _ => fun f tail => f First :: push (fun i => f (Next i)) tail
  end.

Lemma read_push {n} (i : slot n) : forall (f : values n) tail,
  nth (index i) (push f tail) 0 = f i.
Proof.
  induction i; intros f tail; simpl; [reflexivity|].
  apply (IHi (fun j => f (Next j))).
Qed.

Lemma skip_push n k : forall (f : values n) tail,
  nth (n + k) (push f tail) 0 = nth k tail 0.
Proof.
  induction n; intros f tail; simpl; [reflexivity|apply IHn].
Qed.

Definition column (i : nat) := Build_linear (repeat 0 i ++ [1]) 0.

Lemma column_correct i x : value (column i) x = nth i x 0.
Proof.
  unfold value, column. cbn [coefficients offset]. rewrite Z.add_0_r.
  revert x. induction i; intros [|v x]; simpl; try reflexivity.
  - destruct v; reflexivity.
  - apply IHi.
Qed.

(* Spatial atoms consume evaluated operands. Both obligations are
   pointwise, so assertions may share arithmetic variables. *)
Record operations (Op : Type) := {
  meaning : Op -> list Z -> list Z -> Prop;
  emit : Op -> list linear -> list linear -> formula;
  emit_closed : forall o a b, admissible (emit o a b) = true;
  emit_correct : forall o a b rho x,
    eval rho x (emit o a b) = true <->
    meaning o (map (fun t => value t x) a) (map (fun t => value t x) b)
}.
Arguments meaning {Op} _ _ _ _.
Arguments emit {Op} _ _ _ _.
Arguments emit_closed {Op} _ _ _ _.
Arguments emit_correct {Op} _ _ _ _ _ _.

Section Translation.
  Context {Op : Type} (ops : operations Op).
  Variables (na nw np nq : nat).

  Record state := {
    arguments : values na;
    logical : values nw;
    before : values np;
    after1 : values (S nq);
    after2 : values (S nq)
  }.

  Definition arg_at (i : slot na) := index i.
  Definition with_at (i : slot nw) := (na + index i)%nat.
  Definition pre_at (i : slot np) := (na + (nw + index i))%nat.
  Definition left_at (i : slot (S nq)) := (na + (nw + (np + index i)))%nat.
  Definition right_at (i : slot (S nq)) :=
    (na + (nw + (np + (S nq + index i))))%nat.

  Definition represents (s : state) (x : list Z) :=
    (forall i, nth (arg_at i) x 0 = arguments s i) /\
    (forall i, nth (with_at i) x 0 = logical s i) /\
    (forall i, nth (pre_at i) x 0 = before s i) /\
    (forall i, nth (left_at i) x 0 = after1 s i) /\
    (forall i, nth (right_at i) x 0 = after2 s i).

  Definition pack s := push (arguments s) (push (logical s)
    (push (before s) (push (after1 s) (push (after2 s) [])))).

  Definition unpack x := Build_state
    (fun i => nth (arg_at i) x 0)
    (fun i => nth (with_at i) x 0)
    (fun i => nth (pre_at i) x 0)
    (fun i => nth (left_at i) x 0)
    (fun i => nth (right_at i) x 0).

  Theorem pack_correct s : represents s (pack s).
  Proof.
    unfold represents, pack, arg_at, with_at, pre_at, left_at, right_at.
    repeat split; intro i; repeat rewrite skip_push; apply read_push.
  Qed.

  Theorem unpack_correct x : represents (unpack x) x.
  Proof. repeat split; intros; reflexivity. Qed.

  Inductive term (n : nat) :=
  | Numeral (z : Z)
  | Argument (i : slot na)
  | WithVar (i : slot nw)
  | Local (i : slot n)
  | Plus (a b : term n)
  | Times (k : Z) (a : term n).
  Arguments Numeral {n} _.
  Arguments Argument {n} _.
  Arguments WithVar {n} _.
  Arguments Local {n} _.
  Arguments Plus {n} _ _.
  Arguments Times {n} _ _.

  Definition result : term (S nq) := Local First.

  Inductive condition (n : nat) :=
  | Truth (b : bool)
  | AtMost (a b : term n)
  | Equal (a b : term n)
  | Both (a b : condition n)
  | Either (a b : condition n)
  | Opposite (a : condition n).
  Arguments Truth {n} _.
  Arguments AtMost {n} _ _.
  Arguments Equal {n} _ _.
  Arguments Both {n} _ _.
  Arguments Either {n} _ _.
  Arguments Opposite {n} _.

  Record assertion (n : nat) := {
    pure : condition n;
    space : Op;
    operands : list (term n)
  }.
  Arguments pure {n} _.
  Arguments space {n} _.
  Arguments operands {n} _.

  Record contract := {
    requires : list (assertion np);
    ensures : list (assertion (S nq))
  }.

  Inductive binding :=
  | BindArg (i : slot na) (v : Z)
  | BindWith (i : slot nw) (v : Z).

  Inductive request :=
  | CheckEntry
  | CheckMember (filter : Op -> Op)
  | CheckTwo (apart : Op -> Op -> Op).

  Fixpoint denote {n} (s : state) (local : values n) (t : term n) : Z :=
    match t with
    | Numeral z => z
    | Argument i => arguments s i
    | WithVar i => logical s i
    | Local i => local i
    | Plus a b => denote s local a + denote s local b
    | Times k a => k * denote s local a
    end.

  Fixpoint satisfies {n} s (local : values n) (p : condition n) : Prop :=
    match p with
    | Truth b => b = true
    | AtMost a b => denote s local a <= denote s local b
    | Equal a b => denote s local a = denote s local b
    | Both a b => satisfies s local a /\ satisfies s local b
    | Either a b => satisfies s local a \/ satisfies s local b
    | Opposite a => ~ satisfies s local a
    end.

  Definition matches (s : state) b :=
    match b with
    | BindArg i z => arguments s i = z
    | BindWith i z => logical s i = z
    end.

  Definition payload {n} s (l : values n) (a : assertion n) :=
    map (denote s l) (operands a).

  Definition models {n} s (l : values n) (a : assertion n) :=
    satisfies s l (pure a) /\ meaning ops (space a) (payload s l a) [].

  Fixpoint lower_term {n} (at_local : slot n -> nat) (t : term n) : linear :=
    match t with
    | Numeral z => literal z
    | Argument i => column (arg_at i)
    | WithVar i => column (with_at i)
    | Local i => column (at_local i)
    | Plus a b => add (lower_term at_local a) (lower_term at_local b)
    | Times k a => scale k (lower_term at_local a)
    end.

  Definition difference a b := add a (scale (-1) b).

  Fixpoint lower_pure {n} (loc : slot n -> nat) (p : condition n) : formula :=
    match p with
    | Truth b => Constant b
    | AtMost a b => nonpositive (difference (lower_term loc a) (lower_term loc b))
    | Equal a b => zero (difference (lower_term loc a) (lower_term loc b))
    | Both a b => And (lower_pure loc a) (lower_pure loc b)
    | Either a b => Or (lower_pure loc a) (lower_pure loc b)
    | Opposite a => Not (lower_pure loc a)
    end.

  Definition lower_payload {n} loc (a : assertion n) :=
    map (lower_term loc) (operands a).

  Definition lower_assertion {n} loc (a : assertion n) :=
    And (lower_pure loc (pure a)) (emit ops (space a) (lower_payload loc a) []).

  Fixpoint lower_bindings (bs : list binding) :=
    match bs with
    | [] => Constant true
    | b :: rest =>
        let eqn := match b with
          | BindArg i z => zero (difference (column (arg_at i)) (literal z))
          | BindWith i z => zero (difference (column (with_at i)) (literal z))
          end in
        And eqn (lower_bindings rest)
    end.

  Theorem lower_pure_closed {n} loc (p : condition n) :
    admissible (lower_pure loc p) = true.
  Proof. induction p; simpl; auto; now rewrite IHp1, IHp2. Qed.

  Lemma lower_assertion_closed {n} loc (a : assertion n) :
    admissible (lower_assertion loc a) = true.
  Proof. unfold lower_assertion. simpl. now rewrite lower_pure_closed, emit_closed. Qed.

  Lemma lower_bindings_closed bs : admissible (lower_bindings bs) = true.
  Proof. induction bs as [|[|] bs IH]; simpl; auto. Qed.

  Section Correct.
    Variable s : state.
    Variable x : list Z.
    Hypothesis R : represents s x.
    Variable rho : interpretation.

    Lemma lower_bindings_correct bs :
      eval rho x (lower_bindings bs) = true <-> Forall (matches s) bs.
    Proof.
      destruct R as [A [W _]].
      induction bs as [|[i z|i z] bs IH].
      { split; simpl; auto. }
      all: cbn [lower_bindings eval]; rewrite andb_true_iff, IH, Forall_cons_iff,
             zero_spec; unfold difference; rewrite value_add, value_scale, column_correct;
             cbn [matches]; replace (value (literal z) x) with z by reflexivity.
      all: first [rewrite A | rewrite W]; split; intros [P Q]; split; auto; lia.
    Qed.

    Section Locals.
      Context {n : nat} (loc : slot n -> nat) (l : values n).
      Hypothesis L : forall i, nth (loc i) x 0 = l i.

      Lemma lower_term_correct t :
        value (lower_term loc t) x = denote s l t.
      Proof.
        destruct R as [A [W _]].
        induction t; cbn [lower_term denote].
        - reflexivity.
        - rewrite column_correct. apply A.
        - rewrite column_correct. apply W.
        - rewrite column_correct. apply L.
        - now rewrite value_add, IHt1, IHt2.
        - now rewrite value_scale, IHt.
      Qed.

      Lemma lower_pure_correct p :
        eval rho x (lower_pure loc p) = true <-> satisfies s l p.
      Proof.
        induction p; cbn [lower_pure satisfies eval].
        - reflexivity.
        - rewrite nonpositive_spec. unfold difference.
          rewrite value_add, value_scale, !lower_term_correct. lia.
        - rewrite zero_spec. unfold difference.
          rewrite value_add, value_scale, !lower_term_correct. lia.
        - now rewrite andb_true_iff, IHp1, IHp2.
        - now rewrite orb_true_iff, IHp1, IHp2.
        - now rewrite negb_true_iff, <- not_true_iff_false, IHp.
      Qed.

      Lemma lower_payload_correct a :
        map (fun t => value t x) (lower_payload loc a) = payload s l a.
      Proof.
        unfold lower_payload, payload. rewrite map_map. apply map_ext.
        apply lower_term_correct.
      Qed.

      Theorem lower_assertion_correct a :
        eval rho x (lower_assertion loc a) = true <-> models s l a.
      Proof.
        unfold lower_assertion, models. cbn [eval].
        now rewrite andb_true_iff, lower_pure_correct, emit_correct, lower_payload_correct.
      Qed.
    End Locals.
  End Correct.

  (* The binding selects arguments and With values. Existentials of
     different assertions are local. Both exits see the same input. *)
  Definition requested s c q :=
    match q with
    | CheckEntry => True
    | CheckMember filter =>
        exists a, In a (ensures c) /\ models s (after1 s) a /\
          meaning ops (filter (space a)) (payload s (after1 s) a) []
    | CheckTwo apart =>
        exists a b, In a (ensures c) /\ In b (ensures c) /\
          models s (after1 s) a /\ models s (after2 s) b /\
          meaning ops (apart (space a) (space b))
            (payload s (after1 s) a) (payload s (after2 s) b)
    end.

  Definition possible bs c q :=
    exists s, Forall (matches s) bs /\
      (exists a, In a (requires c) /\ models s (before s) a) /\ requested s c q.

  (* Assign a slot to each alternative. Equality of the two compiled
     guards does not identify their observation payloads. *)
  Fixpoint indexed {A B : Type} (xs : list A) (f : nat -> A -> B) : list B :=
    match xs with
    | [] => []
    | a :: rest => f O a :: indexed rest (fun i => f (S i))
    end.

  Lemma indexed_spec {A B : Type} (xs : list A) (f : nat -> A -> B) z :
    In z (indexed xs f) <-> exists i a, nth_error xs i = Some a /\ f i a = z.
  Proof.
    revert f. induction xs as [|a xs IH]; intro f.
    - split; [contradiction|intros [[|i] [b [H _]]]; discriminate].
    - simpl. rewrite IH. split.
      + intros [E|[i [b [H E]]]].
        * exists O,a. now split.
        * exists (S i),b. now split.
      + intros [[|i] [b [H E]]].
        * simpl in H. inversion H; subst. now left.
        * right. exists i,b. now split.
  Qed.

  Definition lower_exit i (a : assertion (S nq)) :=
    Build_alternative i (lower_assertion left_at a) (lower_assertion right_at a).

  Definition lower_path bs c a := Build_path
    (And (lower_bindings bs) (lower_assertion pre_at a))
    (indexed (ensures c) lower_exit).

  Definition paths bs c := map (lower_path bs c) (requires c).

  Definition lookup_exit c z := nth_error (ensures c) (observation_slot z).

  Definition lower_request c q :=
    match q with
    | CheckEntry => Entry
    | CheckMember filter => Member (fun z =>
        match lookup_exit c z with
        | Some a => emit ops (filter (space a)) (lower_payload left_at a) []
        | None => Constant false
        end)
    | CheckTwo apart => Two (fun u v =>
        match lookup_exit c u, lookup_exit c v with
        | Some a, Some b => emit ops (apart (space a) (space b))
            (lower_payload left_at a) (lower_payload right_at b)
        | _, _ => Constant false
        end)
    end.

  Definition test bs c q := classify (paths bs c) (lower_request c q).

  Lemma exit_closed c z : In z (indexed (ensures c) lower_exit) ->
    admissible (left_guard z) = true /\ admissible (right_guard z) = true.
  Proof.
    rewrite indexed_spec. intros [i [a [_ <-]]].
    split; apply lower_assertion_closed.
  Qed.

  Theorem translation_closed bs c q : supported (paths bs c) (lower_request c q).
  Proof.
    intros p H. apply in_map_iff in H as [a [<- _]]. split.
    - cbn [entry_guard lower_path admissible].
      now rewrite lower_bindings_closed, lower_assertion_closed.
    - destruct q; cbn [exits lower_path lower_request].
      + exact I.
      + intros z Hz. split; [exact (proj1 (exit_closed c z Hz))|].
        destruct (lookup_exit c z); [apply emit_closed|reflexivity].
      + intros u v Hu Hv.
        split; [exact (proj1 (exit_closed c u Hu))|].
        split; [exact (proj2 (exit_closed c v Hv))|].
        destruct (lookup_exit c u), (lookup_exit c v); try reflexivity; apply emit_closed.
  Qed.

  Lemma exit_in c i a : nth_error (ensures c) i = Some a ->
    In (lower_exit i a) (indexed (ensures c) lower_exit).
  Proof. intro H. apply indexed_spec. exists i,a. auto. Qed.

  Theorem selection_correct bs c q pre s x (R : represents s x) rho :
    selected rho x (lower_path bs c pre) (lower_request c q) <->
    requested s c q.
  Proof.
    destruct R as [A [W [P [L U]]]].
    assert (R : represents s x) by (repeat split; assumption).
    pose proof (lower_assertion_correct s x R rho left_at (after1 s) L) as G1.
    pose proof (lower_assertion_correct s x R rho right_at (after2 s) U) as G2.
    pose proof (lower_payload_correct s x R left_at (after1 s) L) as V1.
    pose proof (lower_payload_correct s x R right_at (after2 s) U) as V2.
    destruct q; cbn [selected requested lower_request lower_path exits].
    - tauto.
    - split.
      + intros [z [Hz [G F]]]. apply indexed_spec in Hz as [i [a [H <-]]].
        exists a. split; [eapply nth_error_In; eassumption|].
        unfold lookup_exit in F. cbn [lower_exit observation_slot] in F.
        rewrite H, emit_correct, V1 in F. split; [now apply G1|exact F].
      + intros [a [Ha [G F]]]. apply In_nth_error in Ha as [i H].
        exists (lower_exit i a). split; [now apply exit_in|].
        split; [now apply G1|]. unfold lookup_exit. cbn [lower_exit observation_slot].
        now rewrite H, emit_correct, V1.
    - split.
      + intros [u [v [Hu [Hv [G [J F]]]]]].
        apply indexed_spec in Hu as [i [a [H <-]]].
        apply indexed_spec in Hv as [j [b [K <-]]].
        exists a,b. split; [now apply (nth_error_In _ i)|].
        split; [now apply (nth_error_In _ j)|].
        unfold lookup_exit in F. cbn [lower_exit observation_slot] in F.
        rewrite H, K, emit_correct, V1, V2 in F.
        split; [now apply G1|]. split; [now apply G2|exact F].
      + intros [a [b [Ha [Hb [G [J F]]]]]].
        apply In_nth_error in Ha as [i H]. apply In_nth_error in Hb as [j K].
        exists (lower_exit i a), (lower_exit j b).
        split; [now apply exit_in|]. split; [now apply exit_in|].
        split; [now apply G1|]. split; [now apply G2|].
        unfold lookup_exit. cbn [lower_exit observation_slot].
        now rewrite H, K, emit_correct, V1, V2.
  Qed.

  Theorem path_correct bs c q pre s x (R : represents s x) rho :
    (eval rho x (entry_guard (lower_path bs c pre)) = true /\
      selected rho x (lower_path bs c pre) (lower_request c q)) <->
    Forall (matches s) bs /\ models s (before s) pre /\ requested s c q.
  Proof.
    pose proof (proj1 (proj2 (proj2 R))) as P.
    rewrite (selection_correct _ _ _ _ s x R rho).
    cbn [entry_guard lower_path eval].
    rewrite andb_true_iff, (lower_bindings_correct s x R),
      (lower_assertion_correct s x R rho pre_at (before s) P). tauto.
  Qed.

  Theorem translation_correct bs c q rho :
    feasible rho (paths bs c) (lower_request c q) <-> possible bs c q.
  Proof.
    split.
    - intros [x [p [Hp H]]]. apply in_map_iff in Hp as [a [<- Ha]].
      apply (path_correct bs c q a (unpack x) x (unpack_correct x) rho)
        in H as [B [P Q]].
      exists (unpack x). split; [exact B|].
      split; [now exists a|exact Q].
    - intros [s [B [[a [Ha P]] Q]]].
      exists (pack s), (lower_path bs c a). split.
      + unfold paths. now apply in_map.
      + apply (path_correct _ _ _ _ s _ (pack_correct s)). auto.
  Qed.

  Theorem total bs c q :
    exists b, answer (paths bs c) (lower_request c q) = Some b.
  Proof. apply decision_total, translation_closed. Qed.

  Theorem test_spec bs c q :
    test bs c q <> Outside /\
    (test bs c q = Invalid <-> ~ possible bs c CheckEntry) /\
    (test bs c q = Found <-> possible bs c q) /\
    (test bs c q = Excluded <-> possible bs c CheckEntry /\ ~ possible bs c q).
  Proof.
    unfold test.
    pose proof (translation_closed bs c q).
    pose proof (classify_spec (fun _ _ => false) (paths bs c) (lower_request c q))
      as Hc.
    change Entry with (lower_request c CheckEntry) in Hc.
    rewrite !translation_correct in Hc. tauto.
  Qed.
End Translation.
