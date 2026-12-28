From Coq Require Import List Bool Arith ZArith Lia Sorting.Permutation Sorting.Sorted.
Import ListNotations.
Local Open Scope Z_scope.
Set Implicit Arguments.

Definition size (xs : list Z) := Z.of_nat (length xs).
Definition cell (xs : list Z) (i : Z) := nth (Z.to_nat i) xs 0.
Definition inside (lo hi i : Z) := lo <= i < hi.
Definition decides (P : Prop) := P \/ ~ P.

(* A finite cover and decidable membership suffice to decide each cut.
   Abstract domains can supply the cut test directly. *)
Section Objectives.
  Context {A : Type}.
  Variable valid : A -> Prop.
  Variable value : A -> Z.

  Definition upper b := forall x, valid x -> value x <= b.
  Definition maximum b := (exists x, valid x /\ value x = b) /\ upper b.
  Definition least_upper b := upper b /\ forall c, upper c -> b <= c.

  Lemma maximum_unique a b : maximum a -> maximum b -> a = b.
  Proof.
    intros [[x [P <-]] U] [[y [Q <-]] V].
    specialize (U y Q). specialize (V x P). lia.
  Qed.

  Lemma maximum_least b : maximum b -> least_upper b.
  Proof.
    intros [[x [P <-]] U]. split; [exact U|].
    intros c V. exact (V x P).
  Qed.

  Theorem attained_upper hi :
    (forall k, decides (exists x, valid x /\ k < value x)) ->
    upper hi -> (exists x, valid x) -> exists b, maximum b.
  Proof.
    intros cut U [x P].
    remember (Z.to_nat (hi - value x)) as n. revert x P Heqn.
    induction n as [n IH] using lt_wf_ind. intros x P ->.
    destruct (cut (value x)) as [[y [Q G]]|F].
    - apply (IH (Z.to_nat (hi - value y))) with y; auto.
      specialize (U y Q). lia.
    - exists (value x). split; [now exists x|].
      intros y Q. destruct (Z_le_gt_dec (value y) (value x)); [assumption|].
      exfalso. apply F. exists y. split; [exact Q|lia].
  Qed.

  Theorem least_upper_iff_maximum b :
    (forall k, decides (exists x, valid x /\ k < value x)) ->
    (exists x, valid x) -> (least_upper b <-> maximum b).
  Proof.
    intros C N. split; [|apply maximum_least].
    intros [U L]. destruct (attained_upper C U N) as [m M].
    destruct (maximum_least M) as [V R].
    specialize (R b U). specialize (L m V). now replace b with m by lia.
  Qed.
End Objectives.

Theorem attained_lower {A : Type} (valid : A -> Prop) (value : A -> Z) lo :
  (forall k, decides (exists x, valid x /\ value x < k)) ->
  (forall x, valid x -> lo <= value x) -> (exists x, valid x) ->
  exists b, (exists x, valid x /\ value x = b) /\
            (forall y, valid y -> b <= value y).
Proof.
  intros cut L N.
  destruct (@attained_upper A valid (fun x => - value x) (-lo)) as [m [[x [X E]] U]].
  - intros k. destruct (cut (-k)) as [[x [X W]]|F].
    + left. exists x. split; [exact X|lia].
    + right. intros [x [X W]]. apply F. exists x. split; [exact X|lia].
  - intros x X. specialize (L x X). lia.
  - exact N.
  - exists (value x). split; [now exists x|].
    intros y Y. specialize (U y Y). cbn beta in *. lia.
Qed.

Lemma finite_decision {A : Type} (P : A -> Prop) xs :
  (forall x, P x -> In x xs) -> (forall x, decides (P x)) ->
  decides (exists x, P x).
Proof.
  intros cover dec.
  assert (D : decides (exists x, In x xs /\ P x)).
  { clear cover. induction xs as [|x xs IH].
    - right. intros [y [F _]]. inversion F.
    - destruct (dec x) as [K|K]; [left; exists x; now split; auto using in_eq|].
      destruct IH as [[y [Y W]]|H].
      + left. exists y. split; [now right|exact W].
      + right. intros [y [[<-|Y] W]]; [contradiction|]. apply H. now exists y. }
  destruct D as [[x [_ H]]|H]; [left; now exists x|].
  right. intros [x X]. apply H. exists x. auto.
Qed.

Theorem finite_optimum {A : Type} (P : A -> Prop) (f : A -> Z) xs hi :
  (forall x, P x -> In x xs) -> (forall x, decides (P x)) ->
  upper P f hi -> (exists x, P x) -> exists m, maximum P f m.
Proof.
  intros incl dec. apply attained_upper. intros k.
  apply finite_decision with xs.
  - intros x [X _]. now apply incl.
  - intro x. unfold decides in *. destruct (dec x), (Z_lt_dec k (f x)); tauto.
Qed.

Definition indices n := map Z.of_nat (seq 0 (Z.to_nat n)).

Lemma indices_spec n i : In i (indices n) <-> inside 0 n i.
Proof.
  unfold indices, inside. rewrite in_map_iff. split.
  - intros [j [<- H]]. apply in_seq in H. lia.
  - intros H. exists (Z.to_nat i). split; [lia|apply in_seq; lia].
Qed.

Lemma cells_forall (P : Z -> Prop) xs :
  Forall P xs <-> forall i, inside 0 (size xs) i -> P (cell xs i).
Proof.
  unfold cell, inside, size. rewrite Forall_nth. split.
  - intros H i I. apply H. lia.
  - intros H i d I. rewrite (@nth_indep _ _ _ d 0 I).
    specialize (H (Z.of_nat i) ltac:(lia)). now rewrite Nat2Z.id in H.
Qed.

Lemma cells_equal xs ys :
  size xs = size ys ->
  (forall i, inside 0 (size xs) i -> cell xs i = cell ys i) -> xs = ys.
Proof.
  unfold size, inside, cell. intros E H. apply nth_ext with 0 0; [lia|].
  intros i I. specialize (H (Z.of_nat i) ltac:(lia)). now rewrite Nat2Z.id in H.
Qed.

(* Each slot has one obligation, possibly the vacuous one outside a
   sparse image.  Finite induction produces a list without choice. *)
Theorem materialize n (R : Z -> Z -> Prop) :
  0 <= n -> (forall i, inside 0 n i -> exists v, R i v) ->
  exists xs, size xs = n /\ forall i, inside 0 n i -> R i (cell xs i).
Proof.
  intros N. rewrite <- (Z2Nat.id n N). generalize (Z.to_nat n) as k.
  unfold size, inside, cell. intro k. induction k as [|k IH]; intros pick.
  - exists []. split; [reflexivity|lia].
  - destruct (IH ltac:(intros i I; apply pick; lia)) as [xs [E X]].
    destruct (pick (Z.of_nat k) ltac:(lia)) as [v V].
    exists (xs ++ [v]). split.
    + rewrite length_app. cbn [length]. lia.
    + intros i I. destruct (Z_lt_dec i (Z.of_nat k)).
      * rewrite app_nth1 by lia. apply X. lia.
      * replace i with (Z.of_nat k) by lia.
        replace (Z.to_nat (Z.of_nat k)) with (length xs) by lia.
        now rewrite nth_middle.
Qed.

Section Slots.
  Context {A : Type}.
  Variable active : A -> Prop.
  Variable slot : A -> Z.
  Variable good : Z -> Prop.
  Variable post : A -> Z -> Prop.

  Theorem restricted_array n domain :
    0 <= n -> (exists v, good v) ->
    (forall x, active x -> In x domain) ->
    (forall x, decides (active x)) ->
    (forall x, active x -> inside 0 n (slot x)) ->
    (forall x y, active x -> active y -> slot x = slot y -> x = y) ->
    (forall x, active x -> exists v, good v /\ post x v) ->
    exists xs, size xs = n /\ Forall good xs /\
      forall x, active x -> post x (cell xs (slot x)).
  Proof.
    intros N [d D] cover test range unique total.
    set (R := fun i v => good v /\ forall x, active x -> slot x = i -> post x v).
    assert (pick : forall i, inside 0 n i -> exists v, R i v).
    { intros i _.
      assert (H : decides (exists x, active x /\ slot x = i)).
      { apply finite_decision with domain.
        - intros x [X _]. now apply cover.
        - intro x. unfold decides in *. destruct (test x), (Z.eq_dec (slot x) i); tauto. }
      destruct H as [[x [X E]]|F].
      - destruct (total x X) as [v [V W]]. exists v. split; [exact V|].
        intros y Y J. now replace y with x by (apply unique; congruence).
      - exists d. split; [exact D|]. intros x X E. exfalso. apply F. now exists x. }
    destruct (materialize R N pick) as [xs [E H]].
    exists xs. split; [exact E|]. split.
    - apply cells_forall. rewrite E. intros i I. exact (proj1 (H i I)).
    - intros x X. exact (proj2 (H _ (range x X)) x X eq_refl).
  Qed.
End Slots.

Theorem indicator_array n (P : Z -> Prop) :
  0 <= n -> (forall i, inside 0 n i -> decides (P i)) ->
  exists xs, size xs = n /\ Forall (fun v => v = 0 \/ v = 1) xs /\
    forall i, inside 0 n i -> (cell xs i <> 0 <-> P i).
Proof.
  intros N D.
  set (R := fun i v => (v = 0 \/ v = 1) /\ (v <> 0 <-> P i)).
  assert (T : forall i, inside 0 n i -> exists v, R i v).
  { intros i I. unfold R. destruct (D i I); [exists 1|exists 0]; intuition lia. }
  destruct (materialize R N T) as [xs [E H]]. exists xs.
  split; [exact E|]. split.
  - apply cells_forall. rewrite E. intros i I. exact (proj1 (H _ I)).
  - intros i I. exact (proj2 (H _ I)).
Qed.

Lemma flatten_inside rows stride i j :
  inside 0 rows i -> inside 0 stride j -> inside 0 (rows * stride) (i * stride + j).
Proof. unfold inside. nia. Qed.

Lemma flatten_injective stride i j p q :
  inside 0 stride j -> inside 0 stride q ->
  i * stride + j = p * stride + q -> i = p /\ j = q.
Proof.
  unfold inside. intros J Q E. destruct (Z.lt_trichotomy i p) as [H|[H|H]]; nia.
Qed.

Definition range_max xs l r := maximum (inside l r) (cell xs).

Lemma range_witness (good : Z -> Prop) xs l r hi :
  Forall good xs -> Forall (fun v => v <= hi) xs ->
  0 <= l -> l < r -> r <= size xs ->
  exists m, good m /\ range_max xs l r m.
Proof.
  intros G B L W R. rewrite cells_forall in G, B.
  assert (U : upper (inside l r) (cell xs) hi).
  { intros i I. apply B. unfold inside in *. lia. }
  assert (N : exists i, inside l r i) by (exists l; unfold inside; lia).
  destruct (finite_optimum (indices r) (P := inside l r) (f := cell xs)
    (hi := hi)) as [m M]; auto.
  - intros i I. apply indices_spec. unfold inside in *. lia.
  - intro i. unfold decides, inside. lia.
  - exists m. split; [|exact M].
    destruct M as [[i [I <-]] _]. apply G. unfold inside in *. lia.
Qed.

Theorem sliding_image (good : Z -> Prop) xs w hi :
  Forall good xs -> Forall (fun v => v <= hi) xs -> 1 <= w <= size xs ->
  exists ys, size ys = size xs - w + 1 /\ Forall good ys /\
    forall i, inside 0 (size ys) i -> range_max xs i (i + w) (cell ys i).
Proof.
  intros G B W.
  set (R := fun i v => good v /\ range_max xs i (i + w) v).
  assert (T : forall i, inside 0 (size xs - w + 1) i -> exists v, R i v).
  { intros i I. unfold R. apply (range_witness G B); unfold inside in *; lia. }
  destruct (materialize (n:=size xs - w + 1) R ltac:(lia) T) as [ys [E H]].
  exists ys. split; [exact E|]. split.
  - apply cells_forall. rewrite E. intros i I. exact (proj1 (H i I)).
  - rewrite E. intros i I. exact (proj2 (H i I)).
Qed.

Section Windows.
  Variable width : Z -> Z.
  Variable stride : Z.

  Definition enabled n (p : Z * Z) :=
    0 <= fst p /\ inside 0 stride (snd p) /\ fst p + width (snd p) <= n.
  Definition address (p : Z * Z) := fst p * stride + snd p.
  Definition table xs ys :=
    size ys = size xs * stride /\ forall p, enabled (size xs) p ->
      range_max xs (fst p) (fst p + width (snd p)) (cell ys (address p)).

  Theorem window_image (good : Z -> Prop) xs hi :
    0 < stride -> (forall j, inside 0 stride j -> 0 < width j) ->
    (exists v, good v) -> Forall good xs -> Forall (fun v => v <= hi) xs ->
    exists ys, Forall good ys /\ table xs ys.
  Proof.
    intros S W D G B.
    assert (N : 0 <= size xs * stride) by (unfold size; nia).
    assert (bound : forall p, enabled (size xs) p -> inside 0 (size xs) (fst p)).
    { intros [i j] [L [J U]]. specialize (W _ J). unfold inside. lia. }
    destruct (restricted_array (enabled (size xs)) address good
      (fun p v => range_max xs (fst p) (fst p + width (snd p)) v)
      (list_prod (indices (size xs)) (indices stride)) N D)
      as [ys [E [Y R]]].
    - intros [i j] H. apply in_prod; apply indices_spec.
      + exact (bound _ H).
      + exact (proj1 (proj2 H)).
    - intro p. unfold decides, enabled, inside. lia.
    - intros p H. apply flatten_inside; [now apply bound|exact (proj1 (proj2 H))].
    - intros [i j] [p q] [_ [J _]] [_ [Q _]] H.
      destruct (@flatten_injective stride i j p q J Q H). cbn in *. congruence.
    - intros p [L [J U]]. apply (range_witness G B); specialize (W _ J); lia.
    - exists ys. split; [exact Y|now split].
  Qed.

  (* A single unit level yields a left inverse.  All logical inputs
     compatible with the same visible array therefore agree. *)
  Theorem unit_level_read xs ys i :
    0 < stride -> width 0 = 1 -> table xs ys -> inside 0 (size xs) i ->
    cell ys (i * stride) = cell xs i.
  Proof.
    intros S W [_ H] I.
    specialize (H (i, 0) ltac:(unfold enabled, inside; cbn; unfold inside in I; lia)).
    unfold address in H. cbn [fst snd] in H. rewrite W, Z.add_0_r in H.
    destruct H as [[k [K <-]] _]. unfold inside in K. now replace k with i by lia.
  Qed.

  Theorem table_determines_source xs zs ys :
    0 < stride -> width 0 = 1 -> table xs ys -> table zs ys -> xs = zs.
  Proof.
    intros S W U V.
    assert (L : size xs = size zs) by (pose proof (proj1 U); pose proof (proj1 V); nia).
    apply cells_equal; [exact L|]. intros i I.
    rewrite <- (unit_level_read S W U I). apply (unit_level_read S W V).
    now rewrite <- L.
  Qed.
End Windows.

(* One descending enumeration satisfies every comparison whose larger
   endpoint is at an earlier position. The edge set need not be a chain. *)
Definition earlier (edge : Z -> Z -> Prop) n :=
  forall i j, edge i j -> 0 <= i <= j /\ j < n.
Definition descending xs n :=
  0 <= n <= size xs /\
  forall i j, 0 <= i <= j -> j < n -> cell xs j <= cell xs i.

Lemma descending_edges xs n edge :
  descending xs n -> earlier edge n ->
  forall i j, edge i j -> cell xs j <= cell xs i.
Proof.
  intros [_ D] E i j H. destruct (E _ _ H). auto.
Qed.

Lemma descending_top xs n :
  descending xs n -> 0 < n -> range_max xs 0 n (cell xs 0).
Proof.
  intros [_ D] N. split.
  - exists 0. unfold inside. auto with zarith.
  - intros j J. unfold inside in J. apply D; lia.
Qed.

Lemma quotient_earlier factor n :
  0 < factor ->
  earlier (fun i j => 0 < j < n /\ i = Z.quot (j - 1) factor) n.
Proof.
  intros F i j [J ->]. split; [|lia]. split.
  - apply Z.quot_pos; lia.
  - apply Z.quot_le_upper_bound; nia.
Qed.

Section Ordering.
  Variable key : Z -> Z.
  Local Notation before := (fun x y => key x >= key y).

  Lemma insert_ordered x xs :
    StronglySorted before xs ->
    exists ys, Permutation (x :: xs) ys /\ StronglySorted before ys.
  Proof.
    induction 1 as [|a xs H [ys [P D]] F].
    - exists [x]. split; [reflexivity|repeat constructor].
    - destruct (Z_le_gt_dec (key a) (key x)).
      + exists (x :: a :: xs). split; [reflexivity|].
        constructor; [now constructor|]. constructor; [lia|].
        eapply Forall_impl; [|exact F]. intros y Y. cbn in *. lia.
      + exists (a :: ys). split.
        * eapply Permutation_trans; [apply perm_swap|now apply perm_skip].
        * constructor; [exact D|]. eapply Permutation_Forall; [exact P|].
          constructor; [lia|exact F].
  Qed.

  Lemma order_exists xs :
    exists ys, Permutation xs ys /\ StronglySorted before ys.
  Proof.
    induction xs as [|x xs [ys [P D]]].
    - exists []. split; constructor.
    - destruct (insert_ordered x D) as [zs [Q S]]. exists zs.
      split; [|exact S]. eapply Permutation_trans; [apply perm_skip; exact P|exact Q].
  Qed.

  Lemma order_indices xs : StronglySorted before xs ->
    forall i j, (i <= j < length xs)%nat -> key (nth j xs 0) <= key (nth i xs 0).
  Proof.
    induction 1 as [|a xs D IH F].
    - cbn. lia.
    - intros [|i] [|j] H; cbn in *; try lia.
      + rewrite Forall_nth in F. specialize (F j 0 ltac:(lia)). lia.
      + apply IH. lia.
  Qed.

  Theorem anchor_order xs k :
    inside 0 (size xs) k ->
    exists ys, Permutation xs (cell xs k :: ys) /\
      Permutation xs (ys ++ [cell xs k]) /\
      forall i j, 0 <= i <= j -> j < size ys -> key (cell ys j) <= key (cell ys i).
  Proof.
    intros K. assert (I : In (cell xs k) xs).
    { unfold cell. apply nth_In. unfold inside, size in K. lia. }
    destruct (in_split _ _ I) as [l [r E]].
    destruct (order_exists (l ++ r)) as [ys [P D]].
    assert (T : Permutation xs (cell xs k :: ys)).
    { eapply Permutation_trans; [|apply perm_skip; exact P].
      apply Permutation_sym. eapply Permutation_trans; [apply Permutation_middle|].
      rewrite <- E. reflexivity. }
    exists ys. split; [exact T|]. split.
    - eapply Permutation_trans; [exact T|apply Permutation_cons_append].
    - unfold cell, size. intros i j I' J. apply (order_indices D). lia.
  Qed.
End Ordering.

Lemma segment_read pre xs post i :
  0 <= i -> cell (pre ++ xs ++ post) (size pre + i) =
    cell (xs ++ post) i.
Proof.
  unfold cell, size. intros I. rewrite app_nth2 by lia.
  f_equal. lia.
Qed.

Theorem segment_frame pre xs ys post :
  Permutation xs ys ->
  Permutation (pre ++ xs ++ post) (pre ++ ys ++ post) /\
  forall i, inside 0 (size pre) i \/ size pre + size xs <= i ->
    cell (pre ++ xs ++ post) i = cell (pre ++ ys ++ post) i.
Proof.
  intros P. split; [apply Permutation_app_head, Permutation_app_tail; exact P|].
  pose proof (Permutation_length P). unfold cell, size, inside. intros i [I|I].
  - now rewrite !app_nth1 by lia.
  - rewrite !app_nth2 by lia. f_equal. lia.
Qed.

Theorem order_transport (P : Z -> Prop) xs :
  Forall P xs ->
  exists ys, Permutation xs ys /\ Forall P ys /\ descending ys (size xs).
Proof.
  intro B. destruct (order_exists (fun x => x) xs) as [ys [E D]].
  exists ys. split; [exact E|]. split; [eapply Permutation_Forall; eauto|].
  pose proof (Permutation_length E). unfold descending, size, cell.
  split; [lia|]. intros i j I J. apply (order_indices (fun x => x) D). lia.
Qed.

Theorem maximum_last (P : Z -> Prop) xs m :
  Forall P xs -> range_max xs 0 (size xs) m ->
  exists ys, Permutation xs ys /\ Forall P ys /\
    descending ys (size xs - 1) /\ cell ys (size xs - 1) = m.
Proof.
  intros B [[k [K <-]] _].
  destruct (anchor_order (fun x => x) xs K) as [zs [E [T D]]].
  exists (zs ++ [cell xs k]). split; [exact T|].
  split; [eapply Permutation_Forall; eauto|].
  apply Permutation_length in E. cbn in E.
  unfold descending, cell, size in *. rewrite length_app. split.
  - split; [lia|]. intros i j I J. rewrite !app_nth1 by lia. apply D; lia.
  - replace (Z.to_nat (Z.of_nat (length xs) - 1)) with (length zs) by lia.
    now rewrite nth_middle.
Qed.

Definition increasing xs :=
  forall i j, 0 <= i -> i < j -> j < size xs -> cell xs i < cell xs j.

Lemma increasing_distinct xs : increasing xs -> NoDup xs.
Proof.
  unfold increasing, size, cell. intros H. apply (proj2 (NoDup_nth xs 0)).
  intros i j I J E. destruct (Nat.lt_trichotomy i j) as [K|[K|K]]; [|exact K|].
  - specialize (H (Z.of_nat i) (Z.of_nat j) ltac:(lia) ltac:(lia) ltac:(lia)).
    rewrite !Nat2Z.id in H. lia.
  - specialize (H (Z.of_nat j) (Z.of_nat i) ltac:(lia) ltac:(lia) ltac:(lia)).
    rewrite !Nat2Z.id in H. lia.
Qed.

Lemma selection_length n picks :
  0 <= n -> NoDup picks -> Forall (inside 0 n) picks -> 0 <= size picks <= n.
Proof.
  intros N D P. assert (I : incl picks (indices n)).
  { intros x X. apply indices_spec. now apply Forall_forall with (x := x) in P. }
  pose proof (NoDup_incl_length D I) as H. unfold indices in H.
  rewrite length_map, length_seq in H. unfold size. lia.
Qed.

Definition weight := fold_right Z.add 0.

Lemma weight_bounds l h xs :
  Forall (fun x => l <= x <= h) xs ->
  size xs * l <= weight xs <= size xs * h.
Proof.
  intros H. induction H as [|x xs X B IH]; unfold size, weight in *.
  - cbn. lia.
  - cbn [length fold_right]. rewrite Nat2Z.inj_succ. nia.
Qed.

Theorem selected_weight xs picks n l h :
  0 <= n <= size xs -> NoDup picks -> Forall (inside 0 n) picks ->
  Forall (fun x => l <= x <= h) xs ->
  n * Z.min l 0 <= weight (map (cell xs) picks) <= n * Z.max h 0.
Proof.
  intros N D P B. rewrite cells_forall in B.
  assert (R : Forall (fun x => l <= x <= h) (map (cell xs) picks)).
  { apply Forall_map. eapply Forall_impl; [|exact P].
    intros i I. apply B. unfold inside in *. lia. }
  pose proof (weight_bounds R) as W. unfold size in W. rewrite length_map in W.
  pose proof (selection_length (proj1 N) D P) as L. unfold size in L. nia.
Qed.

Definition slice xs l r := firstn (Z.to_nat (r - l)) (skipn (Z.to_nat l) (xs : list Z)).

Lemma slice_length xs l r :
  0 <= l <= r -> r <= size xs -> size (slice xs l r) = r - l.
Proof.
  unfold size, slice. rewrite length_firstn, length_skipn. lia.
Qed.

Lemma slice_read xs l r i :
  0 <= l <= r -> r <= size xs -> inside 0 (r - l) i ->
  cell (slice xs l r) i = cell xs (l + i).
Proof.
  unfold cell, slice, size, inside. intros L R I.
  apply nth_error_nth. rewrite nth_error_firstn.
  assert (B : Nat.ltb (Z.to_nat i) (Z.to_nat (r - l)) = true)
    by (apply Nat.ltb_lt; lia).
  rewrite B, nth_error_skipn, <- Z2Nat.inj_add by lia.
  apply nth_error_nth'. lia.
Qed.

Lemma slice_preserves (P : Z -> Prop) xs l r :
  Forall P xs -> Forall P (slice xs l r).
Proof.
  intros H. unfold slice.
  rewrite <- (firstn_skipn (Z.to_nat l) xs), Forall_app in H.
  destruct H as [_ H].
  rewrite <- (firstn_skipn (Z.to_nat (r - l)) (skipn (Z.to_nat l) xs)),
    Forall_app in H. exact (proj1 H).
Qed.

Theorem interval_weight xs l r a b :
  0 <= l <= r -> r <= size xs -> Forall (fun x => a <= x <= b) xs ->
  (r - l) * a <= weight (slice xs l r) <= (r - l) * b.
Proof.
  intros L R B. pose proof (weight_bounds (slice_preserves l r B)) as W.
  now rewrite (slice_length xs L R) in W.
Qed.

(* Finite enumeration is used to establish decidability in the metatheory.
   The witness bound depends on the interval cardinality alone. *)
Fixpoint words (alphabet : list Z) (depth : nat) : list (list Z) :=
  match depth with
  | O => [[]]
  | S k => [] :: flat_map (fun x => map (cons x) (words alphabet k)) alphabet
  end.

Lemma words_cover alphabet depth xs :
  (length xs <= depth)%nat -> incl xs alphabet -> In xs (words alphabet depth).
Proof.
  revert xs. induction depth as [|depth IH]; intros [|x xs] L I.
  - now left.
  - cbn in L. lia.
  - now left.
  - right. apply in_flat_map. exists x. split; [apply I; now left|].
    apply in_map. apply IH; [cbn in L; lia|]. intros y Y. apply I. now right.
Qed.

Theorem selection_peak (P : list Z -> Prop) (score : list Z -> Z) n hi :
  0 <= n -> (forall picks, decides (P picks)) ->
  (forall picks, P picks -> NoDup picks /\ Forall (inside 0 n) picks) ->
  upper P score hi -> (exists picks, P picks) -> exists m, maximum P score m.
Proof.
  intros N test valid U H.
  eapply finite_optimum; [|exact test|exact U|exact H].
  instantiate (1 := words (indices n) (Z.to_nat n)).
  intros picks A. destruct (valid _ A) as [D I].
  apply words_cover.
  - pose proof (selection_length N D I). unfold size in *. lia.
  - intros i B. apply indices_spec. now apply Forall_forall with (x:=i) in I.
Qed.

Theorem length_peak (P : list Z -> Prop) n seed :
  0 <= n -> (forall picks, decides (P picks)) ->
  (forall picks, P picks -> increasing picks /\ Forall (inside 0 n) picks) ->
  P seed -> exists m, maximum P size m /\ size seed <= m <= n.
Proof.
  intros N test valid X.
  assert (dom : forall picks, P picks -> NoDup picks /\ Forall (inside 0 n) picks).
  { intros xs Y. destruct (valid _ Y) as [I V]. now split; [apply increasing_distinct|]. }
  assert (U : upper P size n).
  { intros xs Y. destruct (dom _ Y). now apply selection_length. }
  destruct (selection_peak N test dom U (ex_intro _ seed X)) as [m M].
  exists m. split; [exact M|]. split; [exact (proj2 M seed X)|].
  destruct M as [[xs [Y <-]] _]. now apply U.
Qed.

Theorem prefix_optima n (P : Z -> list Z -> Prop) :
  0 <= n ->
  (forall i, inside 0 n i -> forall xs, decides (P i xs)) ->
  (forall i, inside 0 n i -> forall xs, P i xs ->
    increasing xs /\ Forall (inside 0 (i + 1)) xs) ->
  (forall i, inside 0 n i -> P i [i]) ->
  exists ys, size ys = n /\ Forall (fun v => 1 <= v <= n) ys /\
    forall i, inside 0 n i ->
      maximum (P i) size (cell ys i) /\ 1 <= cell ys i <= i + 1.
Proof.
  intros N test valid seed.
  set (R := fun i v => maximum (P i) size v /\ 1 <= v <= i + 1).
  assert (T : forall i, inside 0 n i -> exists v, R i v).
  { intros i I. exact (@length_peak (P i) (i+1) [i] ltac:(unfold inside in I; lia)
      (test i I) (valid i I) (seed i I)). }
  destruct (materialize R N T) as [ys [E H]].
  exists ys. split; [exact E|]. split; [|exact H].
  apply cells_forall. rewrite E. intros i I. destruct (H i I) as [_ K].
  unfold inside in I. lia.
Qed.

(* Optimize over the actual interval arguments. Keeping the source and
   offset in the result lets a caller copy the attaining slice even when
   several intervals have the same length. *)
Theorem maximizing_slice (P : list Z -> Z -> Z -> Prop) xs :
  (forall l d, P xs l d -> 0 <= l /\ 0 <= d /\ l + d <= size xs) ->
  (forall l d, decides (P xs l d)) ->
  (exists l d, P xs l d /\ 0 < d) ->
  exists l ys, ys = slice xs l (l + size ys) /\ P xs l (size ys) /\
    0 < size ys /\ forall i d, P xs i d -> d <= size ys.
Proof.
  intros bounds test [i [d [I D]]].
  set (valid := fun p : Z * Z => P xs (fst p) (snd p)).
  set (ends := indices (size xs + 1)).
  destruct (@finite_optimum _ valid snd (list_prod ends ends) (size xs))
    as [m [[[l k] [K E]] U]].
  - intros [a b] H. destruct (bounds a b H) as [A [B C]].
    apply in_prod; apply indices_spec; unfold inside; lia.
  - intros [a b]. apply test.
  - intros [a b] H. destruct (bounds a b H) as [A [B C]]. cbn. lia.
  - now exists (i, d).
  - change (P xs l k) in K. cbn in E. subst m.
    destruct (bounds _ _ K) as [L [N R]].
    assert (S : size (slice xs l (l + k)) = k).
    { rewrite slice_length by lia. lia. }
    exists l, (slice xs l (l + k)). rewrite S.
    split; [reflexivity|]. split; [exact K|]. split.
    + pose proof (U (i, d) I) as B. cbn in B. lia.
    + intros a b H. exact (U (a, b) H).
Qed.

(* An in-bounds undefined cell is [Some None] under [nth_error].
   [None] at the outer layer is reserved for addresses outside the buffer. *)
Theorem buffer_split (good : Z -> Prop) ys v capacity :
  Forall good ys -> good v -> size ys < capacity ->
  exists buffer : list (option Z),
    Z.of_nat (length buffer) = capacity /\
    Forall (fun x => match x with Some z => good z | None => True end) buffer /\
    (forall i, inside 0 (size ys) i ->
      nth_error buffer (Z.to_nat i) = Some (Some (cell ys i))) /\
    nth_error buffer (Z.to_nat (size ys)) = Some (Some v) /\
    forall i, size ys < i < capacity -> nth_error buffer (Z.to_nat i) = Some None.
Proof.
  unfold inside, size, cell. intros G V C.
  exists (map (@Some Z) ys ++ Some v :: repeat None (Z.to_nat (capacity - Z.of_nat (length ys) - 1))).
  split.
  - rewrite length_app, length_map. cbn [length]. rewrite repeat_length. lia.
  - split.
    + apply Forall_app. split; [now apply Forall_map|].
      constructor; [exact V|]. apply Forall_forall. intros x H.
      apply repeat_spec in H. now subst x.
    + split.
      * intros i I. rewrite nth_error_app1 by (rewrite length_map; lia).
        rewrite nth_error_map, (@nth_error_nth' Z ys _ 0) by lia. reflexivity.
      * split.
        -- rewrite Nat2Z.id, nth_error_app2 by (rewrite length_map; lia).
           now rewrite length_map, Nat.sub_diag.
        -- intros i I. rewrite nth_error_app2 by (rewrite length_map; lia).
           rewrite length_map. replace (Z.to_nat i - length ys)%nat with
             (S (Z.to_nat i - length ys - 1)) by lia.
           cbn [nth_error]. apply nth_error_repeat. lia.
Qed.

Definition feasible (n : Z) (R : Z -> Z -> Prop) :=
  exists xs, size xs = n /\ forall i, inside 0 n i -> R i (cell xs i).

(* R collects all restrictions on one slot. The factorization is exact
   because a local witness never constrains a different position. *)
Theorem slot_feasibility n R :
  feasible n R <-> 0 <= n /\ forall i, inside 0 n i -> exists v, R i v.
Proof.
  split.
  - intros [xs [E H]]. split; [unfold size in E; lia|].
    intros i I. exists (cell xs i). exact (H i I).
  - intros [N H]. now apply materialize.
Qed.

Theorem bounded_slots_decidable n (R : Z -> Z -> Prop) (lower limit : Z -> Z) :
  (forall i v, inside 0 n i -> R i v -> inside (lower i) (limit i) v) ->
  (forall i v, inside 0 n i -> inside (lower i) (limit i) v -> decides (R i v)) ->
  decides (feasible n R).
Proof.
  intros range test. unfold decides. rewrite slot_feasibility.
  destruct (Z_le_gt_dec 0 n) as [N|N]; [|right; lia].
  assert (local : forall i, inside 0 n i -> decides (exists v, R i v)).
  { intros i I. apply finite_decision with
      (map (Z.add (lower i)) (indices (limit i - lower i))).
    - intros v V. specialize (range i v I V). apply in_map_iff.
      exists (v - lower i). split; [lia|apply indices_spec; unfold inside in *; lia].
    - intro v. assert (D : decides (inside (lower i) (limit i) v))
        by (unfold decides, inside; lia).
      destruct D as [B|F]; [now apply test|].
      right. exact (fun V => F (range i v I V)). }
  assert (missing : decides (exists i, inside 0 n i /\ ~ exists v, R i v)).
  { apply finite_decision with (indices n).
    - intros i [I _]. now apply indices_spec.
    - intro i. destruct (in_dec Z.eq_dec i (indices n)) as [I|I].
      + apply indices_spec in I. unfold decides. destruct (local i I); tauto.
      + right. intros [H _]. apply I. now apply indices_spec. }
  destruct missing as [[i [I F]]|M].
  - right. intros [_ H]. exact (F (H i I)).
  - left. split; [exact N|]. intros i I.
    destruct (local i I) as [V|F]; [exact V|]. exfalso. apply M. now exists i.
Qed.

(* Eliminate the list even when its length is an unbounded parameter.
   Position zero of the affine valuation is reserved for the bad index.
   All remaining coordinates belong to the visible input. *)
Require Import DecisionCore.

Module AffineSlots.

Definition plain : interpretation := fun _ _ => false.
Definition head_index := Build_linear [1] 0.
Definition lift_term t := Build_linear (0 :: coefficients t) (offset t).

Fixpoint lift (f : formula) : formula :=
  match f with
  | Le (a,b) => Le (0::a,b)
  | And p q => And (lift p) (lift q)
  | Or p q => Or (lift p) (lift q)
  | Not p => Not (lift p)
  | _ => f
  end.

Lemma lifted f x :
  eval plain x (lift f) = eval plain (tl x) f /\
  admissible (lift f) = admissible f.
Proof.
  induction f as [b|[a b]|p [P Q] q [R S]|p [P Q] q [R S]|p [P Q]|i];
    cbn [eval lift admissible]; try rewrite P,Q; try rewrite R,S; split;
    try reflexivity. destruct x; [destruct a|]; reflexivity.
Qed.

Definition leq a b := nonpositive (add a (scale (-1) b)).
Lemma leq_spec a b x :
  eval plain x (leq a b) = true <-> value a x <= value b x.
Proof.
  unfold leq. rewrite nonpositive_spec, value_add, value_scale. lia.
Qed.

Definition gap entry n lower limit :=
  And (lift entry)
      (Or (Not (leq (literal 0) (lift_term n)))
          (And (leq (literal 0) head_index)
               (And (Not (leq (lift_term n) head_index)) (leq limit lower)))).

Definition bad entry n lower limit x i :=
  eval plain x entry = true /\
  (value n x < 0 \/
   inside 0 (value n x) i /\ value limit (i::x) <= value lower (i::x)).

Lemma gap_spec entry n lower limit z :
  eval plain z (gap entry n lower limit) = true <->
  bad entry n lower limit (tl z) (hd 0 z).
Proof.
  assert (V : forall t, value t (hd 0 z::tl z) = value t z).
  { intros [a b]. destruct z; [destruct a as [|c cs]; [|destruct c; destruct cs]|]; reflexivity. }
  assert (H : value head_index z = hd 0 z).
  { destruct z as [|i z]; [reflexivity|]. change (1*i+0+0 = i). lia. }
  assert (T : value (lift_term n) z = value n (tl z)).
  { destruct z; destruct n as [a b]; [destruct a|]; reflexivity. }
  assert (Z0 : value (literal 0) z = 0) by reflexivity.
  unfold bad,inside,gap. cbn [eval].
  rewrite (proj1 (lifted entry z)), !andb_true_iff, orb_true_iff.
  rewrite !andb_true_iff, !negb_true_iff. rewrite <- !Bool.not_true_iff_false.
  rewrite !leq_spec, H, T, Z0, !V. intuition lia.
Qed.

Definition all_lengths entry n lower limit :=
  forall x, eval plain x entry = true ->
    SymbolicIntervals.feasible (value n x)
      (fun i v => inside (value lower (i::x)) (value limit (i::x)) v).

Theorem eliminate_slots entry n lower limit :
  all_lengths entry n lower limit <->
  ~ exists z, eval plain z (gap entry n lower limit) = true.
Proof.
  split.
  - intros H [z B]. rewrite gap_spec in B.
    destruct B as [E B]. specialize (H _ E). apply slot_feasibility in H.
    destruct H as [N F]. destruct B as [M|[I L]]; [lia|].
    destruct (F _ I) as [v [A C]]. lia.
  - intros H x E. apply slot_feasibility.
    assert (N : forall i, ~ bad entry n lower limit x i).
    { intros i B. apply H. exists (i::x). rewrite gap_spec. exact B. }
    split.
    + specialize (N 0). unfold bad in N. intuition lia.
    + intros i I. exists (value lower (i::x)). specialize (N i).
      unfold bad,inside in *. intuition lia.
Qed.

Definition check entry n lower limit :=
  option_map negb (run (gap entry n lower limit)).

Lemma gap_admission entry n lower limit :
  admissible (gap entry n lower limit) = admissible entry.
Proof.
  unfold gap,leq,nonpositive. cbn [admissible].
  rewrite (proj2 (lifted entry [])), andb_true_r. reflexivity.
Qed.

Theorem check_total entry n lower limit :
  admissible entry = true <-> exists b, check entry n lower limit = Some b.
Proof.
  rewrite <- (gap_admission entry n lower limit), run_total.
  unfold check. destruct (run _); cbn.
  - split; intro; eauto.
  - split; intros [b E]; discriminate.
Qed.

Theorem check_correct entry n lower limit :
  check entry n lower limit = Some true <->
  admissible entry = true /\ all_lengths entry n lower limit.
Proof.
  rewrite eliminate_slots, <- (gap_admission entry n lower limit), <- run_no.
  unfold check. destruct (run _) as [[]|]; simpl; intuition discriminate.
Qed.

Theorem rejected_position entry n lower limit :
  check entry n lower limit = Some false <->
  admissible entry = true /\ exists x i, bad entry n lower limit x i.
Proof.
  assert (E : (exists x i, bad entry n lower limit x i) <->
    exists z, eval plain z (gap entry n lower limit) = true).
  { split.
    - intros [x [i H]]. exists (i::x). rewrite gap_spec. exact H.
    - intros [z H]. rewrite gap_spec in H. now exists (tl z),(hd 0 z). }
  rewrite E, <- (gap_admission entry n lower limit), <- run_yes.
  unfold check. destruct (run _) as [[]|]; simpl; intuition discriminate.
Qed.
End AffineSlots.
