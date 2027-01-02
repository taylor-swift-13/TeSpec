(* A loop invariant describes which values an index can witness. A caller
   may extend this domain and then observe the exact extremum, including
   its key. No enumeration or decidability of the domain is assumed. *)
From Coq Require Import List Bool.
Import ListNotations.

Module Attained.
Section Domain.
  Context {A : Type}.
  Variable le : A -> A -> Prop.
  Definition upper (S : A -> Prop) x := forall y, S y -> le y x.
  Definition best (S : A -> Prop) x := S x /\ upper S x.
  Definition add (S T : A -> Prop) x := S x \/ T x.
  Definition same S T :=
    (forall x, upper S x <-> upper T x) /\ (forall x, best S x <-> best T x).

  Lemma merge_upper S T x :
    upper (add S T) x <-> upper S x /\ upper T x.
  Proof. unfold upper, add. firstorder. Qed.

  Lemma merge_best S T x :
    best (add S T) x <->
      (best S x /\ upper T x) \/ (best T x /\ upper S x).
  Proof. unfold best. rewrite merge_upper. unfold add. tauto. Qed.

  Lemma extend S T D (H : same S T) x :
    best (add S D) x <-> best (add T D) x.
  Proof.
    destruct H as [U B]. rewrite !merge_best, (B x), (U x). reflexivity.
  Qed.

  Hypothesis refl : forall x, le x x.

  (* Both tests are necessary. Testing only the current winners cannot
     tell an empty set from a pair of incomparable elements. *)
  Theorem extension_exact S T :
    (forall D x, best (add S D) x <-> best (add T D) x) <-> same S T.
  Proof.
    split; [intro H|intros H D x; exact (extend S T D H x)].
    split; intro x.
    - specialize (H (fun y => y = x) x). rewrite !merge_best in H.
      assert (U : upper (fun y => y = x) x) by (intros y ->; apply refl).
      unfold best in H. tauto.
    - specialize (H (fun _ => False) x). rewrite !merge_best in H.
      assert (U : upper (fun _ => False) x) by (intros y F; contradiction).
      unfold best in *. tauto.
  Qed.

  Context {K : Type}.
  Definition accepts (S D : K -> A -> Prop) (G : K -> A -> Prop) :=
    exists k x, best (add (S k) (D k)) x /\ G k x.

  Theorem keyed_exact (S T : K -> A -> Prop) :
    (forall D G, accepts S D G <-> accepts T D G) <->
    forall k, same (S k) (T k).
  Proof.
    split.
    - intros H k. apply extension_exact. intros D x.
      specialize (H (fun _ => D) (fun j y => j = k /\ y = x)).
      split; intro B.
      + destruct (proj1 H (ex_intro _ k (ex_intro _ x (conj B (conj eq_refl eq_refl)))))
          as [j [y [E [-> ->]]]]. exact E.
      + destruct (proj2 H (ex_intro _ k (ex_intro _ x (conj B (conj eq_refl eq_refl)))))
          as [j [y [E [-> ->]]]]. exact E.
    - intros H D G. split; intros [k [x [E R]]]; exists k, x; split; try assumption.
      + now apply (proj1 (extend _ _ _ (H k) x)).
      + now apply (proj2 (extend _ _ _ (H k) x)).
  Qed.

  Hypothesis trans : forall x y z, le x y -> le y z -> le x z.

  Theorem singleton_exact S m :
    same S (fun x => x = m) <-> best S m /\ (forall x, best S x -> x = m).
  Proof.
    split.
    - intros [_ H]. split.
      + apply (proj2 (H m)). split; [reflexivity | intros y ->; apply refl].
      + intros x B. exact (proj1 (proj1 (H x) B)).
    - intros [[M U] unique]. split; intro x; split.
      + intros H y ->. now apply H.
      + intros H y Y. apply (trans y m x); [now apply U | now apply H].
      + intro B. assert (x = m) by now apply unique. subst.
        split; [reflexivity | intros y ->; apply refl].
      + intros [-> _]. now split.
  Qed.

  Hypothesis antisym : forall x y, le x y -> le y x -> x = y.
  Corollary retain_best S m (B : best S m) :
    same S (fun x => x = m).
  Proof.
    apply singleton_exact. split; [exact B|]. destruct B as [M U].
    intros x [X V]. apply antisym; [now apply U|now apply V].
  Qed.

  (* A symbolic step may start at an arbitrary, even infinite prefix.
     Only the new contribution has to be inspected. *)
  Variable choose : A -> A -> A.
  Hypothesis choice : forall x y, (choose x y = y /\ le x y) \/
                                  (choose x y = x /\ le y x).

  Lemma one_step S m y (B : best S m) :
    best (add S (fun x => x = y)) (choose m y).
  Proof.
    destruct B as [M U]. destruct (choice m y) as [[-> L]|[-> L]].
    - split; [now right|]. intros z [Z| ->].
      + apply (trans z m y); [now apply U|exact L].
      + apply refl.
    - split; [now left|]. intros z [Z| ->]; [now apply U|exact L].
  Qed.

  Fixpoint grow (S : A -> Prop) (ys : list A) : A -> Prop :=
    match ys with
    | [] => S
    | y :: tl => grow (add S (fun x => x = y)) tl
    end.

  Theorem stream_exact ys S m (B : best S m) :
    same (grow S ys) (fun x => x = fold_left choose ys m).
  Proof.
    revert S m B. induction ys as [| y tl IH]; intros S m B; simpl.
    - now apply retain_best.
    - apply IH. now apply one_step.
  Qed.
End Domain.

Example old_answers_alone :
  let none := fun _ : bool => False in
  let both := fun _ : bool => True in
  (forall b, best eq none b <-> best eq both b) /\ ~same eq none both.
Proof.
  simpl. split.
  - intros b. split; [intros [F _]; contradiction|].
    intros [_ H]. specialize (H (negb b) I). destruct b; discriminate.
  - intros [H _]. assert (U : upper eq (fun _ => False) true) by firstorder.
    discriminate (proj1 (H true) U false I).
Qed.
End Attained.
