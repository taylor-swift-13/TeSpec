(* Specializing a call may hide an unreachable branch and replace the
   observed value. The state, including the heap and all witnesses that
   later calls may reference, stays available to the continuation. *)

Inductive polarity := May | Must.

Definition collect_at {S : Type} (q : polarity) (R P : S -> Prop) : Prop :=
  match q with
  | May => exists s, R s /\ P s
  | Must => forall s, R s -> P s
  end.

Section OneCall.
  Context {S V : Type}.
  Variable R : S -> Prop.
  Variable read : S -> V.
  Variable answer : S -> option V.

  Definition faithful := forall s, R s -> answer s = Some (read s).
  Definition selected s := R s /\ exists v, answer s = Some v.
  Definition residual s :=
    match answer s with Some v => v | None => read s end.

  Definition same_clients q := forall Q : S -> V -> Prop,
    collect_at q R (fun s => Q s (read s)) <->
    collect_at q selected (fun s => Q s (residual s)).

  Lemma on_support : faithful -> forall s, R s -> selected s /\ residual s = read s.
  Proof.
    intros H s L. unfold selected, residual. rewrite (H s L).
    split; [split; [assumption|eexists; reflexivity]|reflexivity].
  Qed.

  (* Local clients can inspect both the state and the observation. The
     existential argument needs no excluded middle or choice function. *)
  Theorem observation_test_exact q : same_clients q <-> faithful.
  Proof.
    split.
    - intros H s L. destruct q.
      + specialize (H (fun t v => t = s /\ v = read s)).
        destruct (proj1 H (ex_intro _ s (conj L (conj eq_refl eq_refl))))
          as [t [[_ [v E]] [-> D]]].
        unfold residual in D. rewrite E in D. now rewrite E, D.
      + specialize (H (fun t v => answer t = Some v)).
        refine (proj2 H _ s L).
        intros t [_ [v E]]. unfold residual. now rewrite E.
    - intros H Q. destruct q; simpl; split.
      + intros [s [L K]]. destruct (on_support H s L) as [G E].
        exists s. now rewrite E.
      + intros [s [G K]]. destruct (on_support H s (proj1 G)) as [_ E].
        exists s. rewrite E in K. exact (conj (proj1 G) K).
      + intros K s G. rewrite (proj2 (on_support H s (proj1 G))).
        exact (K s (proj1 G)).
      + intros K s L. destruct (on_support H s L) as [G E].
        rewrite <- E. exact (K s G).
  Qed.

  (* The generator chooses its proof rule at each potential successor.
     A functional atom determines only this coordinate. Its inhabitant
     alone is not a witness for the other constraints in R. *)
  Inductive reason (s : S) : option V -> Prop :=
  | Retain : reason s (Some (read s))
  | Exclude : forall P : Prop, (R s -> P) -> ~ P -> reason s None
  | Image : forall (G : V -> Prop) b, (R s -> G (read s)) ->
      G b -> (forall y, G y -> y = b) -> reason s (Some b).

  Theorem rules_exact : (forall s, reason s (answer s)) <-> faithful.
  Proof.
    split.
    - intros H s L. destruct (H s) as [|P C N|G b C _ U].
      + reflexivity.
      + exact (False_rect _ (N (C L))).
      + now rewrite (U _ (C L)).
    - intros H s. destruct (answer s) as [b|] eqn:E.
      + apply Image with (G := fun y => y = b); try easy.
        intro L. specialize (H s L). congruence.
      + apply Exclude with (P := R s); [easy|].
        intro L. specialize (H s L). congruence.
  Qed.
End OneCall.

Section Adaptive.
  Context {S V A : Type}.

  (* The next question can depend on the current answer, including for
     a mixture of angelic witnesses and demonic procedure outcomes. *)
  Inductive search :=
  | EndAt (a : A)
  | Ask (q : polarity) (R : S -> Prop) (read : S -> V)
        (answer : S -> option V) (next : S -> V -> search).

  Fixpoint run (specialize_calls : bool) (Q : A -> Prop) (t : search) : Prop :=
    match t with
    | EndAt a => Q a
    | Ask q R read answer next =>
        let support := if specialize_calls then selected R answer else R in
        let observe := if specialize_calls then residual read answer else read in
        collect_at q support (fun s => run specialize_calls Q (next s (observe s)))
    end.

  (* Only a selected subtree can create obligations. Reasoning about
     a discarded child would require the very call we just eliminated. *)
  Fixpoint certified (t : search) : Prop :=
    match t with
    | EndAt _ => True
    | Ask _ R read answer next =>
        (forall s, reason R read s (answer s)) /\
        forall s v, R s -> answer s = Some v -> certified (next s v)
    end.

  Theorem adaptive_preservation t :
      certified t -> forall Q, run false Q t <-> run true Q t.
  Proof.
    induction t as [a|q R read answer next IH]; [easy|].
    intros [H D] Q.
    pose proof (proj1 (rules_exact R read answer) H) as F.
    cbn [run].
    apply iff_trans with (B := (collect_at q R (fun s => run true Q (next s (read s))))).
    - assert (K : forall s, R s ->
           (run false Q (next s (read s)) <-> run true Q (next s (read s)))).
      { intros s L. exact (IH s _ (D s _ L (F s L)) Q). }
      destruct q; simpl; split.
      + intros [s [L P]]. exists s. split; [assumption|now apply (K s L)].
      + intros [s [L P]]. exists s. split; [assumption|now apply (K s L)].
      + intros P s L. apply (K s L). exact (P s L).
      + intros P s L. apply (K s L). exact (P s L).
    - exact (proj2 (observation_test_exact R read answer q) F
             (fun s v => run true Q (next s v))).
  Qed.
End Adaptive.

Example false_exclusion_loses_execution :
    ~ @same_clients unit bool (fun _ => True) (fun _ => true) (fun _ => None) May.
Proof.
  intro H. pose proof (proj1 (observation_test_exact _ _ _ _) H tt I).
  discriminate.
Qed.

Example unsupported_image_changes_client :
    ~ @same_clients bool bool (fun _ => True) (fun x => x) (fun _ => Some true) Must.
Proof.
  intro H. pose proof (proj1 (observation_test_exact _ _ _ _) H false I).
  discriminate.
Qed.
