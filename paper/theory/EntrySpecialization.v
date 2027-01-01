(* Entry equalities after a cut. IDs have already been resolved. S marks
   the inputs justified at entry; sigma supplies their immutable typed
   values, independent of the current heap and local witnesses. Only
   values with closed representations may be selected in D. *)
From Coq Require Import List Arith Setoid.
Import ListNotations.

Module EntryVC.
Definition mask := nat -> bool.
Definition remaining (S D : mask) : mask := fun x => if D x then false else S x.

Section Entry.
Variable kind : nat -> Type.
Variable heap : Type.
Definition env := forall x : nat, kind x.
Definition assertion := env -> heap -> Prop.
Variable sigma : env.

Definition agrees (S : mask) (r : env) :=
  forall x, S x = true -> r x = sigma x.
Definition entail (S : mask) (P Q : assertion) :=
  forall r h, agrees S r -> P r h -> Q r h.
Definition supported (F : mask) (P : assertion) :=
  forall (r t : env) h, (forall x, F x = true -> r x = t x) -> (P r h <-> P t h).

Definition fill (D : mask) (r : env) : env := fun x => if D x then sigma x else r x.
(* t interprets the source, r the residual assertion. Pointwise agreement
   avoids any axiom of extensionality for dependent environments. *)
Definition rewrites (D : mask) (Q R : assertion) :=
  forall (r t : env) h, (forall x, t x = fill D r x) -> (Q t h <-> R r h).

(* Each disjunct may use its own free support F. *)
Lemma close_free D F Q :
  supported F Q ->
  rewrites D Q (fun r h => Q (fill (fun x => if F x then D x else false) r) h).
Proof.
  intros H r t h E. apply H. intros x X. rewrite (E x).
  unfold fill. now rewrite X.
Qed.

Fixpoint branches (qs : list assertion) : assertion :=
  match qs with
  | [] => fun _ _ => False
  | q :: tail => fun r h => q r h \/ branches tail r h
  end.

Lemma rewrite_branches D qs rs :
  Forall2 (rewrites D) qs rs -> rewrites D (branches qs) (branches rs).
Proof.
  intro L. induction L as [|q p qs rs Head Tail IH]; intros r t h E.
  - reflexivity.
  - cbn [branches]. now rewrite (Head r t h E), (IH r t h E).
Qed.

Variable join : heap -> heap -> heap -> Prop.
Definition sep (P Q : assertion) : assertion :=
  fun r h => exists a b, join a b h /\ P r a /\ Q r b.

Lemma rewrite_separating D P Q R T :
  rewrites D P R -> rewrites D Q T -> rewrites D (sep P Q) (sep R T).
Proof.
  intros L K r t h E. split; intros (a & b & J & A & B); exists a, b.
  - exact (conj J (conj (proj1 (L r t a E) A) (proj1 (K r t b E) B))).
  - exact (conj J (conj (proj2 (L r t a E) A) (proj2 (K r t b E) B))).
Qed.

(* A local binder replaces the value at its ID in both environments
   and removes that ID from the substitution below it. *)
Definition put (x : nat) (v : kind x) (r : env) : env :=
  fun y => match Nat.eq_dec x y with
           | left e => eq_rect x kind v y e
           | right _ => r y
           end.
Definition below (D : mask) (x : nat) : mask :=
  fun y => if Nat.eq_dec x y then false else D y.

Lemma local_binding D (r t : env) x (v : kind x) :
  (forall y, t y = fill D r y) ->
  forall y, put x v t y = fill (below D x) (put x v r) y.
Proof.
  intros E y. unfold fill, below, put.
  destruct (Nat.eq_dec x y); [reflexivity | exact (E y)].
Qed.

Lemma rewrite_exists D x Q R :
  rewrites (below D x) Q R ->
  rewrites D (fun t h => exists v, Q (put x v t) h)
             (fun r h => exists v, R (put x v r) h).
Proof.
  intros H r t h E. split; intros [v V]; exists v.
  - exact (proj1 (H (put x v r) (put x v t) h (local_binding D r t x v E)) V).
  - exact (proj2 (H (put x v r) (put x v t) h (local_binding D r t x v E)) V).
Qed.

Lemma rewrite_forall D x Q R :
  rewrites (below D x) Q R ->
  rewrites D (fun t h => forall v, Q (put x v t) h)
             (fun r h => forall v, R (put x v r) h).
Proof.
  intros H r t h E. split; intros V v.
  - exact (proj1 (H (put x v r) (put x v t) h (local_binding D r t x v E)) (V v)).
  - exact (proj2 (H (put x v r) (put x v t) h (local_binding D r t x v E)) (V v)).
Qed.

(* The antecedent support can conservatively include opened witnesses. *)
Theorem snapshot_entailment S D F P Q R :
  (forall x, D x = true -> S x = true) ->
  supported F P -> (forall x, F x = true -> D x = false) ->
  rewrites D Q R ->
  (entail S P Q <-> entail (remaining S D) P R).
Proof.
  intros Sub Supp Fresh Step. split; intros H r h A B.
  - apply (proj1 (Step r (fill D r) h (fun _ => eq_refl))).
    apply H.
    + intros x X. unfold fill. destruct (D x) eqn:E; [reflexivity|].
      apply A. unfold remaining. now rewrite E.
    + assert (E : forall x, F x = true -> r x = fill D r x).
      { intros x X. unfold fill. now rewrite (Fresh x X). }
      exact (proj1 (Supp r (fill D r) h E) B).
  - assert (E : forall x, r x = fill D r x).
    { intro x. unfold fill. destruct (D x) eqn:X; [exact (A x (Sub x X))|reflexivity]. }
    apply (proj2 (Step r r h E)). apply H; [|exact B].
    intros x X. apply A. unfold remaining in X.
    destruct (D x); [discriminate|exact X].
Qed.

(* Only an independently established entailment can remove the rest of S. *)
Corollary encoded_remainder S D F P Q R :
  (forall x, D x = true -> S x = true) ->
  supported F P -> (forall x, F x = true -> D x = false) ->
  rewrites D Q R ->
  (forall r h, P r h -> agrees (remaining S D) r) ->
  (entail S P Q <-> forall r h, P r h -> R r h).
Proof.
  intros Sub Supp Fresh Step Keep.
  rewrite (snapshot_entailment S D F P Q R Sub Supp Fresh Step).
  split.
  - intros H r h B. exact (H r h (Keep r h B) B).
  - intros H r h _ B. exact (H r h B).
Qed.
End Entry.

(* A single Boolean input fixed to true, an empty antecedent and a
   postcondition reading that input. Dropping its binding strengthens the VC. *)
Example forgotten_input :
  let ty := fun _ : nat => bool in
  let s : env ty := fun _ => true in
  let P : assertion ty unit := fun _ _ => True in
  let Q : assertion ty unit := fun r _ => r 0 = true in
  entail ty unit s (Nat.eqb 0) P Q /\ ~ entail ty unit s (fun _ => false) P Q.
Proof.
  cbv zeta. split.
  - intros r h A _. exact (A 0 eq_refl).
  - intro H. assert (A : forall x : nat, false = true -> false = true) by auto.
    specialize (H (fun _ => false) tt A I). discriminate.
Qed.

(* Disjunction outside an entailment chooses a branch before the state
   is known. A disjunction in its consequent can choose afresh. The
   state includes any still-universally-quantified values and the heap.
   A case may itself quantify over local existential witnesses. *)
Section Alternatives.
Variables (arm state : Type) (valid : arm -> state -> bool).
Variable sample : list state.
Definition uniform (rs : list arm) : bool :=
  existsb (fun a => forallb (valid a) sample) rs.
Definition per_state (rs : list arm) : bool :=
  forallb (fun s => existsb (fun a => valid a s) rs) sample.

(* A finite quotient can depend on the arm. It suffices to preserve a
   failure when one exists. No assumption on how witnesses are found. *)
Theorem uniform_exact rs (P : arm -> state -> Prop) :
  (forall a s, valid a s = true <-> P a s) ->
  (forall a, In a rs -> forall s, exists t, In t sample /\ (P a t -> P a s)) ->
  (uniform rs = true <-> exists a, In a rs /\ forall s, P a s).
Proof.
  intros Correct Cover. unfold uniform. rewrite existsb_exists. split.
  - intros [a [A H]]. exists a. split; [exact A|]. intro s.
    destruct (Cover a A s) as [t [T Step]]. apply Step, Correct.
    apply forallb_forall with (x := t) in H; assumption.
  - intros [a [A H]]. exists a. split; [exact A|].
    apply forallb_forall. intros t _. apply Correct, H.
Qed.

Lemma failed_sample {A : Type} (f : A -> bool) xs :
  forallb f xs = false <-> exists x, In x xs /\ f x = false.
Proof.
  induction xs as [|x xs IH].
  - split; [discriminate | intros [z [[] _]]].
  - cbn. rewrite Bool.andb_false_iff, IH. split.
    + intros [F|[z [I F]]]; [exists x|exists z]; auto.
    + intros [z [[E|I] F]]; [subst; auto|right; now exists z].
Qed.

(* When suppressing arbitrary alternatives, one shared counterstate
   suffices exactly when one row covers every refutable column. *)
Theorem shared_counterstate rs :
  (forall kept, incl kept rs -> uniform kept = per_state kept) <->
  exists s, In s sample /\
    forall a, In a rs -> forallb (valid a) sample = false -> valid a s = false.
Proof.
  split.
  - intros Same.
    pose (bad := filter (fun a => negb (forallb (valid a) sample)) rs).
    assert (Sub : incl bad rs).
    { intros a I. apply filter_In in I. tauto. }
    assert (F : uniform bad = false).
    { destruct (uniform bad) eqn:E; [|reflexivity].
      unfold uniform in E. apply existsb_exists in E as [a [B V]].
      apply filter_In in B as [_ B]. rewrite V in B. discriminate. }
    rewrite (Same bad Sub) in F. unfold per_state in F.
    apply failed_sample in F as [s [S H]]. exists s. split; [exact S|].
    intros a A E. destruct (valid a s) eqn:V; [|reflexivity].
    assert (B : In a bad) by (apply filter_In; split; [exact A|now rewrite E]).
    assert (K : existsb (fun b => valid b s) bad = true)
      by (apply existsb_exists; now exists a).
    congruence.
  - intros [s [S All]] kept Sub.
    destruct (uniform kept) eqn:E.
    + unfold uniform in E. apply existsb_exists in E as [a [A H]].
      symmetry. apply forallb_forall. intros t T. apply existsb_exists.
      exists a. split; [exact A|]. apply forallb_forall with (x := t) in H; assumption.
    + destruct (per_state kept) eqn:H; [|reflexivity].
      unfold per_state in H. apply forallb_forall with (x := s) in H; [|exact S].
      apply existsb_exists in H as [a [A V]].
      destruct (forallb (valid a) sample) eqn:W.
      * assert (K : uniform kept = true) by (apply existsb_exists; now exists a).
        congruence.
      * rewrite (All a (Sub a A) W) in V. discriminate.
Qed.
End Alternatives.

Example distinct_counterstates :
  uniform bool bool Bool.eqb [false; true] [true; false] = false /\
  per_state bool bool Bool.eqb [false; true] [true; false] = true.
Proof. split; reflexivity. Qed.
End EntryVC.
