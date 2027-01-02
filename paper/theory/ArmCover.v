(* Sharing complete existential postconditions. Rows carry a precondition
   identity, including the order and types of its universally bound names.
   The interpretation can depend on the valuation and on the entire heap. *)
From Coq Require Import Bool List PeanoNat.
Import ListNotations.

Module ArmSharing.
Section Rules.
Context {K B : Type}.
Definition clause := (K * list B)%type.
Definition roots := list clause.
Definition table := list (K * B).

Definition covers (certs : table) (goals : roots) :=
  forall k arms, In (k,arms) goals ->
    exists b, In b arms /\ In (k,b) certs.

Section Interpretation.
Context {S W : Type}.
Variable P : K -> S -> Prop.
Variable Q : K -> B -> S -> W -> Prop.

Definition checked (certs : table) :=
  forall k b, In (k,b) certs -> forall s, P k s -> exists w, Q k b s w.

Definition closed (goals : roots) :=
  forall k arms, In (k,arms) goals ->
    forall s, P k s -> exists b w, In b arms /\ Q k b s w.

Theorem inject_rows certs goals :
  covers certs goals -> checked certs -> closed goals.
Proof.
  intros C D k arms H s A.
  destruct (C k arms H) as (b & M & V).
  destruct (D k b V s A) as [w Wb].
  exists b,w. now split.
Qed.
End Interpretation.

(* Necessity is for a rule which treats whole arms as opaque. A singleton
   state and singleton witness already distinguish every missing row. *)
Theorem parametric_cover certs goals :
  covers certs goals <->
  forall (P : K -> unit -> Prop) (Q : K -> B -> unit -> unit -> Prop),
    checked P Q certs -> closed P Q goals.
Proof.
  split; [intros C P Q; apply inject_rows, C|].
  intros U k arms H.
  pose proof (U (fun _ _ => True) (fun k b _ _ => In (k,b) certs)) as specialize_all.
  assert (V : @checked unit unit (fun _ _ => True) (fun k b _ _ => In (k,b) certs) certs)
    by (intros i b E s _; now exists tt).
  destruct (specialize_all V k arms H tt I) as (b & w & A & D).
  exists b. now split.
Qed.

Variable same : (K * B) -> (K * B) -> bool.
Hypothesis exact_key : forall x y, same x y = true <-> x = y.

Definition covered (certs : table) (goals : roots) :=
  forallb (fun row =>
    existsb (fun b => existsb (same (fst row,b)) certs) (snd row)) goals.

Theorem cover_reflect certs goals :
  covered certs goals = true <-> covers certs goals.
Proof.
  unfold covered, covers. rewrite forallb_forall. split.
  - intros H k arms M. specialize (H (k, arms) M). cbn in H.
    apply existsb_exists in H. destruct H as (b & A & D).
    apply existsb_exists in D. destruct D as (kb & B0 & E).
    apply exact_key in E. subst kb. now exists b.
  - intros H [k arms] M. cbn.
    destruct (H k arms M) as (b & A & D).
    apply existsb_exists. exists b. split; [assumption|].
    apply existsb_exists. exists (k,b). split; [assumption|].
    apply exact_key. reflexivity.
Qed.

Lemma false_row {X : Type} (f : X -> bool) xs :
  forallb f xs = false -> exists x, In x xs /\ f x = false.
Proof.
  induction xs as [|x xs IH]; cbn; [discriminate|].
  destruct (f x) eqn:E; cbn.
  - intros H. destruct (IH H) as (y & M & F). exists y. auto.
  - intros _. exists x. auto.
Qed.

(* Removing a registered arm loses coverage exactly when its deletion
   leaves a row without a checked arm, even for repeated occurrences. *)
Definition drop (p : K * B) (certs : table) :=
  filter (fun x => negb (same p x)) certs.

Theorem essential certs goals p :
  covered (drop p certs) goals = false <->
  exists k bs, In (k,bs) goals /\
    forall b, In b bs -> In (k,b) certs -> p = (k,b).
Proof.
  split.
  - unfold covered. intro H.
    apply false_row in H. destruct H as ([k bs] & E & A). cbn in A.
    exists k,bs. split; [assumption|].
    intros b M D. destruct (same p (k,b)) eqn:S; [now apply exact_key|].
    assert (Z : existsb (fun b => existsb (same (k,b)) (drop p certs)) bs = true).
    { apply existsb_exists. exists b. split; [assumption|].
      apply existsb_exists. exists (k,b). split; [|apply exact_key; reflexivity].
      unfold drop. rewrite filter_In, S. now split. }
    congruence.
  - intros (k & bs & H & A).
    destruct (covered (drop p certs) goals) eqn:E; [|reflexivity].
    apply cover_reflect in E. destruct (E k bs H) as (b & M & D).
    unfold drop in D. rewrite filter_In in D. destruct D as [F N].
    specialize (A b M F). apply exact_key in A. rewrite A in N. discriminate.
Qed.
End Rules.

(* A valid disjunction need not have any globally sufficient arm. *)
Example state_dependent :
  let P := fun (_ : unit) (_ : bool) => True in
  let Q := fun (_ : unit) (b s : bool) (_ : unit) => b = s in
  let goals := [(tt,[true;false])] in
  closed P Q goals /\ ~ exists certs, checked P Q certs /\ covers certs goals.
Proof.
  cbn. split.
  - intros k arms [E|[]] s _. inversion E; subst.
    exists s,tt. destruct s; cbn; auto.
  - intros (cs & H & C).
    destruct (C tt [true;false] (or_introl eq_refl)) as (b & _ & M).
    destruct (H tt b M (negb b) I) as [_ E]. destruct b; discriminate.
Qed.
End ArmSharing.
