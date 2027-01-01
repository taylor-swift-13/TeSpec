
From Coq Require Import Classes.DecidableClass micromega.Lia.
From SimpleC.SL Require Import SeparationLogic.
Module TeSpecAutoDecide.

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

Ltac reflected :=
  match goal with |- ?P =>
    let d := constr:(_ : DecidableClass.Decidable P) in
    apply (@DecidableClass.Decidable_sound P d); vm_compute; reflexivity
  end.
Ltac ordered_context := idtac.
Ltac normalize_context :=
  repeat match goal with
  | H : _ /\ _ |- _ => destruct H
  | H : ?x = _ |- _ => is_var x; subst x
  | H : _ = ?x |- _ => is_var x; subst x
  end; ordered_context.
Ltac fixed_integer :=
  match goal with
  | H : (?lo <= ?x)%Z |- _ =>
    is_var x; let E := fresh in assert (E : x = lo) by lia; progress subst x
  | H : (?x <= ?hi)%Z |- _ =>
    is_var x; let E := fresh in assert (E : x = hi) by lia; progress subst x
  end.
(* Enumerate at most eight indices. The interval is an obligation, not
   an assumption about the C input or the range of logical integers. *)
Ltac split_index_upto top :=
  let rec cases x fuel :=
    lazymatch fuel with
    | O => constr:(x = 0%Z)
    | S ?n => let rest := cases x n in
              let i := eval vm_compute in (Z.of_nat fuel) in
              constr:(x = i \/ rest)
    end in
  let rec eliminate x H :=
    lazymatch type of H with
    | _ \/ _ => destruct H as [H|H]; [subst x | eliminate x H]
    | _ => subst x
    end in
  match goal with
  | x : Z |- ?G =>
    lazymatch G with context [x] => idtac end;
    let cover := cases x top in let H := fresh in
    assert (H : cover) by
      first [lia | match goal with
              | K : (x < ?hi)%Z |- _ =>
                is_ground hi; let top := eval vm_compute in hi in
                change hi with top in K; lia
              | K : (x <= ?hi)%Z |- _ =>
                is_ground hi; let top := eval vm_compute in hi in
                change hi with top in K; lia
              end];
    eliminate x H; try solve [lia]
  end.
Ltac split_index := split_index_upto 7%nat.
Ltac compute_list_argument :=
  lazymatch goal with
  | |- ?p ?xs ?n =>
    let t := type of xs in constr_eq t (list Z); is_ground xs;
    let l := (eval vm_compute in xs) in cut_target l;
    progress change xs with l
  end.
(* The whole list is one candidate for an existential slice. *)
Ltac whole_range :=
  lazymatch goal with
  | |- exists p : (Z * Z)%type, ?P =>
    match goal with
    | |- context [@cons Z ?a ?l] =>
      let xs := constr:(@cons Z a l) in
      let n := (eval vm_compute in (Z.of_nat (List.length xs))) in
      exists (0%Z, n)
    end
  end.
Ltac introduce :=
  let H := fresh in intro H;
  try lazymatch type of H with
      | naive_C_Rules.IntArray.full _ _ _ _ => idtac
      | (Z * Z)%type => destruct H
      | ?P => let Q := eval hnf in P in
              lazymatch Q with _ /\ _ => change Q in H end
      end;
  normalize_context.
(* Remove one matching occurrence per step, preserving multiplicities. *)
Ltac finite_permutation :=
  let rec perm :=
    first [reflexivity |
    lazymatch goal with
    | |- @Coq.Sorting.Permutation.Permutation ?A (@cons _ ?x ?xs) ?ys =>
      let rec scan pre rest :=
        lazymatch rest with
        | @cons _ ?a ?tl =>
          first [constr_eq a x; apply (@Coq.Sorting.Permutation.Permutation_cons_app A xs pre tl x);
                 cbn [app]; perm
                | let next := (eval cbv [app] in (app pre (@cons A a (@nil A)))) in
                  scan next tl]
        end in scan (@nil A) ys
    end] in
  lazymatch goal with
  | |- @Coq.Sorting.Permutation.Permutation ?A ?xs ?ys =>
    let l := eval vm_compute in xs in let r := eval vm_compute in ys in
    cut_target l; cut_target r;
    change (@Coq.Sorting.Permutation.Permutation A l r); perm
  end.
(* A list in the antecedent is only a witness proposal. The remaining
   postcondition must still hold for the exact same state. *)
Ltac array_witness :=
  lazymatch goal with
  | |- exists w : list Z, _ =>
    match goal with
    | H : naive_C_Rules.IntArray.full _ _ ?xs _ |- _ =>
      let l := eval vm_compute in xs in cut_target l; exists l
    end
  end.
(* Invert one inductive step and recover a predecessor from its index. *)
Ltac invert_transition :=
  match goal with
  | H : ?R ?n |- _ =>
    is_var n; inversion H; subst; normalize_context;
    first [ lia
          | match goal with
            | K : (?i + ?d = ?k)%Z |- _ =>
              is_var i; let E := fresh in assert (E : i = (k - d)%Z) by lia;
              subst i; first [lia | match goal with
                | B : (?x <= ?y)%Z |- _ => exfalso; exact (B eq_refl)
                end]
            end ]
  end.
Ltac certify :=
  first [ solve [assumption | reflexivity | exact I | discriminate]
        | solve [reflected]
        | solve [finite_permutation]
        | solve [match goal with
                 | |- (?x <= ?y)%Z => split_index; certify
                 | |- (?x >= ?y)%Z => split_index; certify
                 | |- (?x < ?y)%Z => invert_transition
                 end]
        | solve [match goal with
                 | |- ~ _ => let H := fresh in intro H; inversion H; lia
                 | |- List.Forall _ _ => constructor; certify
                 end]
        | lazymatch goal with
          | |- _ /\ _ => split; certify
          | |- _ \/ _ => first [solve [right; certify] | solve [left; certify]]
          | |- _ <-> _ => split; certify
          | |- exists _, _ => first [solve [prove_list_cut certify]
              | solve [array_witness; certify]
              | solve [whole_range; certify] | solve [exists 0%Z; certify]
              | solve [unshelve (eexists; certify)]]
          | |- forall _, _ => introduce; certify
          | H : False |- _ => destruct H
          | H : _ \/ _ |- _ => destruct H; normalize_context; certify
          | _ => first [ compute_list_argument; certify
                       | progress hnf; certify
                       | fixed_integer; certify
                       | solve [constructor 1; first [assumption | reflexivity | reflected | lia]]
                       | lia
                       | split_index; certify ]
          end ].
(* Normalize list equations after a constructor step. On exit, split one
   still-symbolic list in an assertion at a fixed base. Each branch must
   close against the original heap, including its empty-list requirement. *)
Ltac list_equations :=
  normalize_context; cbn [List.rev List.app] in *;
  repeat rewrite <- List.app_assoc in *;
  cbn [List.app] in *; normalize_context;
  solve [repeat match goal with |- _ /\ _ => split end;
         first [assumption | reflexivity | exact I | congruence | lia]].
Ltac list_step :=
  first [solve [list_equations] |
    match goal with
    | H : ?P ?p ?xs ?heap |- _ =>
      lazymatch type of xs with
      | list Z =>
        is_var xs; destruct xs; hnf in H; normalize_context;
        first [solve [list_equations] | solve [exfalso; apply H; reflexivity] | contradiction | congruence]
      end
    end].
(* Constructor injectivity identifies the payload of a frozen input. At
   a null root, try both list constructors. The nonempty branch must
   actually produce a contradiction in the imported predicate. *)
Ltac structural_entailment :=
  try left; intros; normalize_context;
  repeat match goal with
  | H : _ = _ |- _ => progress injection H as ? ?; normalize_context
  end;
  first [reflexivity |
    match goal with
    | |- context [?p 0%Z ?l] =>
       is_var l; let t := type of l in constr_eq t (list Z);
       destruct l;
       [ rewrite ?List.app_nil_r in *; rewrite ?List.rev_involutive;
         cbn [p]; entailer!; apply store_ptr_undef_store_ptr
       | cbn [p]; let y := fresh in Intros y; contradiction ]
    end ].
Ltac original :=
  cbv beta iota zeta delta
    [naive_C_Rules.derivable1 naive_C_Rules.andp naive_C_Rules.orp
     naive_C_Rules.truep naive_C_Rules.coq_prop naive_C_Rules.impp];
  first [solve [right; intros; normalize_context; list_step] | certify].
