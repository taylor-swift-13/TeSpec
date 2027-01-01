"""Finite sequence constraints over the actual QCP entailment.

The cheap syntactic filter selects a tactic. Its sole output is a proof term
for the original goal. Unresolved evars, frame changes, missing branches and
expired budgets all fall back to the normal schedule.
"""

from .qcp_import import ARRAYS


def eligible(body):
    return all(token in body for token in ("|--", "EX ", "Permutation", "Zlength", "@cons"))


TACTICS = r"""
Ltac word_pull :=
  lazymatch goal with
  | |- _ |-- @naive_C_Rules.exp ?T _ =>
      let hole := open_constr:(_ : T) in rexists hole; word_pull
  | _ => idtac
  end.

(* Splitting a known word at an indicated length only proposes a witness.
   Negative and out-of-bounds cuts still have to satisfy the source equation. *)
Ltac word_length part k :=
  first [tryif has_evar part then fail else k (List.length part)
  | lazymatch goal with |- _ |-- ?rhs =>
    match rhs with
    | context [naive_C_Rules.coq_prop (?n = Zlength ?x)] =>
       constr_eq x part; tryif has_evar n then fail else k (Z.to_nat n)
    | context [naive_C_Rules.coq_prop (Zlength ?x = ?n)] =>
       constr_eq x part; tryif has_evar n then fail else k (Z.to_nat n)
    end end
  | lazymatch part with
    | @cons _ _ ?l => word_length l ltac:(fun t => k (S t))
    | @app _ ?l ?r => word_length l ltac:(fun t => word_length r ltac:(fun u => k (Nat.add t u)))
    end].
Ltac word_bind pat val :=
  first [is_evar pat; unify pat val
  | lazymatch pat with
    | @app _ ?l ?r =>
      let split_at n :=
        let fr := eval vm_compute in (List.firstn n val) in
        let bk := eval vm_compute in (List.skipn n val) in
        first [word_bind l fr | word_bind r bk] in
      first [
       lazymatch r with
       | @cons _ ?x (@app _ ?y ?z) =>
         word_length (List.app l (x :: y)) ltac:(fun _ => word_bind (List.app (List.app l (x :: y)) z) val)
       | @app _ ?y ?z =>
         word_length (List.app l y) ltac:(fun _ => word_bind (List.app (List.app l y) z) val)
       end | word_length l split_at |
       word_length r ltac:(fun t => split_at (Nat.sub (List.length val) t))
      | lazymatch r with
        | @app _ ?y ?z => word_bind (List.app (List.app l y) z) val end]
    | @cons _ ?x ?l =>
      let ans := eval vm_compute in val in
      lazymatch ans with
      | @cons _ ?y ?r => first [word_bind x y | word_bind l r]
      end
    end].
Ltac word_link :=
 let try_bind p v :=
   has_evar p; is_ground v; word_bind p v in
 lazymatch goal with |- ?lhs |-- ?rhs =>
   match rhs with
   | context[?pred ?a ?b ?pat] =>
      has_evar pat; let R := type of (pred a b pat) in unify R Assertion;
      match lhs with context[pred a b ?v] => try_bind pat v end
   | context[naive_C_Rules.coq_prop (?x = ?y)] => first [try_bind x y | try_bind y x]
   end
 end.

Ltac word_closed t := tryif match t with context[?x] => is_var x end then fail else idtac.
Ltac word_subst :=
 repeat match goal with
 | H : ?v = ?xs |- _ => is_var v; word_closed xs; subst v
 | H : ?xs = ?v |- _ => is_var v; word_closed xs; subst v
 | H : (?v + ?n = ?a)%Z |- _ =>
    is_var v; word_closed n; word_closed a;
    let t := eval vm_compute in (a - n)%Z in
    let E := fresh in assert (E:v=t) by (rewrite <- (Z.add_simpl_r v n);rewrite H;reflexivity); subst v
 end.
Ltac word_small xs :=
  word_closed xs; let ok := eval vm_compute in (Nat.leb (List.length xs) 4) in constr_eq ok true.
(* A symbolic premise needs all compatible words, including every position
   of repeated elements. Use the existing constructive permutation cover.
   The size check bounds work, never the quantifier in the theorem. *)
Ltac word_cases H v xs :=
  is_var v; word_small xs;
  move H before v; generalize dependent v;
  lazymatch goal with
  | |- forall y, Coq.Sorting.Permutation.Permutation y ?zs -> @?P y =>
    refine (exit_arrangements_cover zs P _);
    cbn [exit_arrangements GroundRelations.check_splits List.app];
    repeat lazymatch goal with |- _ /\ _ => split end;
    first [exact I|intros]
  end.
Ltac word_split H l :=
  lazymatch l with
  | @app _ _ _ => rewrite <- List.app_assoc in H
  | @cons _ _ _ => cbn [List.app] in H; first [discriminate H|injection H as ? H]
  | _ => is_var l; destruct l as [|? l];cbn [List.app] in H;
      [idtac|first [discriminate H|injection H as ? H]]
  end.
Ltac word_refine :=
  match reverse goal with
  | H : ?xs = @app _ ?l _ |- _ => word_small xs;
    let zs := eval vm_compute in xs in change xs with zs in H; word_split H l
  | H : ?xs = @cons _ _ _ |- _ => word_small xs;
    let P := type of H in tryif word_closed P then fail else
    first [discriminate H | injection H as ? H]
  end.
Ltac word_enumerate :=
  match reverse goal with
  | H : Coq.Sorting.Permutation.Permutation ?xs ?v |- _ => is_var v; word_small xs; symmetry in H; word_cases H v xs
  | H : Coq.Sorting.Permutation.Permutation ?v ?xs |- _ => word_cases H v xs
  end.
Ltac word_close :=
  match goal with H : ?P |- _ =>
    let U := type of P in constr_eq U Prop; word_closed P;
    let K := fresh in
    let neg q := let N := eval vm_compute in q in change (~N); exit_no in
    assert (K:~P) by first [neg P |
      let F := eval hnf in P in
      lazymatch F with
      | forall x, List.In x ?l -> @?R x =>
        let xs := eval vm_compute in l in
        match xs with context[cons ?v _] =>
          intro; let A := fresh in let B := fresh in
          assert (A:List.In v xs) by (vm_compute;exit_yes);
          assert (B:~(R v)) by neg (R v);
          apply B;match goal with T:P |- _ => exact (T v A) end end
      end];
    exact (False_rect _ (K H))
  end.
(* Refine equalities before expanding another permutation. Once the goal is
   closed, no unrelated quantified source needs a Cartesian product. *)
Ltac word_open :=
 word_subst;
 first [word_refine; word_open | solve [word_close]
       | match goal with |- ?P => word_closed P end
       | word_enumerate; word_open ].
(* Reuse unchanged components of the invariant by unification. The resulting
   assignment still has to prove the complete postcondition and its frame. *)
Ltac word_copy :=
  lazymatch goal with |- _ |-- ?rhs =>
    match rhs with
    | context[naive_C_Rules.coq_prop ?P] =>
      has_evar P; match goal with H : ?Q |- _ =>
         tryif word_closed Q then fail else unify P Q end
    end
  end.
(* The unchanged order is one candidate when a permutation still
   contains a hole. Keep the length equations and every spatial guard. *)
Ltac word_identity :=
  let guess pat known :=
    has_evar pat; is_ground known; word_bind pat known in
  lazymatch goal with |- _ |-- ?rhs =>
    match rhs with
    | context[Coq.Sorting.Permutation.Permutation ?xs ?ys] =>
      first [guess xs ys | guess ys xs]
    end
  end.
Ltac word_holes :=
  match goal with
WORD_HOLES
  end.
Ltac word_discharge :=
 lazymatch goal with
 | |- naive_C_Rules.andp ?l ?r _ => split; word_discharge
 | |- naive_C_Rules.coq_prop ?P _ => change P;
    first [assumption | reflexivity | finite_permutation | solve [vm_compute; exit_yes]
          | solve [vm_compute; intros; intuition (subst; try discriminate; try congruence)]]
 | _ => first [assumption |
    match goal with M: ?p ?m |- ?q ?m =>
      let E := fresh in assert (E : p |-- q) by
        first [solve [word_holes; repeat progress (Intros; Split; entailer!); Left; entailer!]
              | solve [entailer!]];
      exact (E _ M)
    end]
 end.
Ltac word_finish :=
  unshelve (word_pull; repeat word_link; repeat word_copy; repeat word_identity;
            repeat word_link; intros ? ?; word_discharge).
(* Match a demand for a prefix by a checked cut in a source array.
   Keep both pieces and the frame. The normal word solver may now read
   either piece at its exact bounds, even if the target order differs. *)
Ltac word_cut :=
 lazymatch goal with |- ?lhs |-- ?rhs =>
   let cut seg law p n xs :=
     match rhs with
     | context [seg p 0%Z ?mid _] =>
       is_ground mid; is_ground n;
       let H := fresh in
       assert (H : (0 <= mid <= n)%Z) by lia;
       sep_apply (law p mid n xs H); clear H
     end in
   match lhs with
WORD_ARRAYS
   end
 end.
Ltac word_arm :=
 intros; word_subst;
 repeat match goal with H : ?P |- _ =>
    let U := type of P in constr_eq U Prop; word_closed P; clear H end;
 word_open; first [solve [word_cut; word_finish] | word_finish].
Ltac finite_words :=
 lazymatch goal with
 | |- _ \/ _ => first [solve [right; word_arm] | left; word_arm]
 | _ => word_arm
 end.
""".replace("WORD_ARRAYS", "\n".join(
    f"   | context [{a}.full ?p ?n ?xs] => cut {a}.seg {a}.full_split_to_seg p n xs"
    for a in ARRAYS
)).replace("WORD_HOLES", "\n".join(
    f"  | |- context [{a}.missing_i _ _ _ _ ?xs] => word_small xs; {a}.ArraySimplify"
    for a in ARRAYS
))
