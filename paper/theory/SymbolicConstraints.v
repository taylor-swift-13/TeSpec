From Coq Require Import List PeanoNat Bool Lia Permutation Sorted ZArith.
Require Import ContractBounds PredicateAnalysis InductiveRelations.
Import ListNotations.
Set Implicit Arguments.

(* A half-open interval starts at lo and has width n. It may be empty or
   extend past the end of the list. The order need only be antisymmetric
   on possible elements. Strong sorting compares every pair in the slice. *)
Section Interval.
  Context {A : Type}.
  Variable order : A -> A -> Prop.
  Hypothesis anti : forall x y, order x y -> order y x -> x = y.
  Variable lo n : nat.

  Definition middle (xs : list A) := firstn n (skipn lo xs).
  Definition outside (xs ys : list A) :=
    forall i, i < lo \/ lo + n <= i -> nth_error xs i = nth_error ys i.

  Lemma split_middle xs :
    xs = firstn lo xs ++ middle xs ++ skipn (lo + n) xs.
  Proof.
    unfold middle. replace (lo+n) with (n+lo) by lia.
    rewrite <- skipn_skipn. now rewrite !firstn_skipn.
  Qed.

  Lemma cancel_outside xs ys :
    outside xs ys -> Permutation xs ys -> Permutation (middle xs) (middle ys).
  Proof.
    intros H Hp.
    assert (Hl : firstn lo xs = firstn lo ys).
    { apply nth_error_ext. intro i. rewrite !nth_error_firstn.
      destruct (i <? lo) eqn:E; [apply Nat.ltb_lt in E; apply H; auto|auto]. }
    assert (Hr : skipn (lo+n) xs = skipn (lo+n) ys).
    { apply nth_error_ext. intro i. rewrite !nth_error_skipn. apply H. lia. }
    rewrite (split_middle xs), (split_middle ys), Hl, Hr in Hp.
    apply Permutation_app_inv_l in Hp. now apply Permutation_app_inv_r in Hp.
  Qed.

  Theorem interval_dependency src xs ys :
    Permutation src xs -> Permutation src ys ->
    outside src xs -> outside src ys ->
    StronglySorted order (middle xs) -> StronglySorted order (middle ys) ->
    xs = ys.
  Proof.
    intros Hx Hy Ex Ey Sx Sy.
    assert (E : outside xs ys).
    { intros i Hi. now rewrite <- (Ex i Hi), <- (Ey i Hi). }
    assert (H : middle xs = middle ys).
    { eapply ordered_permutation; [exact anti|exact Sx|exact Sy|].
      apply cancel_outside; [exact E|].
      eapply Permutation_trans; [apply Permutation_sym; exact Hx|exact Hy]. }
    apply nth_error_ext. intro i. destruct (lt_dec i lo) as [L|L].
    - apply E. lia.
    - destruct (le_dec (lo+n) i) as [R|R]; [apply E; lia|].
      pose proof (f_equal (fun s => nth_error s (i-lo)) H) as Hi.
      unfold middle in Hi. simpl in Hi. rewrite !nth_error_firstn in Hi.
      assert (Hinner : (i-lo <? n) = true) by (apply Nat.ltb_lt; lia).
      rewrite Hinner, !nth_error_skipn in Hi. replace (lo+(i-lo)) with i in Hi by lia.
      exact Hi.
  Qed.
End Interval.

(* Complementary result guards can determine an integer even if deciding
   the guard itself is outside the supported language. *)
Definition binary_guard (P : Prop) (x : Z) :=
  (0 <= x <= 1)%Z /\ (x = 1%Z -> P) /\ (x = 0%Z -> ~ P).

Theorem binary_dependency P x y : binary_guard P x -> binary_guard P y -> x = y.
Proof.
  intros [Hx [Px Nx]] [Hy [Py Ny]].
  destruct (Z.eq_dec x y); [assumption|].
  destruct (Z.eq_dec x 0) as [E|E]; exfalso.
  - apply (Nx E), Py. lia.
  - apply Ny; [lia|apply Px; lia].
Qed.

(* Each ground application carries a symbol and its argument tuple.
   Identifiers for values of different sorts may be tagged by the compiler.
   A finite graph needs congruence, not injectivity. *)
Definition key := (nat * list Z)%type.
Definition interpretation := key -> Z.
Definition key_eq : forall x y : key, {x = y} + {x <> y}.
Proof. decide equality; [apply list_eq_dec, Z.eq_dec|apply Nat.eq_dec]. Defined.

Record row := {
  tag_id : nat;
  magnitude : nat;
  intercept : nat;
  slope : nat;
  bytes : nat;
  head : key;
  image : Z
}.

Definition consistent_rows (rs : list row) :=
  forall x y, In x rs -> In y rs -> head x = head y -> image x = image y.

Fixpoint lookup (rs : list row) (k : key) : Z :=
  match rs with
  | [] => 0%Z
  | r :: rest => if key_eq (head r) k then image r else lookup rest k
  end.

Lemma lookup_sound rs :
  consistent_rows rs -> forall r, In r rs -> lookup rs (head r) = image r.
Proof.
  induction rs as [|a rs IH]; intros H r Hr; [contradiction|].
  simpl. destruct (key_eq (head a) (head r)) as [E|E].
  - apply H; simpl; auto.
  - apply IH.
    + intros x y Hx Hy. apply H; simpl; auto.
    + destruct Hr as [->|H']; [contradiction|assumption].
Qed.

Theorem table_extension rs :
  consistent_rows rs <-> exists f : interpretation, forall r, In r rs -> f (head r) = image r.
Proof.
  split.
  - intro H. exists (lookup rs). now apply lookup_sound.
  - intros [f H] x y Hx Hy E. now rewrite <- (H x Hx), <- (H y Hy), E.
Qed.

Definition compatible (x y : row) :=
  if key_eq (head x) (head y) then Z.eqb (image x) (image y) else true.
Definition table_check (rs : list row) := forallb (fun r => forallb (compatible r) rs) rs.

Lemma table_check_spec rs : table_check rs = true <-> consistent_rows rs.
Proof.
  unfold table_check, consistent_rows. rewrite forallb_forall. split.
  - intros H x y Hx Hy E. specialize (H x Hx).
    rewrite forallb_forall in H. specialize (H y Hy). unfold compatible in H.
    destruct (key_eq _ _) in H; [now apply Z.eqb_eq|contradiction].
  - intros H x Hx. rewrite forallb_forall. intros y Hy. unfold compatible.
    destruct (key_eq _ _) as [E|E]; [apply Z.eqb_eq; auto|reflexivity].
Qed.

(* One assignment binds the entry segment once. Each exit has its own
   segment. The graph interpreting all applications spans all three. *)
Record assignment := {
  base_rows : list row;
  left_rows : list row;
  right_rows : list row
}.
Definition rows (a : assignment) := base_rows a ++ left_rows a ++ right_rows a.

Section System.
  (* Local shape guards and shared-entry tests can read every coordinate.
     In particular these predicates can impose equalities between magnitudes
     or linear combinations of resource counts. *)
  Variable guard : row -> bool.
  Variable joint : assignment -> bool.

  Definition balanced r :=
    guard r = true /\ bytes r = intercept r + slope r * magnitude r.
  Definition check_row r :=
    guard r && Nat.eqb (bytes r) (intercept r + slope r * magnitude r).
  Definition model (a : assignment) (f : interpretation) :=
    joint a = true /\ forall r, In r (rows a) ->
      balanced r /\ f (head r) = image r.
  Definition sat a := exists f, model a f.
  Definition check a := joint a && forallb check_row (rows a) && table_check (rows a).

  Lemma check_row_spec r : check_row r = true <-> balanced r.
  Proof. unfold check_row, balanced. now rewrite andb_true_iff, Nat.eqb_eq. Qed.

  Theorem check_spec a : check a = true <-> sat a.
  Proof.
    unfold check, sat, model.
    rewrite !andb_true_iff, forallb_forall, table_check_spec, table_extension.
    split.
    - intros [[J U] [f H]]. exists f. split; [exact J|].
      intros r Hr. split; [apply check_row_spec, U|apply H]; exact Hr.
    - intros [f [J H]]. split.
      + split; [exact J|]. intros r Hr. apply check_row_spec. exact (proj1 (H r Hr)).
      + exists f. intros r Hr. exact (proj2 (H r Hr)).
  Qed.

  Section Clauses.
    Context {Fact : Type}.
    Variable clause : Fact -> list Fact -> Prop.
    Variable project : Fact -> row.
    Variable local_bytes : Fact -> list Fact -> nat.

    (* A shared rate on a call edge allows distinct offsets per relation.
       A leaf contributes zero to rank and a nonleaf contributes one.
       Structural fields are represented once each in the child list. *)
    Definition invariant x := balanced (project x).
    Hypothesis shape :
      forall x cs, clause x cs ->
        (forall y, In y cs -> invariant y) ->
        guard (project x) = true /\
        magnitude (project x) = weight cs + total (fun y => magnitude (project y)) cs.
    Hypothesis separate :
      forall x cs, clause x cs ->
        bytes (project x) = local_bytes x cs + total (fun y => bytes (project y)) cs.
    Hypothesis balance :
      forall x cs, clause x cs ->
        intercept (project x) + slope (project x) * weight cs =
          local_bytes x cs + total (fun y => intercept (project y)) cs /\
        forall y, In y cs -> slope (project y) = slope (project x).

    Lemma add_children k cs :
      (forall y, In y cs -> invariant y) ->
      (forall y, In y cs -> slope (project y) = k) ->
      total (fun y => bytes (project y)) cs =
        total (fun y => intercept (project y)) cs +
        k * total (fun y => magnitude (project y)) cs.
    Proof.
      induction cs as [|a cs IH]; intros Hi Hk; simpl; [lia|].
      rewrite (proj2 (Hi a (or_introl eq_refl))), (Hk a (or_introl eq_refl)).
      rewrite IH; [nia|intros; apply Hi; now right|intros; apply Hk; now right].
    Qed.

    Theorem joint_closed : closed clause invariant.
    Proof.
      intros x [cs [Hc Hi]].
      destruct (shape Hc Hi) as [Hg Hm].
      destruct (balance Hc) as [Hcost Hk].
      split; [exact Hg|].
      rewrite (separate Hc), (add_children _ Hi Hk), Hm. nia.
    Qed.

    (* The local dependency test may use both shape and resource facts.
       All function symbols share the same key space, including their tag. *)
    Hypothesis dependency :
      pair_closed clause (fun x => head (project x))
        (fun x => image (project x)) invariant.

    Theorem joint_projection xs :
      (forall x, In x xs -> derives clause x) ->
      (forall r, In r (map project xs) -> balanced r) /\
      consistent_rows (map project xs).
    Proof.
      intros D. split.
      - intros r Hr. apply in_map_iff in Hr as [x [<- Hx]].
        exact (least_fixed_point joint_closed (D _ Hx)).
      - intros r s Hr Hs.
        apply in_map_iff in Hr as [x [<- Hx]].
        apply in_map_iff in Hs as [y [<- Hy]].
        exact (functional joint_closed dependency (D _ Hx) (D _ Hy)).
    Qed.

    Definition encode (pre left right : list Fact) :=
      {| base_rows := map project pre; left_rows := map project left;
         right_rows := map project right |}.

    Lemma shared_model pre left right :
      (forall x, In x (pre ++ left ++ right) -> derives clause x) ->
      joint (encode pre left right) = true -> sat (encode pre left right).
    Proof.
      intros D J. apply check_spec. unfold check. rewrite J. simpl.
      unfold rows, encode. simpl. rewrite <- !map_app.
      destruct (joint_projection _ D) as [U H]. apply andb_true_iff. split.
      - rewrite forallb_forall. intros r Hr. now apply check_row_spec, U.
      - now apply table_check_spec.
    Qed.

    Section Projection.
      Context {Args Logical Heap Out : Type}.
      Local Notation Input := (entry Args Logical Heap).
      Variable C : @contract Args Logical Heap Out.
      Variable binding : Input -> Prop.
      Variable apart : Input -> Out -> Out -> Prop.
      Variable admit : assignment -> Prop.
      Variable pre : Input -> list Fact -> Prop.
      Variable post : Input -> Out -> list Fact -> Prop.

      (* Source-specific obligations are local to entry, one exit and the
         comparison. In particular, exit completeness is quantified over
         the SAME entry realization for every outcome. *)
      Hypothesis pre_cover :
        forall i, binding i -> requires C i ->
          exists es, pre i es /\ Forall (derives clause) es.
      Hypothesis post_cover :
        forall i es o, binding i -> requires C i -> pre i es -> ensures C i o ->
          exists os, post i o os /\ Forall (derives clause) os.
      Hypothesis link :
        forall i x y es xs ys, binding i -> requires C i -> pre i es ->
          ensures C i x -> post i x xs -> ensures C i y -> post i y ys ->
          apart i x y -> admit (encode es xs ys) /\ joint (encode es xs ys) = true.

      Theorem pair_projection :
        holds binding (Two apart) C -> exists a, admit a /\ sat a.
      Proof.
        intros [i [Bi [Ri [[x y] [Ex [Ey D]]]]]]. simpl in *.
        destruct (@pre_cover i Bi Ri) as [es [E De]].
        destruct (@post_cover i es x Bi Ri E Ex) as [xs [X Dx]].
        destruct (@post_cover i es y Bi Ri E Ey) as [ys [Y Dy]].
        destruct (@link i x y es xs ys Bi Ri E Ex X Ey Y D) as [A J].
        exists (encode es xs ys). split; [exact A|].
        apply shared_model; [|exact J].
        rewrite <- Forall_forall, !Forall_app. auto.
      Qed.

      Theorem exclude_pair :
        (~ exists a, admit a /\ sat a) -> ~ holds binding (Two apart) C.
      Proof. intros H Q. exact (H (pair_projection Q)). Qed.
    End Projection.
  End Clauses.

  (* A finite graph can have unbounded integer entries. Eliminating the
     function interpretation leaves just a test on the projected rows. *)
  Theorem eliminate_functions (admit : assignment -> Prop) :
    (exists a, admit a /\ sat a) <-> exists a, admit a /\ check a = true.
  Proof.
    split; intros [a [H S]]; exists a; split; [exact H|now apply check_spec|exact H|now apply check_spec].
  Qed.

  Section Decision.
    Variable Q : Prop.
    Variable admit : assignment -> Prop.
    Hypothesis cover : Q -> exists a, admit a /\ sat a.
    (* Replay is a separate completeness condition. A model of a mere
       necessary relation is insufficient for a positive decision. *)
    Hypothesis replay : forall a, admit a -> sat a -> Q.

    Theorem exact_symbolic :
      Q <-> exists a, admit a /\ check a = true.
    Proof.
      rewrite <- eliminate_functions. split; [exact cover|].
      intros [a [A S]]. now apply (@replay a).
    Qed.

    Theorem symbolic_decision :
      {exists a, admit a /\ check a = true} + {~ exists a, admit a /\ check a = true} ->
      {Q} + {~ Q}.
    Proof.
      intros [H|H]; [left; now apply exact_symbolic|right; intro E; apply H; now apply exact_symbolic].
    Qed.
  End Decision.

  Definition find_model (domain : list assignment) := find check domain.

  Lemma model_found domain a :
    find_model domain = Some a -> In a domain /\ sat a.
  Proof.
    unfold find_model. intro H. apply find_some in H as [Ha S].
    split; [exact Ha|now apply check_spec].
  Qed.

  Lemma model_absent domain :
    find_model domain = None <-> ~ exists a, In a domain /\ sat a.
  Proof.
    split.
    - unfold find_model. intros H [a [Ha S]].
      pose proof (find_none _ _ H a Ha) as E. apply check_spec in S. congruence.
    - intro H. destruct (find_model domain) as [a|] eqn:E; [|reflexivity].
      exfalso. apply H. exists a. now apply model_found.
  Qed.

  (* A finite domain need not enumerate heaps, executions or derivations.
     Only a cover by projected assignments is required. *)
  Theorem finite_decision (Q : Prop) domain :
    (Q -> exists a, In a domain /\ sat a) ->
    (forall a, In a domain -> sat a -> Q) ->
    {Q} + {~ Q}.
  Proof.
    intros H R. destruct (find_model domain) as [a|] eqn:E.
    - left. apply model_found in E as [A S]. now apply (R _ A).
    - right. intro P. apply (proj1 (model_absent domain) E). auto.
  Defined.
End System.

(* A finite cover may be obtained from proved intervals on integer
   coordinates. An arbitrary small search limit only justifies witnesses.
   Signed intervals include both endpoints, and empty intervals stay empty. *)
Local Open Scope Z_scope.
Definition axis := (Z * Z)%type.
Definition inside (b : axis) x := fst b <= x <= snd b.
Definition enumerate_axis (b : axis) :=
  map (fun i => fst b + Z.of_nat i) (seq 0 (Z.to_nat (snd b - fst b + 1))).

Lemma axis_complete b x : In x (enumerate_axis b) <-> inside b x.
Proof.
  unfold enumerate_axis, inside. rewrite in_map_iff. split.
  - intros [i [<- H]]. apply in_seq in H. lia.
  - intro H. exists (Z.to_nat (x - fst b)). split; [lia|].
    apply in_seq. lia.
Qed.

Fixpoint box (bounds : list axis) : list (list Z) :=
  match bounds with
  | [] => [[]]
  | b :: bs => flat_map (fun x => map (cons x) (box bs)) (enumerate_axis b)
  end.

Lemma box_complete bounds values :
  In values (box bounds) <-> Forall2 inside bounds values.
Proof.
  revert values. induction bounds as [|b bs IH]; intro vs.
  - split.
    + intros [<-|H]; [constructor|contradiction].
    + intro H. inversion H. now left.
  - simpl. rewrite in_flat_map. split.
    + intros [x [Hx Hxs]]. rewrite axis_complete in Hx.
      apply in_map_iff in Hxs as [xs [<- Hxs]]. constructor; [exact Hx|now apply IH].
    + intro H. inversion H as [|? x ? xs Hx Hxs]; subst.
      exists x. split; [now apply axis_complete|]. apply in_map. now apply IH.
Qed.

Section Bounded.
  Variable guard : row -> bool.
  Variable joint : assignment -> bool.
  (* Each branch supplies its own box and decoding map. A rejection by
     joint removes points that violate the original, correlated guard. *)
  Definition branch := (list axis * (list Z -> assignment))%type.
  Definition expand (b : branch) := map (snd b) (box (fst b)).
  Definition represents (branches : list branch) (a : assignment) :=
    exists b values, In b branches /\ Forall2 inside (fst b) values /\ snd b values = a.

  Lemma expand_spec branches a :
    In a (flat_map expand branches) <-> represents branches a.
  Proof.
    rewrite in_flat_map. unfold represents, expand. split.
    - intros [b [Hb H]]. apply in_map_iff in H as [values [E H]].
      exists b, values. split; [exact Hb|]. split; [now apply box_complete|exact E].
    - intros [b [values [Hb [H E]]]]. exists b. split; [assumption|].
      apply in_map_iff. exists values. split; [exact E|now apply box_complete].
  Qed.

  Definition search (bs : list branch) := find_model guard joint (flat_map expand bs).

  Theorem search_spec bs :
    search bs = None <-> ~ exists a, represents bs a /\ sat guard joint a.
  Proof.
    unfold search. rewrite model_absent.
    split; intros H [a [A S]]; apply H; exists a;
      split; [now apply expand_spec|assumption|now apply expand_spec|assumption].
  Qed.

  Theorem replay_positive bs a (Q : Prop) :
    (forall x, represents bs x -> sat guard joint x -> Q) ->
    search bs = Some a -> Q.
  Proof.
    intros R H. apply model_found in H as [A S]. apply R with a;
      [now apply expand_spec|assumption].
  Qed.

  Theorem filter_negative bs (Q : Prop) :
    (Q -> exists x, represents bs x /\ sat guard joint x) ->
    search bs = None -> ~ Q.
  Proof.
    intros H E P. exact (proj1 (search_spec bs) E (H P)).
  Qed.

  Theorem bounded_decision bs (Q : Prop) :
    (Q -> exists x, represents bs x /\ sat guard joint x) ->
    (forall x, represents bs x -> sat guard joint x -> Q) ->
    {Q} + {~ Q}.
  Proof.
    intros C R. destruct (search bs) as [a|] eqn:E.
    - left. eapply replay_positive; eassumption.
    - right. eapply filter_negative; eassumption.
  Defined.
End Bounded.

(* Interpret inclusive signed index guards directly. No assumption that
   the bounds are ordered or that the upper bound is a valid index. *)
Section SignedRange.
  Context {A : Type}.
  Variable order : A -> A -> Prop.
  Hypothesis anti : forall x y, order x y -> order y x -> x = y.
  Variables lo hi : Z.

  Definition agrees_outside (xs ys : list A) :=
    forall i, Z.of_nat i < lo \/ hi < Z.of_nat i ->
      nth_error xs i = nth_error ys i.
  Definition ordered_between (xs : list A) :=
    forall i j x y, nth_error xs i = Some x -> nth_error xs j = Some y ->
      lo <= Z.of_nat i -> (i < j)%nat -> Z.of_nat j <= hi -> order x y.

  Local Notation start := (Z.to_nat lo).
  Local Notation width := (Z.to_nat (hi + 1 - Z.of_nat start)).

  Lemma clipped_outside xs ys : agrees_outside xs ys -> outside start width xs ys.
  Proof. intros H i Hi. apply H. lia. Qed.

  Lemma pairwise_strong (xs : list A) :
    (forall i j x y, nth_error xs i = Some x -> nth_error xs j = Some y ->
      (i < j)%nat -> order x y) -> StronglySorted order xs.
  Proof.
    induction xs as [|x xs IH]; intro H; constructor.
    - apply IH. intros i j a b Hi Hj Hij.
      eapply (H (S i) (S j)); [exact Hi|exact Hj|lia].
    - apply Forall_forall. intros y Hy.
      apply In_nth_error in Hy as [j Hj].
      eapply (H 0%nat (S j)); [reflexivity|exact Hj|lia].
  Qed.

  Lemma clipped_order xs :
    ordered_between xs -> StronglySorted order (middle start width xs).
  Proof.
    intro H. apply pairwise_strong. intros i j a b Hi Hj Hij.
    unfold middle in Hi, Hj. rewrite nth_error_firstn in Hi, Hj.
    destruct (i <? width)%nat eqn:I in Hi; [|discriminate].
    destruct (j <? width)%nat eqn:J in Hj; [|discriminate].
    apply Nat.ltb_lt in J. rewrite nth_error_skipn in Hi, Hj.
    eapply H; [exact Hi|exact Hj|lia|lia|lia].
  Qed.

  Theorem signed_range_dependency src xs ys :
    Permutation src xs -> Permutation src ys ->
    agrees_outside src xs -> agrees_outside src ys ->
    ordered_between xs -> ordered_between ys ->
    xs = ys.
  Proof.
    intros Hx Hy Fx Fy Sx Sy.
    exact (interval_dependency anti Hx Hy (clipped_outside Fx) (clipped_outside Fy)
             (clipped_order Sx) (clipped_order Sy)).
  Qed.
End SignedRange.

(* Partition-based introduction rules can certify the pairwise premise
   inductively. An endpoint may omit its empty recursive interval. *)
Section Partitioned.
  Context {A : Type}.
  Variable order : A -> A -> Prop.
  Hypothesis trans : forall a b c, order a b -> order b c -> order a c.
  Variable xs : list A.

  Inductive partitioned : Z -> Z -> Prop :=
  | trivial_part : forall l h, h <= l -> partitioned l h
  | split_part : forall l h p pivot,
      l <= p <= h ->
      (forall i x, nth_error xs i = Some x -> l <= Z.of_nat i < p -> order x pivot) ->
      (forall i x, nth_error xs i = Some x -> p < Z.of_nat i <= h -> order pivot x) ->
      (forall i x, nth_error xs i = Some x -> Z.of_nat i = p -> x = pivot) ->
      (l < p -> partitioned l (p-1)) ->
      (p < h -> partitioned (p+1) h) ->
      partitioned l h.

  Theorem partition_order l h :
    partitioned l h -> ordered_between order l h xs.
  Proof.
    induction 1 as [l h E|l h p pivot Hp L R Eq Hl IHl Hr IHr].
    - intros i j a b Hi Hj Hli Hij Hjh. lia.
    - intros i j a b Hi Hj Hli Hij Hjh.
      destruct (Z.lt_trichotomy (Z.of_nat i) p) as [I|[I|I]].
      + destruct (Z.lt_trichotomy (Z.of_nat j) p) as [J|[J|J]].
        * specialize (IHl ltac:(lia)). eapply IHl; [exact Hi|exact Hj|lia|lia|lia].
        * rewrite (Eq _ _ Hj J). eapply L; [exact Hi|lia].
        * apply trans with pivot; [eapply L; [exact Hi|lia]|eapply R; [exact Hj|lia]].
      + rewrite (Eq _ _ Hi I). eapply R; [exact Hj|lia].
      + specialize (IHr ltac:(lia)). eapply IHr; [exact Hi|exact Hj|lia|lia|lia].
  Qed.
End Partitioned.

(* An entry existential may have many witnesses. Every universal exit
   obligation has to hold at the same one of them. *)
Theorem guarded_dependency {A B : Type}
    (P : A -> Prop) (R : A -> B -> Prop) (x y : B) :
  (exists a, P a) ->
  (forall a, P a -> R a x) -> (forall a, P a -> R a y) ->
  (forall a, P a -> R a x -> R a y -> x = y) -> x = y.
Proof. intros [a H] L R' K. apply (K a H); auto. Qed.

(* Matching two densely addressed byte vectors. The byte sort may include
   a separate marker for uninitialized storage. No wraparound is allowed. *)
Section Dense.
  Context {A : Type}.
  Definition included_block (base : Z) (xs : list A) (origin : Z) (ys : list A) :=
    forall i v, nth_error xs i = Some v ->
      exists j, nth_error ys j = Some v /\ base + Z.of_nat i = origin + Z.of_nat j.

  Theorem dense_match base xs origin ys :
    length xs = length ys -> (0 < length xs)%nat ->
    (included_block base xs origin ys <-> base = origin /\ xs = ys).
  Proof.
    intros Len Nonempty. split.
    - intro H.
      assert (belongs : forall i, (i < length xs)%nat ->
        exists j, (j < length ys)%nat /\ base + Z.of_nat i = origin + Z.of_nat j).
      { intros i Hi. apply nth_error_Some in Hi.
        destruct (nth_error xs i) as [v|] eqn:E; [|contradiction].
        destruct (H _ _ E) as [j [F Eq]]. exists j. split; [|assumption].
        apply nth_error_Some. congruence. }
      destruct (belongs 0%nat Nonempty) as [j [Hj Ej]].
      destruct (belongs (length xs - 1)%nat ltac:(lia)) as [k [Hk Ek]].
      assert (B : base = origin) by lia. split; [exact B|].
      apply nth_error_ext. intro i. destruct (nth_error xs i) as [v|] eqn:E.
      + destruct (H _ _ E) as [u [F Eq]].
        replace i with u by lia. now symmetry.
      + apply nth_error_None in E. symmetry. apply nth_error_None. lia.
    - intros [-> ->] i v E. now exists i.
  Qed.
End Dense.
