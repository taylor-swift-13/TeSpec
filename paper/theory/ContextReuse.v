(* Reusing information from the surrounding proof and the caller.
   We work on interpreted relations, spatial views and typed input slots.
   Resolving names and types, elaborating QCP assertions and producing the
   search candidates are obligations of the front end. These lemmas concern
   the checks on candidates and make no claim about success of search. *)
From Coq Require Import List ZArith Sorting.Permutation.
Require Import CallEffects ResourceCuts ObservationFrames ObservedCells
  ObservedPartition ExactImages.
Import ListNotations.
Set Implicit Arguments.

(* The graph contains both the result and the final state. Each unfolding
   uses a proved equation for the selected definition. Finite derivations
   can expose several mutually dependent definitions underneath binds. *)
Section Graph.
  Context {S : Type}.

  Inductive graph_step : forall A : Type, program S A -> program S A -> Prop :=
  | GraphId A (m : program S A) : graph_step m m
  | GraphReverse A (m p : program S A) :
      graph_step m p -> graph_step p m
  | GraphCompose A (m p q : program S A) :
      graph_step m p -> graph_step p q -> graph_step m q
  | GraphEquation I A (f : I -> program S A)
      (body : (I -> program S A) -> I -> program S A) :
      (forall i s a t, f i s a t <-> body f i s a t) ->
      forall i, graph_step (f i) (body f i)
  | GraphBind A B (m p : program S A) (k l : A -> program S B) :
      graph_step m p -> (forall a, graph_step (k a) (l a)) ->
      graph_step (bind m k) (bind p l)
  | GraphLeft A B (a : A) (k : A -> program S B) :
      graph_step (bind (ident a) k) (k a)
  | GraphRight A (m : program S A) :
      graph_step (bind m ident) m
  | GraphAssoc A B C (m : program S A)
      (k : A -> program S B) (l : B -> program S C) :
      graph_step (bind (bind m k) l) (bind m (fun a => bind (k a) l)).

  Theorem graph_step_sound {A} (m p : program S A) :
      graph_step m p -> forall s a t, m s a t <-> p s a t.
  Proof.
    induction 1 as [A m|A m p _ IH|A m p q _ IH _ JH|I A f body Eq i|
      A B m p k l _ IH _ JH|A B a k|A m|A B C m k l]; intros s b u.
    - reflexivity.
    - symmetry. apply IH.
    - rewrite IH. apply JH.
    - apply Eq.
    - split; intros (x & t & H & K); exists x, t.
      + rewrite <- IH, <- JH. auto.
      + rewrite IH, JH. auto.
    - split.
      + intros (x & t & [-> ->] & H). exact H.
      + intro H. exists a, s. repeat split. exact H.
    - split.
      + intros (x & t & H & [-> ->]). exact H.
      + intro H. exists b, u. repeat split. exact H.
    - split.
      + intros (y & t & (x & r & H & K) & L). exists x, r. split; [exact H|].
        now exists y, t.
      + intros (x & r & H & y & t & K & L). exists y, t. split; [|exact L].
        now exists x, r.
  Qed.

  Corollary graph_cancel {A B} (m : program S A)
      (k : A -> program S B) (l : B -> program S A) :
      (forall a, graph_step (bind (k a) l) (ident a)) ->
      graph_step (bind (bind m k) l) m.
  Proof.
    intro H. eapply GraphCompose; [apply GraphAssoc|].
    eapply GraphCompose; [|apply GraphRight]. now apply GraphBind; [apply GraphId|].
  Qed.

  Theorem graph_reuse {A} (m p : program S A) (P : S -> Prop) s :
      graph_step m p -> P s ->
      safeExec P m (p s) /\ safeExec P m (bind p ident s).
  Proof.
    intros Eq H. split; exists s; split; try exact H; intros a t K.
    - now apply (graph_step_sound Eq).
    - exists a, t. split; [now apply (graph_step_sound Eq)|split; reflexivity].
  Qed.

  (* A singleton source state lets us eliminate quantification over all
     continuations. A graph obtained by rewriting can be used directly. *)
  Theorem graph_return_exact {A} (m p : program S A) (P E : S -> Prop) s (a : A) :
      graph_step m p -> P s -> (forall t, P t -> t = s) ->
      (safeExec E (ident a) (bind p ident s) <->
       forall B (k : A -> program S B) X,
         safeExec P (bind m k) X -> safeExec E (k a) X).
  Proof.
    intros Eq H U. rewrite <- (exact_return P m s E a H U).
    assert (G : graph_step (bind m ident) (bind p ident)).
    { apply GraphBind; [exact Eq|intro; apply GraphId]. }
    split; intros [t [T K]]; exists t; split; [exact T| |exact T|];
      intros x r I; apply (graph_step_sound G); now apply K.
  Qed.
End Graph.

(* A missing spatial component can be added if it holds on the empty
   heap. A predicate may also admit other, nonempty interpretations. *)
Import SpatialCuts.

Lemma neutral_pieces_exact xs :
    pieces xs [] <-> Forall (fun P : view => P []) xs.
Proof.
  induction xs as [|P xs IH].
  - split; intro H; [constructor|exists []; split; constructor].
  - split.
    + intros (parts & R & E).
      inversion R as [|? d ? rest H T]; subst.
      change (Permutation [] (d ++ flat_map (@id heap) rest)) in E.
      apply Permutation_nil, app_eq_nil in E as [-> E].
      constructor; [exact H|]. apply IH. exists rest.
      split; [exact T|now rewrite E].
    + intro H. inversion H as [|? ? U V]; subst.
      apply IH in V as (parts & R & E).
      exists ([] :: parts). split; [now constructor|exact E].
Qed.

(* Eliminating an index requires an inconsistency proof for that branch.
   Every surviving branch chooses its own hidden target witness. The
   proof of the join can use imported spatial laws. Both views own the
   identical subheap d and the frame f is shared without being opened. *)
Theorem hidden_frame_reuse {I J : Type} n (src : I -> list view)
    (dst : J -> list view) (keep : I -> bool) F h :
    (forall i d, keep i = false -> legal n d -> pieces (src i) d -> False) ->
    (forall i, keep i = true -> exists j extras,
      Forall (fun P : view => P []) extras /\ plan n (src i ++ extras) (dst j)) ->
    legal n h -> (exists i, pieces (src i ++ F) h) ->
    exists i j d f, keep i = true /\ Permutation h (d ++ f) /\
      pieces F f /\ pieces (src i) d /\ pieces (dst j) d.
Proof.
  intros Exclude Pack L [i H]. apply regroup in H as (d & f & E & R & K).
  pose proof (legal_prefix n d f (legal_perm n E L)) as D.
  destruct (keep i) eqn:A; [|exfalso; exact (Exclude i d A D R)].
  destruct (Pack i A) as (j & extras & N & P).
  exists i, j, d, f. repeat split; try assumption.
  apply (cuts_sound P D), regroup. exists d, [].
  split; [now rewrite app_nil_r|]. split; [exact R|now apply neutral_pieces_exact].
Qed.

Example neutral_reject_owned c :
    ~ pieces [owns c] [].
Proof.
  intro H. apply neutral_pieces_exact in H. inversion H. discriminate.
Qed.

(* T is the resolved type of the missing input. Each unresolved slot has
   one eligibility bit for value sort, occurrence in Require and type.
   The head frame lists all caller slots of that type, including unusable
   slots as None. A live slot contains a closed value. At top level the
   front end supplies the in-scope input table as the head frame. *)
Definition scope_pick {T : Type} (holes : list bool)
    (stack : list (list (option T))) : option T :=
  match holes, stack with
  | [true], [Some x] :: _ => Some x
  | _, _ => None
  end.

Lemma scope_pick_exact {T} holes stack (x : T) :
    scope_pick holes stack = Some x <->
    holes = [true] /\ exists outer, stack = [Some x] :: outer.
Proof.
  split.
  - destruct holes as [|[|] [|b bs]], stack as [|fr outer]; try discriminate.
    destruct fr as [|[y|] [|z zs]]; try discriminate.
    intro E. inversion E. split; [reflexivity|now exists outer].
  - intros [-> [rest ->]]. reflexivity.
Qed.

Section Retry.
  Context {T X A : Type} (dec : forall x y : X, {x = y} + {x <> y}).
  Variable writable : X -> bool.
  Variable accepts : T -> A -> (X -> option Z) -> bool.
  Variable keys : list X.
  Variable requirement : T -> @partition_tree X A.
  Variable seed : X -> option Z.

  (* Only the eligibility check comes from the blocked attempt. Matching
     restarts on the original caller heap and original rigid parameters.
     The selected value instantiates the full tree before any new reads. *)
  Definition scoped_retry holes (stack : list (list (option T))) h :=
    match scope_pick holes stack with
    | None => None
    | Some x =>
        option_map (fun answer => (x, answer))
          (partition_run dec writable (accepts x) keys false (requirement x) seed h)
    end.

  Theorem scoped_retry_exact holes stack h x a vs b :
      scoped_retry holes stack h = Some (x, (a, vs, b)) <->
      holes = [true] /\ (exists outer, stack = [Some x] :: outer) /\
      partition_run dec writable (accepts x) keys false (requirement x) seed h =
        Some (a, vs, b).
  Proof.
    unfold scoped_retry. split.
    - destruct (scope_pick holes stack) as [y|] eqn:S; [|discriminate].
      destruct (partition_run _ _ _ _ _ _ _ _) as [out|] eqn:M; [|discriminate].
      intro R. inversion R; subst. apply scope_pick_exact in S. tauto.
    - intros [H [E R]]. rewrite (proj2 (scope_pick_exact holes stack x) (conj H E)), R.
      reflexivity.
  Qed.

  Lemma exported_slots (ks : list X) s vs :
      partition_export ks s = Some vs -> map s ks = map (@Some Z) vs.
  Proof.
    revert vs. induction ks as [|k ks IH]; intros vs H; simpl in *.
    - now inversion H.
    - destruct (s k) as [v|] eqn:V; [|discriminate].
      destruct (partition_export ks s) as [tail|] eqn:E; [|discriminate].
      inversion H; subst. simpl. now rewrite (IH tail eq_refl).
  Qed.

  (* Before trusting any semantic guard we can certify the bookkeeping.
     All exported slots have values even if some local witnesses do not.
     The footprint and frame account for the entire original heap. *)
  Theorem scoped_retry_accounting holes stack h x a vs b :
      scoped_retry holes stack h = Some (x, (a, vs, b)) ->
      refines_binding writable seed (updated b) /\
      map (updated b) keys = map (@Some Z) vs /\
      Permutation h (observed b ++ remainder b).
  Proof.
    intro R. apply scoped_retry_exact in R as (_ & _ & M).
    destruct (@partition_run_sound X A dec writable (accepts x) keys
      (fun _ _ => True) (fun _ _ _ _ _ => I) false (requirement x) seed h a vs b M)
      as (U & E & P & _).
    split; [exact U|]. split; [exact (exported_slots keys (updated b) E)|exact P].
  Qed.

  (* The fold premise validates the whole original spatial assertion
     under the same tuple that instantiates the successor. keys lists
     all remaining exported inputs. Local witnesses stay inside the path.
     The proof of liveness and every continuation obligation are separate. *)
  Context {Y B : Type} (decl : T -> list Z -> contract Y B).
  Variable guard : T -> A -> (X -> Z) -> Prop.
  Variable next : Z -> heap -> @tree Y B.
  Theorem scoped_retry_call n holes stack h x a vs b input :
      let c := decl x vs in
      scoped_retry holes stack h = Some (x, (a, vs, b)) ->
      legal n h -> agrees seed input ->
      (forall t s, accepts x t s = true -> forall r, agrees s r -> guard x t r) ->
      (forall r u, agrees_on_inputs writable seed input r ->
        partition_path (guard x) (requirement x) a r u ->
        region (decl x (map r keys)) u) ->
      caller c h -> pre_fact c -> frame c (remainder b) ->
      (exists z v k, permits n c (observed b) (remainder b) z v k) ->
      (forall z v k, permits n c (observed b) (remainder b) z v k ->
        incl (remainder b) k -> winning n (next v k) k) ->
      winning n (Invoke c next) h.
  Proof.
    intros c R L U G Fold C P F Live Continue.
    apply scoped_retry_exact in R as (_ & _ & M).
    exact (@partition_call X A dec writable (accepts x) keys (guard x) G
      n (requirement x) seed h a vs b input U L Y B (decl x) next
      M Fold C P F Live Continue).
  Qed.
End Retry.

Example scope_reject_shadow :
    scope_pick [true] [[None]; [Some true]] = None.
Proof. reflexivity. Qed.

Example scope_reject_two_slots {T} (x : T) :
    scope_pick [true] [[Some x; Some x]] = None.
Proof. reflexivity. Qed.

(* The head slot supplies a proposal, never a necessity claim. A failed
   proposal can coexist with a satisfying interpretation of Require. *)
Example failed_retry_feasible :
    let accept := fun x (_ : unit) (_ : bool -> option Z) => x in
    let req := fun _ : bool => @PartitionLeaf bool unit tt in
    let blank := fun _ : bool => @None Z in
    let run := scoped_retry Bool.bool_dec (fun _ => false) accept [] req blank in
    run [true] [[Some false]; [Some true]] [] = None /\
    exists x answer, partition_run Bool.bool_dec (fun _ => false) (accept x)
      [] false (req x) blank [] = Some answer.
Proof. split; [reflexivity|exists true; eexists; reflexivity]. Qed.
