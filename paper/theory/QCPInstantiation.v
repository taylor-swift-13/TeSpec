From Coq Require Import List Bool ZArith.
Require Import DecisionCore QCPSpatial QCPTranslation.
Import ListNotations.

Definition spatial_ops : operations op :=
  Build_operations op QCPSpatial.sem QCPSpatial.emit
    QCPSpatial.emit_admissible QCPSpatial.emit_spec.

(* A branch owns the heap described by its predicate. Slot zero in
   postconditions names the actual result, including when the return
   observation is omitted. All other slots have the same numbering
   in guards, snapshots, and comparisons. *)
Definition precondition {na nw np} (g : condition na nw np) p args :=
  @Build_assertion op na nw np g (Own p) args.

Definition postcondition {na nw nq} (g : condition na nw (S nq)) p args :=
  @Build_assertion op na nw (S nq) g (Own p) (result na nw nq :: args).

Definition resource (o : op) :=
  match o with
  | Own p | MatchHeap p _ _ | Different _ _ p _ => p
  end.

Definition entry := @CheckEntry op.
Definition member ret snapshot := @CheckMember op
  (fun o => MatchHeap (resource o) ret snapshot).
Definition two returns memory := @CheckTwo op
  (fun a b => Different returns memory (resource a) (resource b)).

Section Concrete.
  Context {na nw np nq : nat}.
  Variable bs : list (binding na nw).
  Variable c : @contract op na nw np nq.

  Definition check := test spatial_ops na nw np nq bs c.
  Definition witness := possible spatial_ops na nw np nq bs c.

  Theorem check_spec q :
    check q <> Outside /\
    (check q = Invalid <-> ~ witness entry) /\
    (check q = Found <-> witness q) /\
    (check q = Excluded <-> witness entry /\ ~ witness q).
  Proof. apply test_spec. Qed.

  Theorem check_terminates q :
    exists b, DecisionCore.answer (paths spatial_ops na nw np nq bs c)
      (lower_request spatial_ops na nw np nq c q) = Some b.
  Proof. apply total. Qed.

  Theorem check_equivalence q rho :
    feasible rho (paths spatial_ops na nw np nq bs c)
      (lower_request spatial_ops na nw np nq c q) <-> witness q.
  Proof. apply translation_correct. Qed.
End Concrete.

(* At a concrete postcondition, recover the source-level existential
   heap and the observed result from the operand encoding. *)
Section Observations.
  Context {na nw np nq : nat}.
  Variable s : state na nw np nq.
  Local Notation Exit := (@assertion op na nw (S nq)).
  Local Notation payload_of := (@payload op na nw np nq (S nq) s).
  Local Notation valid_exit := (@models op spatial_ops na nw np nq (S nq) s).
  Local Notation tag := (@space op na nw (S nq)).

  Definition realizes l (a : Exit) h :=
    @satisfies na nw np nq (S nq) s l (@pure op na nw (S nq) a) /\
    denotes (resource (tag a)) (payload_of l a) h.

  Theorem observed_result l (g : condition na nw (S nq)) p args ret snapshot :
    let a := postcondition g p args in
    (valid_exit l a /\
     sem (MatchHeap (resource (tag a)) ret snapshot) (payload_of l a) []) <->
    exists h, realizes l a h /\
      (match ret with None => True | Some z => l First = z end) /\
      (match snapshot with None => True | Some m => exact h m end).
  Proof.
    cbv zeta. split.
    - intros [[H _] [h [D K]]]. exists h. split; [split; assumption|exact K].
    - intros [h [[H D] K]]. split.
      + split; [exact H|now exists h].
      + exists h. now split.
  Qed.

  Theorem observed_pair l r (g f : condition na nw (S nq)) p q args more ret mem :
    let a := postcondition g p args in
    let b := postcondition f q more in
    (valid_exit l a /\ valid_exit r b /\
     sem (Different ret mem (resource (tag a)) (resource (tag b)))
       (payload_of l a) (payload_of r b)) <->
    exists h k, realizes l a h /\ realizes r b k /\
      ((ret = true /\ l First <> r First) \/ (mem = true /\ apart h k)).
  Proof.
    cbv zeta. split.
    - intros [[H _] [[G _] [h [k [D [E K]]]]]].
      exists h,k. split; [split; assumption|].
      split; [split; assumption|exact K].
    - intros [h [k [[H D] [[G E] K]]]]. split.
      + split; [exact H|now exists h].
      + split; [split; [exact G|now exists k]|].
        exists h,k. split; [exact D|now split].
  Qed.
End Observations.

Module SourceExamples.
  Local Open Scope Z_scope.

  (* With and Require both use their first slot. Neither slot aliases
     the result. The With assignment is shared across both outcomes. *)
  Definition shared :=
    @Build_contract op 0 1 1 0
      [precondition (@Equal 0 1 1 (@Local 0 1 1 First) (@Numeral 0 1 1 0)) Emp []]
      [postcondition (@Equal 0 1 1 (result 0 1 0) (@WithVar 0 1 1 First)) Emp []].

  Example separate_scopes :
    check [BindWith 0 1 First 1] shared (member (Some 1) (Some [])) = Found.
  Proof. vm_compute. reflexivity. Qed.

  Example incompatible_bindings :
    check [BindWith 0 1 First 0; BindWith 0 1 First 1] shared entry = Invalid.
  Proof. vm_compute. reflexivity. Qed.

  Example one_shared_input : check [] shared (two true false) = Excluded.
  Proof. vm_compute. reflexivity. Qed.

  (* Both exits return zero. Only the final byte differs. *)
  Definition byte_exit v :=
    let k := @Numeral 0 0 1 in
    postcondition (@Equal 0 0 1 (result 0 0 0) (k 0))
      (Store (Cell (Layout 1 1 256 0 255) 1 2 (Some 3%nat) [4%nat]))
      [k 4; k 4; k v; k v].

  Definition alternatives := @Build_contract op 0 0 0 0
    [precondition (@Truth 0 0 0 true) Emp []] [byte_exit 42; byte_exit 43].

  Example match_second_exit :
    check [] alternatives (member (Some 0) (Some [(4,43)])) = Found.
  Proof. vm_compute. reflexivity. Qed.

  Example differing_heaps : check [] alternatives (two false true) = Found.
  Proof. vm_compute. reflexivity. Qed.
End SourceExamples.
