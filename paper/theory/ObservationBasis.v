(* Observations at one fixed call entry. The logical interpretation, ABI
   and input binding stay fixed. A successor exposes only the return and
   the complete owned heap after reattaching the frame. *)
From Coq Require Import List ZArith Sorting.Permutation.
Require Import CallEffects.
Import ListNotations.
Open Scope Z_scope.
Set Implicit Arguments.

Definition outcome := (Z * heap)%type.
Definition admissible n (o : outcome) := legal n (snd o).
Definition same (a b : outcome) :=
  fst a = fst b /\ Permutation (snd a) (snd b).

Lemma same_refl a : same a a.
Proof. split; reflexivity. Qed.

Lemma same_sym a b : same a b -> same b a.
Proof. intros [R K]. split; now symmetry. Qed.

Lemma same_trans a b c : same a b -> same b c -> same a c.
Proof. intros [R K] [V L]. split; etransitivity; eassumption. Qed.

(* No address abstraction: the logical store includes its resolved layout
   and distinguishes uninitialized storage from every initialized value. *)
Definition describe_cell {X : Type} (c : cell) : vc X :=
  Store (kind (loc c)) (Lit (base (loc c))) (option_map Lit (data c)).

Fixpoint describe_heap {X : Type} (h : heap) : vc X :=
  match h with
  | [] => Emp
  | c :: rest => Star (describe_cell c) (describe_heap rest)
  end.

Definition characteristic {X : Type} (o : outcome) : vc (option X) :=
  Conj (Fact eq (Var None) (Lit (fst o))) (describe_heap (snd o)).

Fixpoint alternatives {X : Type} (sample : list outcome) : vc (option X) :=
  match sample with
  | [] => Fact (fun _ _ => False) (Lit 0) (Lit 0)
  | x :: xs => Disj (characteristic x) (alternatives xs)
  end.

Lemma describe_cell_exact n X (rho : X -> Z) c h :
    holds n (describe_cell c) rho h <-> Permutation h [c].
Proof. destruct c as [[a k] [v|]]; reflexivity. Qed.

Theorem describe_heap_exact n X (rho : X -> Z) d :
    forall h, holds n (describe_heap d) rho h <->
              legal n h /\ Permutation h d.
Proof.
  induction d as [|c d IH]; intros h.
  - simpl. split; [|tauto]. intros P. split; [|exact P].
    eapply legal_perm; [apply Permutation_sym; exact P|exact I].
  - cbn [describe_heap holds]. split.
    + intros [L [u [v [H [C D]]]]]. apply describe_cell_exact in C.
      apply IH in D as [_ D]. split; [exact L|].
      eapply Permutation_trans; [exact H|]. exact (Permutation_app C D).
    + intros [L H]. split; [exact L|]. exists [c], d. split; [exact H|].
      split; [apply describe_cell_exact; reflexivity|].
      apply IH. split; [|reflexivity].
      exact (proj2 (proj2 (legal_perm n H L))).
Qed.

Lemma characteristic_at n X (rho : X -> Z) a o :
    holds n (characteristic a) (extend (fst o) rho) (snd o) <->
    admissible n o /\ same o a.
Proof.
  unfold characteristic, same, admissible.
  cbn [holds eval extend]. rewrite describe_heap_exact. tauto.
Qed.

Lemma alternatives_at n X (rho : X -> Z) sample o :
    holds n (alternatives sample) (extend (fst o) rho) (snd o) <->
    admissible n o /\ exists b, In b sample /\ same o b.
Proof.
  induction sample as [|a xs IH].
  - split; [contradiction|intros [_ [? [[] _]]]].
  - cbn [alternatives holds]. rewrite characteristic_at, IH. simpl.
    split.
    + intros [[L E]|[L [b [I E]]]]; split; try exact L.
      * exists a. split; [now left|exact E].
      * exists b. split; [now right|exact E].
    + intros [L [b [[<-|I] E]]]; [now left|right; split; [exact L|now exists b]].
Qed.

Section Observers.
  Context {X : Type} (n : Z) (sigma : X -> option Z).

  (* An observation has the quantifiers of the original caller VC. *)
  Definition observes (p : vc (option X)) (o : outcome) :=
    source_goal n sigma p (fst o) (snd o).

  (* Even a partial binding has a completion. The characteristic tests
     only read the return coordinate, so any one completion will do. *)
  Lemma completion : exists rho, agrees sigma rho.
  Proof.
    exists (fill sigma (fun _ => 0)). intros x z E. unfold fill. now rewrite E.
  Qed.

  Theorem characteristic_exact a o :
      observes (characteristic a) o <-> admissible n o /\ same o a.
  Proof.
    split.
    - intros H. destruct completion as [r A]. exact (proj1 (characteristic_at n r a o) (H r A)).
    - intros E r _. now apply characteristic_at.
  Qed.

  Theorem alternatives_exact sample o :
      observes (alternatives sample) o <->
      admissible n o /\ exists b, In b sample /\ same o b.
  Proof.
    split.
    - intros H. destruct completion as [r A]. exact (proj1 (alternatives_at n r sample o) (H r A)).
    - intros E r _. now apply alternatives_at.
  Qed.

  Lemma transport p a b : same a b -> (observes p a <-> observes p b).
  Proof.
    intros [R P]. unfold observes, source_goal. rewrite R.
    split; intros H r B; specialize (H r B);
      now rewrite (holds_perm n p (extend (fst b) r) P) in *.
  Qed.

  Theorem indistinguishable a b : admissible n a -> admissible n b ->
      ((forall p, observes p a <-> observes p b) <-> same a b).
  Proof.
    intros _ L. split; [|intros E p; now apply transport].
    intro H. assert (A : observes (characteristic b) a).
    { apply H, characteristic_exact. split; [exact L|apply same_refl]. }
    now apply characteristic_exact in A as [_ A].
  Qed.

  Definition sufficient (sample : list outcome) (successors : outcome -> Prop) :=
    forall p, (forall b, In b sample -> observes p b) ->
              forall o, successors o -> observes p o.

  Definition represents (sample : list outcome) (successors : outcome -> Prop) :=
    forall o, successors o -> exists b, In b sample /\ same o b.

  (* No finiteness or decidability assumption on the successor relation.
     Inclusion of the sample in that relation is needed only for the
     converse implication between the two universal checks. *)
  Theorem finite_basis sample successors :
      (forall b, In b sample -> admissible n b) ->
      (sufficient sample successors <-> represents sample successors).
  Proof.
    intro L. split.
    - intros H o O.
      assert (A : forall b, In b sample -> observes (alternatives sample) b).
      { intros b I. apply alternatives_exact. split; [now apply L|].
        exists b. split; [exact I|apply same_refl]. }
      exact (proj2 (proj1 (alternatives_exact sample o) (H _ A o O))).
    - intros H p A o O. destruct (H o O) as [b [I E]].
      apply (transport p E). now apply A.
  Qed.

  Corollary exact_checks sample (successors : outcome -> Prop) :
      (forall o, successors o -> admissible n o) ->
      (forall b, In b sample -> successors b) ->
      ((forall p, (forall b, In b sample -> observes p b) <->
                  (forall o, successors o -> observes p o)) <->
       represents sample successors).
  Proof.
    intros L I. rewrite <- (finite_basis sample successors (fun b i => L b (I b i))).
    split.
    - intros H p. apply H.
    - intros H p. split; [apply H|intros A b E; now apply A, I].
  Qed.

  Corollary one_test (successors : outcome -> Prop) a :
      successors a -> admissible n a ->
      (sufficient [a] successors <->
       forall b c, successors b -> successors c -> same b c).
  Proof.
    intros A L. rewrite finite_basis; [|intros b [<-|[]]; exact L].
    split.
    - intros R b c H J.
      destruct (R b H) as [x [[<-|[]] E]], (R c J) as [y [[<-|[]] F]].
      eapply same_trans; [exact E|now apply same_sym].
    - intros H b J. exists a. split; [now left|now apply H].
  Qed.

  Corollary empty_insufficient (successors : outcome -> Prop) :
      (exists o, successors o) -> ~ sufficient [] successors.
  Proof.
    intros [o E] H. apply finite_basis in H; [|intros b []].
    destruct (H o E) as [? [[] _]].
  Qed.
End Observers.

(* A fixed client can observe less. This sufficient test only inspects the
   syntactic support. A tautology can mention an irrelevant coordinate. *)
Lemma support_at n X (p : vc X) (r u : X -> Z) h :
    (forall x, In x (support p) -> r x = u x) ->
    (holds n p r h <-> holds n p u h).
Proof.
  intro A.
  assert (E : instantiate p (fun x => Some (r x)) =
              instantiate p (fun x => Some (u x))).
  { apply instantiate_reuse. intros x I. now rewrite A. }
  pose proof (instantiate_exact n p (fun x => Some (r x)) (fun _ => 0) h) as L.
  rewrite E, instantiate_exact in L. symmetry. exact L.
Qed.

Lemma heap_support X h : support (@describe_heap X h) = [].
Proof.
  induction h as [|[[a k] [v|]] h IH]; simpl; auto.
Qed.

Definition enough {X : Type} (p : vc (option X)) (a b : outcome) :=
  (In None (support p) -> fst a = fst b) /\
  (pure p \/ Permutation (snd a) (snd b)).

Lemma enough_at n X (p : vc (option X)) a b (rho : X -> Z) :
    enough p a b ->
    (holds n p (extend (fst a) rho) (snd a) <->
     holds n p (extend (fst b) rho) (snd b)).
Proof.
  intros [R H].
  transitivity (holds n p (extend (fst b) rho) (snd a)).
  - apply support_at. intros [x|] I; [reflexivity|now apply R].
  - destruct H; [now apply pure_heap|now apply holds_perm].
Qed.

Section Restricted.
  Context {X : Type} (n : Z) (sigma : X -> option Z).

  Theorem formula_transport (p : vc (option X)) a b :
      enough p a b -> (observes n sigma p a <-> observes n sigma p b).
  Proof.
    intros E. split; intros H r A; specialize (H r A);
      now rewrite (enough_at n r E) in *.
  Qed.

  Corollary formula_basis (p : vc (option X)) sample (successors : outcome -> Prop) :
      (forall o, successors o -> exists b, In b sample /\ enough p o b) ->
      (forall b, In b sample -> observes n sigma p b) ->
      forall o, successors o -> observes n sigma p o.
  Proof.
    intros C A o O. destruct (C o O) as [b [I E]].
    apply (formula_transport E). now apply A.
  Qed.

  (* If all observers are pure, agreement on the scalar is also
     necessary. Equality to one particular return distinguishes it. *)
  Theorem pure_observers a b :
      ((forall p, pure p -> (observes n sigma p a <-> observes n sigma p b))
       <-> fst a = fst b).
  Proof.
    split.
    - intro E. destruct (completion sigma) as [r A].
      pose (p := @Fact (option X) eq (Var None) (Lit (fst b))).
      assert (H : observes n sigma p b) by (intros u _; reflexivity).
      exact (proj2 (E p I) H r A).
    - intros R p P. apply formula_transport. split; auto.
  Qed.

  (* Conversely, observers with no free return coordinate can still
     distinguish all owned heaps, because every heap description is closed. *)
  Theorem return_free_observers a b : admissible n a -> admissible n b ->
      ((forall p, ~ In None (support p) ->
          (observes n sigma p a <-> observes n sigma p b)) <->
       Permutation (snd a) (snd b)).
  Proof.
    intros _ L. split.
    - intro E. destruct (completion sigma) as [r A].
      assert (H : observes n sigma (describe_heap (snd b)) b).
      { intros u _. apply describe_heap_exact. split; [exact L|reflexivity]. }
      apply E in H; [|rewrite heap_support; tauto].
      exact (proj2 (proj1 (describe_heap_exact n _ _ _) (H r A))).
    - intros K p R. apply formula_transport. unfold enough. tauto.
  Qed.
End Restricted.
