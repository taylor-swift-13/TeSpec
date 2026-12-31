(* A search bound is a proposal. Coverage and the meaning of the tests
   are obligations at each interpretation of the original return VC. *)
From Coq Require Import Bool ZArith Lia.
Require Import GroundIntervals CallEffects.
Local Open Scope Z_scope.

Record window := Bounds { low : Z; high : Z }.
Definition inside w i := low w <= i < high w.
Definition member w i := (low w <=? i) && (i <? high w).

Lemma member_exact w i : member w i = true <-> inside w i.
Proof. unfold member, inside. now rewrite andb_true_iff, Z.leb_le, Z.ltb_lt. Qed.

(* Integer upper bounds are exclusive. A closed bound h uses h+1.
   Substituting zero is exact for translations. Other expressions must
   establish coverage separately. *)
Definition proposed lo hi (lhs : Z -> Z) := Bounds lo (hi - lhs 0).

Theorem translation_window lo hi lhs :
    (forall x, lhs x = x + lhs 0) -> forall x,
    inside (proposed lo hi lhs) x <-> lo <= x /\ lhs x < hi.
Proof. intros T x. unfold inside, proposed. simpl. specialize (T x). lia. Qed.

Fixpoint every_from (n : nat) (lo : Z) (p : Z -> bool) : bool :=
  match n with
  | O => true
  | S k => p lo && every_from k (lo + 1) p
  end.

Definition every w p := every_from (Z.to_nat (high w - low w)) (low w) p.
Definition some w (p : Z -> bool) := negb (every w (fun i => negb (p i))).

Lemma every_points n lo p :
    every_from n lo p = true <-> check_points n lo (fun x => p x = true).
Proof.
  revert lo. induction n; intro lo; simpl; [tauto|].
  now rewrite andb_true_iff, IHn.
Qed.

Theorem every_exact w p :
    every w p = true <-> forall i, inside w i -> p i = true.
Proof. unfold every, inside. now rewrite every_points, interval_points. Qed.

(* A failed universal returns a counterexample constructively. *)
Lemma every_failure n lo p :
    every_from n lo p = false <->
    exists x, lo <= x < lo + Z.of_nat n /\ p x = false.
Proof.
  revert lo. induction n as [|n IH]; intro lo.
  - simpl. split; [discriminate|intros [x [B _]]; lia].
  - cbn [every_from]. rewrite andb_false_iff, IH, Nat2Z.inj_succ. split.
    + intros [F|[x [B F]]].
      * exists lo; split; [lia|assumption].
      * exists x; split; [lia|assumption].
    + intros [x [B F]]. destruct (Z.eq_dec x lo) as [->|D]; [now left|].
      right. exists x; split; [lia|assumption].
Qed.

Theorem some_exact w p :
    some w p = true <-> exists i, inside w i /\ p i = true.
Proof.
  unfold some, every, inside. rewrite negb_true_iff, every_failure.
  split; intros [x [B F]]; exists x; split; try lia; now apply negb_false_iff.
Qed.

(* A dependent interval for each outer candidate. The guards may have
   holes, and bounds may include negative indices or no indices at all. *)
Record domain := Domain {
  outer : window;
  inner : Z -> window;
  eligible : Z -> bool;
  relevant : Z -> Z -> bool
}.

Definition covers d :=
  (forall i, eligible d i = true -> inside (outer d) i) /\
  (forall i j, eligible d i = true -> relevant d i j = true ->
               inside (inner d i) j).

Definition formula d (p : Z -> bool) (r : Z -> Z -> bool) :=
  exists i, eligible d i = true /\ p i = true /\
    forall j, relevant d i j = true -> r i j = true.

Definition decide d (p : Z -> bool) (r : Z -> Z -> bool) :=
  some (outer d) (fun i => eligible d i && p i &&
    every (inner d i) (fun j => implb (relevant d i j) (r i j))).

Lemma searched_formula d p r :
    decide d p r = true <->
    exists i, inside (outer d) i /\ eligible d i = true /\ p i = true /\
      forall j, inside (inner d i) j -> relevant d i j = true -> r i j = true.
Proof.
  unfold decide. rewrite some_exact. split.
  - intros [i [I A]]. rewrite !andb_true_iff, every_exact in A.
    destruct A as [[G P] R]. exists i. split; [exact I|].
    split; [exact G|]. split; [exact P|].
    intros j J. now apply implb_true_iff, R.
  - intros [i [I [G [P R]]]]. exists i. split; [exact I|].
    rewrite !andb_true_iff, every_exact. split; [tauto|].
    intros j J. now apply implb_true_iff, R.
Qed.

Theorem nested_exact d p r :
    covers d -> (decide d p r = true <-> formula d p r).
Proof.
  intros [O I]. rewrite searched_formula. split.
  - intros [i [_ [G [P R]]]]. exists i. split; [exact G|]. split; [exact P|].
    intros j H. apply R; [now apply I|exact H].
  - intros [i [G [P R]]]. exists i. split; [now apply O|].
    split; [exact G|]. split; [exact P|]. auto.
Qed.

(* Uniform correctness forces both inclusions. A singleton predicate
   isolates any lost witness. Testing membership in its proposed inner
   interval exposes a lost counterexample. *)
Theorem coverage_iff_uniform d :
    covers d <-> forall p r, decide d p r = true <-> formula d p r.
Proof.
  split; [intros C p r; now apply nested_exact|]. intro E.
  assert (O : forall i, eligible d i = true -> inside (outer d) i).
  { intros i G.
    assert (F : formula d (Z.eqb i) (fun _ _ => true)).
    { exists i. rewrite Z.eqb_refl. auto. }
    apply E, searched_formula in F as [x [I [_ [A _]]]].
    now apply Z.eqb_eq in A as ->. }
  split; [exact O|]. intros i j G H.
  assert (F : decide d (Z.eqb i) (fun x => member (inner d x)) = true).
  { apply searched_formula. exists i. rewrite Z.eqb_refl.
    split; [now apply O|]. split; [exact G|]. split; [reflexivity|].
    intros k K _. now apply member_exact. }
  apply E in F as [x [_ [A R]]]. apply Z.eqb_eq in A. subst x.
  now apply member_exact, R.
Qed.

Theorem negative_witnesses d p r :
    covers d -> (decide d p r = false <->
      forall i, eligible d i = true -> p i = true ->
        exists j, inside (inner d i) j /\ relevant d i j = true /\ r i j = false).
Proof.
  intro C. split.
  - intros N i G P.
    assert (F : every (inner d i) (fun j => implb (relevant d i j) (r i j)) = false).
    { apply not_true_iff_false. intro A. apply not_true_iff_false in N. apply N.
      unfold decide. apply some_exact. exists i. rewrite G, P, A.
      split; [now apply (proj1 C)|reflexivity]. }
    unfold every in F. apply every_failure in F as [j [B A]].
    exists j. split; [unfold inside; lia|now apply implb_false_iff].
  - intro N. apply not_true_iff_false. rewrite nested_exact by exact C.
    intros [i [G [P R]]]. destruct (N i G P) as [j [_ [H F]]].
    specialize (R j H). congruence.
Qed.

(* Replacing the two implications in every continuation is equivalent
   to deciding the guard itself. This does not assume excluded middle. *)
Theorem uniform_branch (a : bool) (P : Prop) :
    (a = true <-> P) <->
    forall Q : bool -> Prop, ((P -> Q true) /\ (~P -> Q false)) <-> Q a.
Proof.
  split.
  - intros E Q. destruct a; simpl in *; intuition discriminate.
  - intro E. specialize (E (fun b => if b then P else ~P)).
    assert (D : if a then P else ~P) by (apply E; simpl; tauto).
    destruct a; simpl in *; intuition discriminate.
Qed.

(* Each binder extends the environment by its own variable. The heap
   stays fixed across both quantifiers. *)
Section Original.
  Context {X : Type} (g : vc (option X)) (h body : vc (option (option X))).

  Definition quantified := Ex (Conj g (All (Impl h body))).

  Definition explains n rho k a :=
    exists d p r, covers d /\ decide d p r = a /\
      (forall i, (eligible d i = true /\ p i = true) <->
                 holds n g (extend i rho) k) /\
      (forall i j, eligible d i = true -> p i = true ->
        ((relevant d i j = true -> r i j = true) <->
          holds n (Impl h body) (extend j (extend i rho)) k)).

  Theorem guard_iff n rho k a :
      explains n rho k a -> (a = true <-> holds n quantified rho k).
  Proof.
    intros [d [p [r [C [<- [G H]]]]]]. rewrite nested_exact by exact C.
    split.
    - intros [i [A [B R]]]. exists i. split; [apply G; auto|].
      intro j. apply (H i j A B), R.
    - intros [i [T U]]. apply G in T as [A B]. exists i.
      split; [exact A|]. split; [exact B|]. intro j. apply (H i j A B). exact (U j).
  Qed.
End Original.

Definition branches {X} (g : vc X) (q : bool -> vc X) :=
  let bottom := Fact (fun _ _ => False) (Lit 0) (Lit 0) in
  Conj (Impl g (q true)) (Impl (Impl g bottom) (q false)).

(* Coverage is local to an allowed outcome and a valuation of all
   unresolved inputs. An unanswered query keeps both original branches. *)
Section Calls.
  Context {X B : Type} (n : Z) (c : contract X B) (d f : heap).
  Variable g : vc (option (option X)).
  Variable h body : vc (option (option (option X))).
  Variable answer : B -> Z -> heap -> (option X -> Z) -> option bool.

  Definition at_return v := extend (Some v) (binding c).
  Hypothesis justified : forall b v k rho a,
    permits n c d f b v k -> agrees (at_return v) rho ->
    answer b v k rho = Some a -> explains g h body n rho k a.

  Variable post : B -> bool -> vc (option X).
  Definition original b := branches (quantified g h body) (post b).
  Definition remaining b v k rho :=
    match answer b v k rho with
    | Some a => post b a
    | None => original b
    end.

  Lemma preserved_branch b v k rho :
      permits n c d f b v k -> agrees (at_return v) rho ->
      (holds n (original b) rho k <-> holds n (remaining b v k rho) rho k).
  Proof.
    intros A E. unfold remaining. destruct (answer b v k rho) as [a|] eqn:D; [|tauto].
    pose proof (guard_iff g h body n rho k a (justified b v k rho a A E D)) as T.
    exact (proj1 (uniform_branch a _) T (fun bit => holds n (post b bit) rho k)).
  Qed.

  Theorem permitted_returns_exact :
      (forall b v k, permits n c d f b v k ->
        forall eta, holds n (instantiate (original b) (at_return v)) eta k) <->
      (forall b v k, permits n c d f b v k ->
        forall rho, agrees (at_return v) rho -> holds n (remaining b v k rho) rho k).
  Proof.
    split; intros V b v k A.
    - specialize (V b v k A). rewrite residual_exact in V.
      intros rho E. apply (preserved_branch b v k rho A E). now apply V.
    - rewrite residual_exact. intros rho E.
      apply (preserved_branch b v k rho A E). now apply V.
  Qed.
End Calls.
