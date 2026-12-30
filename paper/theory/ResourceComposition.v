(* Resources are interpreted atoms. Equality includes their constructor,
   typed arguments and observed payload. Multiplicity counts occurrences. *)
From Coq Require Import List Sorting.Permutation Bool Arith Lia.
Import ListNotations.
Set Implicit Arguments.

Section Inventory.
  Context {A : Type}.
  Variable eqA : forall x y : A, {x = y} + {x <> y}.

  Definition inventory (xs ys : list A) :=
    Nat.eqb (length xs) (length ys) &&
    forallb (fun a => Nat.eqb (count_occ eqA xs a) (count_occ eqA ys a)) xs.

  (* Checking just the support of the left side suffices. Remove one
     matching occurrence and use the length test to rule out leftovers. *)
  Lemma support_suffices xs ys :
    length xs = length ys ->
    (forall a : A, In a xs -> count_occ eqA xs a = count_occ eqA ys a) ->
    Permutation xs ys.
  Proof.
    revert ys. induction xs as [|a xs IH]; intros ys L H.
    - destruct ys; [constructor|discriminate].
    - assert (I : In a ys).
      { apply (proj2 (count_occ_In eqA ys a)).
        rewrite <- H by now left. apply (proj1 (count_occ_In eqA _ a)). now left. }
      apply in_split in I. destruct I as [u [v ->]].
      eapply Permutation_trans; [|apply Permutation_middle].
      constructor. apply IH.
      + rewrite length_app in *. simpl in *. lia.
      + intros b B. specialize (H b (or_intror B)).
        rewrite count_occ_app in H |- *. simpl in H.
        destruct (eqA a b); lia.
  Qed.

  Theorem inventory_exact xs ys :
    inventory xs ys = true <-> Permutation xs ys.
  Proof.
    unfold inventory. rewrite andb_true_iff, Nat.eqb_eq, forallb_forall.
    split.
    - intros [L H]. apply support_suffices; auto.
      intros a I. now apply Nat.eqb_eq, H.
    - intro P. split; [now apply Permutation_length|].
      intros a _. apply Nat.eqb_eq, (proj1 (Permutation_count_occ eqA _ _) P).
  Qed.

  Theorem frame_unique xs used left right :
    inventory xs (used ++ left) = true ->
    inventory xs (used ++ right) = true ->
    Permutation left right.
  Proof.
    rewrite !inventory_exact. intros P Q.
    assert (H : Permutation (used ++ left) (used ++ right)).
    { eapply Permutation_trans; [apply Permutation_sym; exact P|exact Q]. }
    now apply Permutation_app_inv_l in H.
  Qed.

  Theorem split_transitive xs ys tail demand frame :
    inventory xs (ys ++ tail) = true ->
    inventory ys (demand ++ frame) = true ->
    inventory xs (demand ++ frame ++ tail) = true.
  Proof.
    rewrite !inventory_exact, app_assoc. intros P Q.
    eapply Permutation_trans; [exact P|]. now apply Permutation_app_tail.
  Qed.
End Inventory.

Section Traversal.
  Context {T : Type}.
  Definition every_live (p : T -> bool) (xs : list T) :=
    match xs with
    | [] => false
    | _ :: _ => forallb p xs
    end.

  Lemma every_live_spec p xs :
    every_live p xs = true <->
      xs <> [] /\ (forall x, In x xs -> p x = true).
  Proof.
    destruct xs as [|x xs]; [simpl; intuition discriminate|].
    unfold every_live. rewrite forallb_forall. intuition discriminate.
  Qed.
End Traversal.

(* A state carries the current logical environment and a multiset of
   resources. A witness can include hidden values as well as a proposed
   frame. The guard includes local pure facts and validity of the split.
   At a leaf the guard can require an empty frame for exact entailment. *)
Section Composition.
  Context {A E W : Type}.
  Variable eqA : forall x y : A, {x = y} + {x <> y}.
  Definition state := (E * list A)%type.
  Record relation := {
    candidates : state -> list W;
    demand : state -> W -> list A;
    frame : state -> W -> list A;
    guard : state -> W -> bool;
    outcomes : state -> W -> list state
  }.

  Definition fits r s w :=
    guard r s w = true /\
    Permutation (snd s) (demand r s w ++ frame r s w).
  Definition accepts r s w :=
    guard r s w && inventory eqA (snd s) (demand r s w ++ frame r s w).
  Definition resume r s w (y : state) : state :=
    (fst y, snd y ++ frame r s w).

  Theorem accepts_exact r s w : accepts r s w = true <-> fits r s w.
  Proof. unfold accepts, fits. rewrite andb_true_iff, inventory_exact. tauto. Qed.

  Theorem caller_retained r s w y a :
    count_occ eqA (snd (resume r s w y)) a =
    count_occ eqA (snd y) a + count_occ eqA (frame r s w) a.
  Proof. apply count_occ_app. Qed.

  (* The same w has to account for the split and all its continuations.
     Each following obligation can in turn choose its own witness. *)
  Variable leaf : relation.

  Fixpoint valid (calls : list relation) (s : state) : Prop :=
    match calls with
    | [] => exists w, fits leaf s w
    | r :: rest =>
        exists w, fits r s w /\ outcomes r s w <> [] /\
          forall y, In y (outcomes r s w) -> valid rest (resume r s w y)
    end.

  Fixpoint check (calls : list relation) (s : state) : bool :=
    match calls with
    | [] => existsb (accepts leaf s) (candidates leaf s)
    | r :: rest =>
        existsb (fun w => accepts r s w &&
          every_live (fun y => check rest (resume r s w y)) (outcomes r s w))
          (candidates r s)
    end.

  Theorem compose_sound calls s : check calls s = true -> valid calls s.
  Proof.
    revert s. induction calls as [|r rest IH]; intros s H; simpl in *;
      apply existsb_exists in H; destruct H as [w [_ H]]; exists w.
    - now apply accepts_exact.
    - rewrite andb_true_iff, accepts_exact, every_live_spec in H.
      destruct H as [F [N All]]. repeat split; try apply F; auto.
  Qed.

  (* This assumption is local to the completeness direction. Missing a
     witness can only prevent a positive decision. *)
  Definition exhaustive r :=
    forall s w, fits r s w -> In w (candidates r s).

  Theorem compose_complete calls s :
    exhaustive leaf -> Forall exhaustive calls ->
    valid calls s -> check calls s = true.
  Proof.
    intros L C. revert s. induction C as [|r rest Cr C IH]; intros s H;
      simpl in *; apply existsb_exists; destruct H as [w H]; exists w.
    - split; [now apply L|now apply accepts_exact].
    - destruct H as [F [N All]]. split; [now apply Cr|].
      rewrite andb_true_iff, accepts_exact, every_live_spec. auto.
  Qed.

  Theorem no_empty_call r rest s :
    (forall w, fits r s w -> outcomes r s w = []) ->
    check (r :: rest) s = false.
  Proof.
    intros H. destruct (check (r :: rest) s) eqn:D; auto.
    apply compose_sound in D. destruct D as [w [F [N _]]]. now destruct (N (H w F)).
  Qed.

  (* A visible input can have multiple logical realizations. Enumerate
     them universally, keeping the existential choice local to each call. *)
  Variable legal : state -> Prop.
  Variable entries : list state.
  Hypothesis cover : forall s, In s entries <-> legal s.

  Definition passes calls :=
    (exists s, legal s) /\ forall s, legal s -> valid calls s.

  Theorem test_sound calls :
    every_live (check calls) entries = true -> passes calls.
  Proof.
    rewrite every_live_spec. intros [N All]. split.
    - destruct entries as [|s ss]; [contradiction|].
      exists s. apply cover. now left.
    - intros s H. apply compose_sound, All, cover. exact H.
  Qed.

  Theorem test_complete calls :
    exhaustive leaf -> Forall exhaustive calls ->
    passes calls -> every_live (check calls) entries = true.
  Proof.
    intros L C [[s Ent] H]. rewrite every_live_spec. split.
    - apply cover in Ent. intro Q. rewrite Q in Ent. contradiction.
    - intros y I. apply compose_complete; auto. apply H, cover. exact I.
  Qed.
  (* Concrete soundness allows an overapproximation of call outcomes.
     Guards justify permission and each real transition must be covered.
     This implication is for partial correctness and never assumes that a
     merely unrefuted symbolic state denotes an inhabited concrete state. *)
  Section Simulation.
    Context {World : Type}.
    Variable represents : state -> World -> Prop.
    Variable allowed : relation -> World -> W -> Prop.
    Variable step : relation -> World -> W -> World -> Prop.
    Hypothesis permission : forall r s w x,
      represents s x -> fits r s w -> allowed r x w.
    Hypothesis simulation : forall r s w x x',
      represents s x -> fits r s w -> step r x w x' ->
      exists y, In y (outcomes r s w) /\ represents (resume r s w y) x'.

    Fixpoint safe (calls : list relation) (x : World) : Prop :=
      match calls with
      | [] => exists w, allowed leaf x w
      | r :: rest => exists w, allowed r x w /\
          forall x', step r x w x' -> safe rest x'
      end.

    Theorem simulation_sound calls s x :
      valid calls s -> represents s x -> safe calls x.
    Proof.
      revert s x. induction calls as [|r rest IH]; intros s x V R;
        destruct V as [w V]; exists w.
      - eapply permission; eauto.
      - destruct V as [F [_ All]]. split; [eapply permission; eauto|].
        intros z S. destruct (simulation R F S) as [y [I Y]].
        exact (IH _ _ (All y I) Y).
    Qed.

    Corollary checked_execution calls x :
      every_live (check calls) entries = true ->
      (exists s, legal s /\ represents s x) -> safe calls x.
    Proof.
      intros H [s [L R]]. apply test_sound in H.
      eapply simulation_sound; [exact (proj2 H s L)|exact R].
    Qed.
  End Simulation.
End Composition.
