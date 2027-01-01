(* An ordered row contains the alternative patterns and context positions
   tried at one depth. Distinct patterns can select the same resource.
   Tickets identify positions, including their side and kind. *)
From Coq Require Import List PeanoNat Bool Sorting.Permutation.
Import ListNotations.

Module PatternDFS.
Section Machine.
  Context {Candidate Value Test : Type}.
  Variable ticket : Candidate -> nat.
  Definition store := (list (nat * Value) * list Test)%type.
  Definition unique (s : store) := NoDup (map fst (fst s)).
  Definition same (s t : store) :=
    Permutation (fst s) (fst t) /\ snd s = snd t /\ unique s.

  (* A physical copy reinserts each entry at the head. Matchers and guards
     read through their finitely many keys, never by allocation order. *)
  Definition clone (s : store) : store := (rev (fst s), snd s).
  Variable keys : list nat.
  Definition lookup k (xs : list (nat * Value)) :=
    find (fun p => Nat.eqb k (fst p)) xs.
  Definition view := (list (option (nat * Value)) * list Test)%type.
  Definition read (s : store) : view :=
    (map (fun k => lookup k (fst s)) keys, snd s).

  Lemma lookup_order k xs ys : Permutation xs ys -> NoDup (map fst xs) ->
      lookup k xs = lookup k ys.
  Proof.
    unfold lookup. induction 1 as [|x xs ys P IH|x y xs|xs ys zs P IH Q J]; intro D.
    - reflexivity.
    - inversion D; simpl. destruct (k =? fst x); auto.
    - inversion D as [|? ? N _]; subst. simpl.
      destruct (k =? fst x) eqn:X, (k =? fst y) eqn:Y; try reflexivity.
      apply Nat.eqb_eq in X, Y. exfalso. apply N. left. congruence.
    - rewrite IH by assumption. apply J. eapply Permutation_NoDup; [apply Permutation_map; exact P|exact D].
  Qed.

  Lemma read_same s t : same s t -> read s = read t.
  Proof.
    intros (P & E & U). unfold read. rewrite E. f_equal. apply map_ext.
    intro k. now apply lookup_order.
  Qed.

  Lemma clone_same s t : same s t -> same (clone s) t.
  Proof.
    intros (P & E & U). unfold same, unique, clone in *. simpl.
    split; [etransitivity; [symmetry; apply Permutation_rev|exact P]|].
    split; [exact E|]. rewrite map_rev. now apply NoDup_rev.
  Qed.

  (* Both successful and rejected attempts may have inserted entries and
     deferred equations. None denotes the final type-inference pass. *)
  Variable delta : option Candidate -> view -> store.
  Variable matched : option Candidate -> view -> bool.
  Definition push (d s : store) : store := (fst d ++ fst s, snd d ++ snd s).
  Definition step c s := push (delta c (read s)) s.
  (* Repeated pattern variables can constrain a binding. A binding already
     present must never be overwritten, even on a path that will fail. *)
  Hypothesis fresh : forall c s, unique s -> unique (step c s).

  Lemma same_store s : unique s -> same s s.
  Proof. intro U. exact (conj (Permutation_refl _) (conj eq_refl U)). Qed.

  Lemma step_same c s t : same s t -> same (step c s) (step c t).
  Proof.
    intro A. split; [|split].
    - unfold step, push. simpl. rewrite (read_same _ _ A).
      apply Permutation_app_head. exact (proj1 A).
    - unfold step, push. simpl. now rewrite (read_same _ _ A), (proj1 (proj2 A)).
    - apply fresh. exact (proj2 (proj2 A)).
  Qed.

  (* List lengths are abstract head marks. Rewind has only those two
     numbers and the current store, never a copy of either old list. *)
  Definition mark (s : store) := (length (fst s), length (snd s)).
  Definition pop {A} n (xs : list A) := skipn (length xs - n) xs.
  Definition rewind (m : nat * nat) (s : store) : store :=
    (pop (fst m) (fst s), pop (snd m) (snd s)).

  Lemma undo s d : rewind (mark s) (push d s) = s.
  Proof.
    destruct s as [bs qs]. unfold rewind, mark, pop, push. simpl.
    now rewrite !length_app, !Nat.add_sub, !skipn_app, !skipn_all, !Nat.sub_diag.
  Qed.

  Variable discharge : view -> Test -> bool.
  Variable side : view -> bool.
  Definition valid (v : view) := forallb (discharge v) (snd v) && side v.
  Definition witness := (list Candidate * view)%type.
  Definition busy (c : Candidate) (p : list Candidate) :=
    in_dec Nat.eq_dec (ticket c) (map ticket p).
  Definition accept s t := matched None (read s) && valid (read t).

  (* The reference semantics enumerates all witnesses in depth-first order.
     A rejected copy is discarded. The trail is stored newest choice first. *)
  Fixpoint copies (rows : list (list Candidate)) p s : list witness :=
    match rows with
    | [] => let t := step None s in if accept s t then [(p, read t)] else []
    | xs :: rest =>
      flat_map (fun c =>
        if busy c p then [] else
        let t := clone s in
        if matched (Some c) (read t)
        then copies rest (c :: p) (step (Some c) t) else []) xs
    end.

  (* A hit returns its witness immediately. A miss exposes the actual store
     at failure. The caller must rewind that store before trying a sibling. *)
  Definition reply := (witness + store)%type.
  Fixpoint scan (next : list Candidate -> store -> reply) m p xs s : reply :=
    match xs with
    | [] => inr s
    | c :: cs =>
      if busy c p then scan next m p cs s else
      let t := step (Some c) s in
      let r := if matched (Some c) (read s) then next (c :: p) t else inr t in
      match r with
      | inl w => inl w
      | inr u => scan next m p cs (rewind m u)
      end
    end.

  Fixpoint machine (rows : list (list Candidate)) p s : reply :=
    match rows with
    | [] => let t := step None s in
            if accept s t then inl (p, read (clone t)) else inr t
    | xs :: rest => scan (machine rest) (mark s) p xs s
    end.

  Definition failed (rows : list (list Candidate)) s :=
    match rows with [] => step None s | _ => s end.
  Definition first (ws : list witness) (s : store) : reply :=
    match ws with [] => inr s | w :: _ => inl w end.

  Lemma undo_child rows c s :
    rewind (mark s) (failed rows (step c s)) = s.
  Proof.
    destruct rows; [|apply undo].
    cbn [failed]. unfold step.
    match goal with |- rewind _ (push ?d (push ?e _)) = _ =>
      replace (push d (push e s)) with (push (push d e) s)
        by (unfold push; simpl; now rewrite !app_assoc)
    end. apply undo.
  Qed.

  Theorem dfs_simulation rows p s t : same s t ->
    machine rows p t = first (copies rows p s) (failed rows t).
  Proof.
    revert p s t. induction rows as [|xs rest IH]; intros p s t E.
    - cbn [machine copies]. unfold accept.
      pose proof (step_same None s t E) as D.
      assert (C : read (clone (step None t)) = read (step None s)).
      { apply read_same, clone_same. destruct D as [P [B U]].
        split; [now symmetry|]. split; [now symmetry|].
        eapply Permutation_NoDup; [apply Permutation_map; exact P|exact U]. }
      rewrite C, (read_same _ _ E), (read_same _ _ D).
      destruct (matched None (read t) && valid (read (step None t))); reflexivity.
    - cbn [machine copies failed].
      induction xs as [|c xs J]; [reflexivity|].
      cbn [scan flat_map]. destruct (busy c p); [exact J|].
      pose proof (clone_same _ _ E) as D.
      rewrite (read_same _ _ D) at 1. destruct (matched (Some c) (read t)).
      + rewrite (IH _ _ _ (step_same (Some c) _ _ D)).
        destruct (copies rest (c :: p) (step (Some c) (clone s))) as [|w ws].
        * cbn [first app]. rewrite undo_child. exact J.
        * reflexivity.
      + cbn [app]. unfold step at 1. rewrite undo. exact J.
  Qed.

  (* Only a failing leaf may return with uncommitted writes. For any row
     of alternatives, exhaustion restores both lists exactly. *)
  Corollary failed_frame xs rows p s u : unique s ->
    machine (xs :: rows) p s = inr u -> u = s.
  Proof.
    intros D. rewrite (dfs_simulation _ _ s s (same_store _ D)).
    destruct (copies (xs :: rows) p s); inversion 1. reflexivity.
  Qed.

  (* The outside observer also discards the private store of a failing
     zero-row call. Rewinding it describes this discard at a caller mark. *)
  Definition run rows s : reply :=
    match machine rows [] s with
    | inl w => inl w
    | inr u => inr (rewind (mark s) u)
    end.

  Theorem rollback_first rows s : unique s ->
    run rows s = first (copies rows [] s) s.
  Proof.
    intro D. unfold run.
    rewrite (dfs_simulation _ _ s s (same_store _ D)).
    destruct (copies rows [] s); [|reflexivity].
    cbn [first]. f_equal. destruct rows; [apply undo|].
    change (rewind (mark s) (push ([], []) s) = s).
    apply undo.
  Qed.

  Lemma copies_legal rows p s q v :
    NoDup (map ticket p) -> In (q,v) (copies rows p s) ->
    NoDup (map ticket q) /\ valid v = true /\
    exists cs, q = rev cs ++ p /\ Forall2 (@In Candidate) cs rows.
  Proof.
    revert p s. induction rows as [|xs rows IH]; intros p s D H; cbn [copies] in H.
    - destruct (accept s (step None s)) eqn:A; [|contradiction].
      apply andb_true_iff in A as [_ V]. destruct H as [H|[]]. inversion H; subst.
      split; [assumption|]. split; [assumption|]. exists []. split; [reflexivity|constructor].
    - apply in_flat_map in H as (c & belongs & H).
      destruct (busy c p) as [|free]; [contradiction|].
      destruct (matched (Some c) (read (clone s))); [|contradiction].
      destruct (IH (c :: p) _ (NoDup_cons _ free D) H) as (B & V & cs & E & F).
      split; [assumption|]. split; [assumption|]. exists (c :: cs).
      split; [simpl; now rewrite <- app_assoc|now constructor].
  Qed.

  Corollary rollback_legal rows s q v : unique s ->
    run rows s = inl (q,v) ->
    NoDup (map ticket q) /\ Forall2 (@In Candidate) (rev q) rows /\
    (forall e, In e (snd v) -> discharge v e = true) /\ side v = true.
  Proof.
    intro D. rewrite rollback_first by assumption.
    destruct (copies rows [] s) as [|w ws] eqn:E; [discriminate|].
    inversion 1; subst.
    assert (M : In (q,v) (copies rows [] s)) by (rewrite E; now left).
    destruct (copies_legal rows [] s q v (NoDup_nil _) M) as (U & V & cs & Q & Hcs).
    rewrite app_nil_r in Q. subst q. rewrite rev_involutive.
    unfold valid in V. rewrite andb_true_iff, forallb_forall in V. auto.
  Qed.

End Machine.
End PatternDFS.
