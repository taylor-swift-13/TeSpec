(* A fixed word may be presented as raw elements, abstract blocks, or any
   mixture of the two. The predicate laws apply only at admitted intervals
   and on legal heaps. Padding between fields need not be owned. *)
From Coq Require Import List ZArith Lia Bool Sorting.Permutation.
Require Import CallEffects ObservedCells.
Import ListNotations.
Local Open Scope Z_scope.

Section SegmentFolding.
  Context {A : Type}.
  Variables (limit origin stride capacity : Z) (fields : A -> heap).

  Definition segment_end i (xs : list A) := i + Z.of_nat (length xs).
  Definition segment_row i x :=
    map (fun c => Cell (Slot (origin + i * stride + start c) (kind (loc c))) (data c))
        (fields x).
  Fixpoint segment_cells i xs : heap :=
    match xs with
    | [] => []
    | x :: t => segment_row i x ++ segment_cells (i + 1) t
    end.

  Lemma segment_cells_app i xs ys :
    segment_cells i (xs ++ ys) =
    segment_cells i xs ++ segment_cells (segment_end i xs) ys.
  Proof.
    unfold segment_end. revert i. induction xs as [|x xs IH]; intro i;
      cbn [segment_cells length app].
    - now rewrite Z.add_0_r.
    - rewrite IH, app_assoc. replace (i + 1 + Z.of_nat (length xs))
        with (i + Z.of_nat (S (length xs))) by lia. reflexivity.
  Qed.

  Definition segment_bounds i xs :=
    0 < origin /\ 0 < stride /\ origin + capacity * stride <= limit /\
    0 <= i /\ segment_end i xs <= capacity /\
    forall x, In x xs -> (0 < length (fields x))%nat /\
      forall c, In c (fields x) -> 0 <= start c /\ stop c <= stride.

  Definition segment_guard i xs :=
    (0 <? origin) && (0 <? stride) && (origin + capacity * stride <=? limit) &&
    (0 <=? i) && (segment_end i xs <=? capacity) &&
    forallb (fun x => Nat.ltb 0 (length (fields x)) &&
      forallb (fun c => (0 <=? start c) && (stop c <=? stride)) (fields x)) xs.

  Lemma segment_guard_exact i xs :
    segment_guard i xs = true <-> segment_bounds i xs.
  Proof.
    unfold segment_guard, segment_bounds.
    rewrite !andb_true_iff, !Z.ltb_lt, !Z.leb_le, forallb_forall.
    setoid_rewrite andb_true_iff. setoid_rewrite Nat.ltb_lt.
    setoid_rewrite forallb_forall. setoid_rewrite andb_true_iff.
    setoid_rewrite Z.leb_le. tauto.
  Qed.

  Lemma segment_bounds_split i xs ys :
    segment_bounds i (xs ++ ys) ->
    segment_bounds i xs /\ segment_bounds (segment_end i xs) ys.
  Proof.
    unfold segment_bounds, segment_end. rewrite length_app.
    intros (O & S & E & I & B & R).
    split; do 5 (split; [lia|]); intros x X; apply R, in_or_app; auto.
  Qed.

  Lemma segment_addresses i xs c :
    segment_bounds i xs -> In c (segment_cells i xs) ->
    origin + i * stride <= start c /\ stop c <= origin + segment_end i xs * stride.
  Proof.
    revert i. induction xs as [|x xs IH]; intros i B C; [contradiction|].
    destruct (segment_bounds_split i [x] xs B) as [_ T].
    destruct B as (_ & S & _ & _ & _ & F).
    unfold segment_end. cbn [length]. apply in_app_iff in C as [C|C].
    - apply in_map_iff in C as (d & <- & D).
      destruct (proj2 (F x (or_introl eq_refl)) d D) as [P Q].
      unfold stop, start in *. cbn [loc base kind]. nia.
    - specialize (IH (i + 1) T C). unfold segment_end in IH. nia.
  Qed.

  Definition segment_sep (P Q : heap -> Prop) (h : heap) :=
    exists a b, Permutation h (a ++ b) /\ P a /\ Q b.

  Lemma segment_sep_exact P Q u v h :
    legal limit h ->
    (forall a, legal limit a -> (P a <-> Permutation a u)) ->
    (forall b, legal limit b -> (Q b <-> Permutation b v)) ->
    (segment_sep P Q h <-> Permutation h (u ++ v)).
  Proof.
    intros H L R. split.
    - intros (a & b & T & X & Y).
      destruct (legal_decompose _ _ _ (legal_perm limit T H)) as [A' B].
      eapply Permutation_trans; [exact T|].
      apply Permutation_app; [apply (L a A')|apply (R b B)]; assumption.
    - intro T. destruct (legal_decompose _ _ _ (legal_perm limit T H)) as [U V].
      exists u, v. split; [assumption|].
      split; [apply (L u U)|apply (R v V)]; reflexivity.
  Qed.

  Variable segment : Z -> list A -> heap -> Prop.
  Hypothesis segment_empty : forall i h, segment_bounds i [] -> legal limit h ->
    (segment i [] h <-> h = []).
  Hypothesis segment_singleton : forall i x h,
    segment_bounds i [x] -> legal limit h ->
    (segment i [x] h <-> Permutation h (segment_row i x)).
  Hypothesis segment_concat : forall i xs ys h,
    segment_bounds i (xs ++ ys) -> legal limit h ->
    (segment i (xs ++ ys) h <->
     segment_sep (segment i xs) (segment (segment_end i xs) ys) h).

  Theorem segment_canonical i xs h :
    segment_bounds i xs -> legal limit h ->
    (segment i xs h <-> Permutation h (segment_cells i xs)).
  Proof.
    revert i h. induction xs as [|x xs IH]; intros i h B L.
    - rewrite (segment_empty i h B L). simpl.
      split; [now intros ->|intro T; now apply Permutation_nil, Permutation_sym].
    - destruct (segment_bounds_split i [x] xs B) as [U V].
      rewrite (segment_concat i [x] xs h B L).
      change (Permutation h (segment_cells i (x :: xs)))
        with (Permutation h (segment_row i x ++ segment_cells (segment_end i [x]) xs)).
      apply segment_sep_exact; [assumption| |].
      + intros a M. exact (segment_singleton i x a U M).
      + intros b M. exact (IH _ b V M).
  Qed.

  Inductive segment_tree :=
  | RawElement (x : A)
  | FoldedBlock (xs : list A)
  | Adjacent (l r : segment_tree).

  Fixpoint segment_word t :=
    match t with
    | RawElement x => [x]
    | FoldedBlock xs => xs
    | Adjacent l r => segment_word l ++ segment_word r
    end.

  Fixpoint segment_tree_holds i t : heap -> Prop :=
    match t with
    | RawElement x => fun h => Permutation h (segment_row i x)
    | FoldedBlock xs => segment i xs
    | Adjacent l r => segment_sep (segment_tree_holds i l)
        (segment_tree_holds (segment_end i (segment_word l)) r)
    end.

  Theorem segment_tree_exact i t h :
    segment_bounds i (segment_word t) -> legal limit h ->
    (segment_tree_holds i t h <-> Permutation h (segment_cells i (segment_word t))).
  Proof.
    revert i h. induction t as [x|xs|l IH r J]; intros i h B L;
      cbn [segment_tree_holds segment_word] in *.
    - cbn [segment_cells]. now rewrite app_nil_r.
    - now apply segment_canonical.
    - destruct (segment_bounds_split _ _ _ B) as [U V].
      rewrite segment_cells_app. apply segment_sep_exact; [assumption| |].
      + intros a M. now apply IH.
      + intros b M. now apply J.
  Qed.

  Corollary segment_regroup i t u h :
    segment_word t = segment_word u -> segment_bounds i (segment_word t) ->
    legal limit h -> (segment_tree_holds i t h <-> segment_tree_holds i u h).
  Proof.
    intros W B L. rewrite (segment_tree_exact i t h B L), W in *.
    symmetry. now apply segment_tree_exact.
  Qed.

  Definition segment_check i xs h :=
    if segment_guard i xs && valid limit h
    then split_heap (segment_cells i xs) h else None.

  Definition segment_framed i t h f :=
    segment_bounds i (segment_word t) /\ legal limit h /\
    exists a, Permutation h (a ++ f) /\ segment_tree_holds i t a.

  Theorem segment_fold_exact i t h f :
    (exists g, segment_check i (segment_word t) h = Some g /\ Permutation f g)
    <-> segment_framed i t h f.
  Proof.
    unfold segment_check, segment_framed.
    destruct (segment_guard i (segment_word t) && valid limit h) eqn:E.
    - apply andb_true_iff in E as [B L].
      apply segment_guard_exact in B. apply valid_exact in L. split.
      + intros (g & C & F). apply split_sound in C.
        destruct (legal_decompose _ _ _ (legal_perm limit C L)) as [U _].
        split; [exact B|]. split; [exact L|]. exists (segment_cells i (segment_word t)).
        split; [eapply Permutation_trans; [exact C|now apply Permutation_app_head, Permutation_sym]|].
        apply (segment_tree_exact _ _ _ B U). reflexivity.
      + intros (_ & _ & a & P & H). apply split_complete.
        destruct (legal_decompose _ _ _ (legal_perm limit P L)) as [U _].
        eapply Permutation_trans; [exact P|]. apply Permutation_app_tail.
        now apply (segment_tree_exact _ _ _ B U).
    - split; [intros (g & C & _); discriminate|].
      intros (B & L & _). apply segment_guard_exact in B. apply valid_exact in L.
      rewrite B, L in E. discriminate.
  Qed.

  Corollary segment_frame_apart i t h f :
    segment_framed i t h f ->
    legal limit f /\
    forall c d, In c (segment_cells i (segment_word t)) -> In d f -> apart c d.
  Proof.
    intros (B & L & a & P & H).
    pose proof (legal_perm limit P L) as M.
    destruct (legal_decompose _ _ _ M) as [U V]. split; [exact V|].
    apply (segment_tree_exact _ _ _ B U) in H.
    intros c d C D. apply (legal_parts limit a f M c d); [|exact D].
    eapply Permutation_in; [apply Permutation_sym; exact H|exact C].
  Qed.

  Corollary segment_frame_unique i t u h f g :
    segment_word t = segment_word u ->
    segment_framed i t h f -> segment_framed i u h g -> Permutation f g.
  Proof.
    intros W T U. apply segment_fold_exact in T as (a & X & F).
    apply segment_fold_exact in U as (b & Y & G). rewrite W, Y in X.
    injection X as ->. eapply Permutation_trans; [exact F|now apply Permutation_sym].
  Qed.

  (* A row owns only its fields. On the owned subheap the end address of
     that row separates all of its fields from the remaining rows. *)
  Local Lemma segment_filter_perm (p : cell -> bool) (a b : heap) :
    Permutation a b -> Permutation (filter p a) (filter p b).
  Proof.
    induction 1 as [|x a b P IH|x y a|a b d P IH Q J]; cbn [filter].
    - reflexivity.
    - destruct (p x); auto using perm_skip.
    - destruct (p x), (p y); auto using perm_swap.
    - now transitivity (filter p b).
  Qed.

  Lemma segment_first_row i x xs :
    segment_bounds i (x :: xs) -> legal limit (segment_cells i (x :: xs)) ->
    filter (fun c => start c <? origin + (i + 1) * stride)
      (segment_cells i (x :: xs)) = segment_row i x.
  Proof.
    intros B L. destruct (segment_bounds_split i [x] xs B) as [U V].
    cbn [segment_cells] in *. rewrite filter_app.
    set (p := fun c => start c <? origin + (i + 1) * stride).
    assert (H : filter p (segment_row i x) = segment_row i x).
    { apply forallb_filter_id, forallb_forall. intros c C.
      assert (I : In c (segment_cells i [x])) by (simpl; now rewrite app_nil_r).
      destruct (segment_addresses i [x] c U I) as [_ E].
      apply in_split in C as (l & r & R). rewrite R, <- app_assoc in L.
      destruct (legal_decompose _ _ _ L) as [_ [[_ [W _]] _]].
      unfold p. apply Z.ltb_lt. exact (Z.lt_le_trans _ _ _ W E). }
    rewrite H. assert (F : filter p (segment_cells (i + 1) xs) = []).
    { destruct (filter p (segment_cells (i + 1) xs)) as [|c t] eqn:E; [reflexivity|].
      assert (I : In c (filter p (segment_cells (i + 1) xs))) by (rewrite E; now left).
      apply filter_In in I as [C P]. unfold p in P. apply Z.ltb_lt in P.
      destruct (segment_addresses (i + 1) xs c V C) as [A' _]. lia. }
    now rewrite F, app_nil_r.
  Qed.

  Local Lemma segment_cells_nonempty i x xs :
    segment_bounds i (x :: xs) -> segment_cells i (x :: xs) <> [].
  Proof.
    intros (_ & _ & _ & _ & _ & R) E.
    destruct (R x (or_introl eq_refl)) as [N _].
    apply app_eq_nil in E as [E _]. apply map_eq_nil in E.
    rewrite E in N. inversion N.
  Qed.

  (* Different logical values must not share a translated row at an
     admitted index. No decidable equality on A is required. *)
  Hypothesis segment_row_injective : forall i x y,
    segment_bounds i [x] -> segment_bounds i [y] ->
    Permutation (segment_row i x) (segment_row i y) -> x = y.

  (* The nonempty-row check determines the length as well as each entry. *)
  Theorem segment_cells_injective i xs ys :
    segment_bounds i xs -> segment_bounds i ys ->
    legal limit (segment_cells i xs) ->
    Permutation (segment_cells i xs) (segment_cells i ys) -> xs = ys.
  Proof.
    revert i ys. induction xs as [|x xs IH]; intros i [|y ys] B D L P.
    - reflexivity.
    - exfalso. apply (segment_cells_nonempty _ _ _ D), Permutation_nil. exact P.
    - exfalso. apply (segment_cells_nonempty _ _ _ B), Permutation_nil. now symmetry.
    - destruct (segment_bounds_split i [x] xs B) as [U V].
      destruct (segment_bounds_split i [y] ys D) as [W X].
      assert (E : x = y).
      { apply (segment_row_injective i x y U W).
        rewrite <- (segment_first_row _ _ _ B L),
          <- (segment_first_row _ _ _ D (legal_perm limit P L)).
        now apply segment_filter_perm. }
      subst y. f_equal. apply (IH (i+1) ys V X).
      + exact (proj2 (legal_decompose _ _ _ L)).
      + now apply Permutation_app_inv_l with (segment_row i x).
  Qed.

  Theorem segment_word_unique i t u a b :
    segment_bounds i (segment_word t) -> segment_bounds i (segment_word u) ->
    legal limit a -> Permutation a b ->
    segment_tree_holds i t a -> segment_tree_holds i u b ->
    segment_word t = segment_word u.
  Proof.
    intros B D L P T U.
    apply (segment_tree_exact _ _ _ B L) in T.
    apply (segment_tree_exact _ _ _ D (legal_perm limit P L)) in U.
    apply (segment_cells_injective _ _ _ B D (legal_perm limit T L)).
    transitivity a; [now symmetry|now transitivity b].
  Qed.

  Corollary segment_framed_word_unique i t u h f g :
    segment_framed i t h f -> segment_framed i u h g -> Permutation f g ->
    segment_word t = segment_word u.
  Proof.
    intros (B & L & a & P & T) (D & _ & b & Q & U) F.
    apply (segment_word_unique i t u a b B D); [| |exact T|exact U].
    - exact (proj1 (legal_decompose _ _ _ (legal_perm limit P L))).
    - apply Permutation_app_inv_r with g. transitivity (a ++ f).
      + now apply Permutation_app_head, Permutation_sym.
      + transitivity h; [now symmetry|exact Q].
  Qed.

  Corollary segment_owned_pure_exact i t h (G : list A -> Prop) :
    segment_bounds i (segment_word t) -> legal limit h -> segment_tree_holds i t h ->
    ((exists xs, segment_bounds i xs /\ segment i xs h /\ G xs) <->
      G (segment_word t)).
  Proof.
    intros B L T. split.
    - intros (xs & D & U & C).
      now rewrite (segment_word_unique i t (FoldedBlock xs) h h B D L
        (Permutation_refl h) T U).
    - intro C. exists (segment_word t). split; [exact B|]. split; [|exact C].
      exact (proj1 (segment_regroup i t (FoldedBlock (segment_word t)) h eq_refl B L) T).
  Qed.

  Corollary segment_pure_exact i t h f (G : list A -> Prop) :
    segment_framed i t h f ->
    ((exists xs, segment_framed i (FoldedBlock xs) h f /\ G xs) <->
      G (segment_word t)).
  Proof.
    intro T. split.
    - intros (xs & U & C).
      now rewrite (segment_framed_word_unique _ _ _ _ _ _ T U (Permutation_refl f)).
    - intro C. exists (segment_word t). split; [|exact C].
      apply segment_fold_exact. exact (proj2 (segment_fold_exact i t h f) T).
  Qed.
End SegmentFolding.
