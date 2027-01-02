(* A certificate for a single operation before the first heap change.
   J is separation join. P, S and F describe the captured argument heap,
   live slots and retained caller frame. R is Require at fixed binders.
   Q is the typed request and L is the store of its pointer operand. *)
Section Local.
Context {H : Type}.
Variable J : H -> H -> H -> Prop.

Definition access_has (Q : H -> Prop) a :=
  exists u v, J u v a /\ Q u /\ True.

Definition access_local (R S Q : H -> Prop) :=
  forall a, (exists o s, J o s a /\ R o /\ S s) -> access_has Q a.

Definition access_stop (P S F Q : H -> Prop) (C : H -> H -> H -> Prop) :=
  exists o s a f w, P o /\ S s /\ F f /\ J o s a /\ J a f w /\
    C o s f /\ ~ access_has Q a.

(* The original entry, pointer slot and refutation share one decomposition.
   No part of f is available to the typed request. *)
Theorem access_origin (P R S F L Q : H -> Prop) C :
  (forall o, P o -> R o) -> (forall s, S s -> access_has L s) ->
  access_stop P S F Q C ->
  (~ (forall o, R o -> False)) /\
  access_stop (fun o => P o /\ R o) (fun s => S s /\ access_has L s) F Q C /\
  ~ access_local R S Q.
Proof.
  intros PR SL (o & s & a & f & w & HP & HS & HF & B & K & HC & N).
  pose proof (PR o HP) as HR. split.
  - intro Empty. exact (Empty o HR).
  - split.
    + exists o,s,a,f,w. exact (conj (conj HP HR) (conj (conj HS (SL s HS))
        (conj HF (conj B (conj K (conj HC N)))))).
    + intro Safe. apply N, Safe. exists o,s. exact (conj B (conj HR HS)).
Qed.
End Local.

(* X fixes values, layout and the operation site. Both relations are
   indexed by the very same input x, owned heap o and caller frame f.
   Only the view of the private slots s needs to agree. *)
Section Observations.
Context {X H V : Type}.
Variable view : H -> V.
Variables D T : X -> H -> H -> H -> Prop.

Definition access_cover :=
  forall x o f s, D x o f s -> exists t, T x o f t /\ view t = view s.

Theorem access_cover_exact :
  access_cover <->
  forall x o f (A : V -> Prop),
    (forall t, T x o f t -> A (view t)) ->
    (forall s, D x o f s -> A (view s)).
Proof.
  split.
  - intros Cover x o f A All s E.
    destruct (Cover x o f s E) as [t [Run Eq]]. rewrite <- Eq. now apply All.
  - intros Preserve x o f.
    apply (Preserve x o f (fun v => exists t, T x o f t /\ view t = v)).
    intros t Run. now exists t.
Qed.
End Observations.

Section Reachability.
Context {X H V : Type}.
Variable J : H -> H -> H -> Prop.
Variable reach : X -> H -> H -> H -> H -> H -> Prop.

Definition access_at x o f s :=
  exists a w, J o s a /\ J a f w /\ reach x o s a f w.

(* C is a sufficient obstruction, for example the conflict used by
   AccessSplit.denied. The view need only preserve the pointer and C.
   Reaching this site with the right split is a separate hypothesis. *)
Theorem access_transfer (view : H -> V) D (R F L Q : H -> Prop)
    (C : H -> H -> H -> Prop) x o f s :
  access_cover view D access_at ->
  (forall t, view t = view s -> access_has J L t /\ C o t f) ->
  (forall t a w, J o t a -> J a f w -> C o t f -> ~ access_has J Q a) ->
  D x o f s -> R o -> F f ->
  exists t a w, reach x o t a f w /\ R o /\ F f /\ J o t a /\ J a f w /\
    access_has J L t /\ C o t f /\ ~ access_has J Q a.
Proof.
  intros Cover Keep Deny E HR HF.
  destruct (Cover x o f s E) as [t [(a & w & B & K & Run) Eq]].
  destruct (Keep t Eq) as [Ptr Block].
  exists t,a,w. exact (conj Run (conj HR (conj HF (conj B (conj K
    (conj Ptr (conj Block (Deny t a w B K Block)))))))).
Qed.
End Reachability.

(* Even matching the concrete slots with the same frame and, separately,
   with the same input does not preserve assertions for the pair. *)
Example access_mixed_origins :
  let D := fun i (_ : bool) f s => s = negb (xorb i f) in
  let T := fun i (_ : bool) f s => s = xorb i f in
  (forall i f s, D i false f s -> exists j, T j false f s) /\
  (forall i f s, D i false f s -> exists g, T i false g s) /\
  (forall s, T true false false s -> s = true) /\
  (exists s, D true false false s /\ s <> true) /\
  ~ access_cover (fun b => b) D T.
Proof.
  cbv beta zeta. split.
  - intros i f s E. exists (negb i). destruct i,f; exact E.
  - split.
    + intros i f s E. exists (negb f). destruct i,f; exact E.
    + split; [intros s E; exact E|]. split.
      * exists false. split; [reflexivity|discriminate].
      * intro Cover. destruct (Cover true false false false eq_refl) as [t [Y N]].
        cbn in *. congruence.
Qed.

(* One byte. None means absent. Some false and Some true are respectively
   uninitialized and initialized. Both satisfy the unspecified store. *)
Example access_unspecified :
  let J := fun l r h : option bool =>
    (l = None /\ h = r) \/ (r = None /\ h = l) in
  let R := fun h => h = Some false \/ h = Some true in
  let Q := fun h => h = Some true in
  let empty := fun h : option bool => h = None in
  access_stop J R empty empty Q (fun o _ _ => o = Some false) /\
  exists o s a f w, R o /\ empty s /\ empty f /\ J o s a /\ J a f w /\ access_has J Q a.
Proof.
  cbv beta zeta. split.
  - exists (Some false), None, (Some false), None, (Some false).
    repeat split; try (right; split; reflexivity); try (left; reflexivity).
    intros (u & v & [[A B]|[A B]] & E & _); congruence.
  - exists (Some true), None, (Some true), None, (Some true).
    split; [now right|]. split; [reflexivity|]. split; [reflexivity|].
    split; [now right|]. split; [now right|]. exists (Some true), None.
    split; [now right|]. now split.
Qed.
