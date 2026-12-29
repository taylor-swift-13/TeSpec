(* Each state contains the store and all live terms, including immutable
   parameters. [back] follows a guard and one iteration to the next test.
   [leave] includes false guards, breaks, and returns. Faults and
   annotation checks are obligations on the transitions, not exits. *)
From Coq Require Import Arith Lia.

Section Loop.
  Context {State O : Type}.
  Variable entry : State -> Prop.
  Variable back : State -> State -> Prop.
  Variable leave : State -> O -> Prop.

  Fixpoint head (n : nat) : State -> Prop :=
    match n with
    | 0 => entry
    | S k => fun y => exists x, head k x /\ back x y
    end.

  Inductive reachable : State -> Prop :=
  | start x : entry x -> reachable x
  | follow x y : reachable x -> back x y -> reachable y.

  Definition closed (fuel : nat) := forall x, ~head (S fuel) x.
  Definition image fuel o :=
    exists n x, n <= fuel /\ head n x /\ leave x o.
  Definition complete_image o := exists x, reachable x /\ leave x o.

  Lemma head_reachable n x : head n x -> reachable x.
  Proof.
    revert x; induction n; simpl; intros x E.
    - exact (start x E).
    - destruct E as [a [H B]]. exact (follow a x (IHn a H) B).
  Qed.

  Lemma image_lower fuel o : image fuel o -> complete_image o.
  Proof.
    intros [n [x [_ [H L]]]]. exists x. split; [eapply head_reachable|]; eauto.
  Qed.

  Lemma finite_frontier fuel (C : closed fuel) x :
    reachable x -> exists n, n <= fuel /\ head n x.
  Proof.
    intro R. induction R as [x E|x y R [i [rng H]] B].
    - exists 0; split; [lia|exact E].
    - destruct (Nat.eq_dec i fuel) as [->|N].
      + exfalso. apply (C y). simpl. exists x; auto.
      + exists (S i); split; [lia|]. simpl. exists x; auto.
  Qed.

  Theorem closed_image fuel (C : closed fuel) o :
    image fuel o <-> complete_image o.
  Proof.
    split; [apply image_lower|].
    intros [x [R L]]. destruct (finite_frontier fuel C x R) as [n [B H]].
    exists n, x; auto.
  Qed.

  Theorem no_infinite_iteration fuel (C : closed fuel)
          (run : nat -> State) (E : entry (run 0)) :
    ~ (forall n, back (run n) (run (S n))).
  Proof.
    intro B. assert (H : forall n, head n (run n)).
    { induction n; simpl. exact E. exists (run n); auto. }
    apply (C _ (H _)).
  Qed.

  (* A symbolic solver may retain extra heads. This suffices to propagate
     safety and exclude omitted answers. A reported violation still needs
     an actual reachable state. *)
  Variable approx : nat -> State -> Prop.
  Hypothesis covers_entry : forall x, entry x -> approx 0 x.
  Hypothesis covers_step :
    forall i x y, approx i x -> back x y -> approx (S i) y.

  Lemma covers_layer n x : head n x -> approx n x.
  Proof.
    revert x; induction n; simpl; intros x E.
    - auto.
    - destruct E as [a [H B]]. eapply covers_step; eauto.
  Qed.

  Theorem exhausted_frontier fuel :
    (forall x, ~approx (S fuel) x) -> closed fuel.
  Proof. intros N x H. apply (N x). now apply covers_layer. Qed.

  Theorem closed_checks fuel (P : State -> Prop) :
    (forall x, ~approx (S fuel) x) ->
    (forall n x, n <= fuel -> approx n x -> P x) ->
    forall x, reachable x -> P x.
  Proof.
    intros N test x R.
    destruct (finite_frontier _ (exhausted_frontier _ N) x R) as [i [B H]].
    apply (test i x B). now apply covers_layer.
  Qed.
End Loop.
