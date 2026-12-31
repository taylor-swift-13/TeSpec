(* State-relation semantics. Safety chooses one allowed initial state
   and constrains every transition there, including the empty relation. *)
Definition program (S A : Type) := S -> A -> S -> Prop.

Definition safeExec {S A : Type} (P : S -> Prop) (m : program S A)
    (X : A -> S -> Prop) :=
  exists s, P s /\ forall a t, m s a t -> X a t.

Definition bind {S A B : Type} (m : program S A) (k : A -> program S B)
    : program S B :=
  fun s b u => exists a t, m s a t /\ k a t b u.

Definition demands {S A B : Type} (k : A -> program S B) (X : B -> S -> Prop) :=
  fun a s => forall b t, k a s b t -> X b t.

Definition ident {S A : Type} (a : A) : program S A :=
  fun s b t => b = a /\ t = s.

Section Image.
  Context {S A : Type} (P : S -> Prop) (m : program S A) (s0 : S).
  Hypothesis starts : P s0.
  Hypothesis unique : forall s, P s -> s = s0.

  Lemma image_least (X : A -> S -> Prop) :
    safeExec P m X <-> forall a t, m s0 a t -> X a t.
  Proof.
    split.
    - intros [s [Hs H]]. now rewrite (unique s Hs) in H.
    - intro H. now exists s0.
  Qed.

  Variable Q : (A -> S -> Prop) -> Prop.
  Hypothesis positive : forall R R' : A -> S -> Prop,
    (forall a t, R a t -> R' a t) -> Q R -> Q R'.

  Theorem exact_post :
    Q (m s0) <-> forall X, safeExec P m X -> Q X.
  Proof.
    split.
    - intros H X Hsafe. exact (positive _ _ (proj1 (image_least X) Hsafe) H).
    - intro H. apply H, image_least. auto.
  Qed.

  Lemma identity_observes a t :
    demands ident (bind m ident s0) a t <-> m s0 a t.
  Proof.
    split.
    - intro H. destruct (H a t (conj eq_refl eq_refl)) as [b [u [Hb [-> ->]]]].
      exact Hb.
    - intros H b u [-> ->]. exists a, t. repeat split. exact H.
  Qed.

  (* All uses of k and X by Q must factor through demands k X. *)
  Theorem exact_continuation :
    Q (demands ident (bind m ident s0)) <->
    forall B (k : A -> program S B) X, safeExec P (bind m k) X -> Q (demands k X).
  Proof.
    split.
    - intros H B k X [s [Hs Hsafe]]. rewrite (unique s Hs) in Hsafe.
      eapply (positive _ _); [|exact H].
      intros a t Hi b u Hk. apply Hsafe. exists a, t.
      exact (conj (proj1 (identity_observes a t) Hi) Hk).
    - intro H. apply H. exists s0. split; [exact starts|auto].
  Qed.
End Image.

(* The client tests a fixed result a at some permitted exit state.
   Neither a nor the exit predicate may depend on the logical binding. *)
Corollary exact_return {S A : Type} (P : S -> Prop) (m : program S A)
    (s0 : S) (E : S -> Prop) (a : A) :
  P s0 -> (forall s, P s -> s = s0) ->
  (safeExec E (ident a) (bind m ident s0) <->
   forall B (k : A -> program S B) X,
     safeExec P (bind m k) X -> safeExec E (k a) X).
Proof.
  intros H U.
  apply (exact_continuation P m s0 H U (fun R => exists t, E t /\ R a t)).
  intros R R' inc [t [Ht Ht']]. exists t. split; [exact Ht|now apply inc].
Qed.
