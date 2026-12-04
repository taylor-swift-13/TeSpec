"""Rocq tactics for an exhaustive append decomposition of a constructor list."""

# For a cons target the prefix is either empty or starts with the same head.
# Refutation eliminates both cases in the original proposition.
LIST_CUT_TACTICS = r"""
Ltac cut_target xs :=
  lazymatch xs with
  | @nil _ => idtac
  | @cons _ _ ?tl => cut_target tl
  end.
Ltac prove_list_cut finish :=
  let rec choose A prefix rest :=
    first [solve [exists prefix, rest; split; [reflexivity | finish]]
          | lazymatch rest with
            | @cons _ ?head ?tail =>
              let next := (eval cbv [app] in (app prefix (@cons A head (@nil A)))) in
              choose A next tail
            end] in
  lazymatch goal with
  | |- exists l r, @app ?A l r = ?xs /\ _ =>
    cut_target xs; choose A (@nil A) xs
  | |- exists l r, ?xs = @app ?A l r /\ _ =>
    cut_target xs; choose A (@nil A) xs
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
