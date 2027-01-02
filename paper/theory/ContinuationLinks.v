(* A cut changes the local program and can change its allowed starting
   states. The same caller observes results and final states at both cuts. *)
Require Import CallImages.

Section Links.
Context {S A : Type}.
Definition transport (P : S -> Prop) (m : S -> A -> S -> Prop)
                     (Q : S -> Prop) (k : S -> A -> S -> Prop) :=
  forall s, P s -> exists t, Q t /\ forall a u, k t a u -> m s a u.

(* The new start may depend on the old one but must work uniformly over
   all results. Necessity instantiates the post with a single graph row. *)
Theorem transport_exact P m Q k :
  transport P m Q k <->
  forall X, may_start P m X -> may_start Q k X.
Proof.
  split.
  - intros Link X (s & Ps & Safe).
    destruct (Link s Ps) as (t & Qt & Sub).
    exists t. split; [assumption|]. intros a u E. exact (Safe a u (Sub a u E)).
  - intros T s Ps. apply (T (m s)). exists s. split; [assumption|auto].
Qed.

Lemma transport_compose P m Q k R j :
  transport P m Q k -> transport Q k R j -> transport P m R j.
Proof.
  intros F G. apply transport_exact. intro X.
  intro H. apply (proj1 (transport_exact _ _ _ _) G X).
  exact (proj1 (transport_exact _ _ _ _) F X H).
Qed.

(* A suffix can be nondeterministic. Only the prefix needs a witness.
   The observation includes the state reached at the cut. *)
Theorem prefix_transport {B : Type} (P : S -> Prop) (f : S -> B -> S -> Prop)
    (g : B -> S -> A -> S -> Prop) (b : B) (t : S)
    (step : forall s, P s -> f s b t) :
  transport P (seq f g) (eq t) (g b).
Proof.
  intros s Ps. exists t. split; [reflexivity|].
  intros a u E. exists b,t. split; [apply step; assumption|assumption].
Qed.

(* At a concrete call the preceding start is fixed. *)
Corollary prefix_at {B : Type} (f : S -> B -> S -> Prop)
    (g : B -> S -> A -> S -> Prop) s b t X :
  f s b t -> may_start (eq s) (seq f g) X -> may_start (eq t) (g b) X.
Proof.
  intros Edge. apply (proj1 (transport_exact _ _ _ _)).
  apply prefix_transport. intros q E. subst q. exact Edge.
Qed.

(* The tail run is a separate obligation. From safety alone one cannot
   extract an outcome. A triple about the original operation applies
   only to the run recovered from its image. *)
Theorem project_terminal (P Q : S -> Prop) m k t a u
    (post : A -> S -> Prop) :
  (forall v, Q v -> v = t) ->
  may_start Q k (image P m) ->
  k t a u ->
  guarantees P m post ->
  post a u.
Proof.
  intros EqT (v & Qv & Safe) End Rules.
  rewrite (EqT v Qv) in Safe.
  apply (proj1 (least_image P m post) Rules). exact (Safe a u End).
Qed.

(* Export after checking a different quantified heap at every cut.
   The exported certificate has no free branch or local heap variable. *)
Theorem extend_package {Heap : Type} (old : Prop) (vc : Heap -> Prop)
    (P Q : S -> Prop) m k X :
  old /\ may_start P m X ->
  transport P m Q k ->
  (may_start Q k X -> forall h, vc h) ->
  (forall h, vc h) /\ may_start Q k X.
Proof.
  intros [_ A0] L Check.
  pose proof (proj1 (transport_exact _ _ _ _) L X A0) as B. exact (conj (Check B) B).
Qed.
End Links.

(* Even a nonempty execution from one allowed start cannot witness
   another start's result. The suffix here forces false. *)
Example prefix_needs_the_same_start :
  let f := fun (s : bool) (a : bool) (t : bool) => a = s /\ t = s in
  let g := fun a (t : bool) (r : bool) u => r = a /\ u = t in
  let X := fun (r : bool) (_ : bool) => r = true in
  may_start (fun _ => True) (seq f g) X /\ f false false false /\
  ~ may_start (eq false) (g false) X.
Proof.
  cbn. split.
  - exists true. split; [exact I|].
    intros a u (b & v & [E _] & [F _]). now rewrite F, E.
  - split; [auto|]. intros (s & _ & H).
    specialize (H false s (conj eq_refl eq_refl)). discriminate.
Qed.

Example no_endpoint_from_safety :
  let empty := fun (_ : unit) (_ : bool) (_ : unit) => False in
  may_start (eq tt) empty (image (eq tt) empty) /\
  ~ (exists a s, image (eq tt) empty a s).
Proof.
  split.
  - exists tt. split; [reflexivity|]. intros a u H. contradiction.
  - intros (a & s & v & _ & H). contradiction.
Qed.
