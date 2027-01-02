(* Choosing logical parameters at a dynamic call.  The relation may be
   nondeterministic or empty. "May" chooses the initial state angelically,
   as in StateRelMonad.safeExec. At a fixed state all outcomes are demonic. *)
Section Operators.
Context {S A B : Type}.
Variable P : S -> Prop.
Variable m : S -> A -> S -> Prop.
Variable X : B -> S -> Prop.
Definition image a t := exists s, P s /\ m s a t.
Definition residual a t b u := image a t -> X b u.
Definition seq (k : A -> S -> B -> S -> Prop) s b u :=
  exists a t, m s a t /\ k a t b u.
Definition guarantees {T : Type} (f : S -> T -> S -> Prop) (Q : T -> S -> Prop) :=
  forall s, P s -> forall r u, f s r u -> Q r u.
Definition may_start {T : Type} (f : S -> T -> S -> Prop) (Q : T -> S -> Prop) :=
  exists s, P s /\ forall r u, f s r u -> Q r u.

Theorem least_image (Y : A -> S -> Prop) :
  guarantees m Y <-> forall a t, image a t -> Y a t.
Proof.
  split.
  - intros H a t (s & Hp & Hm). exact (H s Hp a t Hm).
  - intros H s Hp a t Hm. apply H. now exists s.
Qed.

Theorem greatest_residual k :
  guarantees (seq k) X <-> forall a t b u, k a t b u -> residual a t b u.
Proof.
  split.
  - intros H a t b u Hk (s & Hp & Hm).
    apply (H s Hp). now exists a,t.
  - intros H s Hp b u (a & t & Hm & Hk).
    apply (H a t b u Hk). now exists s.
Qed.

(* An application may constrain the same slots at several program points.
   A use C must be closed under shrinking the postcondition and enlarging
   the continuation. This is sufficient even for mutually dependent uses. *)
Definition compatible (Y : A -> S -> Prop) (k : A -> S -> B -> S -> Prop) :=
  guarantees m Y /\ (forall a t b u, Y a t -> k a t b u -> X b u).

Theorem extreme_pair Y k :
  compatible Y k ->
  (forall a t, image a t -> Y a t) /\
  (forall a t b u, k a t b u -> residual a t b u).
Proof.
  intros [YM K]. pose proof (proj1 (least_image Y) YM) as Min.
  split; [exact Min|].
  intros a t b u R I. exact (K a t b u (Min a t I) R).
Qed.

Theorem simultaneous_choice
    (C : (A -> S -> Prop) -> (A -> S -> B -> S -> Prop) -> Prop)
    (closed : forall Y k (Y' : A -> S -> Prop) (k' : A -> S -> B -> S -> Prop), C Y k ->
      (forall a t, Y' a t -> Y a t) ->
      (forall a t b u, k a t b u -> k' a t b u) -> C Y' k') :
  (exists Y k, compatible Y k /\ C Y k) <-> C image residual.
Proof.
  split.
  - intros (Y & k & H & G). destruct (extreme_pair Y k H) as [L R].
    exact (closed Y k image residual G L R).
  - intro H. exists image, residual. split; [|exact H]. split.
    + apply (proj2 (least_image image)). auto.
    + intros a t b u I K. exact (K I).
Qed.

Lemma fixed_start {T} (f : S -> T -> S -> Prop) Q s :
  P s -> (forall t, P t -> t = s) ->
  (may_start f Q <-> guarantees f Q).
Proof.
  intros A0 E. split.
  - intros (t & Ht & F) u Hu. rewrite (E u Hu), <- (E t Ht). exact F.
  - intro H. exists s. split; [assumption | exact (H s A0)].
Qed.

Theorem call_witnesses :
  (exists s, P s) <->
  may_start m image /\ may_start (seq residual) X.
Proof.
  split.
  - intros (s & H). split; exists s; split; try assumption.
    + intros a t M. now exists s.
    + intros b u (a & t & M & D). apply D. now exists s.
  - intros [(s & H & _) _]. now exists s.
Qed.

(* A failed membership check supplies an actual countermodel when X
   excludes any outcome. No excluded middle is needed for this direction. *)
Definition observes a t := forall b u, residual a t b u -> X b u.
Theorem residual_refutation a t (bad : exists b u, ~ X b u) :
  ~ image a t <-> ~ observes a t.
Proof.
  destruct bad as (b & u & N). split.
  - intros D O. apply N, O. intro M. contradiction.
  - intros K0 M. apply K0. intros y z K. exact (K M).
Qed.

Theorem residual_membership a t (bad : exists b u, ~ X b u)
    (test : image a t \/ ~ image a t) :
  observes a t <-> image a t.
Proof.
  split.
  - intros H. destruct test as [Y|N]; [assumption|].
    now destruct (proj1 (residual_refutation a t bad) N H).
  - intros H y z K. exact (K H).
Qed.
End Operators.

(* Distinct starts may require distinct witnesses. A single postcondition
   can satisfy may_start without containing the union image. *)
Example two_starts :
  let P := fun _ : bool => True in
  let m := fun s (_ : unit) (t : bool) => t = s in
  let Y := fun (_ : unit) (t : bool) => t = true in
  may_start P m Y /\ ~ guarantees P m Y.
Proof.
  cbn. split.
  - exists true. split; [exact I | auto].
  - intros H. specialize (H false I tt false eq_refl). discriminate.
Qed.

(* Distinguish a single cut from two separately quantified safeExec
   assertions. In the second problem the starts need not coincide. *)
Section ChoiceOfStart.
Context {S A B : Type}.
Variable P : S -> Prop.
Variable m : S -> A -> S -> Prop.
Variable X : B -> S -> Prop.
Variable C : (A -> S -> Prop) -> (A -> S -> B -> S -> Prop) -> Prop.
Hypothesis closed :
  forall Y k (Y' : A -> S -> Prop) (k' : A -> S -> B -> S -> Prop),
    C Y k -> (forall a t, Y' a t -> Y a t) ->
    (forall a t b u, k a t b u -> k' a t b u) -> C Y' k'.
Definition at_start s a t b u := m s a t -> X b u.

Theorem shared_start_choice :
  (exists Y k, may_start P m Y /\
     (forall a t b u, Y a t -> k a t b u -> X b u) /\ C Y k) <->
  exists s, P s /\ C (m s) (at_start s).
Proof.
  split.
  - intros (Y & k & (s & Ps & H) & K & Q).
    exists s. split; [exact Ps|].
    apply (closed Y k _ _ Q H).
    intros a t b u E M. exact (K a t b u (H a t M) E).
  - intros (s & Ps & Q). exists (m s), (at_start s).
    split; [exists s; split; [exact Ps|auto]|].
    split; [intros a t b u M K; exact (K M)|exact Q].
Qed.

Theorem independent_start_choice :
  (exists Y k, may_start P m Y /\ may_start P (seq m k) X /\ C Y k) <->
  exists s r, P s /\ P r /\ C (m s) (at_start r).
Proof.
  split.
  - intros (Y & k & (s & Ps & H) & (r & Pr & K) & Q).
    exists s,r. split; [exact Ps|]. split; [exact Pr|].
    apply (closed Y k _ _ Q H).
    intros a t b u E M. apply (K b u). now exists a,t.
  - intros (s & r & Ps & Pr & Q).
    exists (m s), (at_start r). split; [exists s; split; [exact Ps|auto]|].
    split; [|exact Q]. exists r. split; [exact Pr|].
    intros b u (a & t & M & E). exact (E M).
Qed.
End ChoiceOfStart.
