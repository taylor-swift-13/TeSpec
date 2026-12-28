(* A 32-bit target has 2^30 aligned four-byte words.  The resource
   equations that connect these interval facts to QCP are audited separately. *)
From Coq Require Import ZArith Lia List.
Local Open Scope Z_scope.

(* Disjoint d-word records in increasing address order, allowing gaps.
   The occupied interval starts at lo and ends just before hi. *)
Inductive fits (d hi : Z) : Z -> Z -> Prop :=
| empty : forall lo, lo <= hi -> fits d hi lo 0
| next : forall lo p k, lo <= p -> fits d hi (p + d) k -> fits d hi lo (k + 1).

Lemma fits_count : forall d hi lo k, fits d hi lo k -> lo + d * k <= hi.
Proof. intros d hi lo k H. induction H; nia. Qed.

Lemma fits_pack : forall d hi k, 0 <= k -> forall lo,
  lo + d * k <= hi -> fits d hi lo k.
Proof.
  intros d hi k H. replace k with (Z.of_nat (Z.to_nat k)) by lia.
  generalize (Z.to_nat k). intro n. induction n; intros lo Hsize.
  - constructor. nia.
  - rewrite Nat2Z.inj_succ in *. change (fits d hi lo (Z.of_nat n + 1)).
    apply next with (p := lo); [lia | apply IHn; nia].
Qed.

Definition limit : Z := 2^30.

(* Fix a header at [s,s+h). Nodes have nonzero bases. The chosen headers
   leave a prefix too short for even one node. For h = 0 we set s = 1. *)
Definition saturated (s h d k : Z) : Prop :=
  (forall p, 1 <= p -> p + d <= s \/ s + h <= p -> s + h <= p) /\
  fits d limit (s + h) k /\
  (forall j, j > k -> ~ fits d limit (s + h) j).

Lemma saturation : forall s h d k,
  s <= d -> 0 <= k -> 0 < d ->
  s + h + d * k <= limit -> limit < s + h + d * (k + 1) ->
  saturated s h d k.
Proof.
  intros s h d k Hs Hk Hd Hlo Hhi.
  split; [intros; lia | ]. split; [apply fits_pack; auto | ].
  intros j Hj Hf. apply fits_count in Hf. nia.
Qed.

(* Abstract map insertion may change the tree shape. The elements of the
   input are distinct keys. The output only needs to retain those keys and
   contain the new one for the cardinality obstruction to apply. *)
Theorem fresh_key_exceeds_capacity : forall s h d (keys out : list Z) x,
  saturated s h d (Z.of_nat (length keys)) ->
  NoDup keys -> ~ In x keys -> incl keys out -> In x out ->
  ~ fits d limit (s + h) (Z.of_nat (length out)).
Proof.
  intros s h d keys out x [_ [_ Hmax]] Hnd Hfresh Hinc Hin.
  assert (H : (length (x :: keys) <= length out)%nat).
  { apply NoDup_incl_length.
    - constructor; assumption.
    - intros y [<- | Hy]; [assumption | apply Hinc; assumption]. }
  apply Hmax. simpl in H. lia.
Qed.

Theorem saturated_layouts :
  saturated 4 1 5 214748363 /\ saturated 4 1 4 268435454 /\
  saturated 1 0 4 268435455 /\ saturated 3 2 3 357913939 /\
  saturated 2 1 2 536870910 /\ saturated 1 2 2 536870910.
Proof. repeat first [apply saturation; unfold limit; lia | split]. Qed.
