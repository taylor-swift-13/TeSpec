(* Restrict the outcome before projecting exit locals.  A hidden choice
   made by the executor cannot restrict the universal entry quantifier. *)
From Coq Require Import List Bool.
Import ListNotations.

Section Instance.
  Context {G O W : Type}.
  (* Fix the visible arguments and the exact input footprint throughout. *)
  Variable R : G -> Prop.
  Variable E : G -> O -> W -> Prop.
  Variable observed : O.

  Definition covered g := exists w, E g observed w.
  Definition valid_trace := (exists g, R g) /\ forall g, R g -> covered g.
  Definition member := exists g, R g /\ covered g.

  Theorem trace_is_restricted_totality :
    valid_trace <->
    (exists g, R g) /\ forall g, R g -> exists o w, o = observed /\ E g o w.
  Proof.
    split; intros [A H]; split; auto; intros g B.
    - destruct (H g B) as [w P]. exists observed, w. auto.
    - destruct (H g B) as [o [w [-> P]]]. exists w. exact P.
  Qed.

  Theorem trace_member : valid_trace -> member.
  Proof. intros [[g A] H]. exists g. auto. Qed.

  Theorem functional_entry :
    (forall g h, R g -> R h -> g = h) -> (valid_trace <-> member).
  Proof.
    intros U. split; [apply trace_member|].
    intros [g [A B]]. split; [now exists g|].
    intros h H. now rewrite (U h g H A).
  Qed.

  Variables rlo rhi elo ehi : G -> Prop.
  Hypotheses (RL : forall g, rlo g -> R g) (RU : forall g, R g -> rhi g)
             (EL : forall g, elo g -> covered g) (EU : forall g, covered g -> ehi g).

  (* Project away pure tests to recover parameters.  A unique candidate
     in the larger domain must still meet the original precondition. *)
  Theorem replay_readback s :
    (forall g, rhi g -> g = s) ->
    (valid_trace <-> R s /\ covered s).
  Proof.
    intros key. split.
    - intros [[g P] H]. specialize (H g P).
      now rewrite <- (key g (RU g P)).
    - intros [P H]. split; [now exists s|].
      intros g Q. now rewrite (key g (RU g Q)).
  Qed.

  Theorem certify_trace :
    (exists g, rlo g) -> (forall g, rhi g -> elo g) -> valid_trace.
  Proof.
    intros [g P] C. split; [exists g; auto|]. auto.
  Qed.

  Theorem reject_trace :
    (exists g, rlo g /\ ~ ehi g) -> ~ valid_trace.
  Proof.
    intros [g [A B]] [_ H]. apply B, EU, H, RL, A.
  Qed.

  (* Only positive inputs and successful witnesses require enumeration. *)
  Variables (gs : list G) (ws : G -> list W).
  Variables (pre : G -> bool) (post : G -> W -> bool).
  Hypotheses (pre_ok : forall g, pre g = true <-> R g)
             (post_ok : forall g w, post g w = true <-> E g observed w)
             (inputs : forall g, R g -> In g gs)
             (outputs : forall g, R g -> covered g ->
                          exists w, In w (ws g) /\ E g observed w).
  Definition decide_trace :=
    existsb pre gs &&
    forallb (fun g => negb (pre g) || existsb (post g) (ws g)) gs.

  Theorem finite_trace_exact : decide_trace = true <-> valid_trace.
  Proof.
    unfold decide_trace. rewrite andb_true_iff, existsb_exists, forallb_forall.
    split.
    - intros [[g [_ A]] H]. split; [exists g; now apply pre_ok|].
      intros h B. specialize (H h (inputs h B)).
      rewrite (proj2 (pre_ok h) B) in H. simpl in H.
      apply existsb_exists in H as [w [_ C]]. exists w. now apply post_ok.
    - intros [[g A] H]. split.
      + exists g. split; [now apply inputs|now apply pre_ok].
      + intros h _. destruct (pre h) eqn:B; simpl; auto.
        apply pre_ok in B. destruct (outputs h B (H h B)) as [w [F C]].
        apply existsb_exists. exists w. split; [exact F|now apply post_ok].
  Qed.
End Instance.

(* A cell key includes the typed address. The layout checker establishes
   separation of byte ranges before the view conversion. *)
Section Resources.
  Context {K V : Type}.
  Variable eqK : forall x y : K, {x = y} + {x <> y}.
  Variable heap : K -> option V.

  Fixpoint readback keys :=
    match keys with
    | [] => Some []
    | x :: xs =>
        match heap x, readback xs with
        | Some v, Some vs => Some (v :: vs)
        | _, _ => None
        end
    end.

  Definition cells := Forall2 (fun x v => heap x = Some v).

  Theorem readback_exact keys values :
    readback keys = Some values <-> cells keys values.
  Proof.
    unfold cells. split.
    - revert values. induction keys as [|x xs IH]; simpl; intros vs H.
      + inversion H. constructor.
      + destruct (heap x) eqn:E; [|discriminate].
        destruct (readback xs) eqn:F; [|discriminate].
        inversion H; subst. constructor; auto.
    - intros H. induction H; simpl; [reflexivity|]. now rewrite H, IHForall2.
  Qed.

  Theorem readback_determined keys a b :
    cells keys a -> cells keys b -> a = b.
  Proof.
    rewrite <- !readback_exact. congruence.
  Qed.

  Definition inside (keys : list K) k :=
    if in_dec eqK k keys then heap k else None.
  Definition outside (keys : list K) k :=
    if in_dec eqK k keys then None else heap k.

  Theorem exact_split keys k :
    (inside keys k = heap k /\ outside keys k = None) \/
    (inside keys k = None /\ outside keys k = heap k).
  Proof. unfold inside, outside. destruct (in_dec eqK k keys); auto. Qed.

  Theorem frame_unchanged keys (new : K -> option V) k :
    ~ In k keys ->
    (if in_dec eqK k keys then new k else outside keys k) = heap k.
  Proof. unfold outside. destruct (in_dec eqK k keys); tauto. Qed.

  (* The trace enumerates each owned position once. Repeated values
     are harmless, but a second demand for the same resource is illegal. *)
  Theorem no_second_owner prefix k suffix :
    NoDup (prefix ++ k :: suffix) -> outside (prefix ++ [k]) k = None /\
    ~ In k suffix /\ ~ In k prefix.
  Proof.
    intros H. destruct (NoDup_remove _ _ _ H) as [_ N].
    rewrite in_app_iff in N. split.
    - unfold outside. destruct (in_dec eqK k (prefix ++ [k])); auto.
      exfalso. apply n, in_or_app. right. now left.
    - tauto.
  Qed.

  Theorem consume_once keys vs k :
    cells keys vs -> In k keys ->
    (exists v, heap k = Some v) /\ outside keys k = None.
  Proof.
    intros H I. split.
    - induction H as [|x v xs ys E C IH]; [contradiction|].
      destruct I as [->|J]; [now exists v|auto].
    - unfold outside. destruct (in_dec eqK k keys); tauto.
  Qed.
End Resources.
