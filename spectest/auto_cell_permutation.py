"""A checked permutation of spatial leaves shared by all postconditions.

The Ltac search returns only a list of offsets. At each offset the Rocq
function moves one whole assertion to the front of the remaining sequence.
Conversion compares the final sequence, including the unconsumed frame,
to the target. The proof separately requires all its pure guards.
"""

CELL_PERMUTATION = r"""
(* Flatten only the separating connectives. Each leaf remains an
   assertion including its original address, type and contents. *)
Definition exit_denote := @TeSpecCellStream.meaning Assertion naive_C_Rules.sepcon emp
    (fun P a => “P” && a).
Fixpoint exit_atoms (t : @TeSpecCellStream.tree Assertion) (xs : list Assertion) :=
  match t with
  | @TeSpecCellStream.cell _ a => a :: xs
  | @TeSpecCellStream.empty _ => xs
  | @TeSpecCellStream.pair _ a b => exit_atoms a (exit_atoms b xs)
  | @TeSpecCellStream.guard _ _ a => exit_atoms a xs
  end.
Definition exit_heap := List.fold_right naive_C_Rules.sepcon emp.
Lemma exit_flat t : forall xs,
  exit_denote t ** exit_heap xs |-- exit_heap (exit_atoms t xs).
Proof.
  induction t; intros xs; cbn [exit_denote TeSpecCellStream.meaning exit_atoms].
  - reflexivity.
  - eapply derivable1_trans; [apply derivable1_sepcon_comm|apply derivable1_sepcon_emp_l].
  - apply tespec_l. eapply derivable1_trans; [apply prepend_cell; apply IHt2|apply IHt1].
  - eapply derivable1_trans;
      [apply derivable1_sepcon_mono; [apply derivable1_andp_elim2 | reflexivity]|apply IHt].
Qed.
Lemma exit_build t : forall xs Q, TeSpecCellStream.conditions t Q ->
  exit_heap (exit_atoms t xs) |-- exit_denote t ** exit_heap xs.
Proof.
  induction t; intros xs Q H; cbn [exit_denote TeSpecCellStream.meaning exit_atoms].
  - reflexivity.
  - eapply derivable1_trans; [apply derivable1_sepcon_emp_r | apply derivable1_sepcon_comm].
  - apply tespec_r. eapply derivable1_trans; [apply IHt1 with (TeSpecCellStream.conditions t2 Q); exact H|].
    apply prepend_cell. apply IHt2 with Q. exact (TeSpecCellStream.advance t1 (TeSpecCellStream.conditions t2 Q) H).
  - destruct H as [G H]. apply tespec_require; [exact G|apply IHt with Q; exact H].
Qed.
(* Every step consumes exactly one occurrence. Even an out-of-range
   step can only leave the residual unchanged. *)
Fixpoint exit_pop (n : nat) (xs : list Assertion) : Assertion * list Assertion :=
  match n,xs with
  | _,nil => (emp,nil)
  | O,x :: more => (x,more)
  | S i,x :: more => let '(v,ys) := exit_pop i more in (v,x :: ys)
  end.
Lemma exit_pop_ok n : forall xs x ys, exit_pop n xs = (x,ys) ->
    exit_heap xs |-- x ** exit_heap ys.
Proof.
  induction n; intros [|y xs] x ys H; cbn [exit_pop] in H;
    try (inversion H; subst; solve [reflexivity|apply derivable1_sepcon_emp_r]).
  destruct (exit_pop n xs) as [v zs] eqn:E.
  inversion H; subst; apply tespec_extract; apply IHn; exact E.
Qed.
Fixpoint exit_route (indices : list nat) (xs : list Assertion) :=
  match indices with
  | nil => xs
  | i :: more => let '(v,ys) := exit_pop i xs in v :: exit_route more ys
  end.
Lemma exit_route_ok iseq : forall xs, exit_heap xs |-- exit_heap (exit_route iseq xs).
Proof.
  induction iseq as [|i more IH]; intro xs; [reflexivity|].
  cbn [exit_route]. destruct (exit_pop i xs) as [v ys] eqn:E.
  eapply tespec_take; [exact (exit_pop_ok i xs v ys E)|apply IH].
Qed.
Lemma exit_route_sound s t iseq :
  exit_route iseq (exit_atoms s nil) = exit_atoms t nil ->
  TeSpecCellStream.conditions t True -> exit_denote s |-- exit_denote t.
Proof.
  intros E C. apply tespec_suffix.
  eapply derivable1_trans; [exact (exit_flat s nil)|].
  eapply derivable1_trans; [exact (exit_route_ok iseq (exit_atoms s nil))|]. rewrite E.
  exact (exit_build t nil True C).
Qed.
(* A split view can guard a choice of subheaps at any depth. Construct an
   intermediate assertion with one branch per choice. Its implication
   into the demand is proved separately from conservation of the cells. *)
Lemma exit_guard (P : Prop) (X Y : Assertion) :
    P -> (X |-- Y) -> X |-- “P” && Y.
Proof. intros E A m H; split; [exact E | exact (A m H)]. Qed.
Lemma exit_left (X A B : Assertion) : (X |-- A) -> X |-- A || B.
Proof. intros E m H; left; exact (E m H). Qed.
Lemma exit_right (X A B : Assertion) : (X |-- B) -> X |-- A || B.
Proof. intros E m H; right; exact (E m H). Qed.

Ltac exit_choose :=
  lazymatch goal with
  | |- _ |-- naive_C_Rules.orp _ _ =>
      (apply exit_left; exit_choose) + (apply exit_right; exit_choose)
  | |- _ |-- naive_C_Rules.andp (naive_C_Rules.coq_prop _) _ =>
      apply exit_guard; [solve [repeat split; ground_leaf] | exit_choose]
  | |- _ |-- _ ** _ => eapply derivable1_sepcon_mono; exit_choose
  | |- _ |-- _ => apply derivable1_refl
  end.

Ltac exit_permute_cells :=
  let quote h :=
    let s := quote_cell_stream h in constr:(s : @TeSpecCellStream.tree Assertion) in
  let rec select x xs :=
    lazymatch xs with
    | x :: ?rest => constr:((O, rest))
    | ?y :: ?rest =>
      let result := select x rest in
      lazymatch result with (?n,?more) => constr:((S n, y :: more)) end
    end in
  let rec route xs ys :=
    lazymatch ys with
    | nil => constr:(@nil nat)
    | ?z :: ?tail =>
      let result := select z xs in
      lazymatch result with (?n,?more) =>
        let steps := route more tail in constr:(n :: steps)
      end
    end in
  lazymatch goal with |- ?lhs |-- ?rhs =>
    let s := quote lhs in let t := quote rhs in
    let xs := eval cbv [exit_atoms] in (exit_atoms s nil) in
    let ys := eval cbv [exit_atoms] in (exit_atoms t nil) in
    let n := eval cbv [List.length] in (List.length xs) in
    let m := eval cbv [List.length] in (List.length ys) in
    constr_eq m n;
    let indices := route xs ys in
    refine (exit_route_sound s t indices _ _);
    [reflexivity|cbn [TeSpecCellStream.conditions]; repeat split; solve [ground_leaf]]
  end.

(* Retain both alternatives until the residual heap has been checked.
   Two true guards can impose different spatial demands. *)
Ltac exit_permute :=
  first [lazymatch goal with
         | |- _ |-- ?target => lazymatch target with context [naive_C_Rules.orp _ _] =>
           eapply derivable1_trans; [| exit_choose]; exit_permute_cells end
         end
        | exit_permute_cells].
"""
