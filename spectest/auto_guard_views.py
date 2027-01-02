"""Guard witnesses for symbolic reads, extrema and aligned exits.

The syntactic tests only schedule an attempt. Each witness belongs to a
proof of the unmodified root, under its existing timeout and axiom audit.
"""
from .auto_fibers import eligible


def propose(search, body, imported):
    if "Ltac guarded_safety " not in imported or "Znth " not in body or "forall " not in body:
        return search
    target = body.rpartition("|--")[2]
    if eligible(body):
        if "Znth " not in target or "Zlength " not in body:
            return search
        tactic = "guarded_initial"
    elif "EX " not in body:
        if "@app " not in target or "&&" not in target:
            return search
        tactic = "guarded_safety"
    elif "Zlength " not in body or "Ltac guarded_exit " not in imported:
        return search
    elif "||" in target and "forall " in target and "Znth " in target:
        tactic = "unshelve guarded_aligned"
    elif "replace_Znth " in body and "@app " in body:
        tactic = "unshelve aligned_guards guarded_fact"
    elif r"\/" in body and "EX " in target and "||" not in body and "|->" not in body:
        tactic = "unshelve guarded_exit"
    else:
        return search
    return f"first [solve [timeout 1 ({tactic})] | {search}]"


GUARDS = r"""
Ltac guarded_safety :=
 try lazymatch goal with |- _ \/ _ => left end; intros;
 lazymatch goal with
 | |- _ |-- (naive_C_Rules.coq_prop _ && naive_C_Rules.coq_prop _) =>
    simple apply _derivable1_andp_intros; apply derivable1s_coq_prop_r; fiber_list
 end.

Ltac guarded_membership :=
 repeat first [assumption | reflexivity | solve [lia] |
   match goal with
   | H : forall k:Z, _ -> _ |- context [Znth ?j _ _] =>
     let B := fresh in pose proof (H j ltac:(lia)) as B;
     first [exact B|exact (proj1 B)|exact (proj2 B)] end |
   lazymatch goal with |- _ /\ _ => split end].

(* The membership predicate has an initial alternative and indexed
   witnesses. To extend a prefix, prove that the new extremum is a
   member. For a rival at the boundary, compare directly. Otherwise
   reconstruct membership in the old domain and use its universal bound. *)
Ltac guarded_step Q v :=
 match Q with
 | context [(?j + 1)%Z] =>
   is_var j;
   match goal with
   | H : ?U |- _ =>
     let V := eval hnf in U in
     lazymatch V with
     | exists a : Z, _ /\ a = _ =>
       let a := fresh in let A := fresh in let E := fresh in
       destruct H as [a [[_ A] E]];
       exists v; split; [split|reflexivity];
       [right; exists j; solve [guarded_membership]
       |let k := fresh in let b := fresh in
        intros b [ ? | [k ?]]; [lia|];
        destruct (Z.eq_dec k j); [subst k; lia|];
        let upper := type of (A b) in
        lazymatch upper with
        | ?P -> _ =>
          let B := fresh in assert (B : P) by (right; exists k; guarded_membership);
          pose proof (A b B); lia
        end]
     end
   end
 end.

(* Instantiate a quantified premise at the demanded indices. All index
   bounds, including those on a changed cell, are fresh obligations. *)
Ltac restrict_domain :=
  intros;
  try lazymatch goal with
    | |- context [Znth ?j (replace_Znth ?i ?v ?xs) ?d] =>
      let E := fresh in destruct (Z.eq_dec i j) as [E|E];
      [rewrite E, Znth_replace_Znth_Same by lia | rewrite Znth_replace_Znth_Diff by lia]
  end;
  first [assumption | reflexivity | solve [lia] | solve [instantiate_bounds]
    (* A singleton interval needs only one representative. For a pair
       of equivalences, both differing propositions still need proofs. *)
    | solve [match goal with
       | D : (?lo <= ?x < _)%Z |- _ <-> _ =>
         is_var x; let E := fresh in assert (E : x = lo) by lia; subst x;
         match goal with
         | H : forall k:Z, _ -> _ |- ?A <-> ?B =>
           let F := constr:(H lo ltac:(lia)) in
           lazymatch type of F with A <-> _ =>
             split; intro; [constructor | apply (proj2 F); constructor]
           end
         end
      end]
    | match goal with
      | H : ?P |- _ =>
        let Q := eval hnf in P in
        lazymatch Q with forall _:Z, _ => solve [eapply H; lia] end
      end].

Ltac guard_components :=
  let rec step :=
    first [assumption | reflexivity | solve [lia] |
     lazymatch goal with |- ?P =>
       let Q := eval hnf in P in
       lazymatch Q with
       | _ /\ _ => change Q; split; step
       | forall _: Z, _ => change Q; restrict_domain
       | _ -> _ => change Q; intros; step
       | List.Forall _ _ => change Q; constructor; step
       | exists a : Z, _ /\ a = ?v =>
          change Q;
          first [solve [exists v; split; [split; [left; reflexivity | intros ? [ ? | [ ? ? ]]; lia ] | reflexivity]]
                | guarded_step Q v]
       end
     end] in step.
(* Equal arguments need not have identical syntax. Compare only facts
   with the requested head and prove each index equality by arithmetic. *)
Ltac affine_assumption :=
 match goal with
 | H : ?Q |- ?P =>
   let f := get_head P in let g := get_head Q in constr_eq f g;
   let E := fresh in
   assert (E : P = Q) by (repeat first [solve [reflexivity|lia] | progress f_equal]);
   rewrite E; exact H
 end.
Ltac guarded_fact :=
 first [assumption | reflexivity | solve [rewrite Zlength_replace_Znth; lia]
       | solve [progress repeat rewrite replace_Znth_Znth; guard_components]
       | solve [match goal with |- context[(?a - ?b + ?c)%Z] =>
                replace (a - b + c)%Z with (a + c - b)%Z by lia; apply_visible fiber_atom end]
       | solve [fiber_check ltac:(first [fiber_atom|affine_assumption])]
       | solve [eapply proj1; eassumption]
       | solve [open_conjunctions; guard_components]].
Ltac guarded_initial :=
 pure_tail_with
   ltac:(repeat match goal with H : Zlength ?xs = ?i |- context [Zlength ?xs] =>
           is_var i; progress rewrite H end)
   ltac:(guarded_fact).

(* Closed instances use the same membership and universal obligations.
   split_index proves the entire domain is covered before enumeration. *)
Ltac closed_extreme v :=
 exists v; split; [split|reflexivity];
 [first [solve [left;reflexivity] | right;
         let rec try_i k fuel :=
           first [solve [exists k; guarded_membership; first [vm_compute;easy|lia]] |
             lazymatch fuel with S ?n => try_i (k+1)%Z n end] in
         try_i 0%Z 7%nat]
 | intros ? [ ? | [ ? ? ]]; first [solve [lia] | normalize_context;split_index;vm_compute; easy]].
Ltac closed_components :=
 let rec step :=
 first [eassumption | reflexivity | solve [eapply proj1; eassumption] |
        lazymatch goal with |- ?P =>
           let Q := eval hnf in P in
           lazymatch Q with
           | _ /\ _ => change Q; split; step
           | exists a : Z, _ /\ a = ?v =>
              change Q; open_conjunctions; closed_extreme v
           | _ \/ _ => left; split; reflexivity
           | _ => first [solve [lia] | solve [intros; lia] | solve [vm_compute; easy]]
           end end] in step.

(* A visible step lemma may expose an append and a successor hidden by
   concrete values. Learn each prefix from a checked base and step. The
   next value is proposed by the element or by the previous observation. *)
Ltac prefix_laws :=
 lazymatch goal with
 | |- ?R ?xs ?lim ?out =>
   let t := type of R in unify t (list Z -> Z -> Z -> Prop);
   let rec walk todo pre i old fuel :=
     lazymatch todo with
     | nil => assumption
     | ?x :: ?tail => lazymatch fuel with S ?f =>
       let step y :=
         let P := constr:(R (pre ++ (x :: nil)) (i+1) y) in
         let H := fresh in assert (H : P) by (apply_visible closed_components);
         walk tail (pre ++ (x :: nil))%list (i+1)%Z y f in
       first [solve [step x] | tryif constr_eq x old then fail else step old] end
     end in
   let seed v :=
     let H := fresh in assert (H : R nil 0 v) by closed_components;
     walk xs (@nil Z) 0%Z v 8%nat in
   let z := open_constr:(_ : Z) in
   let rec guess P :=
     let Q := eval hnf in P in
     lazymatch Q with
     | ?A /\ ?B => first [guess A | guess B]
     | ?A \/ ?B => first [guess A | guess B]
     | ?a = ?b => constr_eq a z; is_ground b; unify z b; seed b
     end in
   first [solve [guess (R nil 0 z)] | unify z 0%Z; seed 0%Z]
 end.
Ltac guard_closed :=
  lazymatch goal with |- ?P =>
    is_ground P; let Q := eval hnf in P in
    lazymatch Q with _ /\ _ => idtac | exists a : Z, _ /\ a = _ => idtac end
  end;
  first [solve [prefix_laws] | solve [closed_components]].
"""

ALIGNED = r"""
(* The left endpoint is a witness only on a nonempty integer interval. *)
Ltac interval_absurd :=
 match goal with
 | H : forall k : Z, ?lo <= k < ?hi -> _ |- _ =>
   let F := fresh in pose proof (H lo ltac:(lia)) as F; exfalso; lia
 end.

(* Use the original spatial tail to bind all indices at once. If the
   atoms are permuted, the entire rearrangement must check first. *)
Ltac guard_frame :=
 progress open_witnesses;
 lazymatch goal with |- ?s |-- ?u =>
   let rec align t :=
     lazymatch t with
     | naive_C_Rules.andp _ ?tail => align tail
     | _ => first [unify s t | repeat bind_resource_slot;
         transitivity t; [solve [sepcon_assoc_change; cancel]|]]
     end in align u
 end;
 shared_conditions guarded_fact.
Ltac guarded_aligned :=
 aligned_path;
 first [solve [interval_absurd] | align_reads; choose_aligned ltac:(guard_frame)].

(* Rewrite forced values rather than substituting an arbitrary equality.
   This preserves the extent needed to convert a segment to a full view. *)
Ltac guarded_exit :=
 try lazymatch goal with |- _ \/ _ => right end; intros;
 repeat match goal with
 | H : ?x = ?y |- _ => is_var x; is_ground y; progress rewrite H in *; clear H
 | H : (?x <= ?y)%Z |- _ => is_var x; is_ground y; let E := fresh in
   assert (E : x = y) by lia; progress rewrite E in *; clear E H
 end;
 match_aligned ltac:(first [solve [fiber_fact] | solve [eapply proj1; eassumption]
  | open_conjunctions;
    match goal with H : _ \/ _ |- _ =>
      destruct H; open_conjunctions; first [assumption|lia] end]).
"""
