(* Find a missing index in a finite collection of typed resources.
   Repeated payloads, addresses and whole occurrences are permitted. *)
From Coq Require Import List ZArith Lia Sorting.Permutation.
Import ListNotations.
Local Open Scope Z_scope.

Section IndexedObservations.
  Context {T V : Type}.
  Variables (tag_eq : forall a b : T, {a = b} + {a <> b})
            (val_eq : forall a b : V, {a = b} + {a <> b}).
  Variables (tag : T) (base stride : Z) (value : V).
  Hypothesis positive : 0 < stride.

  Local Notation slot := ((T * Z) * V)%type.
  Definition indexed_slot i : slot := ((tag, base + stride * i), value).

  (* An integer quotient proposes a location. Multiplying back rejects
     gaps, including addresses below the base that round down. *)
  Definition index_at (s : slot) : list Z :=
    let '((t,a),v) := s in
    if tag_eq t tag then
      if val_eq v value then
        let i := (a - base) / stride in
        if Z.eqb (base + stride * i) a then [i] else []
      else []
    else [].

  Lemma index_at_exact s i : In i (index_at s) <-> s = indexed_slot i.
  Proof.
    destruct s as [[t a] v]. unfold index_at, indexed_slot.
    destruct (tag_eq t tag) as [->|]; [|split; [contradiction|congruence]].
    destruct (val_eq v value) as [->|]; [|split; [contradiction|congruence]].
    split.
    - destruct (Z.eqb_spec (base + stride * ((a - base) / stride)) a) as [E|E].
      + intros [<-|[]]. now rewrite E.
      + contradiction.
    - intros [= ->]. rewrite Z.add_simpl_l, (Z.mul_comm stride i), Z.div_mul by lia.
      rewrite Z.mul_comm, Z.eqb_refl. now left.
  Qed.

  (* The suffix is available immediately. A later trial retains this
     occurrence, so only the selected one is consumed. *)
  Fixpoint indexed_trials (h : list slot) : list (Z * list slot) :=
    match h with
    | [] => []
    | c :: t => map (fun i => (i,t)) (index_at c) ++
                map (fun p => (fst p,c :: snd p)) (indexed_trials t)
    end.

  Lemma trial_indices h : map fst (indexed_trials h) = flat_map index_at h.
  Proof.
    induction h as [|c h IH]; [reflexivity|].
    cbn [indexed_trials flat_map]. now rewrite map_app, !map_map, map_id, <- IH.
  Qed.

  Lemma trial_occurrence h i f :
    In (i,f) (indexed_trials h) <->
    exists l r, h = l ++ indexed_slot i :: r /\ f = l ++ r.
  Proof.
    revert f. induction h as [|c h IH]; intro f.
    - split; [contradiction|intros ([|x l] & r & H & _); discriminate].
    - cbn [indexed_trials]. rewrite in_app_iff, !in_map_iff. split.
      + intros [(j & E & I)|([j u] & E & I)]; inversion E; subst.
        * apply index_at_exact in I. subst c. now exists [], f.
        * apply IH in I as (l & r & -> & ->). now exists (c :: l), r.
      + intros ([|x l] & r & E & ->); inversion E; subst.
        * left. exists i. split; [reflexivity|now apply index_at_exact].
        * right. exists (i,l ++ r). split; [reflexivity|apply IH; now exists l, r].
  Qed.

  Variables (G : Z -> Prop) (R : Z -> list slot -> Prop).
  Definition indexed_search h :=
    Exists (fun p => G (fst p) /\ R (fst p) (snd p)) (indexed_trials h).

  Theorem indexed_ordered_exact h :
    indexed_search h <->
    exists i l r, h = l ++ indexed_slot i :: r /\ G i /\ R i (l ++ r).
  Proof.
    unfold indexed_search. rewrite Exists_exists. split.
    - intros ([i f] & I & D & E). apply trial_occurrence in I as (l & r & H & ->).
      now exists i, l, r.
    - intros (i & l & r & H & D & E). exists (i,l ++ r).
      split; [apply trial_occurrence; now exists l, r|now split].
  Qed.

  Theorem indexed_observations_exact h
      (stable : forall i f g, Permutation f g -> R i f -> R i g) :
    indexed_search h <->
    exists i f, Permutation h (indexed_slot i :: f) /\ G i /\ R i f.
  Proof.
    rewrite indexed_ordered_exact. split.
    - intros (i & l & r & -> & D & E). exists i, (l ++ r).
      split; [symmetry; apply Permutation_cons_app; reflexivity|now split].
    - intros (i & f & P & D & E). destruct (Permutation_vs_cons_inv P) as (l & r & ->).
      symmetry in P. apply Permutation_cons_app_inv in P.
      exists i, l, r. split; [reflexivity|]. split; [exact D|exact (stable i f _ P E)].
  Qed.
End IndexedObservations.

Example indexed_repetitions :
  let h := [((1,8),3); ((1,9),3); ((2,10),3); ((1,10),4);
            ((1,14),3); ((1,14),3)] in
  map fst (indexed_trials Z.eq_dec Z.eq_dec 1 10 2 3 h) = [-1;2;2].
Proof. reflexivity. Qed.
