(* Split a symbolic source exhaustively, reconstruct each target uniquely.
   This result concerns a single interpreted VC with a fixed observation per
   source and decidable residual tests. No equality on payloads is required. *)
From Coq Require Import List Sorting.Permutation ZArith Lia Bool.
Require Import BranchProjection.
Import ListNotations.
Set Implicit Arguments.

Module WordVC.
Section Cuts.
  Context {A : Type}.

  (* k separators determine k+1 pieces, possibly empty. *)
  Fixpoint sources (k : nat) (xs : list A) : list (list (list A)) :=
    match k with
    | 0 => [[xs]]
    | S j => flat_map (fun i =>
        map (cons (firstn i xs)) (sources j (skipn i xs)))
        (seq 0 (S (length xs)))
    end.

  Lemma exact_cut (l r : list A) :
      firstn (length l) (l ++ r) = l /\ skipn (length l) (l ++ r) = r.
  Proof.
    induction l as [|a l [H K]]; simpl; auto.
    rewrite H, K. auto.
  Qed.

  Theorem sources_exact k xs vs :
      In vs (sources k xs) <-> length vs = S k /\ concat vs = xs.
  Proof.
    revert xs vs. induction k as [|k IH]; intros xs vs.
    - split.
      + intros [<-|[]]. simpl. now rewrite app_nil_r.
      + destruct vs as [|v [|w rest]]; cbn; try discriminate;
          intros [L E]; try discriminate. rewrite app_nil_r in E. subst. now left.
    - cbn [sources]. rewrite in_flat_map. split.
      + intros [i [_ M]]. apply in_map_iff in M as [ws [<- W]].
        apply IH in W as [L C]. simpl. rewrite L, C, firstn_skipn. auto.
      + destruct vs as [|v vs]; intros [L E]; [discriminate|].
        cbn in L,E. inversion L. subst xs.
        exists (length v). split.
        * rewrite in_seq, length_app. lia.
        * destruct (exact_cut v (concat vs)) as [F B]. rewrite F, B.
          apply in_map. apply IH. auto.
  Qed.

  (* The final piece consumes the remainder. Check signed lengths before
     conversion, so -1 is distinct from the legitimate empty prefix. *)
  Fixpoint decode (widths : list Z) (xs : list A) : option (list (list A)) :=
    match widths with
    | [] => Some [xs]
    | n :: rest =>
        if (0 <=? n)%Z && (n <=? Z.of_nat (length xs))%Z then
          option_map (cons (firstn (Z.to_nat n) xs)) (decode rest (skipn (Z.to_nat n) xs))
        else None
    end.

  Fixpoint agrees (widths : list Z) (parts : list (list A)) : Prop :=
    match widths, parts with
    | [], [_] => True
    | n :: rest, x :: xs => n = Z.of_nat (length x) /\ agrees rest xs
    | _, _ => False
    end.

  Theorem decode_exact widths xs vs :
      decode widths xs = Some vs <-> agrees widths vs /\ concat vs = xs.
  Proof.
    revert xs vs. induction widths as [|n widths IH]; intros xs vs.
    - split.
      + intros E. inversion E; subst. simpl. now rewrite app_nil_r.
      + destruct vs as [|v [|w rest]]; cbn; intros [H E]; try contradiction.
        rewrite app_nil_r in E. now subst.
    - cbn [decode]. split.
      + destruct ((0 <=? n)%Z && (n <=? Z.of_nat (length xs))%Z) eqn:B; try discriminate.
        apply andb_true_iff in B as [P U]. apply Z.leb_le in P,U.
        destruct (decode widths (skipn (Z.to_nat n) xs)) as [tail|] eqn:D; try discriminate.
        intros E. inversion E; subst vs. apply IH in D as [W F].
        cbn [agrees concat]. rewrite F, firstn_skipn, length_firstn.
        rewrite Nat.min_l by lia. repeat split; auto; lia.
      + destruct vs as [|v vs]; cbn [agrees concat]; [tauto|].
        intros [[-> W] <-]. rewrite length_app.
        rewrite (proj2 (Z.leb_le _ _) (Nat2Z.is_nonneg _)).
        rewrite (proj2 (Z.leb_le (Z.of_nat (length v)) (Z.of_nat (length v + length (concat vs)))) ltac:(lia)), Nat2Z.id.
        destruct (exact_cut v (concat vs)) as [F B]. rewrite F, B.
        rewrite (proj2 (IH (concat vs) vs) (conj W eq_refl)). reflexivity.
  Qed.

  Corollary unique_decomposition ws (vs us : list (list A)) :
      agrees ws vs -> agrees ws us -> concat vs = concat us -> vs = us.
  Proof.
    intros V U E.
    pose proof (proj2 (decode_exact ws (concat us) vs) (conj V E)).
    pose proof (proj2 (decode_exact ws (concat us) us) (conj U eq_refl)).
    congruence.
  Qed.
End Cuts.

Section Specialization.
  Context {A B : Type}.
  Variable seed : list A.
  Variable k : nat.
  Variable guard : list (list A) -> bool.
  Variable payload : list (list A) -> list B.
  Variable widths : list (list A) -> list Z.
  Variable residual : list (list A) -> list (list B) -> bool.

  Definition inputs := flat_map (sources k) (arrangements seed).
  Definition source (u : list (list A)) :=
    length u = S k /\ Permutation (concat u) seed.
  Definition target u v :=
    agrees (widths u) v /\ concat v = payload u /\ residual u v = true.
  Definition vc :=
    forall u, source u -> guard u = true -> exists v, target u v.

  Definition check u :=
    if guard u then
      match decode (widths u) (payload u) with
      | Some v => residual u v
      | None => false
      end
    else true.

  Lemma input_cover u : In u inputs <-> source u.
  Proof.
    unfold inputs, source. rewrite in_flat_map. split.
    - intros [xs [P E]]. apply sources_exact in E as [L ->].
      apply enumeration_exact in P. auto.
    - intros [L E]. exists (concat u). rewrite enumeration_exact, sources_exact. auto.
  Qed.

  Lemma branch_exact u : check u = true <-> (guard u = true -> exists v, target u v).
  Proof.
    unfold check, target. destruct (guard u); [|intuition discriminate].
    split.
    - destruct (decode (widths u) (payload u)) as [v|] eqn:E; [|discriminate].
      intros R _. apply decode_exact in E. exists v. tauto.
    - intros H. destruct (H eq_refl) as [v [L [C R]]].
      now rewrite (proj2 (decode_exact _ _ _) (conj L C)).
  Qed.

  Theorem specialization_exact : forallb check inputs = true <-> vc.
  Proof.
    unfold vc. rewrite forallb_forall.
    setoid_rewrite input_cover. now setoid_rewrite branch_exact.
  Qed.

  (* A failed universal check returns an actual admissible source, even
     when the failure is a missing target decomposition. *)
  Definition witness := find (fun u => negb (check u)) inputs.

  Theorem witness_exact :
      match witness with
      | None => vc
      | Some u => source u /\ guard u = true /\ forall v, ~target u v
      end.
  Proof.
    unfold witness. destruct (find _ _) as [u|] eqn:E.
    - apply find_some in E as [I N]. apply input_cover in I.
      apply negb_true_iff in N. split; [exact I|].
      assert (G : guard u = true).
      { unfold check in N. destruct (guard u); congruence. }
      split; [exact G |]. intros v R.
      assert (H : check u = true) by (apply branch_exact; intro; now exists v).
      congruence.
    - apply specialization_exact. apply forallb_forall. intros u I.
      apply negb_false_iff. exact (@find_none _ (fun x => negb (check x)) inputs E u I).
  Qed.
End Specialization.
End WordVC.
