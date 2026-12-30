"""Fold imported assertions against the cells of the current entailment.

The frontend may hide a model parameter behind a definition, so no EX occurs
in the printed VC. Narrow such witnesses in Rocq after reducing the imported
definition. Fresh metavariables shared by the consequent are instantiated
from typed slots or closed equations. No cell or equation is discarded.
"""

# Split an inductive hole one constructor at a time. Its fields remain shared
# with the recursive calls. The cap limits branching, independently of depth.
_CONSTRUCTORS = " | ".join(
    f"solve [let w := open_constr:((ltac:(econstructor {i}; shelve)) : T) in "
    "unify v w; narrow_heap_models k]"
    for i in range(1, 5)
)

_FOLD = r"""
Ltac link_model_slot :=
 lazymatch goal with
 | |- ?lh |-- ?rh =>
   match rh with
   | context [?op ?a ?v] =>
     is_evar v; is_ground a; let ty := type of v in unify ty Z;
     let kind := type of lh in let slot := type of (op a v) in unify kind slot;
     let b := eval vm_compute in a in
     match lh with
     | context [op b ?u] => is_ground u; unify v u
     end
   | context [naive_C_Rules.coq_prop (@eq Z ?x ?y)] =>
     first [is_evar x; is_ground y; unify x y | is_evar y; is_ground x; unify y x]
   end
 end.
(* A false guard only prunes a candidate. It cannot prove any goal. *)
Ltac model_guard_clash :=
 lazymatch goal with
 | |- _ |-- ?rh =>
   match rh with
   | context [naive_C_Rules.coq_prop (@eq Z ?x ?y)] =>
     is_ground x; is_ground y; let b := eval vm_compute in (Z.eqb x y) in constr_eq b false
   | context [naive_C_Rules.coq_prop (@eq Z ?x ?y -> False)] =>
     is_ground x; is_ground y; let b := eval vm_compute in (Z.eqb x y) in constr_eq b true
   end
 end.
Ltac normalize_slot_addresses :=
 cbv beta iota zeta delta
   [Z.add Z.mul Z.sub Z.opp Z.pos_sub Z.double Z.succ_double Z.pred_double
    Pos.sub Pos.add Pos.mul Pos.succ].
(* Open the outermost existential before trying constructor shapes. The
   shelved fields are shared holes. Every one must close on this branch. *)
Ltac narrow_heap_models fuel :=
 lazymatch fuel with
 | S ?k =>
   cbv beta iota; tryif model_guard_clash then fail else idtac;
   repeat link_model_slot;
   lazymatch goal with
   | |- _ |-- @naive_C_Rules.exp _ _ => idtac
   | _ => asrt_simpl; cbv beta iota; repeat link_model_slot
   end;
   lazymatch goal with
   | |- _ |-- @naive_C_Rules.exp ?T _ =>
     let u := open_constr:(_ : T) in rexists u; narrow_heap_models k
   | |- _ |-- ?rhs =>
     first [solve [
       match rhs with
       | context [?f ?v] =>
         is_evar v; let T := type of v in tryif unify T Z then fail else
         first [CONSTRUCTORS]
       end]
     | normalize_slot_addresses;
       entailer!; try solve [discriminate | reflexivity | subst; lia]]
   end
 end.
Ltac fold_views :=
 lazymatch goal with
 | |- _ \/ _ => first [solve [right; fold_views] | left; fold_views]
 | |- naive_C_Rules.derivable1 _ _ =>
   normalize_context; normalize_slot_addresses;
   cbv beta iota zeta delta
    -[Z.add Z.mul Z.sub Z.opp naive_C_Rules.derivable1 naive_C_Rules.sepcon
      naive_C_Rules.emp naive_C_Rules.andp naive_C_Rules.exp naive_C_Rules.coq_prop STORES];
   unshelve (narrow_heap_models 32%nat)
 | |- forall _, _ => intro; fold_views
 end.
"""


def fold_tactics():
    from .auto_bound_entry import _store_symbols

    return _FOLD.replace("STORES", _store_symbols()).replace(
        "CONSTRUCTORS", _CONSTRUCTORS
    )
