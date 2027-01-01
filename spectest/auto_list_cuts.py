"""Rocq tactics for an exhaustive append decomposition of a constructor list."""

# For a cons target the prefix is either empty or starts with the same head.
# Refutation eliminates both cases in the original proposition.
LIST_CUT_TACTICS = r"""
Ltac cut_target xs :=
  lazymatch xs with
  | @nil _ => idtac
  | @cons _ _ ?tl => cut_target tl
  end.
(* Enumerate each split once. The caller must close the whole goal with
   the same two pieces, including any spatial uses of the witnesses. *)
Ltac checked_splits A xs finish :=
  let rec choose prefix rest :=
    first [solve [finish prefix rest]
          | lazymatch rest with
            | @cons _ ?head ?tail =>
              let next := eval cbv [app] in (app prefix (@cons A head (@nil A))) in
              choose next tail
            end] in
  let l := eval cbn [app List.rev] in xs in
  cut_target l; choose (@nil A) l.
Ltac prove_list_cut finish :=
  let use prefix rest := exists prefix, rest; split; [reflexivity | finish] in
  lazymatch goal with
  | |- exists l r, @app ?A l r = ?xs /\ _ => checked_splits A xs use
  | |- exists l r, ?xs = @app ?A l r /\ _ => checked_splits A xs use
  end.
Ltac local_cut finish :=
  let split_at A xs u v :=
    is_evar u; is_ground xs;
    checked_splits A xs ltac:(fun l r => unify u l; unify v r; finish) in
  lazymatch goal with
  | |- ?entails _ ?rhs =>
    match rhs with
    | context [@app ?A ?u ?v = ?xs] => split_at A xs u v
    | context [?xs = @app ?A ?u ?v] => split_at A xs u v
    end
  end.
Ltac refute_list_cut claim finish :=
  let rec exclude left right rest eqn prop :=
    let x := fresh "head" in let l := fresh "tail" in
    destruct left as [|x l];
    [ cbn [app] in eqn; subst right; solve [finish prop]
    | lazymatch rest with
      | @nil _ => discriminate eqn
      | @cons _ _ ?t =>
        let head_eq := fresh "head_eq" in let tail_eq := fresh "tail_eq" in
        cbn [app] in eqn; injection eqn as head_eq tail_eq; subst x;
        exclude l right t tail_eq prop
      end ] in
  let l := fresh "prefix" in let r := fresh "suffix" in
  let eqn := fresh "append_eq" in let prop := fresh "property" in
  lazymatch type of claim with
  | exists l r, @app ?A l r = ?xs /\ _ =>
    cut_target xs; destruct claim as [l [r [eqn prop]]]; exclude l r xs eqn prop
  | exists l r, ?xs = @app ?A l r /\ _ =>
    cut_target xs; destruct claim as [l [r [eqn prop]]]; symmetry in eqn; exclude l r xs eqn prop
  end.
"""
