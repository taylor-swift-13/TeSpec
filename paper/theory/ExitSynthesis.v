From Coq Require Import List Bool ZArith Lia Sorting.Permutation Sorting.Sorted.
Require Import PredicateAnalysis DecisionCore QCPSpatial ContractBounds OutcomeCardinality.
Import ListNotations.
Set Implicit Arguments.
Local Open Scope Z_scope.

(* Each plan proves a sufficient condition on a complete entry.  Different
   plans can cover different entries.  Only the guard must be representable
   to run the affine coverage check; its proof can use infinite types. *)
Definition produces {I W : Type} (D : I -> Prop) (E : I -> W -> Prop) :=
  forall i, D i -> exists w, E i w.

Theorem compose_witnesses {I U V W : Type} (D : I -> Prop)
    (A : I -> U -> Prop) (F : I -> U -> V -> Prop)
    (E : I -> W -> Prop) (pack : U -> V -> W) :
  produces D A ->
  (forall i u, D i -> A i u -> exists v, F i u v) ->
  (forall i u v, D i -> A i u -> F i u v -> E i (pack u v)) ->
  produces D E.
Proof.
  intros first next finish i Di. destruct (first i Di) as [u Au].
  destruct (next i u Di Au) as [v Fv]. exists (pack u v). auto.
Qed.

Section Coverage.
  Context {Args Logic Before Raw Obs : Type}.
  Local Notation I := (entry Args Logic Before).
  Variable B : I -> Prop.
  Variable view : I -> Raw -> Obs.
  Variable C : @contract Args Logic Before Raw.

  Theorem cover_total (gs : list (I -> Prop)) :
    (forall i, legal B C i -> gap gs i) ->
    (forall g, In g gs -> produces (fun i => legal B C i /\ g i) (ensures C)) ->
    total B view C.
  Proof.
    intros cover witnesses. apply total_iff. intros i A R.
    pose proof (conj A R) as L. destruct (cover i L) as [g [Hin H]].
    exact (witnesses g Hin i (conj L H)).
  Qed.

  (* An overapproximation of legal entry coordinates suffices. Each exit
     guard, in contrast, must come with a construction for every legal
     entry mapped to it. Coordinates may forget portions of the heap. *)
  Theorem affine_cover (coords : I -> list Z) rho d (gs : list formula) :
    (forall i, legal B C i -> eval rho (coords i) d = true) ->
    run (And d (Not (fold_right Or (Constant false) gs))) = Some false ->
    (forall g, In g gs -> produces
      (fun i => legal B C i /\ eval rho (coords i) g = true) (ensures C)) ->
    total B view C.
  Proof.
    intros entry nonempty plans. apply (run_no _ rho) in nonempty as [_ no_gap].
    apply total_iff. intros i A R. pose proof (conj A R) as L.
    assert (hit : eval rho (coords i) (fold_right Or (Constant false) gs) = true).
    { destruct (eval rho (coords i) (fold_right Or (Constant false) gs)) eqn:H; auto.
      exfalso. apply no_gap. exists (coords i). cbn [eval]. now rewrite (entry i L), H. }
    clear no_gap. induction gs as [|g gs IH]; [discriminate|].
    cbn [fold_right eval] in hit. apply orb_true_iff in hit as [G|Gs].
    - apply (plans g (or_introl eq_refl) i). auto.
    - apply IH; [intros q Q; apply plans; now right|assumption].
  Qed.
End Coverage.

(* To synthesize an output for every derivable fact, it suffices to
   assemble one at each clause from witnesses for its immediate calls.
   Calls are kept in order, including multiple occurrences of a fact. *)
Section InductiveWitness.
  Context {Fact W : Type}.
  Variable clause : Fact -> list Fact -> Prop.
  Variable witness : Fact -> W -> Prop.

  Lemma gather_witnesses xs :
    (forall x, In x xs -> exists w, witness x w) ->
    exists ws, Forall2 witness xs ws.
  Proof.
    induction xs as [|x xs IH]; intro H.
    - exists []. constructor.
    - destruct (H x (or_introl eq_refl)) as [w Hw].
      destruct (IH (fun y Hy => H y (or_intror Hy))) as [ws Hws].
      exists (w :: ws). now constructor.
  Qed.

  Theorem synthesize_by_clause :
    (forall x cs, clause x cs -> forall ws, Forall2 witness cs ws ->
       exists w, witness x w) ->
    produces (derives clause) witness.
  Proof.
    intros assemble. unfold produces. apply least_fixed_point.
    intros x [cs [rule children]].
    destruct (gather_witnesses cs children) as [ws H].
    exact (assemble x cs rule ws H).
  Qed.
End InductiveWitness.

(* An indexed fold can inspect the element, index and additional fixed
   inputs. Its update need only preserve the two increment bounds. *)
Section FoldRange.
  Variable f : nat -> Z.
  Variables base lo hi : Z.

  Theorem fold_bounds n :
    f O = base ->
    (forall k, (k < n)%nat -> lo <= f (S k) - f k <= hi) ->
    base + Z.of_nat n * lo <= f n <= base + Z.of_nat n * hi.
  Proof.
    intros start. induction n as [|n IH]; intro step.
    - now rewrite start, Nat2Z.inj_0, Z.mul_0_l, Z.mul_0_l, Z.add_0_r; split.
    - specialize (IH (fun k K => step k (Nat.lt_trans _ _ _ K (Nat.lt_succ_diag_r _)))).
      specialize (step n (Nat.lt_succ_diag_r _)). rewrite Nat2Z.inj_succ. nia.
  Qed.

  Theorem fold_representable n l u :
    f O = base ->
    (forall k, (k < n)%nat -> lo <= f (S k) - f k <= hi) ->
    l <= base + Z.of_nat n * lo -> base + Z.of_nat n * hi <= u ->
    exists r, l <= r <= u /\ r = f n.
  Proof.
    intros init step L U. exists (f n). pose proof (fold_bounds init step). lia.
  Qed.
End FoldRange.

Theorem scaled_steps (f : nat -> Z) n b l u :
  f O = b ->
  (n = O -> l <= b <= u) ->
  (forall k, (k < n)%nat ->
    l <= b + Z.of_nat n * (f (S k) - f k) <= u) ->
  l <= f n <= u.
Proof.
  intros init zero step. destruct (Nat.eq_dec n O) as [->|nz].
  - rewrite init. apply zero. reflexivity.
  - pose (g := fun k => Z.of_nat n * (f k - b)).
    assert (start : g O = 0) by (unfold g; rewrite init; ring).
    assert (steps : forall k, (k < n)%nat -> l-b <= g (S k) - g k <= u-b).
    { intros k K. specialize (step k K). unfold g. nia. }
    pose proof (@fold_bounds g 0 (l-b) (u-b) n start steps) as bounds.
    unfold g in bounds. assert (0 < Z.of_nat n) by lia. nia.
Qed.

Theorem scaled_fold {A : Type} (f : list A -> Z) (delta : A -> Z -> Z)
    b l u xs :
  f [] = b ->
  (forall x ys, f (x :: ys) - f ys = delta x (f ys)) ->
  (xs = [] -> l <= b <= u) ->
  (forall x, In x xs -> forall z,
    l <= b + Z.of_nat (length xs) * delta x z <= u) ->
  l <= f xs <= u.
Proof.
  intros init unfold_step zero step.
  pose (g := fun k => f (skipn (length xs - k) xs)).
  replace (f xs) with (g (length xs)) by (unfold g; now rewrite Nat.sub_diag).
  apply (@scaled_steps g (length xs) b l u).
  - unfold g. now rewrite Nat.sub_0_r, skipn_all.
  - intro H. apply zero. now apply length_zero_iff_nil.
  - intros k K. unfold g. set (i := (length xs - S k)%nat).
    replace (length xs - k)%nat with (S i) by (unfold i; lia).
    assert (Hi : (i < length xs)%nat) by (unfold i; lia).
    destruct (skipn i xs) as [|x ys] eqn:E.
    + pose proof (length_skipn i xs). rewrite E in H. simpl in H. lia.
    + replace (skipn (S i) xs) with ys.
      * rewrite unfold_step. apply step.
        rewrite <- (firstn_skipn i xs), E. apply in_or_app. right. now left.
      * change (ys = skipn (1+i) xs). rewrite <- (skipn_skipn 1 i xs), E. reflexivity.
Qed.

(* Inserting under a total preorder produces one sorted permutation.
   No ordering on representations or antisymmetry is required. *)
Section SortedWitness.
  Context {A : Type}.
  Variable le : A -> A -> Prop.
  Hypothesis comparable : forall x y, le x y \/ le y x.
  Hypothesis transitive : forall x y z, le x y -> le y z -> le x z.

  Lemma insert_somewhere x xs :
    StronglySorted le xs ->
    exists ys, Permutation (x :: xs) ys /\ StronglySorted le ys.
  Proof.
    induction 1 as [|a xs ordered [ys [perm sorted]] rest].
    - exists [x]. split; [reflexivity|repeat constructor].
    - destruct (comparable x a) as [H|H].
      + exists (x :: a :: xs). split; [reflexivity|].
        constructor; [now constructor|]. constructor; [assumption|].
        eapply Forall_impl; [|exact rest]. intros b H'. eauto.
      + exists (a :: ys). split.
        * eapply Permutation_trans; [apply perm_swap|now apply perm_skip].
        * constructor; [assumption|]. eapply Permutation_Forall; [exact perm|].
          now constructor.
  Qed.

  Theorem sorted_permutation xs :
    exists ys, Permutation xs ys /\ StronglySorted le ys.
  Proof.
    induction xs as [|x xs [ys [perm sorted]]].
    - exists []. split; constructor.
    - destruct (insert_somewhere x sorted) as [zs [Q H]].
      exists zs. split; [|exact H]. eapply Permutation_trans; [apply perm_skip;exact perm|exact Q].
  Qed.

  Theorem sorted_interval prefix middle suffix (valid : A -> Prop) :
    Forall valid (prefix ++ middle ++ suffix) ->
    exists ys, StronglySorted le ys /\ length ys = length middle /\
      Permutation (prefix ++ middle ++ suffix) (prefix ++ ys ++ suffix) /\
      Forall valid (prefix ++ ys ++ suffix).
  Proof.
    intro input. destruct (sorted_permutation middle) as [ys [P S]].
    assert (Q : Permutation (prefix ++ middle ++ suffix) (prefix ++ ys ++ suffix)).
    { apply Permutation_app_head, Permutation_app_tail. exact P. }
    exists ys. split; [exact S|]. split; [symmetry;now apply Permutation_length|].
    split; [exact Q|]. exact (Permutation_Forall Q input).
  Qed.
End SortedWitness.

(* Resource transport operates on the bytes of QCPSpatial. Contents
   can change at retained addresses. Exactness requires that every
   byte of the constructed heap is justified by the postcondition. *)
Definition vacant : heap := fun _ => None.
Definition owns (h : heap) i := exists b, h i = Some b.
Definition fits_in (k h : heap) := forall i, owns k i -> owns h i.
Definition split_heap a b h := disjoint a b /\ union a b h.
Definition overlay (a b : heap) : heap :=
  fun i => match a i with None => b i | Some v => Some v end.
Definition changes (P Q : heap -> Prop) :=
  forall h, P h -> exists k, fits_in k h /\ Q k.

Lemma overlay_split a b : disjoint a b -> split_heap a b (overlay a b).
Proof.
  intros apart. split; [assumption|]. intros i v. unfold overlay.
  destruct (a i) as [w|] eqn:H.
  - split; [now left|]. intros [E|E]; [assumption|].
    exfalso. eapply apart; eassumption.
  - split; [now right|]. intros [E|E]; [discriminate|assumption].
Qed.

Lemma split_empty h : split_heap vacant h h.
Proof.
  unfold split_heap, disjoint, union, vacant. split.
  - intros; discriminate.
  - intros i x. split; [now right|]. intros [E|E]; [discriminate|exact E].
Qed.

Lemma split_comm a b h : split_heap a b h -> split_heap b a h.
Proof.
  intros [D U]. split.
  - intros i x y B A. exact (D i y x A B).
  - intros i v. rewrite (U i v). tauto.
Qed.

Lemma split_assoc a b m c h :
  split_heap a b m -> split_heap m c h ->
  exists u, split_heap b c u /\ split_heap a u h.
Proof.
  intros [D U] [E V].
  assert (apart : disjoint b c).
  { intros i x y B C. apply (E i x y); [apply U; now right|exact C]. }
  pose proof (overlay_split apart) as W. exists (overlay b c). split; [exact W|].
  destruct W as [_ W]. split.
  - intros i x y A M. apply W in M. destruct M as [B|C].
    + exact (D i x y A B).
    + apply (E i x y); [apply U; now left|exact C].
  - intros i v. rewrite (V i v), (U i v), (W i v). tauto.
Qed.

Lemma split_owns a b h : split_heap a b h ->
  forall i, owns h i <-> owns a i \/ owns b i.
Proof.
  intros [_ U] i. split.
  - intros [v H]. apply U in H. destruct H; [left|right]; now exists v.
  - intros [[v H]|[v H]]; exists v; apply U; auto.
Qed.

Lemma split_transport a b h u v :
  split_heap a b h -> fits_in u a -> fits_in v b ->
  split_heap u v (overlay u v) /\ fits_in (overlay u v) h.
Proof.
  intros J A B.
  assert (D : disjoint u v).
  { intros i x y X Y. destruct (A i (ex_intro _ x X)) as [x' X'].
    destruct (B i (ex_intro _ y Y)) as [y' Y'].
    exact (proj1 J i x' y' X' Y'). }
  pose proof (overlay_split D) as K. split; [exact K|].
  intros i H. apply (split_owns J). apply (split_owns K) in H.
  destruct H as [X|Y]; [left; now apply A|right; now apply B].
Qed.

Lemma changes_refl P : changes P P.
Proof. intros h H. exists h. split; [intros i I; exact I|exact H]. Qed.

Lemma changes_trans P Q R : changes P Q -> changes Q R -> changes P R.
Proof.
  intros A B h H. destruct (A h H) as [k [K X]].
  destruct (B k X) as [r [L Y]]. exists r. split; [|exact Y].
  intros i I. exact (K i (L i I)).
Qed.

Definition together (P Q : heap -> Prop) h :=
  exists a b, split_heap a b h /\ P a /\ Q b.

Theorem changes_pair P P' Q Q' :
  changes P P' -> changes Q Q' -> changes (together P Q) (together P' Q').
Proof.
  intros L R h [a [b [J [A B]]]].
  destruct (L a A) as [u [U X]]. destruct (R b B) as [v [V Y]].
  destruct (split_transport J U V) as [K W].
  exists (overlay u v). split; [exact W|]. exists u,v. auto.
Qed.

Definition bundle {A : Type} := @separating A heap vacant split_heap.

Lemma bundle_pair {A B : Type} (P : A -> heap -> Prop) (Q : B -> heap -> Prop) xs ys :
  Forall2 (fun x y => changes (P x) (Q y)) xs ys ->
  changes (bundle P xs) (bundle Q ys).
Proof.
  induction 1 as [|x y xs ys H R IH].
  - apply changes_refl.
  - exact (changes_pair H IH).
Qed.

(* A successful plan consumes each occurrence at most once. The multiset
   check is executable, including in the presence of duplicate atoms. *)
Theorem bundle_rewrite {A B : Type} eqA (P : A -> heap -> Prop)
    (Q : B -> heap -> Prop) xs used rest ys :
  subtract eqA used xs = Some rest ->
  Forall2 (fun x y => changes (P x) (Q y)) used ys ->
  changes (bundle P xs) (bundle Q ys).
Proof.
  intros H steps. apply changes_trans with (Q := bundle P used).
  - intros h X.
    destruct (@subtract_frame A heap vacant split_heap split_empty split_comm
      split_assoc eqA P used xs rest h H X) as [k [f [J [K _]]]].
    exists k. split; [|exact K]. intros i I. apply (split_owns J). now left.
  - now apply bundle_pair.
Qed.

(* For an initialized value, check both the declared type range and
   representability in the storage width. A permission admits any bytes. *)
Definition writable t z :=
  lower t <= z <= upper t /\ - radix (width t) <= z < radix (width t).

Lemma block_support p xs ys :
  length xs = length ys ->
  forall i v, In (i,v) (block p xs) -> exists w, In (i,w) (block p ys).
Proof.
  revert p ys. induction xs as [|x xs IH]; intros p [|y ys] E i v H;
    try discriminate; try contradiction.
  destruct H as [A|A].
  - inversion A; subst. exists y. now left.
  - destruct (IH (p+1) ys (Nat.succ_inj _ _ E) i v A) as [w W].
    exists w. now right.
Qed.

Lemma typed_value t p z h :
  typed_store t p (Some z) h -> writable t z.
Proof. intros [_ [bytes [[_ [L [W _]]] _]]]. now split. Qed.

Theorem store_write t p old z :
  writable t z -> changes (typed_store t p old) (typed_store t p (Some z)).
Proof.
  intros [R W] h [V [bytes [[L _] X]]].
  destruct (block_exact p (big_endian (width t) z)) as [k K].
  exists k. split.
  - intros i [v H]. apply K in H.
    destruct (block_support p (big_endian (width t) z) bytes
      ltac:(now rewrite big_endian_size) i v H) as [w Y].
    exists w. now apply X.
  - split; [exact V|]. exists (big_endian (width t) z). split; [|exact K].
    split; [apply big_endian_size|]. split; [exact R|]. split; [exact W|].
    apply big_endian_spec. now rewrite big_endian_size.
Qed.

Theorem store_permission t p old :
  changes (typed_store t p old) (typed_store t p None).
Proof.
  intros h [V [bs [[L B] X]]]. exists h. split; [now intros i|].
  split; [exact V|]. exists bs. split; [|exact X]. split; [exact L|].
  destruct old; [|exact B]. destruct B as [_ [_ [H _]]].
  eapply Forall_impl; [|exact H]. simpl. intros; lia.
Qed.

(* A layout is an arbitrary sequence of cell addresses. Neither contiguity
   nor a fixed number of cells is needed. Separation is checked at entry. *)
Section Cells.
  Variable t : layout.
  Definition at_cell (pv : Z * option Z) := typed_store t (fst pv) (snd pv).
  Definition cells ps vs := bundle at_cell (combine ps vs).

  Lemma cells_valid ps xs h :
    length ps = length xs ->
    cells ps (map (@Some Z) xs) h -> Forall (writable t) xs.
  Proof.
    revert ps h. induction xs as [|x xs IH]; intros [|p ps] h L X;
      try discriminate; [constructor|].
    destruct X as [k [f [_ [K F]]]]. constructor.
    - exact (typed_value K).
    - eapply IH; [now inversion L|exact F].
  Qed.

  Theorem cells_write ps old ys :
    length ps = length old -> length old = length ys -> Forall (writable t) ys ->
    changes (cells ps old) (cells ps (map (@Some Z) ys)).
  Proof.
    intros L E W. apply bundle_pair. revert ps old L E.
    induction W as [|y ys H W IH]; intros [|p ps] [|v vs] L E; try discriminate.
    - constructor.
    - constructor; [now apply store_write|]. apply IH; simpl in *; lia.
  Qed.

  Theorem cells_fill ps old z :
    length ps = length old -> writable t z ->
    changes (cells ps old) (cells ps (map (@Some Z) (repeat z (length ps)))).
  Proof.
    intros L W. apply cells_write; [exact L|now rewrite repeat_length|].
    apply Forall_forall. intros x X. apply repeat_spec in X. congruence.
  Qed.

  Theorem cells_permute ps xs ys :
    length ps = length xs -> Permutation xs ys ->
    changes (cells ps (map (@Some Z) xs)) (cells ps (map (@Some Z) ys)).
  Proof.
    intros L P h H. pose proof (@cells_valid ps xs h L H) as W.
    eapply (@cells_write ps (map (@Some Z) xs) ys); [now rewrite length_map|rewrite length_map; now apply Permutation_length
      |exact (Permutation_Forall P W)|exact H].
  Qed.
End Cells.

Lemma fits_self h : fits_in h h.
Proof. now intros i. Qed.

Lemma fits_chain a b c : fits_in a b -> fits_in b c -> fits_in a c.
Proof. intros A B i H. now apply B, A. Qed.

(* Packets record a static layout, with its dynamic fields erased.
   They need only occupy a subset of the original heap. *)
Section Supply.
  Context {Packet : Type}.
  Variable ready : Packet -> heap -> Prop.

  Definition capacity n h :=
    exists ps k, length ps = n /\ fits_in k h /\ bundle ready ps k.

  Lemma capacity_zero h : capacity 0%nat h.
  Proof.
    exists [], vacant. split; [reflexivity|]. split; [|reflexivity].
    intros i [b H]. discriminate.
  Qed.

  Lemma capacity_cons p a b h n :
    split_heap a b h -> ready p a -> capacity n b -> capacity (S n) h.
  Proof.
    intros H A [ps [k [E [K P]]]].
    destruct (split_transport H (@fits_self a) K) as [J W].
    exists (p :: ps), (overlay a k). split; [simpl; now f_equal|].
    split; [assumption|]. exists a,k. auto.
  Qed.

  Lemma capacity_shrink m n h :
    (m <= n)%nat -> capacity n h -> capacity m h.
  Proof.
    intros L [ps [k [E [K P]]]].
    assert (R : submultiset (firstn m ps) ps).
    { exists (skipn m ps). now rewrite firstn_skipn. }
    destruct (@separating_restrict Packet heap vacant split_heap split_empty
      split_comm split_assoc ready _ _ k R P) as [u [[f J] U]].
    exists (firstn m ps),u. split.
    - rewrite length_firstn, E. now apply Nat.min_l.
    - split; [|exact U]. intros i H. apply K. apply (split_owns J). now left.
  Qed.

  Lemma capacity_union a b h m n :
    split_heap a b h -> capacity m a -> capacity n b -> capacity (m+n)%nat h.
  Proof.
    intros J [ps [k [<- [K P]]]] [qs [l [<- [L Q]]]].
    destruct (split_transport J K L) as [W T].
    assert (H : forall h, split_heap k l h ->
      capacity (length ps + length qs)%nat h).
    { clear J W T K L h. revert k P. induction ps as [|p ps IH]; intros k P h W.
      - exists qs,l. split; [reflexivity|]. split; [|exact Q].
        intros i X. apply (split_owns W). now right.
      - destruct P as [u [v [A [U V]]]]. destruct (split_assoc A W) as [s [S J]].
        exact (capacity_cons J U (IH v V s S)). }
    destruct (H _ W) as [rs [r [E [R X]]]].
    exists rs,r. split; [assumption|]. split; [eapply fits_chain; eassumption|exact X].
  Qed.
End Supply.

(* A linear constructor carries one packet and one recursive call.
   Inherited fields flow towards the leaf, synthesized fields towards the
   root. The next inherited fields cannot depend on a later output. *)
Section Threads.
  Context {A Packet Inherited Synthesized : Type}.
  Variable ready : Packet -> heap -> Prop.
  Variable payload : A -> Prop.
  Variable valid_in : Inherited -> Prop.
  Variable valid_out : Synthesized -> Prop.
  Variable descend : Inherited -> Packet -> Inherited.
  Variable terminal : Inherited -> Synthesized.
  Variable ascend : Inherited -> Packet -> Synthesized -> Synthesized.
  Variable node : Packet -> A -> Inherited -> Synthesized -> heap -> Prop.

  Inductive thread (i : Inherited) : list A -> Synthesized -> heap -> Prop :=
    | at_end : thread i [] (terminal i) vacant
    | at_step : forall x xs p o a b h,
        split_heap a b h -> node p x i o a ->
        thread (descend i p) xs o b ->
        thread i (x :: xs) (ascend i p o) h.

  (* Read and write rules are local to one constructor. The write rule
     checks every dynamic field for every admissible incoming tuple and
     synthesized child result. It may not allocate outside the packet. *)
  Hypothesis read_node : forall p x i o h,
      node p x i o h -> ready p h /\ payload x.
  Hypothesis terminal_ok : forall i, valid_in i -> valid_out (terminal i).
  Hypothesis descend_ok : forall i p h,
      valid_in i -> ready p h -> valid_in (descend i p).
  Hypothesis ascend_ok : forall i p h o, valid_in i -> ready p h ->
      valid_out o -> valid_out (ascend i p o).
  Hypothesis write_node : forall p x i o, payload x -> valid_in i -> valid_out o ->
      changes (ready p) (node p x i o).

  Theorem thread_open i xs o h :
    thread i xs o h -> capacity ready (length xs) h /\ Forall payload xs.
  Proof.
    induction 1 as [i|i x xs p o a b h J N _ [C P]].
    - split; [apply capacity_zero|constructor].
    - destruct (@read_node _ _ _ _ _ N) as [R V].
      split; [eapply capacity_cons; eassumption|now constructor].
  Qed.

  Lemma thread_fold ps k ys :
    bundle ready ps k -> length ps = length ys -> Forall payload ys ->
    forall i, valid_in i ->
      exists o h, valid_out o /\ fits_in h k /\ thread i ys o h.
  Proof.
    revert k ys. induction ps as [|p ps IH]; intros k [|y ys] P L V i I;
      try discriminate.
    - exists (terminal i), vacant. split; [now apply terminal_ok|].
      split; [change (k = vacant) in P; rewrite P; apply fits_self|constructor].
    - destruct P as [a [b [J [R Q]]]]. apply Forall_cons_iff in V as [Y W].
      destruct (IH b ys Q (Nat.succ_inj _ _ L) W (descend i p) (@descend_ok i p a I R))
        as [o [v [O [K T]]]].
      destruct (@write_node p y i o Y I O a R) as [u [U X]].
      destruct (split_transport J U K) as [F G].
      exists (ascend i p o), (overlay u v). split.
      + exact (@ascend_ok i p a o I R O).
      + split; [assumption|]. econstructor; eassumption.
  Qed.

  Theorem thread_build n h ys i :
    capacity ready n h -> (length ys <= n)%nat -> Forall payload ys -> valid_in i ->
    exists o k, valid_out o /\ fits_in k h /\ thread i ys o k.
  Proof.
    intros C L V I.
    destruct (capacity_shrink L C) as [ps [a [N [F T]]]].
    destruct (@thread_fold ps a ys T N V i I) as [o [k [O [K X]]]].
    exists o,k. split; [exact O|]. split; [exact (fits_chain K F)|exact X].
  Qed.

  Theorem thread_move i xs o h ys j :
    thread i xs o h -> (length ys <= length xs)%nat ->
    incl ys xs -> valid_in j ->
    exists o' k, valid_out o' /\ fits_in k h /\ thread j ys o' k.
  Proof.
    intros X L included I. destruct (thread_open X) as [C V].
    apply (thread_build C L); [|assumption]. rewrite Forall_forall in *.
    intros x H. now apply V, included.
  Qed.

  (* Independent input fragments may be collected in any order. A
     standalone constructor can be used only if its entire static
     footprint and the corresponding admissible payload are available. *)
  Inductive stock : list A -> heap -> Prop :=
    | stock_thread : forall xs h i o, thread i xs o h -> stock xs h
    | stock_one : forall p x h, ready p h -> payload x -> stock [x] h
    | stock_pair : forall xs ys a b h, split_heap a b h ->
        stock xs a -> stock ys b -> stock (xs ++ ys) h.

  Theorem stock_open xs h :
    stock xs h -> capacity ready (length xs) h /\ Forall payload xs.
  Proof.
    induction 1 as [xs h i o T|p x h R X|xs ys a b h J _ [C V] _ [D W]].
    - exact (thread_open T).
    - split; [|now repeat constructor]. simpl.
      apply (@capacity_cons Packet ready p h vacant h O (split_comm (split_empty h)) R). apply capacity_zero.
    - rewrite length_app, Forall_app. split; [exact (capacity_union J C D)|auto].
  Qed.

  Theorem rethread_stock xs h ys i :
    stock xs h -> submultiset ys xs -> valid_in i ->
    exists o k, valid_out o /\ fits_in k h /\ thread i ys o k.
  Proof.
    intros supply [rest P] I. destruct (stock_open supply) as [C V].
    eapply thread_build; [exact C| | |exact I].
    - pose proof (Permutation_length P). rewrite length_app in H. lia.
    - pose proof (Permutation_Forall P V) as W. now apply Forall_app in W as [W _].
  Qed.

  Theorem rethread_sorted le xs h i :
    (forall x y, le x y \/ le y x) ->
    (forall x y z, le x y -> le y z -> le x z) ->
    stock xs h -> valid_in i ->
    exists ys o k, Permutation xs ys /\ StronglySorted le ys /\
      valid_out o /\ fits_in k h /\ thread i ys o k.
  Proof.
    intros cmp tr S I. destruct (@sorted_permutation A le cmp tr xs) as [ys [P O]].
    assert (D : submultiset ys xs) by (exists []; now rewrite app_nil_r).
    destruct (rethread_stock S D I) as [o [k K]]. exists ys,o,k. auto.
  Qed.
End Threads.

(* The symbolic demand is a bag of tokens. A token may stand for a
   sequence of unbounded size. Substitution preserves every multiplicity,
   even when two tokens denote equal sequences. *)
Section Tokens.
  Context {Token A : Type}.
  Variable expand : Token -> list A.
  Definition demand xs ts := Permutation xs (flat_map expand ts).

  Theorem demand_token x : demand (expand x) [x].
  Proof. unfold demand. simpl. now rewrite app_nil_r. Qed.

  Theorem demand_append xs ys ts us :
    demand xs ts -> demand ys us -> demand (xs ++ ys) (ts ++ us).
  Proof.
    unfold demand. rewrite flat_map_app. now apply Permutation_app.
  Qed.

  Theorem demand_reverse xs ts : demand xs ts -> demand (rev xs) ts.
  Proof.
    intro P. eapply Permutation_trans; [apply Permutation_sym, Permutation_rev|exact P].
  Qed.

  Theorem demand_branch (b : bool) xs ys ts us :
    demand xs ts -> demand ys us -> Permutation ts us ->
    demand (if b then xs else ys) ts.
  Proof.
    intros X Y P. destruct b; [exact X|]. unfold demand in *.
    eapply Permutation_trans; [exact Y|]. apply Permutation_flat_map. now symmetry.
  Qed.

  Theorem demand_consume xs ys supply need :
    demand xs supply -> demand ys need -> submultiset need supply ->
    submultiset ys xs.
  Proof.
    intros X Y [spare P]. exists (flat_map expand spare).
    unfold demand in *. eapply Permutation_trans; [exact X|].
    eapply Permutation_trans; [apply Permutation_flat_map; exact P|].
    rewrite flat_map_app. apply Permutation_app_tail. now symmetry.
  Qed.
End Tokens.

(* A structural function whose recursive clause contributes exactly
   its head has a fixed extra demand, determined by the empty case. *)
Theorem structural_demand {A : Type} (f : list A -> list A) extra :
  Permutation (f []) extra ->
  (forall x xs, Permutation (f xs) (xs ++ extra) ->
    Permutation (f (x :: xs)) (x :: xs ++ extra)) ->
  forall xs, Permutation (f xs) (xs ++ extra).
Proof. intros base step. induction xs; [exact base|now apply step]. Qed.

Theorem sort_cells t ps le prefix middle suffix h :
  (forall x y, le x y \/ le y x) ->
  (forall x y z, le x y -> le y z -> le x z) ->
  length ps = length (prefix ++ middle ++ suffix) ->
  cells t ps (map (@Some Z) (prefix ++ middle ++ suffix)) h ->
  exists ys k, StronglySorted le ys /\ length ys = length middle /\
    Permutation (prefix ++ middle ++ suffix) (prefix ++ ys ++ suffix) /\
    fits_in k h /\ cells t ps (map (@Some Z) (prefix ++ ys ++ suffix)) k.
Proof.
  intros cmp tr L H.
  pose proof (@cells_valid t ps (prefix ++ middle ++ suffix) h L H) as V.
  destruct (@sorted_interval Z le cmp tr prefix middle suffix (writable t) V)
    as [ys [O [E [P _]]]].
  destruct (@cells_permute t ps _ _ L P h H) as [k K].
  exists ys,k. auto.
Qed.

(* Arbitrary compositions of in-bounds reads and replacements keep
   values representable. No injectivity or permutation is required. *)
Section Replacements.
  Context {A : Type}.
  Inductive rewrites (source : list A) : list A -> Prop :=
    | unchanged : rewrites source source
    | replace : forall (left right : list A) old from x,
        rewrites source (left ++ old :: right) ->
        rewrites source from -> In x from ->
        rewrites source (left ++ x :: right).

  Theorem rewrites_valid (P : A -> Prop) source ys :
    Forall P source -> rewrites source ys ->
    length ys = length source /\ Forall P ys.
  Proof.
    intros V R. induction R as [|l r old src x _ [L W] _ [_ U] X].
    - now split.
    - split.
      + rewrite length_app in L |- *. exact L.
      + apply Forall_app in W as [A' B]. apply Forall_cons_iff in B as [_ B].
        rewrite Forall_app. split; [exact A'|]. constructor; [|exact B].
        rewrite Forall_forall in U. now apply U.
  Qed.
End Replacements.

Theorem rewrite_cells t ps xs ys :
  length ps = length xs -> rewrites xs ys ->
  changes (cells t ps (map (@Some Z) xs)) (cells t ps (map (@Some Z) ys)).
Proof.
  intros L R h H. pose proof (@cells_valid t ps xs h L H) as V.
  destruct (rewrites_valid V R) as [E W].
  apply (@cells_write t ps (map (@Some Z) xs) ys); auto; now rewrite length_map.
Qed.

(* The lower bound of a two's-complement mask need only hold on one
   operand of AND. For XOR and OR, both operands must fit. *)
Theorem masked_range a b n :
  0 <= a < 2^n -> 0 <= Z.land a b < 2^n.
Proof.
  intros [L H]. split; [apply Z.land_nonneg; now left|].
  assert (0 <= a - Z.land a b).
  { rewrite Z.sub_land_same_l. apply Z.land_nonneg. now left. }
  lia.
Qed.

Theorem bit_range a b n :
  0 <= a < 2^n -> 0 <= b < 2^n ->
  0 <= Z.lor a b < 2^n /\ 0 <= Z.lxor a b < 2^n.
Proof.
  intros [A U] [B V].
  assert (L : 0 <= Z.lor a b) by (apply Z.lor_nonneg; auto).
  assert (M : 0 <= Z.lxor a b) by (apply Z.lxor_nonneg; tauto).
  destruct (Z.eq_dec a 0) as [->|N]; [now rewrite Z.lor_0_l, Z.lxor_0_l|].
  destruct (Z.eq_dec b 0) as [->|N']; [now rewrite Z.lor_0_r, Z.lxor_0_r|].
  assert (Hpos : 0 < 2^n) by lia. apply Z.log2_lt_pow2 in U, V; try lia.
  pose proof (Z.log2_lor a b A B). pose proof (Z.log2_lxor a b A B).
  split; split; try assumption.
  - destruct (Z.eq_dec (Z.lor a b) 0); [lia|]. apply Z.log2_lt_pow2; lia.
  - destruct (Z.eq_dec (Z.lxor a b) 0); [lia|]. apply Z.log2_lt_pow2; lia.
Qed.

(* Final rule for branch-wise synthesis. A plan chooses the original
   entry factors, an abstract result and its local values. Its spatial
   step produces the complete output heap on existing addresses. All
   postconditions are tested with that very same result and heap. *)
Section CompletePlan.
  Context {Args Logic Value Raw Obs : Type}.
  Local Notation I := (entry Args Logic heap).
  Variable B : I -> Prop.
  Variable view : I -> Raw -> Obs.
  Variable C : @contract Args Logic heap Raw.
  Variable pack : I -> Value -> heap -> Raw.

  Record plan := {
    region : I -> Prop;
    source : I -> heap -> Prop;
    values : I -> Value -> Prop;
    target : I -> Value -> heap -> Prop
  }.

  Definition sound_plan p :=
    (forall i, legal B C i -> region p i -> source p i (initial i)) /\
    (forall i, legal B C i -> region p i ->
        exists v, values p i v /\ changes (source p i) (target p i v)) /\
    (forall i v k, legal B C i -> region p i ->
       values p i v -> target p i v k -> ensures C i (pack i v k)).

  Theorem synthesis_total plans :
    Forall sound_plan plans ->
    (forall i, legal B C i -> exists p, In p plans /\ region p i) ->
    total B view C.
  Proof.
    intros good cover. rewrite Forall_forall in good. apply total_iff.
    intros i A R. pose proof (conj A R) as D.
    destruct (cover i D) as [p [P G]]. destruct (good p P) as [S [build finish]].
    destruct (build i D G) as [v [V write]].
    destruct (write _ (S i D G)) as [k [_ K]]. exists (pack i v k).
    now apply finish.
  Qed.
End CompletePlan.
