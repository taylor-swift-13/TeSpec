"""Share one substitution between resources, abstract facts and guard proofs.

Only declarations already visible to the original VC may supply proof steps.
No expressions from the diagnostic assertion printer enter the script.
"""
import re

from .lemma_index import _signature


def equations(lemmas):
    """Try one equality from the same bounded, ranked premise index as eapply."""
    rules = []
    for name, statement in lemmas:
        if "|--" in statement or not re.search(r"(?<![<>=:])=(?![=>])", statement):
            continue
        parsed = _signature(statement)
        if parsed and parsed[0] is None:
            rules.append(f"solve [step {name}]")
        if len(rules) == 12:
            break
    return "Ltac rewrite_visible step := first [" + " | ".join([*rules, "fail"]) + "].\n"


def applicable(body):
    """A spatial post with pure constraints, including a cancelled emp tail."""
    return "|--" in body and "“" in body and ("EX " in body or "emp" in body)


# H permits projecting guards, not duplicating a spatial resource. The proof
# of the entire spatial tail is built before a pure goal can choose a witness.
_GUARDS = r"""
Ltac assignment_project :=
 let rec find term depth :=
   lazymatch depth with S ?n =>
     first [exact term |
       let T := type of term in let u := eval hnf in T in
       lazymatch u with _ /\ _ =>
         first [find constr:(proj1 term) n | find constr:(proj2 term) n]
       end]
   end in
 match goal with H : ?P |- _ =>
   let Q := eval hnf in P in
   lazymatch Q with _ /\ _ => find H 12%nat end
 end.
Ltac assignment_fact :=
 first [eassumption | reflexivity | solve [lia]
       | solve [rewrite Znth_sublist by lia; rewrite Z.add_0_r; assumption]
       | solve [rewrite Znth_sublist0 by lia; assumption]
       | assignment_project].
Ltac assignment_closed :=
 lazymatch goal with |- ?q =>
   closed_fact q; hnf; repeat split;
   first [assignment_fact |
     solve [intros; repeat match goal with H : _ /\ _ |- _ => destruct H end;
            first [assumption | reflexivity | lia |
                   split_index; first [lia | vm_compute; easy]]]]
 end.
(* A forward rule may have guards depending on later premises. Check them
   once the premise has instantiated their arguments. *)
Ltac assignment_side :=
 first [reflexivity | eassumption | solve [repeat split; assignment_fact]
       | solve [assignment_closed] | checked_side].
Ltac assignment_premise := first [assignment_fact | split; assignment_fact].
Ltac assignment_step := first [assignment_fact | apply_visible assignment_premise].
Ltac assignment_rewrite rule :=
 unshelve erewrite rule by assignment_premise;
 first [assignment_step | exact 0%Z |
        match goal with H : Zlength ?xs = _ |- context [Zlength ?xs] =>
          rewrite H; reflexivity end].
Ltac assignment_guard :=
 first [assignment_fact
       | solve [ASSIGN_QUOTIENT]
       | solve [progress repeat first [rewrite Zlength_app | rewrite Zlength_cons
                                      | rewrite Zlength_sublist by lia]; lia]
       | solve [join_relations] | apply_visible assignment_premise
       | solve [progress repeat fixed_integer; assignment_fact]
       | rewrite_visible assignment_rewrite
       | solve [assignment_closed] | solve [forward_search assignment_side]].

"""


WITNESS_CHECK = r"""
(* Nested relations at the end of a conjunction often constrain several
   witnesses at once. A match is only a proposal. Every occurrence in the
   guards and every remaining cell must still verify at this substitution. *)
Ltac assignment_bind :=
 let rec infer q :=
   lazymatch q with
   | naive_C_Rules.andp ?a ?b => first [infer b | infer a]
   | naive_C_Rules.coq_prop ?p =>
     has_evar p;
     lazymatch p with
     | @eq _ ?x ?y =>
       first [is_evar x; is_ground y; unify x y | is_evar y; is_ground x; unify y x]
     | _ =>
       let f := get_head p in
       match reverse goal with H : ?t |- _ =>
         let g := get_head t in constr_eq f g; unify p t
       end
     end
   end in
 lazymatch goal with |- _ |-- ?t => has_evar t; infer t end.

Ltac assignment_check_using prepare spatial_proof pure_proof :=
 open_witnesses; prepare;
 lazymatch goal with |- ?src |-- ?post =>
   let rec tail t :=
     lazymatch t with
     | naive_C_Rules.andp _ ?r => tail r
     | _ => constr:(t)
     end in
   let spatial := tail post in
   let M := fresh "frame" in
   assert (M : src |-- spatial) by spatial_proof;
   repeat assignment_bind;
   let rec learn q :=
     lazymatch q with
     | naive_C_Rules.andp ?a ?b => learn a; learn b
     | naive_C_Rules.coq_prop ?p =>
       first [match goal with H : p |- _ => idtac end |
              let H := fresh in assert (H : p) by pure_proof]
     | _ => idtac
     end in
   lazymatch goal with |- _ |-- ?t => learn t end;
   let m := fresh in let h := fresh in intros m h;
   let rec check :=
     lazymatch goal with
     | |- naive_C_Rules.andp _ _ m => split; check
     | |- naive_C_Rules.coq_prop ?p m => change p; assumption
     | _ => exact (M m h)
     end in check
 end.

Ltac assignment_check_with spatial_proof pure_proof :=
 assignment_check_using ltac:(idtac) spatial_proof pure_proof.

(* Disjunction outside the quantifiers chooses a whole proof. An inner
   disjunction here receives one sufficient choice. Failure leaves the
   unrestricted tactics available. *)
Ltac assignment_arm_with check :=
 repeat lazymatch goal with |- forall _, _ => intro end;
 normalize_context;
 lazymatch goal with
 | |- _ |-- naive_C_Rules.orp _ _ =>
   let choose inject :=
     eapply derivable1_trans; [ | apply inject]; check in
   first [solve [choose derivable1_orp_intros1] | choose derivable1_orp_intros2]
 | _ => check
 end.
"""


FRAME_CHECK = WITNESS_CHECK + r"""
Ltac assignment_frame :=
 first [lazymatch goal with |- ?src |-- ?dst => unify dst src; reflexivity end
       | apply derivable1_andp_elim2
       | solve [apply tespec_suffix; local_spatial]].
"""

ASSIGNMENT = _GUARDS + FRAME_CHECK + r"""
Ltac assignment_check := assignment_check_with assignment_frame assignment_guard.

Ltac assignment_arm := assignment_arm_with ltac:(assignment_check).
Ltac assign_resources :=
 lazymatch goal with
 | |- _ \/ _ => first [solve [right; assign_resources] | left; assign_resources]
 | _ => assignment_arm
 end.
"""


def advancing(body):
    """Prioritize bounded premise composition on indexed successor steps."""
    return "Zlength" in body and re.search(r"\+\s*1\b", body) is not None


PREMISES = r"""
(* An access with a different default can serve as evidence only at an
   in-range index. Bound the traversal even for competing default values. *)
Ltac premise_reads :=
 let rec align fuel :=
   lazymatch fuel with S ?n =>
     try (match goal with
     | H : context[Znth ?i ?xs ?d] |- context[Znth ?i ?xs ?d'] =>
         tryif constr_eq d d' then fail else rewrite (Znth_indep xs i d' d) by lia
     end; align n)
   | O => idtac end in align 4%nat.

Ltac premise_atom :=
 first [eassumption | reflexivity |
   lazymatch goal with |- ?p => is_ground p; solve [lia] end].

Ltac premise_rewrite rule :=
 rewrite rule in *; try rewrite rule in *; first [assumption | lia].

(* Extend a universally quantified interval. The old predicate covers all
   earlier indices. The new endpoint must follow from current observations. *)
Ltac premise_interval :=
 let k := fresh "k" in let r := fresh in intros k r;
 lazymatch type of r with context[(?i + 1)%Z] =>
   destruct (Z.eq_dec k i);
   [subst k; premise_reads;
    first [premise_atom | let E := fresh in intro E; hnf in E;
           repeat match goal with A : _ /\ _ |- _ => destruct A end;
           first [contradiction | congruence]]
   |match goal with A : forall _, _ |- _ => apply A; lia end]
 end.

Ltac premise_extend :=
 let extend :=
   ltac:(first [assumption | premise_interval |
       split; first [premise_atom | premise_interval]]) in
 match goal with H : ?T |- ?G =>
   let f := get_head G in let g := get_head T in constr_eq f g;
   hnf in H |- *;
   try lazymatch type of H with _ \/ _ => destruct H as [H|H] end;
   try lazymatch type of H with _ /\ _ => destruct H end;
   first [extend | left; extend | right; extend]
 end.

(* Keep the original fact for applications which use the whole relation.
   Project on a copy, then check one complete heap alternative per case. *)
Ltac premise_cases :=
 let rec project H :=
   lazymatch type of H with
   | _ /\ _ =>
     let a := fresh in let b := fresh in destruct H as [a b];
     first [project b | project a]
   | _ \/ _ => destruct H
   end in
 match reverse goal with H : ?T |- ?G =>
   let t := type of T in constr_eq t Prop; let f := get_head T in
   lazymatch G with context[f] =>
     let c := fresh in pose proof H as c; hnf in c;
     lazymatch type of c with _ /\ _ => project c end
   end
 end.

Ltac premise_view :=
 first [match goal with |- Zlength ?xs = _ =>
          let f := get_head xs in unfold f; repeat rewrite Zlength_replace_Znth; lia end
       | hnf; assumption
       | hnf; match goal with H : ?R ?x ?y |- ?R ?x ?z =>
            transitivity y; [exact H | apply_visible premise_atom] end
       | hnf; repeat split; intros; lia].

Ltac premise_guard :=
 let rec chain fuel :=
   first [premise_atom |
     lazymatch goal with |- context[Znth _ _ _] =>
       premise_reads;
       first [premise_atom | rewrite_visible premise_rewrite | split; premise_atom]
     end |
     lazymatch goal with |- ?g => is_ground g end;
     lazymatch fuel with S ?n => apply_visible ltac:(chain n) end] in
 first [premise_atom | premise_view | chain 3%nat | premise_extend].

Ltac assign_premises :=
 try lazymatch goal with |- _ \/ _ => right end;
 repeat lazymatch goal with |- forall _, _ => intro end;
 normalize_context;
 try lazymatch goal with |- _ |-- naive_C_Rules.orp _ _ => premise_cases end;
 choose_aligned ltac:(assignment_check_with assignment_frame premise_guard).
"""
