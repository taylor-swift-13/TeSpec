(* Observing a C result by value. The ABI fixes an ordered list of
   relative scalar slots. A private copy has no observable identity.
   Values, including pointers in fields, are kept verbatim. *)
From Coq Require Import ZArith List Sorting.Permutation Lia.
Require Import CallEffects.
Import ListNotations.
Open Scope Z_scope.
Set Implicit Arguments.

Definition locate (b : Z) (s : slot) := Slot (b + base s) (kind s).
Definition contents (b : Z) (v : list (slot * Z)) : heap :=
  map (fun p => Cell (locate b (fst p)) (Some (snd p))) v.
Definition at_slot (s : slot) (c : cell) : bool :=
  if slot_dec s (loc c) then true else false.

(* Reading one field removes exactly that cell from a disposable heap.
   An undefined or wrongly typed field cannot supply a scalar value. *)
Fixpoint project (b : Z) (shape : list slot) (h : heap)
  : option (list (slot * Z) * heap) :=
  match shape with
  | [] => Some ([], h)
  | s :: t =>
      match find (at_slot (locate b s)) h with
      | Some c =>
          match data c, take c h with
          | Some x, Some rest =>
              match project b t rest with
              | Some (xs,f) => Some ((s,x)::xs,f)
              | None => None
              end
          | _, _ => None
          end
      | None => None
      end
  end.

Lemma slot_found s c : at_slot s c = true <-> s = loc c.
Proof. unfold at_slot. destruct (slot_dec s (loc c)); intuition discriminate. Qed.

Lemma slot_determines_cell n h x y :
  legal n h -> In x h -> In y h -> loc x = loc y -> x = y.
Proof.
  induction h as [|z h IH]; simpl; [tauto|].
  intros [A [D L]] [<-|X] [<-|Y] E; [reflexivity| | |eauto].
  - specialize (D y Y). unfold apart, stop, start in D.
    unfold address_ok, stop, start in A. rewrite <- E in D. lia.
  - specialize (D x X). unfold apart, stop, start in D.
    unfold address_ok, stop, start in A. rewrite E in D. lia.
Qed.

Lemma find_slot_exact n h c :
  legal n h -> In c h -> find (at_slot (loc c)) h = Some c.
Proof.
  intros L I. destruct (find (at_slot (loc c)) h) as [x|] eqn:E.
  - apply find_some in E as [J K]. apply slot_found in K.
    replace x with c by (eapply slot_determines_cell; eauto). reflexivity.
  - apply find_none with (x := c) in E; auto.
    assert (T : at_slot (loc c) c = true) by (apply slot_found; reflexivity).
    congruence.
Qed.

Theorem project_sound b shape h v f :
  project b shape h = Some (v,f) ->
  map fst v = shape /\ Permutation h (contents b v ++ f).
Proof.
  revert h v. induction shape as [|s t IH]; intros h v; simpl.
  - intros E. inversion E. subst. split; reflexivity.
  - destruct (find _ h) as [[l [x|]]|] eqn:E; try discriminate.
    simpl. destruct (take _ h) as [rest|] eqn:T; [|discriminate].
    destruct (project b t rest) as [[xs k]|] eqn:P; [|discriminate].
    intros R. inversion R; subst v k. destruct (IH _ _ P) as [S U].
    apply find_some in E as [_ K]. apply slot_found in K. simpl in K. subst l.
    split; [simpl; now rewrite S|].
    eapply Permutation_trans; [apply take_sound; exact T|]. now apply perm_skip.
Qed.

Theorem project_complete n b v h f :
  legal n h -> Permutation h (contents b v ++ f) ->
  exists k, project b (map fst v) h = Some (v,k) /\ Permutation f k.
Proof.
  revert h. induction v as [|[s x] v IH]; intros h L P; simpl in *.
  - exists h. split; [reflexivity|now symmetry].
  - pose (c := Cell (locate b s) (Some x)).
    assert (I : In c h).
    { eapply Permutation_in; [apply Permutation_sym; exact P|]. now left. }
    pose proof (@find_slot_exact n h c L I) as E.
    change (find (at_slot (locate b s)) h = Some c) in E.
    rewrite E. destruct (@take_exists c h I) as [rest T].
    change (data c) with (Some x). rewrite T.
    pose proof (@take_sound c h rest T) as U.
    assert (Q : Permutation rest (contents b v ++ f)).
    { apply Permutation_cons_inv with c. etransitivity; [symmetry; exact U|exact P]. }
    pose proof (@legal_perm n h (c::rest) U L) as [_ [_ R]].
    destruct (IH _ R Q) as [k [K F]]. exists k. rewrite K. auto.
Qed.

(* This equivalence is relative to a legal ABI realization. It does
   not identify heaps by a global renaming of concrete C addresses. *)
Theorem project_exact n b shape h v f :
  legal n h ->
  ((exists k, project b shape h = Some (v,k) /\ Permutation f k) <->
   (map fst v = shape /\ Permutation h (contents b v ++ f))).
Proof.
  intros L. split.
  - intros [k [E P]]. destruct (@project_sound b shape h v k E) as [S R].
    split; [exact S|]. etransitivity; [exact R|].
    apply Permutation_app_head. now symmetry.
  - intros [<- P]. eapply project_complete; eauto.
Qed.

Theorem private_copy_invariance n b b' shape h h' v f :
  project b shape h = Some (v,f) ->
  legal n h' -> Permutation h' (contents b' v ++ f) ->
  exists k, project b' shape h' = Some (v,k) /\ Permutation f k.
Proof.
  intros E L P. apply (proj2 (@project_exact n b' shape h' v f L)).
  split; [eapply project_sound; eauto|exact P].
Qed.
