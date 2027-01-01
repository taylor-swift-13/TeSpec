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
       entailer!; try solve [apply derivable1_truep_intros | discriminate | reflexivity | subst; lia]]
   end
 end.
Ltac fold_views :=
 lazymatch goal with
 | |- _ \/ _ => first [solve [right; fold_views] | left; fold_views]
 | |- naive_C_Rules.derivable1 _ _ =>
   normalize_context; normalize_slot_addresses;
   cbv beta iota zeta delta
    -[Z.add Z.mul Z.sub Z.opp naive_C_Rules.derivable1 naive_C_Rules.sepcon
      naive_C_Rules.truep naive_C_Rules.emp naive_C_Rules.andp naive_C_Rules.exp naive_C_Rules.coq_prop STORES];
   unshelve (narrow_heap_models 32%nat)
 | |- forall _, _ => intro; fold_views
 end.
(* In a ground heap an outermost neutral fragment and a closed side of
   an index equation can fix two witnesses before any recursive search.
   Align the remaining slots and prove the full residual entailment. *)
Ltac seed_model :=
  try lazymatch goal with |- _ \/ _ => left end;
  intros; normalize_context;
  tryif match goal with x : _ |- ?s |-- _ =>
    lazymatch s with context [x] => idtac end end then fail else idtac;
  lazymatch goal with
  | |- _ |-- @naive_C_Rules.exp ?T _ =>
    let zero := constr:(ltac:(constructor 1) : T) in Exists zero
  end;
  lazymatch goal with
  | |- _ |-- @naive_C_Rules.exp ?A ?g =>
    match g with
    | context [@eq A ?v _] => is_ground v; Exists v
    | context [@eq A _ ?v] => is_ground v; Exists v
    end
  end;
  repeat lazymatch goal with
  | |- _ |-- @naive_C_Rules.exp ?T _ =>
    let w := open_constr:(_ : T) in rexists w; cbv beta iota; repeat link_model_slot
  end;
  entailer!; solve [lia | reflexivity | fold_views].
"""


def fold_tactics():
    from .auto_bound_entry import _store_symbols

    return _FOLD.replace("STORES", _store_symbols()).replace(
        "CONSTRUCTORS", _CONSTRUCTORS
    )


# Choosing the empty remainder is a strengthening. Prove that it suffices
# under each positive connective before trying the exact matcher. A change
# to the antecedent or an unsupported context fails the lifting proof.
_EMPTY_FRAME = r"""
Lemma add_frame (P : Assertion) : P |-- TT ** P.
Proof.
  eapply derivable1_trans; [apply derivable1_sepcon_emp_r|].
  eapply derivable1_trans; [apply derivable1_sepcon_comm|].
  apply derivable1_sepcon_mono; [apply derivable1_truep_intros|reflexivity].
Qed.
Lemma lift_exists {A} (P Q : A -> Assertion) :
    (forall x, P x |-- Q x) -> (EX x : A, P x) |-- EX x : A, Q x.
Proof. intros H m [x p]. exists x. exact (H x m p). Qed.
Lemma lift_choice (P Q R S : Assertion) :
    P |-- R -> Q |-- S -> P || Q |-- R || S.
Proof. intros H K m [p|q]; [left; apply H|right; apply K]; assumption. Qed.
Ltac lift_local :=
  lazymatch goal with
  | |- ?p |-- ?p => reflexivity
  | |- ?p |-- TT ** ?p => apply add_frame
  | |- _ ** _ |-- _ ** _ => simple apply derivable1_sepcon_mono; lift_local
  | |- _ && _ |-- _ && _ => simple apply derivable1_andp_mono; lift_local
  | |- _ || _ |-- _ || _ => simple apply lift_choice; lift_local
  | |- @naive_C_Rules.exp _ _ |-- @naive_C_Rules.exp _ _ =>
     apply lift_exists; intro; cbv beta; lift_local
  end.
Ltac lift_entailment H :=
  let t := type of H in
  lazymatch goal with
  | |- t => exact H
  | |- _ |-- _ => eapply derivable1_trans; [exact H|lift_local]
  | |- _ \/ _ =>
    let a := fresh in let b := fresh in
    destruct H as [a|b]; [left; lift_entailment a|right; lift_entailment b]
  | |- forall _,_ => let x := fresh in intro x; lift_entailment constr:(H x)
  end.
Ltac exact_footprint :=
  repeat match goal with
  | |- context C [naive_C_Rules.sepcon naive_C_Rules.truep] =>
    let x := context C [(fun q : Assertion => q)] in
    let y := eval cbv beta in x in let H := fresh in
    cut y; [intro H; lift_entailment H|]
  end.
"""


def frame_rules(raw):
    return _EMPTY_FRAME if b"naive_C_Rules.truep" in raw else ""


def with_frame(search, body, imported):
    if "naive_C_Rules.truep" not in body:
        return search
    # A fold can discover a nonempty complement. Try it before committing
    # resources to an exact match. Both attempts share the root deadline.
    fold = "solve [timeout 2 fold_views] | " if "Ltac fold_views" in imported else ""
    return (
        f"let check := ltac:({search}) in "
        f"first [{fold}solve [progress exact_footprint; check] | check]"
    )
