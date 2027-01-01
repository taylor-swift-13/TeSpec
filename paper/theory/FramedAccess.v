From Coq Require Import List ZArith Lia.
Require Import QCPSpatial.
Local Open Scope Z_scope.

(* Even a write requiring no initialized value needs a typed subheap
   covering its starting address. Exactness includes all bytes of a cell. *)
Definition can_supply (h : heap) t p v :=
  exists u k, disjoint u k /\ union u k h /\ typed_store t p v u.

Lemma supplied_byte h t p v :
    can_supply h t p v -> exists b, h p = Some b.
Proof.
  intros (u & k & _ & U & V & bs & C & E).
  unfold valid in V. unfold contents in C. destruct C as [L _].
  destruct bs as [|b bs]; [simpl in L; lia|].
  exists b. apply (proj2 (U _ _)). left. apply (proj2 (E _ _)). now left.
Qed.

Theorem foreign_access_denied h k t p v :
    disjoint h k -> can_supply k t p v ->
    ~ exists t' v', can_supply h t' p v'.
Proof.
  intros D F (t' & v' & H).
  destruct (supplied_byte _ _ _ _ F) as [b B].
  destruct (supplied_byte _ _ _ _ H) as [c C].
  exact (D p c b C B).
Qed.

(* Project a separating probe model back to one counterexample.
   Does not infer absence of permission from a failed proof search. *)
Definition needs_at (H : heap -> Prop) (p : Z) :=
  forall h, H h -> exists t v, can_supply h t p v.

Theorem separating_probe_refutes (H : heap -> Prop) t p v :
    (exists whole h k, H h /\ disjoint h k /\ union h k whole /\ typed_store t p v k) ->
    ~ needs_at H p.
Proof.
  intros (whole & h & k & P & D & _ & V) Need.
  eapply (foreign_access_denied h k t p v D); [|exact (Need h P)].
  exists k, (fun _ => None). split.
  - intros a b c E Contra. discriminate.
  - split; [|exact V].
    intros i b. split; [intros ->; now left|].
    intros [E|F]; [exact E|discriminate].
Qed.

(* The expression for a slot may use the allocation base or the address
   passed to a callee. The interpretation of all the cells, including
   their initialization state, is the same on the very same subheap. *)
Fixpoint owns_interval (t : layout) (at_index : Z -> Z)
    (lo : Z) (values : list (option Z)) (h : heap) : Prop :=
  match values with
  | nil => forall p, h p = None
  | v :: tail =>
    exists cell rest, disjoint cell rest /\ union cell rest h /\
      typed_store t (at_index lo) v cell /\
      owns_interval t at_index (lo + 1) tail rest
  end.

Definition index_address (t : layout) p i := p + i * Z.of_nat (width t).

Theorem shift_interval t p delta lo values h :
  owns_interval t (index_address t (index_address t p delta)) lo values h <->
  owns_interval t (index_address t p) (delta + lo) values h.
Proof.
  revert h lo. induction values as [|v vs IH]; intros h lo; [reflexivity|].
  cbn [owns_interval].
  replace (index_address t (index_address t p delta) lo)
    with (index_address t p (delta + lo)) by (unfold index_address; ring).
  replace (delta + lo + 1) with (delta + (lo + 1)) by lia.
  split; intros (c & r & D & U & T & Own); exists c, r;
    (split; [exact D|]; split; [exact U|]; split; [exact T|]; now apply IH).
Qed.
