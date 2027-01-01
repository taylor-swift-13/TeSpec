(* A separately specified body can give names to additional logical inputs.
   One choice must serve the whole invocation, including repeated loop heads. *)
From Coq Require Import List ZArith Sorting.Permutation Relations.Relation_Operators.
Require Import CallEffects ObservationFrames.
Set Implicit Arguments.

Section Scope.
  Context {W V : Type}.
  Variable allowed : W -> Prop.
  Variable visited : V -> Prop.
  Variable check : W -> V -> Prop.

  Definition body_once :=
    exists w, allowed w /\ forall v, visited v -> check w v.
  Definition body_per_visit :=
    forall v, visited v -> exists w, allowed w /\ check w v.

  (* Inhabitance is still needed when the loop was never reached. *)
  Theorem body_unique_scope :
      (forall x y, allowed x -> allowed y -> x = y) ->
      (body_once <-> (exists w, allowed w) /\ body_per_visit).
  Proof.
    intro U. split.
    - intros (w & E & H). split; [now exists w|].
      intros v Vv. exists w. auto.
    - intros ((w & E) & H). exists w. split; [exact E|].
      intros v Vv. destruct (H v Vv) as (u & D & C).
      now rewrite (U w u E D).
  Qed.
End Scope.

(* Two visits see different bits. Both choices fit the same entry. *)
Example body_reselection_changes_verdict :
    body_per_visit (fun _ : bool => True) (fun _ => True) eq /\
    ~ body_once (fun _ : bool => True) (fun _ => True) eq.
Proof.
  split; [intros v _; now exists v|].
  intros (w & _ & H). pose proof (H true I). pose proof (H false I). congruence.
Qed.

Record body_input (Args Shared : Type) := {
  body_arguments : Args;
  body_shared : Shared;
  body_initial : heap
}.

Section Loop.
  Context {Args Shared Hidden State Result : Type} (n : Z).
  Let input := body_input Args Shared.
  Variable selected : input -> Prop.
  Variable lexical : input -> Hidden -> Prop.
  Variable ensure : input -> Result -> heap -> Prop.
  Variable first : input -> State -> Prop.
  Variable back : State -> State -> Prop.
  Variable leave : State -> Result -> heap -> Prop.
  Variable memory_at : State -> heap.
  Variable invariant : input -> Hidden -> State -> heap -> Prop.

  (* The two checks share the entire initial heap. No resource is duplicated.
     Only the lexical check and annotations take a hidden argument. *)
  Variable i : input.
  Definition body_entry w :=
    legal n (body_initial i) /\ selected i /\ lexical i w.

  Definition body_reached x :=
    exists y, first i y /\ clos_refl_trans_n1 State back y x.

  (* The candidate is a multiset of actual typed cells, including contents.
     The part satisfying the invariant may change at each visit. *)
  Variable frame : heap.
  Definition body_cut w x :=
    legal n (memory_at x) /\ exists d,
      Permutation (memory_at x) (d ++ frame) /\ invariant i w x d.

  Lemma body_cut_keeps_value w x a v u :
      body_cut w x -> In (Cell a v) frame ->
      In (Cell a u) (memory_at x) -> u = v.
  Proof.
    intros (L & d & E & _) I H.
    destruct (in_split _ _ I) as (l & r & P). rewrite P, app_assoc in E.
    eapply observed_owned_value; [exact L| |exact H].
    eapply Permutation_trans; [exact E|]. apply Permutation_sym, Permutation_middle.
  Qed.

  (* These are the two induction obligations on the completed assertion.
     Neither follows from success of a footprint matcher. *)
  Lemma body_cut_induction w :
      (forall x, first i x -> body_cut w x) ->
      (forall x y, body_cut w x -> back x y -> body_cut w y) ->
      forall x, body_reached x -> body_cut w x.
  Proof.
    intros Init Step x (y & Y & Path). induction Path as [|a b E _ IH].
    - now apply Init.
    - exact (Step a b IH E).
  Qed.

  (* The selected postcondition is a separate obligation at every exit.
     No postcondition or execution facts from the body contract are imported. *)
  Theorem body_replay_sound w :
      body_entry w ->
      (forall x, first i x -> body_cut w x) ->
      (forall x y, body_cut w x -> back x y -> body_cut w y) ->
      (forall x r h, body_cut w x -> leave x r h -> ensure i r h) ->
      (selected i /\ forall x r h, body_reached x -> leave x r h -> ensure i r h) /\
      body_once body_entry body_reached (fun z x =>
        legal n (memory_at x) /\ exists d f, split_heap d (memory_at x) = Some f /\
          Permutation frame f /\ invariant i z x d).
  Proof.
    intros E Init Step Exit. pose proof (body_cut_induction Init Step) as All.
    split.
    - split; [exact (proj1 (proj2 E))|].
      intros x r h X. exact (Exit x r h (All x X)).
    - exists w. split; [exact E|]. intros x X.
      destruct (All x X) as (L & d & P & D).
      destruct (@split_complete d (memory_at x) frame P) as (f & S & F).
      split; [exact L|]. exists d, f. auto.
  Qed.
End Loop.

(* A finite trace need only retain the first failed visit of each
   representative. A missing failure certifies a pass only for a total
   Boolean test. This construction makes no decision from a timeout. *)
Import ListNotations.
Section TraceBasis.
  Context {W V : Type}.
  Variable ok : W -> V -> bool.
  Variable trace : list V.

  Definition passes w visits := forall v, In v visits -> ok w v = true.

  Fixpoint failures (ws : list W) : list V :=
    match ws with
    | [] => []
    | w :: rest =>
      match find (fun v => negb (ok w v)) trace with
      | Some v => v :: failures rest
      | None => failures rest
      end
    end.

  Lemma failures_size ws :
      incl (failures ws) trace /\ (length (failures ws) <= length ws)%nat.
  Proof.
    induction ws as [|w ws [I B]]; simpl.
    - split; [intros x []|auto].
    - destruct (find (fun v => negb (ok w v)) trace) as [v|] eqn:E.
      + apply find_some in E. split; [|simpl; now apply le_n_S].
        intros x [<-|X]; [exact (proj1 E)|now apply I].
      + split; [exact I|now apply le_S].
  Qed.

  Lemma failures_exact ws w :
      In w ws -> (passes w (failures ws) <-> passes w trace).
  Proof.
    intro A. split.
    - induction ws as [|u ws IH]; [contradiction|]. simpl.
      destruct A as [<-|A].
      + destruct (find (fun v => negb (ok u v)) trace) as [v|] eqn:E.
        * apply find_some in E. intros H. exfalso.
          destruct E as [_ E]. rewrite (H v (or_introl eq_refl)) in E. discriminate.
        * intros _ x X. pose proof (find_none _ _ E x X) as F.
          now apply Bool.negb_false_iff in F.
      + intro H. apply (IH A).
        destruct (find (fun v => negb (ok u v)) trace) in H; intros x X; apply H; simpl; auto.
    - intros H x X. apply H. now apply (proj1 (failures_size ws)).
  Qed.

  (* A representative need only preserve acceptance on this trace.
     It need not be the same logical value as the witness it represents. *)
  Theorem body_trace_basis (allowed : W -> Prop) ws :
      (forall u, In u ws -> allowed u) ->
      (forall w, allowed w -> exists u, In u ws /\
         forall v, In v trace -> ok w v = true -> ok u v = true) ->
      (body_once allowed (fun v => In v trace) (fun w v => ok w v = true) <->
       exists u, In u ws /\ passes u (failures ws)).
  Proof.
    intros Valid Cover. split.
    - intros (w & A & H). destruct (Cover w A) as (u & U & C).
      exists u. split; [exact U|]. apply (proj2 (failures_exact ws u U)).
      intros v Vv. exact (C v Vv (H v Vv)).
    - intros (u & U & H). exists u. split; [now apply Valid|].
      exact (proj1 (failures_exact ws u U) H).
  Qed.
End TraceBasis.

(* Candidate i fails only at visit i. Any collection witnessing failure
   for all n candidates must have at least n members, even with repeats. *)
Theorem body_visits_sharp (n : nat) (vs : list nat) :
    (~ exists i, In i (seq 0 n) /\ passes (fun i j => negb (Nat.eqb i j)) i vs)
    <-> incl (seq 0 n) vs.
Proof.
  split.
  - intros N i I. destruct (in_dec Nat.eq_dec i vs) as [H|H]; [exact H|].
    exfalso. apply N. exists i. split; [exact I|].
    intros j J. apply Bool.negb_true_iff, Nat.eqb_neq. congruence.
  - intros All (i & I & P). specialize (P i (All i I)).
    cbv beta in P. now rewrite Nat.eqb_refl in P.
Qed.

Corollary body_visits_lower_bound (n : nat) (vs : list nat) :
    (~ exists i, In i (seq 0 n) /\ passes (fun i j => negb (Nat.eqb i j)) i vs) ->
    (n <= length vs)%nat.
Proof.
  rewrite body_visits_sharp. intro I.
  pose proof (NoDup_incl_length (seq_NoDup n 0) I) as L.
  now rewrite length_seq in L.
Qed.
