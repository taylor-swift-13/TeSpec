(* Backward search at one spatial cut. An atom is a whole proposition
   after fixing the valuation. Its type and the rule graph may be infinite.
   Each alternative lists all premises of one instantiated implication. *)
From Coq Require Import Bool List PeanoNat Lia.
Require Import GuardedProjection.
Import ListNotations PureGuards.

Module SliceSearch.
Section Search.
Context {A : Type}.
Variable read : A -> bool.
Variable parents : A -> list (list A).

Definition known a := read a = true.
Definition step (D : A -> Prop) a :=
  exists xs, In xs (parents a) /\ D = (fun x => In x xs).

Fixpoint check (fuel : nat) (a : A) : bool :=
  match fuel with
  | O => read a
  | S k => read a || existsb (forallb (check k)) (parents a)
  end.

Lemma check_succ k a :
  check (S k) a = true <->
  known a \/ exists xs, In xs (parents a) /\ forall x, In x xs -> check k x = true.
Proof.
  cbn. rewrite orb_true_iff, existsb_exists.
  unfold known. split; intros [H|(xs & I & H)]; try now left.
  - right. exists xs. rewrite forallb_forall in H. auto.
  - right. exists xs. rewrite forallb_forall. auto.
Qed.

Lemma check_derives k a : check k a = true -> derived known step a.
Proof.
  revert a. induction k as [|k IH]; intros a OK.
  - now constructor.
  - apply check_succ in OK. destruct OK as [R|(xs & I & B)].
    + now constructor.
    + eapply consequence with (D := fun x => In x xs).
      * now exists xs.
      * intros b M. apply IH, B, M.
Qed.

Lemma check_mono n m : n <= m -> forall a, check n a = true -> check m a = true.
Proof.
  revert m. induction n as [|n IH]; intros [|m] L a H; try lia; auto.
  - apply check_succ. now left.
  - apply check_succ in H. apply check_succ. destruct H as [R|(xs & I & B)].
    + now left.
    + right. exists xs. split; [exact I|].
      intros x M. apply (IH m); [lia|auto].
Qed.

Lemma missing (p : A -> bool) xs :
  ~ (forall x, In x xs -> p x = true) -> exists x, In x xs /\ p x = false.
Proof.
  induction xs as [|x xs IH]; intro N.
  - exfalso. apply N. contradiction.
  - destruct (p x) eqn:E.
    + destruct IH as (y & M & F).
      * intros H. apply N. intros a [<-|I]; auto.
      * exists y. now split; [right|].
    + exists x. now split; [left|].
Qed.

(* Only unresolved predecessors of demanded atoms count. A rule with
   several premises may reuse a predecessor on different branches. *)
Variable slice : list A.
Hypothesis covered : forall a xs x,
  In a slice -> In xs (parents a) -> In x xs -> known x \/ In x slice.

Lemma increasing_chain n a :
  In a slice -> check n a = false -> check (S n) a = true ->
  exists path, NoDup path /\ incl path slice /\ length path = S n /\
               forall b, In b path -> check (S n) b = true.
Proof.
  revert a. induction n as [|n IH]; intros a M F T.
  - exists [a]. split; [constructor; [easy|constructor]|].
    split; [intros b [<-|[]]; assumption|].
    split; [reflexivity|intros b [<-|[]]; assumption].
  - assert (T' := T). apply check_succ in T'.
    destruct T' as [R|(xs & I & OK)].
    + assert (check (S n) a = true) by (apply check_succ; now left).
      congruence.
    + assert (N : ~ (forall x, In x xs -> check n x = true)).
      { intro H. apply Bool.not_true_iff_false in F. apply F.
        apply check_succ. right. now exists xs. }
      destruct (missing _ _ N) as (x & X & E).
      assert (Ix : In x slice).
      { destruct (covered a xs x M I X) as [R|R]; [|assumption].
        pose proof (check_mono 0 n (Nat.le_0_l n) x R). congruence. }
      destruct (IH _ Ix E (OK x X)) as (l & D & Inc & L & All).
      exists (a :: l). split.
      * constructor; [intro J; specialize (All a J); congruence|assumption].
      * split; [now apply incl_cons|]. split; [cbn; lia|].
        intros b [<-|J]; [exact T|]. apply (check_mono (S n)); [lia|auto].
Qed.

Theorem check_exact a :
  known a \/ In a slice -> (check (length slice) a = true <-> derived known step a).
Proof.
  intro M. split; [apply check_derives|].
  intro H. revert M. induction H as [a R|D a [xs [I ->]] _ IH]; intro M.
  - exact (check_mono 0 _ (Nat.le_0_l _) a R).
  - destruct M as [R|M].
    + exact (check_mono 0 _ (Nat.le_0_l _) a R).
    + assert (T : check (S (length slice)) a = true).
      { apply check_succ. right. exists xs. split; [exact I|].
        intros x X. exact (IH x X (covered _ _ _ M I X)). }
      destruct (check (length slice) a) eqn:F; [reflexivity|].
      destruct (increasing_chain _ _ M F T) as (l & D & Inc & L & _).
      pose proof (NoDup_incl_length D Inc). lia.
Qed.

(* Check the entire demand under a single spatial assignment. Only
   the supported fragment needs a finite presentation. A rejected
   candidate need not refute the original VC. *)
Context {W : Type}.
Variable fits : W -> bool.
Variable needs : W -> list A.
Variable forbidden : (A -> Prop) -> Prop.

Definition solve_group k candidates :=
  existsb (fun w => fits w && forallb (check k) (needs w)) candidates.

Theorem group_sound k candidates P :
  solve_group k candidates = true -> model known step forbidden P ->
  exists w, In w candidates /\ fits w = true /\ forall a, In a (needs w) -> P a.
Proof.
  unfold solve_group. rewrite existsb_exists.
  intros (w & I & H) MP. rewrite andb_true_iff, forallb_forall in H.
  exists w. split; [assumption|]. destruct H as [F B]. split; [exact F|].
  intros a M. exact (derives_only _ _ _ _ MP a (check_derives k a (B a M))).
Qed.

Theorem group_exact candidates :
  (exists P, model known step forbidden P) ->
  (forall w a, In w candidates -> fits w = true ->
               In a (needs w) -> known a \/ In a slice) ->
  (solve_group (length slice) candidates = true <->
   forall P, model known step forbidden P ->
     exists w, In w candidates /\ fits w = true /\ forall a, In a (needs w) -> P a).
Proof.
  intros Live B. split.
  - intros T P. now apply (group_sound _ _ P T).
  - intro H. destruct (H _ (derived_model _ _ _ Live)) as (w & I & F & D).
    unfold solve_group. apply existsb_exists. exists w. split; [exact I|].
    rewrite andb_true_iff, forallb_forall. split; [exact F|].
    intros a M. apply (check_exact a (B w a I F M)), D, M.
Qed.
End Search.

(* Adjacent intervals share the same witness, even if its type has
   infinitely many inhabitants. *)
Section Endpoints.
Context {W : Type}.
Variable fits : W -> Prop.
Variable holds : W -> nat -> Prop.

Theorem successor_guard n :
  (exists w, fits w /\ forall k, k < S n -> holds w k) <->
  exists w, fits w /\ (forall k, k < n -> holds w k) /\ holds w n.
Proof.
  split.
  - intros (w & F & D). exists w. split; [exact F|].
    split; [intros k L|]; apply D; lia.
  - intros (w & F & D & E). exists w. split; [exact F|].
    intros k L. destruct (Nat.eq_dec k n) as [->|N]; [exact E|apply D; lia].
Qed.
End Endpoints.

Lemma read_agrees {A : Type} (xs : list A) i d e :
  i < length xs -> nth i xs d = nth i xs e.
Proof.
  revert i. induction xs as [|x xs IH]; intros [|i] L; cbn in *; try lia; try reflexivity. apply IH. lia.
Qed.

Example early_stop :
  let r := fun _ : nat => false in
  let p := fun i : nat => match i with 0 => [[]] | S j => [[j]] end in
  check r p 3 3 = false /\ check r p 4 3 = true.
Proof. now split. Qed.
End SliceSearch.
