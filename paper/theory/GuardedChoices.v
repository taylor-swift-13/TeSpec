(* A call occurrence has two independent obligations. Local reduction
   and a reference to an original VC can discharge either one. The
   source location and the formula may repeat along a trace. *)
From Coq Require Import List ListDec Bool ZArith Lia.
Require Import CallEffects.
Import ListNotations.
Set Implicit Arguments.
Open Scope nat_scope.

Module GuardChecks.

Inductive phase := Before | After.
Inductive evidence := Reduced | Deferred (id : nat).
Record gates := Gates { before : evidence; after : evidence }.

Definition select (g : gates) (p : phase) :=
  match p with Before => before g | After => after g end.

Fixpoint flatten (plan : list gates) : list evidence :=
  match plan with
  | [] => []
  | g :: rest => before g :: after g :: flatten rest
  end.

Fixpoint refs (xs : list evidence) : list nat :=
  match xs with
  | [] => []
  | Reduced :: ys => refs ys
  | Deferred i :: ys => i :: refs ys
  end.

(* Indices address the original sequence, including interspersed VCs
   of other kinds (None). A false flag includes pending obligations. *)
Record original := GoalAt { statement : Prop; certified : bool }.
Definition ledger := list (option original).

Definition passed (db : ledger) (i : nat) : bool :=
  match nth_error db i with
  | Some (Some goal) => certified goal
  | _ => false
  end.

Definition check (db : ledger) (plan : list gates) :=
  let ids := refs (flatten plan) in
  (if NoDup_dec Nat.eq_dec ids then true else false) && forallb (passed db) ids.

Theorem check_exact db plan :
    check db plan = true <->
    NoDup (refs (flatten plan)) /\
    (forall i, In i (refs (flatten plan)) -> passed db i = true).
Proof.
  unfold check. rewrite andb_true_iff, forallb_forall.
  destruct (NoDup_dec Nat.eq_dec (refs (flatten plan))); intuition discriminate.
Qed.

(* A deferred precondition and a deferred postcondition each need a
   positive verdict on an index fresh for the remaining trace. *)
Theorem dual_check db plan i j :
    check db (Gates (Deferred i) (Deferred j) :: plan) = true <->
    i <> j /\ ~ In i (refs (flatten plan)) /\ ~ In j (refs (flatten plan)) /\
    passed db i = true /\ passed db j = true /\ check db plan = true.
Proof.
  rewrite !check_exact. simpl. rewrite !NoDup_cons_iff. simpl.
  split.
  - intros [[N [M D]] C]. repeat split; try assumption.
    + intro E. apply N. now left.
    + intro E. apply N. now right.
    + apply C. now left.
    + apply C. now right; left.
    + intros k E. apply C. now right; right.
  - intros [I [N [M [A [B [D C]]]]]]. split.
    + intuition congruence.
    + intros k [<-|[<-|H]]; auto.
Qed.

Lemma ref_in xs i : In (Deferred i) xs -> In i (refs xs).
Proof.
  induction xs as [|[|j] xs IH]; simpl.
  - auto.
  - intros [H|H]; [discriminate|auto].
  - intros [H|H]; [inversion H|]; auto.
Qed.

Lemma distinct_slots xs : NoDup (refs xs) ->
    forall i j k, nth_error xs i = Some (Deferred k) ->
                  nth_error xs j = Some (Deferred k) -> i = j.
Proof.
  induction xs as [|a xs IH].
  - intros _ [] j k H; discriminate.
  - intros D [|i] [|j] k E F; simpl in *.
    + reflexivity.
    + inversion E; subst. inversion D. exfalso.
      apply nth_error_In, ref_in in F. contradiction.
    + inversion F; subst. inversion D. exfalso.
      apply nth_error_In, ref_in in E. contradiction.
    + f_equal. eapply IH; [|exact E|exact F].
      destruct a; [exact D|now inversion D].
Qed.

Definition slot_at (k : nat) (p : phase) :=
  match p with Before => 2 * k | After => S (2 * k) end.

Lemma slot_lookup plan k g : nth_error plan k = Some g ->
    forall p, nth_error (flatten plan) (slot_at k p) = Some (select g p).
Proof.
  revert plan. induction k as [|k IH]; intros [|a plan] E p; try discriminate.
  - inversion E; subst. now destruct p.
  - replace (slot_at (S k) p) with (S (S (slot_at k p))) by
        (unfold slot_at; destruct p; lia).
    simpl. now apply IH.
Qed.

(* Even two copies of an identical formula at a single static site
   require separate identities when a loop visits the site twice. *)
Theorem unique_owner db plan i j g h p q id :
    check db plan = true ->
    nth_error plan i = Some g -> nth_error plan j = Some h ->
    select g p = Deferred id -> select h q = Deferred id ->
    i = j /\ p = q.
Proof.
  intros C A B X Y. apply check_exact in C as [D _].
  pose proof (@slot_lookup plan i g A p) as E.
  pose proof (@slot_lookup plan j h B q) as F.
  rewrite X in E. rewrite Y in F.
  pose proof (@distinct_slots _ D _ _ _ E F) as U.
  unfold slot_at in U. destruct p, q; split; try reflexivity; lia.
Qed.

(* The VCG must preserve each original obligation, including its full
   context. Local reduction supplies a proof directly. A checker for
   deferred goals is trusted only on the references used by this run. *)
Definition corresponds (db : ledger) (e : evidence) (G : Prop) : Prop :=
  match e with
  | Reduced => G
  | Deferred i => exists flag, nth_error db i = Some (Some (GoalAt G flag))
  end.

Definition aligned db plan gs := Forall2 (corresponds db) (flatten plan) gs.
Definition sound_on (db : ledger) (plan : list gates) :=
  forall i G, In i (refs (flatten plan)) ->
    nth_error db i = Some (Some (GoalAt G true)) -> G.

Lemma discharge_all db plan gs :
    aligned db plan gs -> sound_on db plan -> check db plan = true ->
    discharged gs.
Proof.
  unfold aligned, sound_on, discharged. rewrite check_exact.
  generalize (flatten plan) as xs. intros xs A.
  induction A as [|e G xs gs E A IH]; intros T [D V]; constructor.
  - destruct e as [|i]; [exact E|].
    destruct E as [flag H]. specialize (V i (or_introl eq_refl)).
    unfold passed in V. rewrite H in V. simpl in V. subst.
    eapply T; [now left|exact H].
  - apply IH; destruct e; simpl in *; auto.
    + intros i P I. apply T. now right.
    + inversion D. split; auto.
Qed.

Lemma gate_count db plan gs :
    aligned db plan gs -> length gs = 2 * length plan.
Proof.
  intros A. rewrite <- (Forall2_length A). clear A.
  induction plan; simpl in *; lia.
Qed.

Section Trials.
  Context {X B : Type} (n : Z) (gen : @generator X B).

  Definition audited db plan t h es gs a :=
    draft n gen t h es gs a /\ aligned db plan gs /\
    sound_on db plan /\ check db plan = true.

  Lemma guard_count t h es gs a :
      draft n gen t h es gs a -> length gs = 2 * length es.
  Proof. induction 1; simpl in *; lia. Qed.

  (* No draft can be accepted by dropping the pair of gates for one
     iteration, even if both of its obligations were reduced locally. *)
  Theorem audit_trace db plan t h es gs a :
      audited db plan t h es gs a ->
      length plan = length es /\ follows n t h es a.
  Proof.
    intros [D [A [S C]]]. split.
    - pose proof (gate_count A). pose proof (guard_count D). lia.
    - apply (trace_sound D). now apply (discharge_all A S C).
  Qed.

  Theorem audit_report db plan t h es gs a (report : @leaf X -> Prop) :
      audited db plan t h es gs a -> report a ->
      commit n gen report t h es gs a.
  Proof.
    intros [D [A [S C]]] R.
    exact (conj D (conj (discharge_all A S C) R)).
  Qed.

  Corollary audit_pass db plan t h es gs a :
      audited db plan t h es gs a -> passes n a ->
      follows n t h es a /\ satisfies n a.
  Proof. intros T P. exact (inline_pass (audit_report (passes n) T P)). Qed.

  Corollary audit_refutation db plan t h es gs a :
      audited db plan t h es gs a -> fails n a ->
      follows n t h es a /\ violates n a.
  Proof. intros T F. exact (inline_counterexample (audit_report (fails n) T F)). Qed.
End Trials.

(* A canonical layout for an already proved guard list. Numbering
   allocates identities to occurrences without comparing propositions. *)
Fixpoint numbered (start count : nat) : list gates :=
  match count with
  | 0 => []
  | S k => Gates (Deferred start) (Deferred (S start)) ::
           numbered (S (S start)) k
  end.

Lemma numbered_refs count start :
    refs (flatten (numbered start count)) = seq start (2 * count).
Proof.
  revert start. induction count; intros start; [reflexivity|].
  replace (2 * S count) with (S (S (2 * count))) by lia.
  simpl. now rewrite IHcount.
Qed.

Definition positive (G : Prop) := Some (GoalAt G true).

Lemma numbered_alignment db count : forall start gs,
    length gs = 2 * count ->
    (forall i G, nth_error gs i = Some G ->
                 nth_error db (start + i) = Some (positive G)) ->
    aligned db (numbered start count) gs.
Proof.
  induction count as [|k IH]; intros start gs L H.
  - destruct gs; [constructor|discriminate].
  - replace (2 * S k) with (S (S (2 * k))) in L by lia.
    destruct gs as [|G [|F gs]]; try discriminate.
    constructor.
    + exists true. rewrite <- (Nat.add_0_r start). apply H. reflexivity.
    + constructor.
      * exists true. replace (S start) with (start + 1) by lia.
        apply H. reflexivity.
      * apply IH; [now injection L|].
        intros i P I. replace (S (S start) + i) with (start + S (S i)) by lia.
        apply H. exact I.
Qed.

Theorem numbered_exact {X B} n (gen : @generator X B) t h es gs a :
    draft n gen t h es gs a ->
    (discharged gs <->
     audited n gen (map positive gs) (numbered 0 (length es)) t h es gs a).
Proof.
  intro D. split.
  - intro G. pose proof (guard_count D) as L. split; [exact D|]. split.
    + apply numbered_alignment; [exact L|].
      intros i P I. now apply map_nth_error.
    + split.
      * intros i P _ E. rewrite nth_error_map in E.
        destruct (nth_error gs i) as [Q|] eqn:I; [|discriminate].
        inversion E; subst. unfold discharged in G. rewrite Forall_forall in G.
        apply G. now apply nth_error_In in I.
      * apply check_exact. rewrite numbered_refs, <- L. split; [apply seq_NoDup|].
        intros i I. apply in_seq in I.
        assert (H : nth_error gs i <> None) by (apply nth_error_Some; lia).
        unfold passed. rewrite nth_error_map.
        destruct (nth_error gs i); [reflexivity|contradiction].
  - intros [_ [A [S C]]]. exact (discharge_all A S C).
Qed.

(* Replaying a valid ledger against a different proposal can give the
   right number of distinct positive results and a spurious client
   failure. This shows why correspondence is an explicit premise. *)
Theorem provenance_needed :
    ~ (forall X B n (gen : @generator X B) db plan t h es gs a,
        draft n gen t h es gs a -> sound_on db plan -> check db plan = true ->
        length plan = length es -> fails n a ->
        follows n t h es a).
Proof.
  intro unsound. destruct TraceChecks.accepted as [D [G _]].
  destruct (proj1 (numbered_exact D) G) as [_ [_ [S C]]].
  destruct TraceChecks.rejected_candidate as [R [F _]].
  assert (H : follows 32 TraceChecks.client TraceChecks.bytes
                       (TraceChecks.events 2) (TraceChecks.final 2)).
  { eapply unsound; [exact R|exact S|exact C|reflexivity|exact F]. }
  inversion H; subst.
  match goal with R' : follows _ (Invoke _ _) _ [_] _ |- _ => inversion R'; subst end.
  eapply (@invalid_post _ _ 32 TraceChecks.borrow tt 2).
  - now split.
  - intro E. destruct (E (fun _ => 0%Z)) as [_ Y]. discriminate.
  - eassumption.
Qed.

(* Even a successful path with a separate, fully checked original VC
   for every phase of every call cannot imply the universal strategy.
   The same contract admits another observable outcome. *)
Theorem no_modular_lift :
    ~ (forall X B n (gen : @generator X B) db plan t h es gs a,
        audited n gen db plan t h es gs a -> passes n a -> winning n t h).
Proof.
  intro lift. apply TraceChecks.modular_rejects.
  destruct TraceChecks.accepted as [D [G P]].
  eapply lift; [exact (proj1 (numbered_exact D) G)|exact P].
Qed.

End GuardChecks.
