(* A split rule promises a local resource for every available key.
   Repeated splits append disjoint subheaps, counting cells of any width.
   For positive payload sizes we also characterize the largest model. *)
From Coq Require Import List ZArith Lia Sorting.Permutation.
Require Import CallEffects ObservedCells.
Import ListNotations.
Local Open Scope nat_scope.

Section ResourceDomain.
  Context {K : Type} (D : K -> Prop) (limit : Z).
  Variable owns : K -> heap -> Prop.

  Definition permits_splits (R : list K -> heap -> Prop) :=
    forall M h k, legal limit h -> R M h -> D k -> ~ In k M ->
      exists p t, Permutation h (p ++ t) /\ owns k p /\ R (k :: M) t.

  Variable source : list K -> heap -> Prop.
  Hypothesis borrow : permits_splits source.

  Definition resource_piece k p := D k /\ legal limit p /\ owns k p.

  (* Pieces follow the request order. Borrowing pushes onto the list M. *)
  Theorem resource_extract ks M h :
    NoDup ks -> (forall k, In k ks -> D k /\ ~ In k M) ->
    legal limit h -> source M h ->
    exists ps t, Permutation h (concat ps ++ t) /\
      Forall2 resource_piece ks ps /\ legal limit t /\ source (rev ks ++ M) t.
  Proof.
    intros N. revert M h. induction N as [|k ks fresh N IH]; intros M h A L H.
    - exists [], h. simpl. auto using Permutation_refl, Forall2_nil.
    - destruct (A k (or_introl eq_refl)) as [Dk F].
      destruct (borrow M h k L H Dk F) as (p & u & P & O & U).
      destruct (legal_decompose limit p u (legal_perm limit P L)) as [Lp Lu].
      assert (B : forall x, In x ks -> D x /\ ~ In x (k :: M)).
      { intros x I. destruct (A x (or_intror I)) as [Dx Fx].
        split; [assumption|]. intros [->|J]; contradiction. }
      destruct (IH (k :: M) u B Lu U) as (ps & t & Q & V & Lt & T).
      exists (p :: ps), t. simpl. rewrite <- !app_assoc.
      split.
      + eapply Permutation_trans; [exact P|]. now apply Permutation_app_head.
      + split; [constructor; [unfold resource_piece; auto|exact V]|auto].
  Qed.

  Corollary resource_impossible_key k :
    D k -> (forall p, legal limit p -> ~ owns k p) ->
    forall h, legal limit h -> ~ source [] h.
  Proof.
    intros Dk E h L H. destruct (borrow [] h k L H Dk (fun i => i)) as (p & t & P & O & _).
    exact (E p (proj1 (legal_decompose limit p t (legal_perm limit P L))) O).
  Qed.

  Variable cost : K -> nat.
  Hypothesis minimum : forall k p, D k -> legal limit p -> owns k p -> cost k <= length p.

  Theorem resource_budget ks M h :
    NoDup ks -> (forall k, In k ks -> D k /\ ~ In k M) ->
    legal limit h -> source M h -> list_sum (map cost ks) <= length h.
  Proof.
    intros N A L H.
    destruct (resource_extract ks M h N A L H) as (ps & t & P & V & _).
    rewrite (Permutation_length P), length_app.
    eapply Nat.le_trans; [|apply Nat.le_add_r].
    clear N A P. induction V as [|k p ks ps [Dk [Lp O]] _ IH]; simpl; [lia|].
    rewrite length_app. apply Nat.add_le_mono; [now apply minimum|exact IH].
  Qed.

  Corollary resource_over_budget ks h :
    NoDup ks -> Forall D ks -> length h < list_sum (map cost ks) ->
    legal limit h -> ~ source [] h.
  Proof.
    intros N A B L H. rewrite Forall_forall in A.
    apply Nat.lt_nge in B. apply B.
    apply (resource_budget ks [] h N); [|exact L|exact H].
    intros k I. split; [now apply A|simpl; auto].
  Qed.

(* When every successful borrow takes a nonempty piece, even an unbounded
   key space admits an exact depth bound. The interpretation must be shared
   by all the observations in the demand relation. Only the indicated split
   law constrains the unknown predicate. *)
  Hypothesis nonempty : forall k p, D k -> legal limit p -> owns k p -> 0 < length p.

  Fixpoint viable (depth : nat) (M : list K) (h : heap) : Prop :=
    match depth with
    | O => True
    | S n => forall k, D k -> ~ In k M ->
        exists p t, Permutation h (p ++ t) /\ owns k p /\ viable n (k :: M) t
    end.

  Lemma viable_prefix n m M h :
    n <= m -> viable m M h -> viable n M h.
  Proof.
    revert m M h. induction n as [|n IH]; intros [|m] M h B V; try exact I; try lia.
    intros k Dk F. destruct (V k Dk F) as (p & t & P & A & W).
    exists p, t. split; [exact P|]. split; [exact A|]. apply (IH m); [lia|exact W].
  Qed.

  Lemma model_viable R (L : permits_splits R) n M h :
    legal limit h -> R M h -> viable n M h.
  Proof.
    revert M h. induction n as [|n IH]; intros M h H V; [exact I|].
    intros k Dk F. destruct (L M h k H V Dk F) as (p & t & P & A & W).
    exists p, t. split; [exact P|]. split; [exact A|].
    exact (IH _ _ (proj2 (legal_decompose limit p t (legal_perm limit P H))) W).
  Qed.

  Definition largest M h := viable (S (length h)) M h.

  Theorem largest_permits_splits : permits_splits largest.
  Proof.
    intros M h k H V Dk F. unfold largest in *.
    destruct (V k Dk F) as (p & t & P & A & W).
    exists p, t. split; [exact P|]. split; [exact A|].
    apply (viable_prefix _ (length h)); [|exact W].
    pose proof (nonempty k p Dk (proj1 (legal_decompose limit p t (legal_perm limit P H))) A).
    rewrite (Permutation_length P), length_app. lia.
  Qed.

  Theorem shared_split_model (demand : list K -> heap -> Prop) :
    (exists R, permits_splits R /\ forall M h, legal limit h -> demand M h -> R M h)
    <-> forall M h, legal limit h -> demand M h -> largest M h.
  Proof.
    split.
    - intros [R [L A]] M h H Q. apply (model_viable R L); [exact H|now apply A].
    - intros H. exists largest. split; [apply largest_permits_splits|exact H].
  Qed.
End ResourceDomain.
