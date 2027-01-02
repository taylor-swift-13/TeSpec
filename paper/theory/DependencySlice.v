(* Transparent definitions cannot change parsing, resolution or other slots.
   A slot can be overwritten, even by a term reading its old value. *)
From Coq Require Import List Arith.
Require Import BranchProjection.
Import ListNotations.
Set Implicit Arguments.

Section Slice.
  Context {V : Type}.
  Definition valuation := nat -> V.
  Definition agree (xs : list nat) (s t : valuation) :=
    forall i, In i xs -> s i = t i.

  Record declaration := {
    dst : nat;
    reads : list nat;
    rhs : valuation -> V;
    support_rhs : forall s t, agree reads s t -> rhs s = rhs t
  }.

  Definition bind d s : valuation :=
    fun i => if Nat.eq_dec i (dst d) then rhs d s else s i.
  Fixpoint run_defs (ds : list declaration) (s : valuation) :=
    match ds with
    | [] => s
    | d :: rest => run_defs rest (bind d s)
    end.

  Definition before d live := reads d ++ remove Nat.eq_dec (dst d) live.
  Fixpoint project_defs (ds : list declaration) (roots : list nat)
    : list nat * list declaration :=
    match ds with
    | [] => (roots, [])
    | d :: rest =>
      let '(live, saved) := project_defs rest roots in
      if in_dec Nat.eq_dec (dst d) live
      then (before d live, d :: saved)
      else (live, saved)
    end.

  Lemma bind_live d live s t :
      agree (before d live) s t -> agree live (bind d s) (bind d t).
  Proof.
    intros H i I. unfold bind. destruct (Nat.eq_dec i (dst d)).
    - apply support_rhs. intros j J. apply H, in_or_app. now left.
    - apply H, in_or_app. right. apply in_in_remove; congruence.
  Qed.

  Theorem project_preserves ds roots live saved :
      project_defs ds roots = (live, saved) ->
      forall s t, agree live s t -> agree roots (run_defs ds s) (run_defs saved t).
  Proof.
    revert live saved. induction ds as [|d ds IH]; intros live saved E s t A.
    - simpl in E. inversion E; subst. exact A.
    - simpl in E. destruct (project_defs ds roots) as [needed tail] eqn:P.
      destruct (in_dec Nat.eq_dec (dst d) needed) as [D|D]; inversion E; subst.
      + simpl. eapply IH; [reflexivity|]. now apply bind_live.
      + simpl. eapply IH; [reflexivity|]. intros j J. unfold bind.
        destruct (Nat.eq_dec j (dst d)); [subst; contradiction|now apply A].
  Qed.

  (* A competing pass may keep extra declarations. If it drops a binding,
     the remaining program cannot read that slot before redefining it. *)
  Inductive admissible_slice (roots : list nat) :
      list declaration -> list nat -> list declaration -> Prop :=
  | empty_slice : admissible_slice roots [] roots []
  | save_def d ds live saved :
      admissible_slice roots ds live saved ->
      admissible_slice roots (d :: ds) (before d live) (d :: saved)
  | skip_def d ds live saved :
      ~ In (dst d) live -> admissible_slice roots ds live saved ->
      admissible_slice roots (d :: ds) live saved.

  Theorem project_admissible ds roots live saved :
      project_defs ds roots = (live, saved) -> admissible_slice roots ds live saved.
  Proof.
    revert live saved. induction ds as [|d ds IH]; intros live saved E.
    - simpl in E. inversion E; constructor.
    - simpl in E. destruct (project_defs ds roots) as [needed tail] eqn:P.
      destruct (in_dec Nat.eq_dec (dst d) needed); inversion E; subst.
      + constructor. now apply IH.
      + apply skip_def; auto.
  Qed.

  Lemma before_mono d xs ys :
      incl xs ys -> incl (before d xs) (before d ys).
  Proof.
    intros A i I. apply in_app_or in I as [L|R]; apply in_or_app; [now left|right].
    apply in_remove in R as [R N]. apply in_in_remove; auto.
  Qed.

  (* Optimal for the declared reads. The support certificate need not
     establish necessity of any individual read. *)
  Theorem project_minimal roots ds large plan :
      admissible_slice roots ds large plan ->
      forall live saved, project_defs ds roots = (live, saved) ->
      incl live large /\ length saved <= length plan.
  Proof.
    intro A. induction A as [|d ds ids tail A IH|d ds ids tail N A IH];
      intros live saved E; simpl in E.
    - inversion E; subst. split; [apply incl_refl|constructor].
    - destruct (project_defs ds roots) as [need keep] eqn:P.
      destruct (IH need keep eq_refl) as [I L].
      destruct (in_dec Nat.eq_dec (dst d) need) as [D|D]; inversion E; subst.
      + split; [now apply before_mono|now apply le_n_S].
      + split; [|now apply le_S]. intros i M. apply in_or_app. right.
        apply in_in_remove; [congruence|now apply I].
    - destruct (project_defs ds roots) as [need keep] eqn:P.
      destruct (IH need keep eq_refl) as [I L].
      destruct (in_dec Nat.eq_dec (dst d) need) as [D|D].
      + exfalso. now apply N, I.
      + inversion E; subst. auto.
  Qed.

  Corollary replay_roots ds roots live saved s t :
      project_defs ds roots = (live, saved) -> agree live s t ->
      map (run_defs ds s) roots = map (run_defs saved t) roots.
  Proof.
    intros P A. apply map_ext_in. exact (project_preserves ds roots P A).
  Qed.

  (* A proof packet can shrink after every checkpoint. Projecting its
     declarations out of the first slice gives the very same ordered
     program and live-in list as starting again at the original source.
     This also covers a write that reads the old value of its own slot. *)
  Theorem project_absorption ds small large :
      incl small large ->
      incl (fst (project_defs ds small)) (fst (project_defs ds large)) /\
      project_defs (snd (project_defs ds large)) small = project_defs ds small.
  Proof.
    intros sub. induction ds as [|d ds IH]; [simpl; auto|].
    simpl. destruct (project_defs ds small) as [xs a] eqn:A.
    destruct (project_defs ds large) as [ys b] eqn:B.
    simpl in IH. destruct IH as [live same].
    destruct (in_dec Nat.eq_dec (dst d) ys) as [Y|Y].
    - simpl. rewrite same.
      destruct (in_dec Nat.eq_dec (dst d) xs) as [X|X]; simpl.
      + split; [now apply before_mono|reflexivity].
      + split; [|reflexivity]. intros i H. apply in_or_app. right.
        apply in_in_remove; [congruence|now apply live].
    - destruct (in_dec Nat.eq_dec (dst d) xs) as [X|X].
      + exfalso. exact (Y (live _ X)).
      + exact (conj live same).
  Qed.

  Corollary project_packet ds requests packet :
      In packet requests ->
      project_defs (snd (project_defs ds (concat requests))) packet =
      project_defs ds packet.
  Proof.
    intros H. apply project_absorption. intros i I.
    apply in_concat. now exists packet.
  Qed.
End Slice.

(* Necessary for a source-independent policy. If a future packet may
   mention an unretained root, the one-write program for that root alone
   distinguishes a restart from a fresh projection. *)
Theorem project_packets_exact (requests : list (list nat)) keep :
    incl (concat requests) keep <->
    forall (ds : list (@declaration bool)) packet, In packet requests ->
      project_defs (snd (project_defs ds keep)) packet = project_defs ds packet.
Proof.
  split.
  - intros H ds packet P. apply project_absorption. intros i I.
    apply H, in_concat. now exists packet.
  - intros H i I. apply in_concat in I as (p & P & R).
    pose (write := {| dst := i; reads := []; rhs := fun _ => true;
                      support_rhs := fun _ _ _ => eq_refl |}).
    specialize (H [write] p P). simpl in H.
    destruct (in_dec Nat.eq_dec i keep) as [K|K]; [exact K|].
    destruct (in_dec Nat.eq_dec i p) as [A|A]; [discriminate|contradiction].
Qed.

(* One postcondition alternative. None eliminates the alternative. Some
   changes only the observed scalar passed on to a continuation. The
   successor x, including its resources, remains locally quantified. *)
Section Guard.
  Context {A B : Type} (R : A -> Prop) (observe : A -> B).
  Definition correct_hint (hint : option B) :=
    forall x, R x -> Some (observe x) = hint.

  Definition use_hint (hint : option B) (P : A -> B -> Prop) :=
    match hint with
    | Some b => forall x, R x -> P x b
    | None => True
    end.

  Definition reach_hint (hint : option B) (P : A -> B -> Prop) :=
    match hint with
    | Some b => exists x, R x /\ P x b
    | None => False
    end.

  Theorem all_observers hint :
      correct_hint hint <->
      forall P, (forall x, R x -> P x (observe x)) <-> use_hint hint P.
  Proof.
    split.
    - intros E P. destruct hint as [b|]; simpl.
      + split; intros K x X; specialize (K x X); specialize (E x X).
        * injection E as H; now rewrite H in *.
        * injection E as H; now rewrite H in *.
      + split; [trivial|]. intros _ x X. specialize (E x X). discriminate.
    - intro U. refine (proj2 (U (fun _ v => Some v = hint)) _).
      destruct hint; simpl; auto.
  Qed.

  Theorem some_observers hint :
      correct_hint hint <->
      forall P, (exists x, R x /\ P x (observe x)) <-> reach_hint hint P.
  Proof.
    split.
    - intros E P. destruct hint as [b|]; simpl.
      + split; intros [x [X Q]]; exists x; split; [exact X| |exact X|];
          specialize (E x X); injection E as H; now rewrite H in *.
      + split; [|contradiction]. intros [x [X _]]. specialize (E x X). discriminate.
    - intros U x X.
      specialize (U (fun _ v => observe x = v)).
      destruct hint as [b|]; simpl in U.
      + destruct (proj1 U (ex_intro _ x (conj X eq_refl))) as [y [_ E]]. now rewrite E.
      + exfalso. apply U. now exists x.
  Qed.

  Corollary witness_local b :
      correct_hint (Some b) <-> interchangeable R observe b.
  Proof.
    rewrite substitution_exact. split; intros E x X; specialize (E x X); congruence.
  Qed.
End Guard.

(* A guard has an independent proof root. All roots in an occurrence list
   retain their original denotations, even if several use the same lemma. *)
Section CheckedBranch.
  Context {A B : Type} (R : nat -> A -> Prop) (observe : nat -> A -> B)
          (hint : nat -> option B).
  Context (ds saved : list (@declaration Prop)) (roots live : list nat)
          (s t : @valuation Prop).
  Hypothesis projected : project_defs ds roots = (live, saved).
  Hypothesis inputs : agree live s t.
  Hypothesis local_guard : forall i, In i roots ->
    run_defs ds s i -> correct_hint (R i) (observe i) (hint i).

  Theorem projected_calls :
      (forall i, In i roots -> run_defs saved t i) ->
      forall i, In i roots ->
      (forall P, (forall x, R i x -> P x (observe i x)) <-> use_hint (R i) (hint i) P) /\
      (forall P, (exists x, R i x /\ P x (observe i x)) <-> reach_hint (R i) (hint i) P).
  Proof.
    intros proved i I.
    assert (C : correct_hint (R i) (observe i) (hint i)).
    { apply local_guard; [assumption|].
      rewrite (project_preserves ds roots projected inputs i I). now apply proved. }
    split; [now apply all_observers|now apply some_observers].
  Qed.
End CheckedBranch.
