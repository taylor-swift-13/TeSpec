From Coq Require Import List Bool ZArith Lia.
Require Import QCPSpatial.
Import ListNotations.
Local Open Scope Z_scope.

(* One boundary, before any mutation.  A load needs a defined byte.
   A write or ownership transfer needs the slot, irrespective of its value.
   Storage is taken only from the available subheap, never fabricated. *)
Module Grants.
Definition demand := (Z * bool)%type.
Definition below (b f : heap) :=
  forall p v, b p = Some v -> f p = Some v.

Definition admit (read : bool) (x : option Z) :=
  match x with
  | None => false
  | Some v => negb read || ((0 <=? v) && (v <? 256))
  end.

Definition check (h b : heap) (q : demand) :=
  let '(p, read) := q in
  admit read (match h p with Some v => Some v | None => b p end).
Definition supplies h b (ds : list demand) :=
  forall q, In q ds -> check h b q = true.

(* Group repeated and overlapping demands by address. *)
Definition take_bytes (f : heap) (ds : list demand) : heap :=
  fun p => if existsb (fun q => Z.eqb (fst q) p) ds then f p else None.

Definition obstruction h f ds :=
  find (fun q => negb (check h f q)) ds.

Lemma restriction f ds : below (take_bytes f ds) f.
Proof.
  intros p v. unfold take_bytes. destruct existsb; congruence.
Qed.

Lemma taken f ds p r :
  In (p,r) ds -> take_bytes f ds p = f p.
Proof.
  intro I. unfold take_bytes.
  assert (E:existsb (fun q => Z.eqb (fst q) p) ds = true).
  { apply existsb_exists. exists (p,r). split; [assumption|apply Z.eqb_refl]. }
  now rewrite E.
Qed.

Lemma keep_byte h b f q :
  below b f -> check h b q = true -> check h f q = true.
Proof.
  destruct q as [p r]. intros B. unfold check.
  destruct (h p); [trivial|].
  destruct (b p) eqn:E; [now rewrite (B p _ E)|discriminate].
Qed.

Lemma least_bytes h f b ds :
  disjoint h f -> below b f -> supplies h b ds -> below (take_bytes f ds) b.
Proof.
  intros D B S p v. unfold take_bytes.
  destruct existsb eqn:E; [|discriminate]. intros F.
  apply existsb_exists in E. destruct E as ([a r] & I & Eq).
  cbn in Eq. apply Z.eqb_eq in Eq. subst a.
  specialize (S _ I). unfold check in S.
  destruct (h p) eqn:H; [exfalso; eapply D; eauto|].
  destruct (b p) eqn:C; [specialize (B _ _ C); congruence|discriminate].
Qed.

Lemma obstruction_free h f ds :
  obstruction h f ds = None <-> supplies h f ds.
Proof.
  unfold obstruction, supplies. induction ds as [|q qs IH]; simpl.
  - split; auto.
  - destruct (check h f q) eqn:E; simpl.
    + rewrite IH. split.
      * intros S x [<-|I]; auto.
      * intros S x I. apply S. now right.
    + split; [discriminate|]. intro S. specialize (S q (or_introl eq_refl)). congruence.
Qed.

(* The positive and negative answers quantify over exactly the same
   possible grants. In particular, the failure witness refutes every split. *)
Theorem sharp_boundary h f ds :
  disjoint h f ->
  match obstruction h f ds with
  | None =>
      below (take_bytes f ds) f /\
      forall b, below b f -> (supplies h b ds <-> below (take_bytes f ds) b)
  | Some q =>
      In q ds /\ forall b, below b f -> check h b q = false
  end.
Proof.
  intro D. destruct (obstruction h f ds) as [[p r]|] eqn:E.
  - apply find_some in E. destruct E as [I A]. apply negb_true_iff in A.
    split; [exact I|]. intros b B. destruct (check h b (p,r)) eqn:T; [|reflexivity].
    apply (keep_byte h b f _ B) in T. congruence.
  - apply obstruction_free in E. split; [apply restriction|].
    intros b B. split; [apply least_bytes; assumption|].
    intros Incl [p r] I. apply (keep_byte h _ _ _ Incl).
    specialize (E _ I). unfold check in *. now rewrite (taken _ _ _ _ I).
Qed.

(* No equality of functions or uniqueness of a physical partition is assumed. *)
Theorem take_union f xs ys :
  union (take_bytes f xs) (take_bytes f ys) (take_bytes f (xs ++ ys)).
Proof.
  intros p v. unfold take_bytes, demand in *. rewrite existsb_app.
  destruct (existsb _ xs), (existsb _ ys); simpl; intuition congruence.
Qed.

Theorem owned_failure h p v r :
  h p = Some v -> admit r (Some v) = false ->
  forall b, check h b (p,r) = false.
Proof. intros H A b. unfold check. now rewrite H. Qed.
End Grants.
