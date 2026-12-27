From Coq Require Import List Bool ZArith Lia Permutation.
Import ListNotations.
Local Open Scope Z_scope.

Definition row := (list Z * Z)%type.

Fixpoint dot (a x : list Z) : Z :=
  match a, x with
  | c :: cs, v :: vs => c * v + dot cs vs
  | _, _ => 0
  end.

Definition holds (r : row) (x : list Z) := dot (fst r) x <= snd r.

(* Deciding a conjunction of affine inequalities over the integers.
   Read the columns of a two's-complement representation from the low
   end, with a final column of signs. A transition preserves coefficients
   and changes only the right-hand sides. A satisfying assignment always
   has a finite representation, with no a priori bound on its entries. *)
Module AffineGraph.

Definition state := list row.
Definition accepts (s : state) (x : list Z) := Forall (fun r => holds r x) s.

Fixpoint width (s : state) : nat :=
  match s with
  | [] => 0%nat
  | r :: rs => Nat.max (length (fst r)) (width rs)
  end.

Fixpoint fit (n : nat) (x : list Z) : list Z :=
  match n, x with
  | O, _ => []
  | S k, [] => 0 :: fit k []
  | S k, v :: vs => v :: fit k vs
  end.

Lemma fit_length n x : length (fit n x) = n.
Proof.
  revert x. induction n; intros [|v vs]; simpl; auto.
Qed.

Lemma dot_fit n a x :
  (length a <= n)%nat -> dot a (fit n x) = dot a x.
Proof.
  revert a x. induction n as [|n IH]; intros [|c cs] [|v vs] H;
    simpl in *; try reflexivity; try lia.
  - rewrite (IH cs [] ltac:(lia)), Z.mul_0_r. now destruct cs.
  - now rewrite (IH cs vs ltac:(lia)).
Qed.

Lemma accepts_fit s n x :
  (width s <= n)%nat -> accepts s x -> accepts s (fit n x).
Proof.
  unfold accepts. induction s as [|r s IH]; intros H A; [constructor|].
  inversion A as [|? ? Hx Hxs]; subst. simpl in H. constructor.
  - unfold holds. now rewrite dot_fit by lia.
  - apply IH; [lia|exact Hxs].
Qed.

(* A whole column has exactly n entries. The last column chooses each
   sign independently, so positive and negative unknowns may mix. *)
Fixpoint columns (n : nat) (c : Z) : list (list Z) :=
  match n with
  | O => [[]]
  | S k => let rest := columns k c in
           map (cons 0) rest ++ map (cons c) rest
  end.

Lemma columns_spec n c d :
  In d (columns n c) <->
  length d = n /\ Forall (fun v => v = 0 \/ v = c) d.
Proof.
  revert d. induction n as [|k IH]; intro d.
  - destruct d; simpl; intuition auto; try discriminate; constructor.
  - simpl. rewrite in_app_iff, !in_map_iff. split.
    + intros [[t [<- Ht]]|[t [<- Ht]]];
        destruct (proj1 (IH t) Ht) as [L H]; simpl;
        split; [now f_equal|constructor; auto|now f_equal|constructor; auto].
    + intros [L H]. destruct d as [|v t]; [discriminate|].
      inversion H as [|? ? Hv Ht]; subst. simpl in L.
      assert (Hin : In t (columns k c)) by (apply IH; split; [lia|exact Ht]).
      destruct Hv as [-> | ->]; [left|right]; now exists t.
Qed.

Definition low (x : list Z) := map (fun v => v mod 2) x.
Definition high (x : list Z) := map (fun v => v / 2) x.

Lemma low_column n x : length x = n -> In (low x) (columns n 1).
Proof.
  intro L. apply columns_spec. unfold low. split; [now rewrite length_map|].
  rewrite Forall_forall. intros v Hv. apply in_map_iff in Hv as [a [<- _]].
  pose proof (Z.mod_pos_bound a 2 ltac:(lia)). lia.
Qed.

Fixpoint join (d y : list Z) : list Z :=
  match d, y with
  | v :: vs, w :: ws => (v + 2*w) :: join vs ws
  | _, _ => []
  end.

Lemma join_length d y : length d = length y -> length (join d y) = length d.
Proof.
  revert y. induction d as [|v d IH]; intros [|w y] H; simpl in *;
    try discriminate; auto.
Qed.

Lemma reassemble x : join (low x) (high x) = x.
Proof.
  induction x as [|v x IH]; [reflexivity|].
  change ((v mod 2 + 2 * (v / 2)) :: join (low x) (high x) = v :: x).
  rewrite IH. f_equal. pose proof (Z.div_mod v 2 ltac:(lia)). lia.
Qed.

Lemma dot_join a d y :
  length d = length y -> dot a (join d y) = dot a d + 2 * dot a y.
Proof.
  revert d y. induction a as [|c a IH]; intros [|v d] [|w y] H;
    try discriminate; try reflexivity.
  cbn [dot join]. rewrite IH by (simpl in H; lia). ring.
Qed.

Definition shift (d : list Z) (r : row) : row :=
  (fst r, (snd r - dot (fst r) d) / 2).
Definition next (d : list Z) (s : state) := map (shift d) s.

Lemma shift_spec r d y : length d = length y ->
  (holds (shift d r) y <-> holds r (join d y)).
Proof.
  intros L. unfold holds, shift. cbn [fst snd]. rewrite dot_join by exact L.
  split.
  - pose proof (Z.div_mod (snd r - dot (fst r) d) 2 ltac:(lia)).
    pose proof (Z.mod_pos_bound (snd r - dot (fst r) d) 2 ltac:(lia)). lia.
  - intro H. apply Z.div_le_lower_bound; lia.
Qed.

Theorem transition s d y : length d = length y ->
  (accepts (next d s) y <-> accepts s (join d y)).
Proof.
  intro L. unfold accepts, next. rewrite Forall_map, !Forall_forall.
  split; intros H r Hr; specialize (H r Hr); now apply (shift_spec r d y L).
Qed.

Definition final (n : nat) (s : state) :=
  existsb (fun x => forallb (fun r => dot (fst r) x <=? snd r) s) (columns n (-1)).

Lemma final_spec n s :
  final n s = true <-> exists x, In x (columns n (-1)) /\ accepts s x.
Proof.
  unfold final. rewrite existsb_exists. unfold accepts, holds.
  split; intros [x [Hx H]]; exists x; split; try exact Hx.
  - rewrite forallb_forall in H. apply Forall_forall.
    intros r Hr. now apply Z.leb_le, H.
  - rewrite Forall_forall in H. apply forallb_forall.
    intros r Hr. now apply Z.leb_le, H.
Qed.

Fixpoint path (n : nat) (s : state) (ds : list (list Z)) : Prop :=
  match ds with
  | [] => final n s = true
  | d :: rest => In d (columns n 1) /\ path n (next d s) rest
  end.

Lemma path_sound n ds s :
  path n s ds -> exists x, length x = n /\ accepts s x.
Proof.
  revert s. induction ds as [|d ds IH]; intro s; cbn [path].
  - intro E. apply final_spec in E as [x [H A]].
    apply columns_spec in H. exists x. tauto.
  - intros [Hd Hr]. destruct (IH _ Hr) as [y [L A]].
    apply columns_spec in Hd as [Ld _].
    exists (join d y). split.
    + rewrite join_length; congruence.
    + apply (transition s d y ltac:(congruence)). exact A.
Qed.

(* The interval [-m-1,m] contracts under floor division, reaching
   [-1,0], precisely the two possible sign extensions. *)
Definition small (m : nat) (v : Z) := - Z.of_nat m - 1 <= v <= Z.of_nat m.

Lemma smaller m v : small (S m) v -> small m (v / 2).
Proof.
  unfold small. intro H. split.
  - apply Z.div_le_lower_bound; lia.
  - pose proof (Z.div_mod v 2 ltac:(lia)).
    pose proof (Z.mod_pos_bound v 2 ltac:(lia)). lia.
Qed.

Lemma path_of_vector m n s x :
  length x = n -> Forall (small m) x ->
  accepts s x -> exists ds, path n s ds.
Proof.
  revert x s. induction m as [|m IH]; intros x s L B A.
  - exists []. cbn [path]. apply final_spec. exists x. split; [|exact A].
    apply columns_spec. split; [exact L|].
    rewrite Forall_forall in *. intros v Hv. specialize (B v Hv).
    unfold small in B. lia.
  - assert (Lh : length (high x) = n) by (unfold high; now rewrite length_map).
    assert (Bh : Forall (small m) (high x)).
    { unfold high. rewrite Forall_map, Forall_forall. intros v Hv.
      apply smaller. now apply (proj1 (Forall_forall _ _) B v). }
    assert (Ah : accepts (next (low x) s) (high x)).
    { apply transition; [unfold low, high; now rewrite !length_map|].
      now rewrite reassemble. }
    destruct (IH _ _ Lh Bh Ah) as [ds P].
    exists (low x :: ds). split; [now apply low_column|exact P].
Qed.

Fixpoint norm (a : list Z) : Z :=
  match a with
  | [] => 0
  | v :: vs => Z.abs v + norm vs
  end.

Lemma norm_nonnegative a : 0 <= norm a.
Proof.
  induction a; cbn [norm]; lia.
Qed.

Lemma norm_covers x : Forall (small (Z.to_nat (norm x))) x.
Proof.
  induction x as [|v x IH]; [constructor|]. cbn [norm].
  pose proof (norm_nonnegative x). constructor.
  - unfold small. lia.
  - rewrite Forall_forall in *. intros a Ha. specialize (IH a Ha).
    unfold small in *. lia.
Qed.

Theorem path_complete s x :
  accepts s x -> exists ds, path (width s) s ds.
Proof.
  intro A. eapply path_of_vector.
  - apply (fit_length _ x).
  - apply norm_covers.
  - apply accepts_fit; [lia|exact A].
Qed.

(* Any reachable sign test has a path on which no state occurs twice. *)
Fixpoint trace (s : state) (ds : list (list Z)) : list state :=
  s :: match ds with [] => [] | d :: rest => trace (next d s) rest end.

Definition row_eq : forall r q : row, {r = q} + {r <> q}.
Proof. decide equality; [apply Z.eq_dec|apply list_eq_dec, Z.eq_dec]. Defined.
Definition state_eq := list_eq_dec row_eq.

Lemma trace_tail n ds s t :
  path n s ds -> NoDup (trace s ds) -> In t (trace s ds) ->
  exists es, path n t es /\ NoDup (trace t es).
Proof.
  revert s. induction ds as [|d ds IH]; intros s H D [E|E].
  - subst. now exists [].
  - contradiction.
  - subst. now exists (d :: ds).
  - cbn [trace] in D. apply NoDup_cons_iff in D as [_ D].
    exact (IH _ (proj2 H) D E).
Qed.

Lemma simple_path n ds s :
  path n s ds -> exists es, path n s es /\ NoDup (trace s es).
Proof.
  revert s. induction ds as [|d ds IH]; intros s H.
  - exists []. split; [assumption|]. cbn [trace]. constructor; [simpl; tauto|constructor].
  - destruct H as [Hd Hrest]. destruct (IH _ Hrest) as [es [He De]].
    destruct (in_dec state_eq s (trace (next d s) es)) as [I|I].
    + eapply trace_tail; eassumption.
    + exists (d :: es). split; now constructor.
Qed.

(* Every low digit is zero or one. The initial interval [-B,B]
   containing a row's right side and its coefficient norm is invariant:
   -2B <= b - dot a d <= 2B implies -B <= floor((b-dot a d)/2) <= B. *)
Lemma dot_bound a d :
  Forall (fun v => v = 0 \/ v = 1) d -> Z.abs (dot a d) <= norm a.
Proof.
  revert d. induction a as [|c a IH]; intros [|v d] Hd;
    cbn [norm dot]; try (pose proof (norm_nonnegative a); lia); try lia.
  inversion Hd as [|? ? Hv Hds]; subst. specialize (IH d Hds).
  destruct Hv as [-> | ->].
  - rewrite Z.mul_0_r. lia.
  - rewrite Z.mul_1_r. eapply Z.le_trans; [apply Z.abs_triangle|lia].
Qed.

Definition radius (r : row) := Z.max (Z.abs (snd r)) (norm (fst r)).
Definition span (r : row) := 2 * radius r + 1.

(* These lists certify finiteness. The search computes their cardinality
   directly, in binary, without constructing any of them. *)
Definition options (r : row) : list row :=
  map (fun i => (fst r, Z.of_nat i - radius r)) (seq 0 (Z.to_nat (span r))).

Lemma options_spec r q :
  In q (options r) <-> fst q = fst r /\ Z.abs (snd q) <= radius r.
Proof.
  unfold options. rewrite in_map_iff. split.
  - intros [i [<- Hi]]. apply in_seq in Hi. unfold span in Hi.
    cbn [fst snd]. unfold radius in *. split; [reflexivity|lia].
  - destruct q as [a b]. cbn [fst snd]. intros [<- Hb].
    exists (Z.to_nat (b + radius r)). split.
    + f_equal. lia.
    + apply in_seq. unfold span. lia.
Qed.

Lemma options_next r q d : In q (options r) ->
  Forall (fun v => v = 0 \/ v = 1) d -> In (shift d q) (options r).
Proof.
  rewrite !options_spec. intros [E B] Hd. unfold shift. cbn [fst snd].
  split; [exact E|]. rewrite E. pose proof (dot_bound (fst r) d Hd).
  assert (M : norm (fst r) <= radius r) by (unfold radius; lia).
  apply Z.abs_le. split.
  - apply Z.div_le_lower_bound; lia.
  - apply Z.div_le_upper_bound; lia.
Qed.

Fixpoint universe (s : state) : list state :=
  match s with
  | [] => [[]]
  | r :: rs => flat_map (fun q => map (cons q) (universe rs)) (options r)
  end.

Lemma initial s : In s (universe s).
Proof.
  induction s as [|r s IH]; [now left|].
  cbn [universe]. apply in_flat_map. exists r. split.
  - apply options_spec. unfold radius. split; [reflexivity|lia].
  - now apply in_map.
Qed.

Lemma universe_next s t d : In t (universe s) ->
  Forall (fun v => v = 0 \/ v = 1) d -> In (next d t) (universe s).
Proof.
  revert t. induction s as [|r s IH]; intros t H Hd.
  - destruct H as [<-|H]; [now left|contradiction].
  - cbn [universe] in *. apply in_flat_map in H as [q [Hq H]].
    apply in_map_iff in H as [xs [<- Hxs]].
    apply in_flat_map. exists (shift d q). split.
    + now apply options_next.
    + change (In (shift d q :: next d xs) (map (cons (shift d q)) (universe s))).
      apply in_map. now apply IH.
Qed.

Lemma trace_incl s t ds n :
  In t (universe s) -> path n t ds -> incl (trace t ds) (universe s).
Proof.
  revert t. induction ds as [|d ds IH]; intros t Ht P a [E|I].
  - now subst.
  - contradiction.
  - now subst.
  - apply IH with (next d t); [|exact (proj2 P)|exact I].
    apply universe_next; [exact Ht|]. exact (proj2 (proj1 (columns_spec n 1 d) (proj1 P))).
Qed.

Fixpoint capacity (s : state) : positive :=
  match s with
  | [] => 1%positive
  | r :: rs => (Z.to_pos (span r) * capacity rs)%positive
  end.

Lemma options_count r : length (options r) = Pos.to_nat (Z.to_pos (span r)).
Proof.
  unfold options. rewrite length_map, length_seq.
  assert (H : 0 < span r) by (unfold span, radius; lia).
  apply Nat2Z.inj. rewrite positive_nat_Z, Z2Pos.id by exact H. lia.
Qed.

Lemma universe_count s : length (universe s) = Pos.to_nat (capacity s).
Proof.
  induction s as [|r s IH]; [reflexivity|].
  cbn [universe capacity]. rewrite Pos2Nat.inj_mul, <- options_count, <- IH.
  clear IH. induction (options r) as [|q qs H]; [reflexivity|].
  cbn [flat_map]. rewrite length_app, length_map.
  exact (f_equal (Nat.add (length (universe s))) H).
Qed.

Theorem path_bound s ds :
  path (width s) s ds -> NoDup (trace s ds) ->
  (length (trace s ds) <= Pos.to_nat (capacity s))%nat.
Proof.
  intros P D. rewrite <- universe_count. apply NoDup_incl_length;
    [exact D|exact (trace_incl _ _ _ _ (initial s) P)].
Qed.

(* Opposite rows can rule out a low column immediately. If they force
   an equality, only the columns of the right parity survive. This avoids
   revisiting exponentially many inconsistent prefixes for a large offset. *)
Definition compatible (p q : row) :=
  if list_eq_dec Z.eq_dec (fst q) (map Z.opp (fst p))
  then 0 <=? snd p + snd q else true.

Definition viable (s : state) :=
  forallb (fun p => forallb (compatible p) s) s.

Lemma dot_neg a x : dot (map Z.opp a) x = - dot a x.
Proof.
  revert x. induction a as [|c a IH]; intros [|v x]; try reflexivity.
  cbn [map dot]. rewrite IH. ring.
Qed.

Lemma viable_path n s ds : path n s ds -> viable s = true.
Proof.
  intro H. destruct (path_sound _ _ _ H) as [x [_ A]].
  unfold viable. apply forallb_forall. intros p P. apply forallb_forall.
  intros q Q. unfold compatible. destruct (list_eq_dec _ _ _) as [E|E];
    [apply Z.leb_le|reflexivity].
  unfold accepts, holds in A. rewrite Forall_forall in A.
  pose proof (A p P) as Hp. pose proof (A q Q) as Hq.
  rewrite E, dot_neg in Hq. lia.
Qed.

(* The bound on simple paths can be large. Iterating in binary keeps the
   counter small. The test on the current path prunes every cycle, even
   if the bound is much larger than the reachable portion of the graph. *)
Definition searcher := state -> list state -> bool.

Definition advance (n : nat) (f : searcher) : searcher :=
  fun s seen =>
    if in_dec state_eq s seen then false
    else if viable s then
      if final n s then true
      else existsb (fun d => f (next d s) (s :: seen)) (columns n 1)
    else false.

Fixpoint iterate (n : nat) (p : positive) (f : searcher) : searcher :=
  match p with
  | xH => advance n f
  | xO q => fun s seen => iterate n q (iterate n q f) s seen
  | xI q => advance n (fun s seen => iterate n q (iterate n q f) s seen)
  end.

Definition correct (n fuel : nat) (f : searcher) :=
  (forall s seen, f s seen = true -> exists ds, path n s ds) /\
  (forall s seen ds, path n s ds ->
   (length (trace s ds) <= fuel)%nat ->
   NoDup (trace s ds ++ seen) -> f s seen = true).

Lemma start_correct n : correct n O (fun _ _ => false).
Proof.
  split; [discriminate|]. intros s seen [|d ds] _ L; simpl in L; lia.
Qed.

Lemma advance_correct n k f :
  correct n k f -> correct n (S k) (advance n f).
Proof.
  intros [Sound Complete]. unfold advance. split.
  - intros s seen. destruct (in_dec _ _ _); [discriminate|].
    destruct (viable s); [|discriminate].
    destruct (final n s) eqn:E.
    + intro. now exists [].
    + rewrite existsb_exists. intros [d [Hd H]].
      destruct (Sound _ _ H) as [ds P]. exists (d :: ds). now split.
  - intros s seen ds P L D.
    assert (Fresh : ~ In s seen).
    { destruct ds; cbn [trace app] in D; apply NoDup_cons_iff in D as [F _].
      - exact F.
      - intro I. apply F, in_or_app. now right. }
    destruct (in_dec _ _ _); [contradiction|].
    rewrite (viable_path n s ds P).
    destruct (final n s) eqn:E; [reflexivity|].
    destruct ds as [|d ds].
    + cbn [path] in P. congruence.
    + apply existsb_exists. exists d. split; [exact (proj1 P)|].
      apply Complete with ds; [exact (proj2 P)|simpl in L; lia|].
      cbn [trace app] in D. eapply Permutation_NoDup; [apply Permutation_middle|exact D].
Qed.

Lemma iterate_correct n p k f :
  correct n k f -> correct n (Pos.to_nat p + k) (iterate n p f).
Proof.
  revert k f. induction p as [q IH|q IH|]; intros k f H.
  - rewrite Pos2Nat.inj_xI.
    replace (S (2 * Pos.to_nat q) + k)%nat
      with (S (Pos.to_nat q + (Pos.to_nat q + k))) by lia.
    change (correct n (S (Pos.to_nat q + (Pos.to_nat q + k)))
              (advance n (iterate n q (iterate n q f)))).
    apply advance_correct, IH, IH, H.
  - rewrite Pos2Nat.inj_xO.
    replace (2 * Pos.to_nat q + k)%nat
      with (Pos.to_nat q + (Pos.to_nat q + k))%nat by lia.
    change (correct n (Pos.to_nat q + (Pos.to_nat q + k))%nat (iterate n q (iterate n q f))).
    apply IH, IH, H.
  - rewrite Pos2Nat.inj_1. now apply advance_correct.
Qed.

Definition search (s : state) :=
  iterate (width s) (capacity s) (fun _ _ => false) s [].

Theorem search_spec s : search s = true <-> exists x, accepts s x.
Proof.
  unfold search.
  destruct (iterate_correct _ (capacity s) _ _ (start_correct (width s)))
    as [Sound Complete].
  split.
  - intro H. destruct (Sound s [] H) as [ds P].
    destruct (path_sound _ _ _ P) as [x [_ A]]. now exists x.
  - intros [x A]. destruct (path_complete _ _ A) as [ds D].
    destruct (simple_path _ _ _ D) as [es [P N]].
    apply Complete with es; [exact P| |now rewrite app_nil_r].
    rewrite Nat.add_0_r. now apply path_bound.
Qed.
End AffineGraph.

Definition decide (rs : list row) : bool := AffineGraph.search rs.

Theorem decide_spec rs :
  decide rs = true <-> exists x, Forall (fun r => holds r x) rs.
Proof. exact (AffineGraph.search_spec rs). Qed.
