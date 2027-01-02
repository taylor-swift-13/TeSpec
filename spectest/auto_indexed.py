"""Read pure consequences before cancelling a quantified spatial assertion.

The declaration index only proposes proof steps. The original entailment
must prove the range at every specialization and the full residual frame.
"""

import re

from .certificates import QUALIFIED
from .qcp_import import ARRAYS


def projectors(steps):
    """Use in-scope eliminations with a pure conclusion."""
    choices = []
    for name, statement in steps:
        _, turn, rhs = statement.partition("|--")
        if (turn and rhs.lstrip().startswith("“") and "**" not in rhs
                and re.fullmatch(QUALIFIED + "'*", name)):
            choices.append(f"solve [use {name}]")
    if not choices:
        return ""
    return "Ltac project_visible use := first [" + " | ".join(choices[:12]) + "].\n"


def proposals(bodies, imported):
    if "Ltac apply_visible " not in imported:
        return "", set()
    visible = "Ltac project_visible " in imported
    roots, arrays = set(), set()
    for root, body in bodies.items():
        src, _, dst = body.partition("|--")
        if "EX " not in dst:
            continue
        segments = set(re.findall(r"\b(\w+)\.seg\b", src)) & ARRAYS.keys()
        # A quantified comparison is useful when the quantified variable
        # indexes a read. An unrelated bound in a large invariant is not.
        quantified = "Znth " in src and re.search(
            r"\bforall\s+\((\w+)\s*:\s*Z\s*\)\s*,[^”]*?\bZnth\s+\1\b", src
        )
        spatial = src.rpartition(",\n")[2]
        extent = segments and ("@app " in spatial or "Zlength " in dst and "Zlength " not in src)
        if visible or quantified or extent:
            roots.add(root)
            arrays.update(segments)
    if not roots:
        return "", set()
    # Only reference array modules used by this batch. Project an exact
    # segment, never a guessed (or postulated) allocation size.
    segment, empty = [], []
    for a in sorted(arrays):
        segment.append(f"| {a}.seg ?p ?lo ?hi ?xs => prop_apply ({a}.seg_Zlength p lo hi xs); Intros")
        empty.append(f"| context [{a}.undef_seg ?p ?lo ?hi] => trim_interval {a}.undef_seg {a}.undef_seg_empty p lo hi")
    rules = _RULES.replace("SEGMENTS", "\n     ".join(segment)).replace("EMPTY", "\n   ".join(empty))
    rules = rules.replace("PROJECT", "project_visible use" if visible else "fail")
    return rules, roots


_RULES = r"""
Ltac indexed_atom := solve [assumption | reflexivity | lia | instantiate_bounds].

(* Transport a known characterization along an imported equivalence,
   or refute a positive instance from its observable consequence. *)
Ltac indexed_use fact :=
 first [exact fact | solve [lia] |
    lazymatch type of fact with
    | ?A <-> ?B =>
       lazymatch goal with
       | |- A <-> ?C => transitivity B; [exact fact|symmetry; apply_visible indexed_atom]
       | |- ~ B => intro; assert A by (apply (proj2 fact);assumption);lia
       | _ => first [apply (proj1 fact); indexed_atom | apply (proj2 fact); indexed_atom]
       end
    end].
Ltac indexed_at i :=
 match goal with
 | H : forall k:Z,_ -> _ |- _ =>
   let R := fresh in pose proof (H i ltac:(lia)) as R; indexed_use R
 end.
Ltac indexed_premise :=
 first [indexed_atom | solve [constructor] |
    lazymatch goal with |- ?r ?i => let t:=type of i in constr_eq t Z; indexed_at i end].
Ltac indexed_guard :=
 open_conjunctions_to 64%nat; hnf;
 let rec prove :=
  first [indexed_atom |
    lazymatch goal with
    | |- _ /\ _ => split; prove
    | |- forall k:Z,_ -> _ =>
       let k:=fresh in intros k;intro;
       first [indexed_at k |
         match goal with H:context [Znth ?j _ _] |- _ =>
           is_var j; let e:=fresh in assert (e:k=j) by lia;subst k;indexed_at j end]
    end] in prove.
(* A branch can be infeasible when an actual read contradicts a
   constructor at the same index. Its value alone proves nothing. *)
Ltac indexed_exclusion :=
 open_conjunctions_to 64%nat;
 match goal with
 | H: Znth ?i _ _ = _ |- _ =>
    match goal with
    | K: forall k:Z,_ -> _ |- _ =>
        let R := fresh in pose proof (K i ltac:(lia)) as R;
        lazymatch type of R with _ <-> ?b =>
          let W := fresh in assert (W:b) by
            (first [solve [constructor] | replace i with 0%Z by lia; constructor]);
          pose proof (proj2 R W);lia
        end
    end
 end.
Ltac indexed_fact :=
 first [indexed_atom
   | solve [progress repeat fixed_integer; apply_visible indexed_premise]
   | solve [apply_visible ltac:(first [indexed_premise | open_conjunctions_to 64%nat; indexed_premise])]
   | solve [indexed_guard]
   | rewrite_visible ltac:(fun r => unshelve erewrite r by lia;first [exact 0%Z|indexed_guard])
   | indexed_exclusion].

Ltac indexed_project :=
 let rec read term :=
   lazymatch term with
   | ?a ** ?b => read a;read b
   SEGMENTS
   | _ => idtac
   end in
 lazymatch goal with |- ?src |-- _ => read src end.
Ltac indexed_empty :=
 let trim_interval f lemma p lo hi :=
   let E:=fresh in assert (E:f p lo hi --||-- emp) by
     (replace hi with lo by lia; apply lemma); (rewrite E) in
 lazymatch goal with |- _ |-- ?post =>
  match post with
   EMPTY
   | _ => fail
  end end.
Ltac indexed_check :=
 let check := ltac:(assignment_check_using ltac:(repeat indexed_empty)
       ltac:(first [solve [assignment_frame] | solve [entailer!]]) indexed_fact) in
 let use rule := prop_apply rule;Intros;check in
 first [solve [indexed_project;check] | PROJECT].
Ltac assign_indexed :=
 try lazymatch goal with |- _ \/ _ => left end;
 assignment_arm_with indexed_check.
"""
