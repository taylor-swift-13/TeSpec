(* An assertion observed inside a call can acquire a caller frame after
   its local binders have been resolved. The frame still refers to the
   original input slots. We use the typed cells and disjoint heap union of
   CallEffects, with slots of arbitrary data sorts for logical parameters. *)
From Coq Require Import List ZArith Lia Sorting.Permutation.
Require Import CallEffects.
Import ListNotations.
Set Implicit Arguments.
Open Scope Z_scope.

Definition observed_env (G : Set -> Type) := forall A, G A -> A.
Definition observed_snapshot (G : Set -> Type) := forall A, G A -> option A.

(* A fresh existential has its own slot. A captured outer slot of the
   same sort, even with the same source name, is reached via ObservedOuter. *)
Inductive observed_scope (G : Set -> Type) (T : Set) : Set -> Type :=
| ObservedHere : observed_scope G T T
| ObservedOuter {A} (x : G A) : observed_scope G T A.
Arguments ObservedHere {G T}.
Arguments ObservedOuter {G T A} _.

Definition observed_push {G} {T : Set} (r : observed_env G) (v : T) :
    observed_env (observed_scope G T) :=
  fun A x => match x in observed_scope _ _ B return B with
             | ObservedHere => v
             | ObservedOuter y => r _ y
             end.

Definition observed_mask {G T} (s : observed_snapshot G) :
    observed_snapshot (observed_scope G T) :=
  fun A x => match x in observed_scope _ _ B return option B with
             | ObservedHere => None
             | ObservedOuter y => s _ y
             end.

Definition observed_fill {G} (s : observed_snapshot G) (r : observed_env G) :
    observed_env G :=
  fun A x => match s A x with Some v => v | None => r A x end.

Definition observed_agrees {G} (s : observed_snapshot G) (r : observed_env G) :=
  forall A (x : G A) v, s A x = Some v -> r A x = v.

Lemma observed_shadow {G} {T : Set} (s : observed_snapshot G) (r e : observed_env G)
    (v : T) :
    (forall A x, observed_fill s r A x = e A x) ->
    forall A x, observed_fill (observed_mask s) (observed_push r v) A x =
                @observed_push G T e v A x.
Proof. intros H A x; destruct x; [reflexivity|apply H]. Qed.

(* Application suffices for arbitrary resolved operations, including
   constructors of structured logical values and projections from them. *)
Inductive observed_term (G : Set -> Type) : Set -> Type :=
| ObservedLit {A : Set} (v : A) : observed_term G A
| ObservedVar {A : Set} (x : G A) : observed_term G A
| ObservedApp {A B : Set} (f : observed_term G (A -> B)) (x : observed_term G A)
    : observed_term G B.
Arguments ObservedLit {G A} _.
Arguments ObservedVar {G A} _.

Fixpoint observed_eval {G A} (r : observed_env G) (t : observed_term G A) : A :=
  match t with
  | ObservedLit v => v
  | ObservedVar x => r _ x
  | ObservedApp f a => observed_eval r f (observed_eval r a)
  end.

Fixpoint observed_subst {G A} (s : observed_snapshot G) (t : observed_term G A) :
    observed_term G A :=
  match t with
  | ObservedLit v => ObservedLit v
  | ObservedVar x =>
      match s _ x with Some v => ObservedLit v | None => ObservedVar x end
  | ObservedApp f a => ObservedApp (observed_subst s f) (observed_subst s a)
  end.

Lemma observed_term_exact {G A} (s : observed_snapshot G) (r e : observed_env G)
    (t : observed_term G A) :
    (forall B x, observed_fill s r B x = e B x) ->
    observed_eval r (observed_subst s t) = observed_eval e t.
Proof.
  intros E. induction t; cbn; [reflexivity| |now rewrite IHt1, IHt2].
  rewrite <- E. unfold observed_fill. destruct (s _ x); reflexivity.
Qed.

Inductive observed_formula : (Set -> Type) -> Type :=
| ObservedAtom {G} {A : Set} (P : A -> heap -> Prop) (t : observed_term G A)
    : observed_formula G
| ObservedStar {G} (p q : observed_formula G) : observed_formula G
| ObservedEx {G T} (p : observed_formula (observed_scope G T)) : observed_formula G.

Fixpoint observed_holds n {G} (p : observed_formula G) : observed_env G -> heap -> Prop :=
  match p in observed_formula D return observed_env D -> heap -> Prop with
  | ObservedAtom P t => fun r h => P (observed_eval r t) h
  | ObservedStar a b => fun r h =>
      legal n h /\ exists u v, Permutation h (u ++ v) /\
        observed_holds n a r u /\ observed_holds n b r v
  | ObservedEx a => fun r h => exists v, observed_holds n a (observed_push r v) h
  end.

Fixpoint observed_project {G} (p : observed_formula G) :
    observed_snapshot G -> observed_formula G :=
  match p in observed_formula D return observed_snapshot D -> observed_formula D with
  | ObservedAtom P t => fun s => ObservedAtom P (observed_subst s t)
  | ObservedStar a b => fun s => ObservedStar (observed_project a s) (observed_project b s)
  | ObservedEx a => fun s => ObservedEx (observed_project a (observed_mask s))
  end.

Lemma observed_project_exact n {G} (p : observed_formula G) :
    forall (s : observed_snapshot G) (r e : observed_env G) h,
      (forall A x, observed_fill s r A x = e A x) ->
      (observed_holds n (observed_project p s) r h <-> observed_holds n p e h).
Proof.
  induction p; cbn; intros s r e h E.
  - now rewrite (observed_term_exact s r e t E).
  - split; intros [L [a [b [H [U V]]]]]; split; try assumption;
      exists a, b; rewrite (IHp1 s r e a E) in *; rewrite (IHp2 s r e b E) in *; auto.
  - split; intros [v K]; exists v;
      rewrite (IHp _ _ _ h (observed_shadow s r e v E)) in *; assumption.
Qed.

(* Instantiate the source, observation and caller frame in one environment.
   Unbound slots are quantified once for the complete entailment. *)
Theorem observed_entailment_exact n {G} (s : observed_snapshot G)
    (p q f : observed_formula G) :
    (forall r h, observed_holds n (observed_project p s) r h ->
       observed_holds n (ObservedStar (observed_project q s) (observed_project f s)) r h)
    <->
    (forall r h, observed_agrees s r -> observed_holds n p r h ->
       observed_holds n (ObservedStar q f) r h).
Proof.
  change (ObservedStar (observed_project q s) (observed_project f s))
    with (observed_project (ObservedStar q f) s).
  split.
  - intros K r h A. specialize (K r h).
    assert (E : forall T x, observed_fill s r T x = r T x).
    { intros T x. unfold observed_fill. destruct (s T x) eqn:I; [symmetry; now apply A|auto]. }
    now rewrite (observed_project_exact n p s r r h E),
      (observed_project_exact n (ObservedStar q f) s r r h E) in K.
  - intros K r h.
    rewrite (observed_project_exact n p s r (observed_fill s r) h (fun _ _ => eq_refl)),
      (observed_project_exact n (ObservedStar q f) s r (observed_fill s r) h (fun _ _ => eq_refl)).
    apply K. intros T x v E. unfold observed_fill. now rewrite E.
Qed.

(* Only a partial observation can hide the remainder. No successor sees it.
   The chosen footprint can depend on both the valuation and the heap. *)
Definition observed_any {G} : observed_formula G :=
  ObservedAtom (fun (_ : unit) (_ : heap) => True) (ObservedLit tt).

Definition observed_local {G} (q : observed_formula G) :=
  ObservedStar observed_any q.

Theorem observed_local_exact n {G} (s : observed_snapshot G)
    (p q : observed_formula G) :
    (forall r h, observed_holds n (observed_project p s) r h ->
       observed_holds n (observed_local (observed_project q s)) r h)
    <->
    (forall r h, observed_agrees s r -> observed_holds n p r h ->
       legal n h /\ exists d f, split_heap d h = Some f /\ observed_holds n q r d).
Proof.
  change (observed_local (observed_project q s))
    with (ObservedStar (observed_project observed_any s) (observed_project q s)).
  rewrite observed_entailment_exact.
  split; intros K r h A P; specialize (K r h A P).
  - destruct K as [L [f [d [E [_ Q]]]]]. split; [exact L|].
    destruct (@split_complete d h f (Permutation_trans E (Permutation_app_comm f d)))
      as [g [S _]]. now exists d, g.
  - destruct K as [L [d [f [S Q]]]]. split; [exact L|].
    exists f, d. split; [|now split].
    eapply Permutation_trans; [eapply split_sound; exact S|apply Permutation_app_comm].
Qed.

(* Once the view is witnessed, additional disjoint cells cannot falsify
   this observation, even when the view itself tests for an exact heap. *)
Lemma observed_local_extends n {G} (q : observed_formula G) r h k extra :
    legal n k -> Permutation k (h ++ extra) ->
    observed_holds n (observed_local q) r h ->
    observed_holds n (observed_local q) r k.
Proof.
  intros L E [_ [f [d [H [_ Q]]]]]. split; [exact L|].
  exists (extra ++ f), d. split; [|now split].
  rewrite <- app_assoc. eapply Permutation_trans; [exact E|].
  eapply Permutation_trans; [apply Permutation_app_comm|].
  now apply Permutation_app_head.
Qed.

Theorem observed_local_separates n {G} (p q : observed_formula G) r h c d :
    (forall u, observed_holds n p r u -> In c u) ->
    (forall v, observed_holds n q r v -> In d v) ->
    observed_holds n (observed_local (ObservedStar p q)) r h -> apart c d.
Proof.
  intros P Q [_ [f [k [_ [_ [L [u [v [H [U V]]]]]]]]]].
  exact (@legal_parts n u v (legal_perm n H L) c d (P u U) (Q v V)).
Qed.

(* A scalar frame describes one actual slot. None denotes uninitialized
   storage. A hidden driver allocation cannot be appended to the owned heap. *)
Definition observed_scalar {G} (a : observed_term G slot)
    (v : observed_term G (option Z)) :=
  ObservedAtom (fun c h => Permutation h [c])
    (ObservedApp (ObservedApp (ObservedLit Cell) a) v).

Lemma observed_owned_value n h a v d w :
    legal n h -> Permutation h (Cell a v :: d) ->
    In (Cell a w) h -> w = v.
Proof.
  intros L P I. apply (Permutation_in _ P) in I.
  destruct I as [E|I]; [now inversion E|].
  destruct (legal_perm n P L) as [A [D _]].
  specialize (D _ I). unfold address_ok, apart, stop, start in *. cbn in *. lia.
Qed.

(* A split fixes the remainder up to permutation. Leave its order
   existential so that the theorem needs no assumptions on opaque atoms. *)
Theorem observed_scalar_exact n {G} (s : observed_snapshot G) (r : observed_env G)
    (q : observed_formula G) a v h d w :
    let e := observed_fill s r in
    legal n h ->
    Permutation h (Cell (observed_eval e a) w :: d) ->
    (observed_holds n (ObservedStar (observed_project q s)
                    (observed_project (observed_scalar a v) s)) r h <->
     observed_eval e v = w /\
     exists u, Permutation d u /\ observed_holds n q e u).
Proof.
  intros e L P.
  change (ObservedStar (observed_project q s) (observed_project (observed_scalar a v) s))
    with (observed_project (ObservedStar q (observed_scalar a v)) s).
  rewrite (observed_project_exact n _ s r e h (fun _ _ => eq_refl)).
  cbn [observed_holds observed_scalar observed_eval].
  split.
  - intros [_ [u [k [H [Q K]]]]].
    assert (J : Permutation h (Cell (observed_eval e a) (observed_eval e v) :: u)).
    { eapply Permutation_trans; [exact H|].
      eapply Permutation_trans; [apply Permutation_app_comm|].
      exact (Permutation_app_tail u K). }
    assert (W : observed_eval e v = w).
    { eapply observed_owned_value; [exact L|exact P|].
      eapply Permutation_in; [apply Permutation_sym; exact J|now left]. }
    split; [exact W|]. exists u. split; [|exact Q].
    rewrite W in J. apply Permutation_cons_inv with (Cell (observed_eval e a) w).
    exact (Permutation_trans (Permutation_sym P) J).
  - intros [E [u [K Q]]]. split; [exact L|].
    exists u, [Cell (observed_eval e a) w]. split.
    + eapply Permutation_trans; [exact P|].
      eapply Permutation_trans; [apply perm_skip; exact K|].
      apply (Permutation_app_comm [_] u).
    + split; [exact Q|now rewrite E].
Qed.

(* A one-slot countermodel. The entry fixed the caller's saved value to
   seven. A residual valuation remains free to supply zero for that slot. *)
Inductive observed_example_slot : Set -> Set :=
| SavedValue : observed_example_slot (option Z).

Definition observed_example_env (z : Z) : observed_env observed_example_slot :=
  fun T x => match x in observed_example_slot A return A with
             | SavedValue => Some z
             end.

Definition observed_seven : observed_snapshot observed_example_slot :=
  fun T x => Some (@observed_example_env 7 T x).

Definition observed_saved_frame :=
  observed_scalar (ObservedLit (Slot 4 Checks.word)) (ObservedVar SavedValue).

Definition observed_empty : observed_formula observed_example_slot :=
  ObservedAtom (fun (_ : unit) h => Permutation h []) (ObservedLit tt).

Example observed_unprojected_frame :
    let p := observed_project observed_saved_frame observed_seven in
    let q := observed_project observed_empty observed_seven in
    (forall r h, observed_holds 32 p r h ->
       observed_holds 32 (ObservedStar q p) r h) /\
    ~ (forall r h, observed_holds 32 p r h ->
       observed_holds 32 (ObservedStar q observed_saved_frame) r h).
Proof.
  intros p q. split.
  - intros r h P. change (Permutation h [Checks.datum 4 7]) in P. split.
    + eapply legal_perm; [apply Permutation_sym; exact P|apply valid_exact; reflexivity].
    + exists [], h. split; [reflexivity|]. split; [apply Permutation_refl|exact P].
  - intro K. specialize (K (observed_example_env 0) [Checks.datum 4 7]
      (Permutation_refl [Checks.datum 4 7])).
    destruct K as [_ [u [f [P [U F]]]]].
    change (Permutation u []) in U. change (Permutation f [Checks.datum 4 0]) in F.
    pose proof (Permutation_trans P (Permutation_app U F)) as H.
    cbn in H. apply Permutation_length_1_inv in H. discriminate.
Qed.
