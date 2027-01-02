(* A ledger belongs to one execution arm. The input contains one receipt per
   completed admission or positive batch, with the whole batch time including
   its internal retries. Splitting a batch's allowance creates no new grant.
   Receipt identities and elapsed ticks come from the runner. *)
From Coq Require Import List ZArith Lia Bool Sorting.Permutation Sorting.Sorted.
Import ListNotations.
Local Open Scope Z_scope.

Inductive credit_source := AdmissionBill (id : nat) | PositiveBill (id : nat).
Record credit_bill := {
  credit_origin : credit_source;
  credit_grant : Z;
  credit_elapsed : Z;
  credit_earned : bool
}.
Record credit_account := {
  credit_receipts : list credit_bill;
  credit_unique : NoDup (map credit_origin credit_receipts)
}.
Record credit_attempt := {
  credit_call : nat;
  credit_groups : Z;
  credit_reserved : Z;
  credit_used : Z
}.

Definition credit_sum {A} (f : A -> Z) :=
  fold_right (fun x b => f x + b) 0.

Lemma credit_sum_map {A B} (f : B -> Z) (g : A -> B) xs :
  credit_sum f (map g xs) = credit_sum (fun x => f (g x)) xs.
Proof. unfold credit_sum. induction xs; simpl; congruence. Qed.

Lemma credit_reorder {A} (f : A -> Z) xs ys :
  Permutation xs ys -> credit_sum f xs = credit_sum f ys.
Proof. induction 1; unfold credit_sum in *; simpl in *; lia. Qed.

Section Ledger.
Variable u : Z. (* ticks per unit of credit *)
Hypothesis unit_positive : 0 < u.

(* Floor the signed refund. A one-tick overrun incurs a full unit of debt. *)
Definition credit_refund r t := (r * u - t) / u.
Definition credit_charge t := - ((- t) / u).

Lemma credit_rounding r t :
  credit_refund r t = r - credit_charge t /\
  (credit_charge t - 1) * u < t <= credit_charge t * u.
Proof.
  pose proof (Z.div_mod (- t) u ltac:(lia)).
  pose proof (Z.mod_pos_bound (- t) u unit_positive).
  unfold credit_refund, credit_charge. split; [|nia].
  symmetry. apply Z.div_unique with (r := (- t) mod u); [left; assumption|nia].
Qed.

(* Incomplete work forfeits a positive refund but never its debt. *)
Definition credit_saved x :=
  let r := credit_refund (credit_grant x) (credit_elapsed x) in
  if credit_earned x then r else Z.min 0 r.
Definition credit_unused x :=
  let r := credit_refund (credit_grant x) (credit_elapsed x) in
  if credit_earned x then 0 else Z.max 0 r.
Definition credit_initial := credit_sum credit_saved.
Definition credit_forfeited := credit_sum credit_unused.
Definition credit_first := credit_sum (fun x => credit_charge (credit_elapsed x)).
Definition credit_retries xs := credit_sum credit_charge (map credit_used xs).

Lemma credit_discard bills : 0 <= credit_forfeited bills.
Proof.
  unfold credit_forfeited, credit_sum. induction bills as [|x xs IH]; simpl; [lia|].
  unfold credit_unused at 1. destruct (credit_earned x); lia.
Qed.

Lemma credit_opening bills :
  credit_initial bills + credit_first bills + credit_forfeited bills =
    credit_sum credit_grant bills.
Proof.
  unfold credit_initial, credit_first, credit_forfeited, credit_sum.
  induction bills as [|x xs IH]; simpl; [lia|].
  unfold credit_saved at 1, credit_unused at 1.
  rewrite (proj1 (credit_rounding _ _)). destruct (credit_earned x); lia.
Qed.

Variables cap threshold : Z.
Hypothesis cap_nonnegative : 0 <= cap.
Hypothesis threshold_positive : 0 < threshold.

Definition credit_share b k := Z.min cap (Z.max 0 b / k).
Definition credit_reserve b k :=
  if (0 <? k) && (threshold <=? credit_share b k)
  then k * credit_share b k else 0.

Lemma credit_admission b k :
  0 < credit_reserve b k <-> 0 < k /\ threshold <= cap /\ k * threshold <= b.
Proof.
  unfold credit_reserve.
  destruct ((0 <? k) && (threshold <=? credit_share b k))%bool eqn:E.
  - apply Bool.andb_true_iff in E as [P Q]. apply Z.ltb_lt in P. apply Z.leb_le in Q.
    unfold credit_share in *. pose proof (Z.mul_div_le (Z.max 0 b) k P).
    rewrite Z.min_glb_iff in Q. split; intros; nia.
  - split; [lia|]. intros (P & M & H).
    assert (L : threshold <= credit_share b k).
    { unfold credit_share. apply Z.min_glb; [assumption|].
      apply Z.div_le_lower_bound; lia. }
    apply Z.leb_le in L. apply Z.ltb_lt in P. rewrite P, L in E. discriminate.
Qed.

Lemma credit_no_overdraft b k :
  0 < credit_reserve b k ->
  credit_reserve b k <= b /\ credit_reserve b k <= k * cap.
Proof.
  intro H. pose proof (proj1 (credit_admission b k) H) as (P & M & L).
  unfold credit_reserve in *. destruct (_ && _)%bool; [|lia].
  unfold credit_share. rewrite Z.max_r by nia.
  pose proof (Z.mul_div_le b k P). split; nia.
Qed.

(* k counts the independently timed batches after subdivision. A
   subdivision at the full limit is possible exactly at this balance. *)
Theorem credit_full_batches b k :
  0 < k -> threshold <= cap ->
  (credit_reserve b k = k * cap <-> k * cap <= b).
Proof.
  intros K T. split.
  - intro H. pose proof (credit_no_overdraft b k ltac:(rewrite H; nia)). lia.
  - intros F.
    assert (S : credit_share b k = cap).
    { unfold credit_share. apply Z.min_l. apply Z.div_le_lower_bound; nia. }
    unfold credit_reserve. rewrite S, (proj2 (Z.ltb_lt _ _) K),
      (proj2 (Z.leb_le _ _) T). reflexivity.
Qed.

(* The trace lists only launches. A skipped candidate incurs no cost.
   Every launch reserves all remaining groups of one call at once. *)
Inductive credit_run : Z -> list credit_attempt -> Z -> Prop :=
| CreditStop b : credit_run b [] b
| CreditStart b a rest final :
    ~ In (credit_call a) (map credit_call rest) ->
    credit_reserved a = credit_reserve b (credit_groups a) ->
    0 < credit_reserved a -> 0 <= credit_used a ->
    credit_run (b - credit_reserved a +
                credit_refund (credit_reserved a) (credit_used a)) rest final ->
    credit_run b (a :: rest) final.

Lemma credit_once b attempts final :
  credit_run b attempts final -> NoDup (map credit_call attempts).
Proof. induction 1; cbn; constructor; assumption. Qed.

Lemma credit_settlement b attempts final :
  credit_run b attempts final -> final + credit_retries attempts = b.
Proof.
  unfold credit_retries, credit_sum. induction 1; simpl; [lia|].
  rewrite (proj1 (credit_rounding _ _)) in IHcredit_run. lia.
Qed.

(* Order can affect which calls run. Every legal ordering preserves
   the same accounting identity, even in the presence of overruns. *)
Theorem credit_conservation bills attempts final :
  credit_run (credit_initial bills) attempts final ->
  final + credit_first bills + credit_retries attempts + credit_forfeited bills =
    credit_sum credit_grant bills.
Proof.
  intro H. pose proof (credit_opening bills).
  pose proof (credit_settlement _ _ _ H). lia.
Qed.

(* Reservations may change with the ordering. Only the multiset of actual
   charges must stay fixed to recover the same closing balance. *)
Theorem credit_order_independent bills bills' xs ys b c :
  Permutation bills bills' ->
  Permutation (map credit_used xs) (map credit_used ys) ->
  credit_run (credit_initial bills) xs b ->
  credit_run (credit_initial bills') ys c -> b = c.
Proof.
  intros P Q X Y. apply credit_settlement in X, Y.
  unfold credit_initial, credit_retries in *.
  rewrite (credit_reorder _ _ _ P) in X.
  pose proof (credit_reorder credit_charge _ _ Q) as E.
  lia.
Qed.

Lemma credit_solvent b attempts final :
  credit_run b attempts final -> 0 <= b ->
  Forall (fun a => credit_used a <= credit_reserved a * u) attempts ->
  0 <= final.
Proof.
  induction 1 as [|b a rest final fresh eq pos used run IH]; intros B bound; [lia|].
  inversion bound; subst. apply IH; [|assumption].
  rewrite eq in pos. pose proof (credit_no_overdraft b (credit_groups a) pos) as [ok _].
  unfold credit_refund. apply Z.add_nonneg_nonneg; [lia|].
  apply Z.div_pos; lia.
Qed.

Lemma credit_ticks_bound {A} (f : A -> Z) xs :
  credit_sum f xs <= credit_sum (fun x => credit_charge (f x)) xs * u.
Proof.
  unfold credit_sum. induction xs as [|x xs IH]; simpl; [lia|].
  pose proof (credit_rounding 0 (f x)). nia.
Qed.

(* This post hoc check tolerates overruns. All its terms appear in the
   account, even when only millisecond ceilings survive serialization. *)
Theorem credit_after_settlement bills attempts final :
  credit_run (credit_initial bills) attempts final ->
  0 <= final + credit_forfeited bills ->
  credit_sum credit_elapsed bills + credit_sum credit_used attempts <=
    credit_sum credit_grant bills * u.
Proof.
  intros run remaining.
  pose proof (credit_conservation _ _ _ run).
  pose proof (credit_ticks_bound credit_elapsed bills).
  pose proof (credit_ticks_bound credit_used attempts).
  unfold credit_first, credit_retries in *. rewrite credit_sum_map in *. nia.
Qed.

Theorem credit_within_authorization (ledger : credit_account) attempts final :
  let bills := credit_receipts ledger in
  Forall (fun a => 0 <= credit_elapsed a <= credit_grant a * u) bills ->
  credit_run (credit_initial bills) attempts final ->
  Forall (fun a => credit_used a <= credit_reserved a * u) attempts ->
  credit_sum credit_elapsed bills + credit_sum credit_used attempts <=
    credit_sum credit_grant bills * u.
Proof.
  intros bills bounds run limits.
  assert (B : 0 <= credit_initial bills).
  { clear run. unfold credit_initial, credit_sum.
    induction bounds; simpl; [lia|].
    apply Z.add_nonneg_nonneg; [|assumption].
    unfold credit_saved. destruct (credit_earned x); [|apply Z.min_glb; [lia|]];
    unfold credit_refund; apply Z.div_pos; lia. }
  pose proof (credit_solvent _ _ _ run B limits).
  apply (credit_after_settlement _ _ _ run).
  pose proof (credit_discard bills). lia.
Qed.
End Ledger.

(* Static comparison only. Each candidate costs one threshold unit per
   remaining group. Choosing a sublist preserves multiplicity, even when
   distinct calls have the same price. This says nothing about how many
   proofs succeed or about the variable shares used by credit_run. *)
Local Open Scope nat_scope.

Inductive credit_selection : list nat -> list nat -> Prop :=
| CreditNil : credit_selection [] []
| CreditKeep p xs ys : credit_selection xs ys ->
    credit_selection (p :: xs) (p :: ys)
| CreditDrop p xs ys : credit_selection xs ys ->
    credit_selection xs (p :: ys).

Lemma credit_unpick p xs ys :
  credit_selection (p :: xs) ys -> In p ys /\ credit_selection xs ys.
Proof.
  intro H. remember (p :: xs) as chosen eqn:E.
  induction H; inversion E; subst.
  - split; [now left|now constructor].
  - destruct (IHcredit_selection eq_refl). split; [now right|now constructor].
Qed.

Definition credit_price := fold_right Nat.add 0.
Fixpoint credit_prefix (b : nat) (prices : list nat) :=
  match prices with
  | [] => []
  | p :: ps => if p <=? b then p :: credit_prefix (b - p) ps else []
  end.

Theorem credit_maximum_count prices b :
  StronglySorted Nat.le prices ->
  credit_price (credit_prefix b prices) <= b /\
  forall ys, credit_selection ys prices -> credit_price ys <= b ->
    length ys <= length (credit_prefix b prices).
Proof.
  unfold credit_price. intro S. revert b.
  induction S as [|p ps sorted IH lower]; intros b; simpl.
  - split; [lia|]. intros ys H. inversion H; simpl; lia.
  - destruct (IH (b - p)) as [paid best]. split.
    + destruct (p <=? b) eqn:E; simpl; [apply Nat.leb_le in E|]; lia.
    + intros [|q qs] selected cost; [simpl; lia|].
      assert (L : p <= q /\ credit_selection qs ps).
      { inversion selected; subst.
        - split; [lia|assumption].
        - match goal with H : credit_selection (_ :: _) ps |- _ =>
            apply credit_unpick in H as [member tail] end.
          rewrite Forall_forall in lower. split; [apply lower|]; assumption. }
      simpl in cost. rewrite (proj2 (Nat.leb_le p b) ltac:(lia)). simpl.
      apply le_n_S. apply best; [tauto|lia].
Qed.
