"""Propose return witnesses and check them against the original QCP roots.

The Python side supplies terms only. In the generated Rocq program,
`check_observation` fixes one heap before splitting a conjunction. Pure
goals use computation, continuation application or finite bounds. Spatial
goals fold constructors and check all cells by entailment. The two parts
share existential witnesses, so satisfying them on different lists or
different heaps cannot close the proof.

Search depth, constructor alternatives and enumeration sizes are limits
on tactics. They introduce no bounds on universally quantified variables.
"""

from string import Template

from .auto_post_views import list_terms, scalar_runs


def observed_tactics(final, bindings, returned, stores):
    """Every proposed value must close the full goal in the original environment."""
    terms = list_terms(final, bindings, returned) + ["(@nil _)"]
    choices = " | ".join(
        f"solve [exists {value}; check_observation state cells n]" for value in terms
    )
    # For an inductive witness, try a nonempty constructor with empty
    # recursive children. Only its remaining fields can consume scalar cells.
    shapes = []
    for values in scalar_runs(final):
        if 1 <= len(values) <= 8:
            args = " | ".join(f"exact ({x})%Z" for x in values)
            shapes.append(
                "(constructor 2; try (lazymatch goal with |- T => constructor 1 end)); "
                + "["
                + args
                + "]"
            )
        if len(shapes) >= 8:
            break
    shapes.append("constructor 1")
    folds = " | ".join(
        f"solve [let w := constr:(ltac:({step}) : T) in finish_shape w]"
        for step in dict.fromkeys(shapes)
    )
    candidates = " | ".join(
        f"solve [measured_witness; finite_using ({value} : list Z)]" for value in terms
    )
    # Substitute once. Record constructors in the input can have the same
    # spelling as a placeholder, including in a measured witness.
    from .auto_bound_entry import _STORES

    weaken = " | ".join(f"apply store_{ty}_undef_store_{ty}" for ty in _STORES.values())
    return _TACTICS.substitute(
        weaken=weaken,
        measured=candidates, stores=stores, shapes=folds, choices=choices
    )


_TACTICS = Template(r"""
Ltac closed_order :=
  lazymatch goal with
  | |- (?x <= ?y)%Z => is_ground x; is_ground y; vm_compute; discriminate
  | |- (?x >= ?y)%Z => is_ground x; is_ground y; vm_compute; discriminate
  | |- (?x < ?y)%Z => is_ground x; is_ground y; vm_compute; reflexivity
  | |- (?x > ?y)%Z => is_ground x; is_ground y; vm_compute; reflexivity
  end.
Ltac rel_run fuel :=
  lazymatch fuel with
  | S ?f => first [reflexivity | exact I | assumption | solve [closed_order] |
     lazymatch goal with
     | |- ~ ?p => is_ground p; vm_compute; intuition discriminate
     | _ =>
       hnf; lazymatch goal with
       | |- exists _ : nat, _ => exists 8%nat; rel_run f
       | |- exists _ : unit, _ => exists tt; rel_run f
       | |- exists _, _ => eexists; rel_run f
       | |- _ /\ _ => split; rel_run f
       | |- _ \/ _ => first [solve [left; rel_run f] | right; rel_run f]
       | |- List.Forall _ _ => constructor; rel_run f
       | _ => first [solve [constructor; rel_run f] | vm_compute; intuition discriminate]
       end
     end]
  end.
Ltac continue_return :=
  hnf; first [exists tt; split; [exact I|] | eexists; split; [reflexivity|]];
  hnf; intros;
  match goal with K : _ |- _ => destruct K end; subst; rel_run 128%nat.
Ltac clean_bounds :=
  repeat match goal with
  | H : ?x = _ |- _ => is_var x; subst x
  | H : _ = ?x |- _ => is_var x; subst x
  | H : _ /\ _ |- _ => destruct H
  | H : context [Zlength ?l] |- _ =>
     is_ground l; let n := eval vm_compute in (Zlength l) in progress change (Zlength l) with n in H
  | H : ?P |- _ => let Q := eval hnf in P in
    lazymatch Q with
    | _ /\ _ => destruct H
    | exists _, _ => destruct H
    end
  end.
Ltac cut_length :=
  match goal with
  | H : @eq (list ?A) ?x ?y |- _ =>
    apply (f_equal (@List.length A)) in H;
    repeat (rewrite List.length_app in H; cbn [List.length] in H); lia
  end.
(* When a score is a length, an ordered index range is a possible witness.
   The upper bound covers *every* competing list, including symbolic ones. *)
Lemma increasing_length (xs : list Z) (limit : Z) :
  0 <= limit ->
  List.Forall (fun i => 0 <= i < limit) xs ->
  (forall i j, 0 <= i /\ i < j /\ j < Zlength xs ->
       Znth i xs 0 < Znth j xs 0) ->
  Zlength xs <= limit.
Proof.
  intros pos range strict.
  assert (at_index : forall n : nat, Z.of_nat n < Zlength xs ->
           0 <= Znth (Z.of_nat n) xs 0 < limit).
  { intros n H. rewrite List.Forall_forall in range. apply range.
    unfold Znth. rewrite Nat2Z.id. apply List.nth_In.
    rewrite Zlength_correct in H. lia. }
  assert (step : forall n : nat, Z.of_nat n < Zlength xs ->
           Z.of_nat n <= Znth (Z.of_nat n) xs 0).
  { induction n as [|n IH]; intros H.
    - apply (at_index O H).
    - pose proof (strict (Z.of_nat n) (Z.of_nat (S n)) ltac:(lia)).
      specialize (IH ltac:(lia)). lia. }
  destruct (Z_le_gt_dec (Zlength xs) limit); [assumption |].
  specialize (step (Z.to_nat limit) ltac:(lia)).
  specialize (at_index (Z.to_nat limit) ltac:(lia)). lia.
Qed.
Ltac index_limit :=
  match goal with
  | H : List.Forall (fun i => 0 <= i < ?n) ?xs |- Zlength ?xs <= ?k =>
      let B := fresh in
      assert (B : Zlength xs <= n) by
        (apply increasing_length; [lia | exact H | assumption]);
      let score := eval vm_compute in k in change (Zlength xs <= score); lia
  end.
Ltac index_witness :=
  lazymatch goal with
  | |- exists xs : list Z, _ /\ Zlength xs = ?score =>
      is_ground score;
      let n := eval vm_compute in (Z.to_nat score) in
      let ok := eval vm_compute in (Nat.leb n 8) in constr_eq ok true;
      let xs := eval vm_compute in (List.map Z.of_nat (List.seq O n)) in
      exists xs; split; [split | reflexivity]
  end.
Ltac first_index :=
  match goal with
  | H : forall i : Z, 0 <= i < ?n -> _ |- _ =>
      destruct (Z_le_gt_dec n 0);
      [lia | specialize (H 0%Z ltac:(lia)); revert H;
             repeat split_index; intros; first [lia | discriminate]]
  end.
(* An indexed inductive may have a constructor whose conclusion
   adds an increment. Try the zero predecessor, checking all premises. *)
Ltac initial_step :=
  lazymatch goal with
  | |- ?R ?k =>
    is_ground k;
    first [solve [constructor 1]
          | change (R (0%Z + k)%Z); constructor 2;
            first [solve [constructor 1] | solve [simpl; intuition congruence] | lia]]
  end.
Ltac finite_prop fuel :=
  lazymatch fuel with
  | S ?f =>
    first [reflexivity | assumption | exact I | solve [discriminate] | solve [closed_order]
      | solve [finite_permutation]
      | lazymatch goal with
        | |- _ /\ _ => split; finite_prop f
        | |- _ \/ _ => first [solve [left; finite_prop f] | right; finite_prop f]
        | |- _ <-> _ => split; finite_prop f
        | |- List.Forall _ _ => constructor; finite_prop f
        | |- forall _, _ => intros; clean_bounds;
          first [solve [cut_length] | solve [index_limit] | solve [lia]
                | solve [split_index; finite_prop f] | finite_prop f]
        | |- exists _ : list Z, _ => index_witness; finite_prop f
        | |- exists _ : Z, _ => first [solve [split_index; finite_prop f] | solve [exists 0%Z; finite_prop f]
            | solve [exists 1%Z; finite_prop f] | solve [exists 2%Z; finite_prop f] | eexists; finite_prop f]
        | |- @eq _ _ _ => first [lia | split_index; finite_prop f | first_index]
        | |- ~ _ => first [solve [split_index; finite_prop f]| vm_compute; intuition discriminate]
        | |- (?x <= ?y)%Z => first [lia | split_index; finite_prop f | first_index]
        | |- (?x >= ?y)%Z => first [lia | split_index; finite_prop f | first_index]
        | |- (?x < ?y)%Z => first [lia | split_index; finite_prop f | first_index]
        | _ => first [solve [initial_step] | progress hnf; finite_prop f | lia | split_index; finite_prop f]
        end]
  end.
(* Bounded search for a satisfying list of distinct indices, then
   eliminate all competitors from their own range and NoDup evidence.
   Exhausting fuel without closing every branch fails the tactic. *)
Ltac choose_subsequence xs acc :=
  lazymatch xs with
  | nil => exists acc; vm_compute; repeat split;
      first [reflexivity | discriminate | solve [repeat constructor; simpl; intuition congruence]
            | intros; intuition (subst; try congruence; try discriminate)]
  | ?h :: ?t =>
      first [solve [choose_subsequence t (h :: acc)%list] | choose_subsequence t acc]
  end.
Ltac eliminate_lists fuel xs :=
  let y := fresh in let ys := fresh in
  destruct xs as [ | y ys ];
  [ first [closed_order | reflexivity |
      match goal with H : forall i j, List.In i ?l -> List.In j ?l -> _ |- _ =>
       match l with context [?x :: ?t] =>
        match t with context [?b :: _] =>
          pose proof (H x b ltac:(simpl; tauto) ltac:(simpl; tauto) ltac:(discriminate));
          vm_compute in *; intuition discriminate
        end
       end
      end ]
  | lazymatch fuel with
    | S ?f =>
      match goal with
      | N : List.NoDup (y :: ys), R : List.Forall _ (y :: ys) |- _ =>
        inversion N; clear N; inversion R; clear R; subst; clean_bounds;
        split_index;
        first [solve [match goal with H : ~ List.In _ _ |- _ => exfalso; apply H; simpl; tauto end]
              | eliminate_lists f ys]
      end
    end].
Ltac finite_subset :=
  measured_witness;
  [ hnf; match goal with
    | |- context [Zlength ?xs] =>
        let items := eval vm_compute in (List.rev (List.map Z.of_nat (List.seq O (List.length xs)))) in
        let limit := eval vm_compute in (Nat.leb (List.length items) 4) in
        constr_eq limit true; choose_subsequence items (@nil Z)
    end
  | intros; clean_bounds;
    match goal with
    | H : List.NoDup ?xs |- _ => eliminate_lists 5%nat xs
    end ].

Ltac observed_fact :=
  first [reflexivity | solve [closed_order] | solve [finite_permutation]
        | solve [continue_return] | solve [finite_prop 48%nat] | solve [measured_witness; finite_prop 48%nat] | $measured | solve [finite_subset]].

Ltac relation_fact :=
  intros; repeat split; intros; try solve [reflexivity | contradiction | discriminate | lia];
  repeat match goal with
    | H : ?x = Some ?v |- _ =>
      let r := eval hnf in x in
      lazymatch r with
      | if ?d then _ else _ =>
        change x with r in H; destruct d; [first [discriminate | injection H as H; subst] | discriminate]
      end
    | H : ?P |- _ => let Q := eval hnf in P in
      lazymatch Q with
      | exists _, _ => destruct H
      | _ /\ _ => destruct H
      | False => destruct H
      | _ \/ _ => destruct H as [H|H]; [ | solve [destruct H | contradiction]]
      end
    | H : ?x = _ |- _ => is_var x; subst x
    | H : _ = ?x |- _ => is_var x; subst x
    end;
    try solve [intros; contradiction | hnf; intros; vm_compute in *; tauto | congruence | reflexivity | lia
               | eexists; split; [hnf; left; reflexivity | split; reflexivity]
               | lazymatch goal with |- ?x = Some ?v =>
                 let r := eval hnf in x in change x with r;
                 lazymatch r with if ?d then _ else _ => let E := fresh in destruct d as [E|E]; [reflexivity | exfalso; apply E; reflexivity] end end].

Ltac unfold_head :=
  lazymatch goal with |- ?l |-- ?p =>
    let q := eval red in p in change (l |-- q)
  end.
Ltac slots :=
  cbv beta iota zeta delta
    [Z.add Z.mul Z.sub Z.opp Z.pos_sub Z.double Z.succ_double Z.pred_double Pos.sub Pos.add Pos.mul Pos.succ].
Ltac finish_shape w :=
  Exists w;
  lazymatch goal with
  | |- ?l |-- ?a && ?b =>
     let r := eval red in b in change (l |-- a && r)
  end;
  slots; repeat pointer_witness; entailer!; relation_fact.
Ltac fold_cells :=
  unfold_head; slots;
  lazymatch goal with
  | |- _ |-- @naive_C_Rules.exp ?T _ =>
    first [$shapes]
  end.
Ltac forget_contents :=
  first [reflexivity | $weaken
        | apply derivable1_sepcon_mono; forget_contents].
Ltac evaluate_cells :=
  try rewrite !sizeof_char; try rewrite !sizeof_uchar; try rewrite !sizeof_int; try rewrite !sizeof_ptr;
  lazymatch goal with |- ?l |-- ?p =>
    let q := eval cbv beta iota zeta delta
      -[Z.add Z.mul Z.sub Z.opp sizeof_front_end_type naive_C_Rules.sepcon naive_C_Rules.emp
        naive_C_Rules.andp naive_C_Rules.exp naive_C_Rules.coq_prop $stores] in p in
    change (l |-- q)
  end;
  repeat match goal with K : (sizeof_front_end_type _ = _) |- _ => progress rewrite K end;
  try rewrite !sizeof_char; try rewrite !sizeof_uchar; try rewrite !sizeof_int; try rewrite !sizeof_ptr;
  cbv beta iota zeta delta
    -[sizeof_front_end_type naive_C_Rules.derivable1 naive_C_Rules.sepcon naive_C_Rules.emp
      naive_C_Rules.andp naive_C_Rules.exp naive_C_Rules.coq_prop $stores];
  first [reflexivity | solve [repeat pointer_witness; entailer!; forget_contents]].
Ltac observed_heap state cells :=
  let src := type of cells in
  lazymatch src with ?l state =>
    lazymatch goal with |- ?p state =>
      let E := fresh in assert (E : l |-- p) by
        (clear cells state; first [reflexivity | solve [fold_cells] | solve [evaluate_cells]]);
      exact (E state cells)
    end
  end.
Ltac check_observation state cells fuel :=
  lazymatch goal with
  | |- naive_C_Rules.andp _ _ state => split; check_observation state cells fuel
  | |- naive_C_Rules.coq_prop ?P state => change P; clear cells state; observed_fact
  | |- @naive_C_Rules.exp _ _ state =>
      lazymatch fuel with
      | S ?n => first [$choices]
      end
  | _ => observed_heap state cells
  end.
Ltac observed_return :=
  lazymatch goal with
  | |- _ \/ _ => first [solve [right; observed_return] | left; observed_return]
  | |- naive_C_Rules.derivable1 _ _ =>
    normalize_context;
    repeat match goal with H : ?P |- _ =>
      lazymatch P with sizeof_front_end_type _ = _ => fail | _ => clear H end
    end;
    let test := ltac:(let m := fresh "state" in let mem := fresh "cells" in
                      intros m mem; check_observation m mem 4%nat) in
    first [solve [test] | unfold_head; slots; progress repeat pointer_witness; test]
  | |- forall _, _ => intros; observed_return
  end.
""")
