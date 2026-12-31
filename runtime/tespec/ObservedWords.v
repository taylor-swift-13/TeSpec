(* Reading an initialized contiguous span at a known address fixes part
   of a logical sequence. Neither span has to contain the other in advance. *)
From Coq Require Import ZArith List Lia.
Import ListNotations.

Definition read_agreement {A : Type} (xs ys : list A) :=
  forall i x y, nth_error xs i = Some x -> nth_error ys i = Some y -> x = y.

Lemma agree_heads {A : Type} (x y : A) xs ys :
  read_agreement (x :: xs) (y :: ys) -> x = y /\ read_agreement xs ys.
Proof.
  intro H. split.
  - exact (H O _ _ eq_refl eq_refl).
  - intros i. exact (H (S i)).
Qed.

Theorem same_count_readback {A : Type} (xs ys : list A) :
  read_agreement xs ys -> length xs = length ys -> xs = ys.
Proof.
  revert ys. induction xs as [|x xs IH]; intros [|y ys] H E; try discriminate; auto.
  apply agree_heads in H as [-> H]. f_equal. apply IH; [exact H|now injection E].
Qed.

Theorem delimited_readback {A : Type} (stop : A) xs ys rest :
  read_agreement (xs ++ [stop]) (ys ++ stop :: rest) ->
  ~ In stop xs -> ~ In stop ys -> xs = ys.
Proof.
  revert ys. induction xs as [|x xs IH]; intros [|y ys] H X Y; auto.
  - apply agree_heads in H as [-> _]. exfalso. apply Y. now left.
  - apply agree_heads in H as [<- _]. exfalso. apply X. now left.
  - apply agree_heads in H as [-> H]. f_equal. apply IH; auto; intro C.
    + apply X. now right.
    + apply Y. now right.
Qed.

Lemma avoid_by_index (stop : Z) xs d :
  (forall i : Z, (0 <= i < Z.of_nat (length xs))%Z ->
        nth (Z.to_nat i) xs d <> stop) -> ~ In stop xs.
Proof.
  intros H E. apply In_nth with (d := d) in E as [n [N E]].
  apply (H (Z.of_nat n)); [lia | now rewrite Nat2Z.id].
Qed.

(* The same observer also supports subobjects, with an unrelated suffix
   in the caller's frame. The index in the heap need not start at zero. *)
Definition reads_span {A : Type} (read_at : Z -> option A)
    (base stride : Z) (xs : list A) :=
  forall i x, nth_error xs i = Some x ->
    read_at (base + Z.of_nat i * stride)%Z = Some x.

Theorem common_readback {A : Type} f p w (xs ys : list A) :
  reads_span f p w xs -> reads_span f p w ys -> read_agreement xs ys.
Proof.
  intros X Y i x y H K. specialize (X i x H). specialize (Y i y K). congruence.
Qed.

(* A frontend that observes a typed span supplies the reader. Forget its
   identity and every slot outside the observation before doing arithmetic. *)
Definition compatible_span (p base stride : Z) (xs ys : list Z) : Prop :=
  p = base -> exists f, reads_span f p stride xs /\ reads_span f base stride ys.

Theorem compatible_readback p w xs ys :
  compatible_span p p w xs ys -> read_agreement xs ys.
Proof.
  intro H. destruct (H eq_refl) as [f [X Y]]. eapply common_readback; eauto.
Qed.
