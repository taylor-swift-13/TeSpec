"""Check existential entailments by matching one residual heap at a time.

A fold may expose fresh existentials deep inside a separating conjunction.
Do not guess a tuple of addresses from the whole heap. Introduce a shared
metavariable at the binder, then instantiate it at the first matching atom.
Every use, including the other effects of the fold, is typechecked in Rocq.
"""

import re

from .auto_definitions import ID, split_operator, unparen


def can_bind_fold(body):
    """Rank only folds sharing a witness with a usable equation.

    Match the two introductions below: a bare unknown solved by local_bind
    or a sequence decomposition solved by local_cut. Other roots keep their
    existing schedule. This is only a cost estimate on QCP printer output.
    """
    rhs = body.partition("|--")[2].partition(r"\/")[0].strip()
    if not rhs.startswith("EX "):
        return False
    header, _, formula = rhs.partition(",")
    unknowns = set(re.findall(rf"\(\s*({ID})\s*:", header))
    guards, _, space = formula.rpartition("”")
    atoms = (part for part in re.split(r"&&|\*\*", space) if "|->" not in part)
    unknowns.intersection_update(re.findall(ID, " ".join(atoms)))
    if not unknowns:
        return False
    try:
        for clause in guards.split("“")[1:]:
            fact = clause.partition("”")[0]
            pair = split_operator(unparen(fact), " = ")
            if pair and unknowns.intersection(map(unparen, pair)):
                return True
            if (pair and ("@app " in fact or "++" in fact)
                    and unknowns.intersection(re.findall(ID, fact))):
                return True
    except (ValueError, RecursionError):
        pass
    return False


SPATIAL_MATCH = r"""
Ltac local_fact :=
  first [assumption | reflexivity | discriminate
        | lazymatch goal with |- ?p => is_ground p; solve [hnf; repeat constructor; lia] end
        | lia].

(* Seek a single atom. Match the predicate before trying conversion on
   arguments: unfolding a store at each failed comparison is expensive. *)
Ltac local_take :=
  lazymatch goal with
  | |- (_ ** _) ** _ |-- _ => simple apply tespec_l; local_take
  | |- ?x ** _ |-- ?y ** _ =>
      first [constr_eq x y; apply derivable1_refl
            | lazymatch y with ?cell ?addr ?v =>
                lazymatch x with cell ?a ?w =>
                  unify addr a; unify v w; apply derivable1_refl
                end
              end
            | eapply tespec_extract; local_take]
  end.

(* The antecedent after each step is exactly the frame of the previous
   one. Termination at emp requires the entire frame to have been spent. *)
Ltac local_walk depth :=
  lazymatch goal with
  | |- (_ ** _) ** _ |-- _ => simple apply tespec_l; local_walk depth
  | |- _ |-- (_ ** _) ** _ => simple apply tespec_r; local_walk depth
  | |- _ |-- (naive_C_Rules.andp (naive_C_Rules.coq_prop _) _) ** _ =>
    (* A guard can mention a fresh witness whose value is stored in the
       remaining heap. Keep its proof pending until those cells match. *)
    simple apply tespec_require; [idtac | local_walk depth]; local_fact
  | |- _ |-- (@naive_C_Rules.exp _ _) ** _ =>
    simple eapply tespec_exists; cbv beta; local_walk depth
  | |- _ |-- TT ** ?rest =>
    (* Any unused cells may flow only into a true spatial frame.
       Rotate it to the end before consuming the demanded resources. *)
    lazymatch depth with
    | O => simple apply tespec_guard; [apply derivable1_truep_intros | local_walk depth]
    | S _ => lazymatch rest with
      | TT ** _ => simple apply tespec_guard; [apply derivable1_truep_intros | local_walk depth]
      | emp => eapply derivable1_trans;
               [apply derivable1_truep_intros | apply derivable1_sepcon_emp_r]
      | ?x ** ?xs => apply derivable1_trans with (x ** (TT ** xs));
                    [local_walk depth | apply tespec_extract; reflexivity]
      end
    end
  | |- _ |-- emp ** _ => simple apply tespec_guard; [reflexivity | local_walk depth]
  | |- _ |-- _ ** _ =>
    first [simple eapply tespec_take; [local_take | local_walk depth] |
     lazymatch depth with S ?d =>
       lazymatch goal with |- _ |-- (?f ?v) ** _ =>
         is_evar v; let T := type of v in tryif unify T Z then fail else
         let bind k :=
           let w := open_constr:((ltac:(k; shelve)) : T) in unify v w;
           let op := get_head f in let t := eval cbn [op] in (f w) in
           progress change (f w) with t; local_walk d in
         first [solve [bind ltac:(econstructor 1)] | bind ltac:(econstructor 2)]
       end
     end]
  | _ => reflexivity
  end.
Ltac local_spatial := local_walk O.

"""

SPATIAL_SEARCH = SPATIAL_MATCH + r"""
Ltac local_check m h :=
  lazymatch goal with
  | |- naive_C_Rules.andp _ _ m => split; local_check m h
  | |- naive_C_Rules.coq_prop ?P m => change P; local_fact
  | |- ?q m =>
    let H := fresh in let T := type of h in
    lazymatch T with ?p m =>
      assert (H : p |-- q) by
        (first [reflexivity | solve [apply tespec_suffix; local_spatial]
              | exit_reduce; apply tespec_suffix; local_spatial]);
      exact (H m h)
    end
  end.

Ltac local_bind :=
  match goal with |- ?heap |-- ?rhs =>
    has_evar rhs;
    match rhs with
    | context [@eq _ ?u ?v] => exit_equation u v
    | context [?pred ?x ?v] =>
      is_evar v; is_ground x;
      let t := type of (pred x v) in unify t Assertion;
      match heap with context [pred x ?w] => unify v w end
    end
  end.

Ltac local_finish :=
  let m := fresh "state" in let h := fresh "cells" in intros m h; local_check m h.

Ltac local_entailment :=
  lazymatch goal with
  | |- _ \/ _ => first [solve [left; local_entailment] | right; local_entailment]
  | |- _ |-- _ =>
    normalize_context;
    repeat lazymatch goal with
    | |- _ |-- @naive_C_Rules.exp _ _ => apply naive_C_Rules.exp_exp_right; eexists
    end;
    repeat local_bind; first [solve [local_cut local_finish] | local_finish]
  | |- forall _, _ => intros; local_entailment
  end.
"""
