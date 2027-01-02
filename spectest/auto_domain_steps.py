"""Combine imported premise projections with checked witness assignments."""

import re

from .certificates import QUALIFIED
from .lemma_index import _signature
from .qcp_import import ARRAYS


def registrations(steps):
    fields = {"scalar": [], "tuple": [], "relation": []}
    for name, statement in steps:
        if (
            "|--" in statement
            or "->" not in statement
            or not re.fullmatch(QUALIFIED + "'*", name)
        ):
            continue
        sig = _signature(statement)
        if not sig or not (sig[0] or sig[2]):
            continue
        kind = (
            "relation"
            if sig[0]
            else "tuple"
            if "/\\" in statement.split("->")[-1]
            else "scalar"
        )
        fields[kind].append(f"solve [step {name}]")
    return "".join(
        f"Ltac derived_{kind} step := first ["
        + " | ".join(values[:32] + ["fail"])
        + "].\n"
        for kind, values in fields.items()
    )


def selection(body):
    """Choose the VCG's cancelled alternative or one complete postcondition.

    The parser supplies only an injection path. All branch proofs start
    from the actual Coq goal, under its own quantifiers.
    """
    from .auto_branches import _arms, choice
    from .auto_definitions import split_operator, unparen
    from .auto_fibers import eligible
    from .auto_root_witnesses import _header, _resources

    if (
        len(body) > 65536
        or body.count("||") > 32
        or "Zlength" not in body
        or "list Z" not in body
    ):
        return None
    pair = split_operator(body, r"\/", stop_at_binder=True)
    clause = unparen(pair[1] if pair else body)
    if clause.count("|--") != 1:
        return None
    if pair and eligible(body):
        return "right; ", set()
    lhs, post = clause.split("|--")
    command = "right; " if pair else ""
    arms = list(_arms(post))
    if len(arms) > 1:
        chosen = choice(clause)
        if chosen:
            depth, index = chosen[1]
        elif len(set(arms)) == 1:
            depth, index = len(arms) - 1, 0
        else:
            return None
        command += f"focus_arm {depth}%nat {index}%nat; "
    elif not pair:
        return None
    else:
        index = 0
    arm = arms[index].strip()
    if not arm.startswith("EX "):
        return None
    _, formula = split_operator(arm[3:], ",")
    _, heap, _ = _header(lhs.strip())
    # A candidate consumes an existing slot. The spatial checker will
    # still check extent, element type, ownership and every remaining cell.
    before = {key[:2] for key, _ in _resources(heap) if len(key) >= 2}
    after = {key[:2] for key, _ in _resources(formula) if len(key) >= 2}
    if not before.intersection(after):
        return None
    retired = {
        a
        for a in ARRAYS
        for head, base in before - after
        if head == a + ".seg"
        and (a + ".undef_seg", base) in before
        and (a + ".undef_full", base) in after
    }
    return command, retired


def expand(bodies):
    from .core import JobError
    from .heap_encoding import Unsupported

    calls, arrays = {}, set()
    for name, body in bodies.items():
        try:
            candidate = selection(body)
        except (
            JobError,
            Unsupported,
            TypeError,
            ValueError,
            IndexError,
            RecursionError,
        ):
            continue
        if not candidate:
            continue
        command, modules = candidate
        arrays.update(modules)
        bind = "choose_retire" if modules else "ltac:(idtac)"
        calls[name] = command + "unshelve (verify_arm " + bind + ")"
    steps = [
        f"drop {a}.seg {a}.undef_full {a}.undef_seg {a}.seg_to_undef_seg {a}.undef_seg_merge_to_undef_full"
        for a in sorted(arrays)
    ]
    return _RULES.replace("ERASE_STEPS", " | ".join(steps or ["fail"])), calls


_RULES = r"""
Ltac enter_domain := repeat lazymatch goal with |- forall _, _ => intro end.
Ltac focus_arm k pos :=
 enter_domain;
 let rec focus n := lazymatch n with
 | S ?u => eapply derivable1_trans;[ | apply derivable1_orp_intros1]; focus u
 | O => lazymatch pos with
        | O => idtac
        | _ => eapply derivable1_trans;[ | apply derivable1_orp_intros2]
        end
 end in focus k.

Ltac simple_premise := first [eassumption | reflexivity | solve [lia]
  | solve [lazymatch goal with |- ?t = _ => let x:=eval vm_compute in t in
             lazymatch x with Z0 => idtac | Zpos _ => idtac | Zneg _ => idtac end;
             progress change t with x; lia end]
  | solve [progress repeat first [rewrite Zlength_app |rewrite Zlength_cons | rewrite Zlength_nil |rewrite Zlength_replace_Znth]; lia]].

Ltac derive_premises :=
 repeat match goal with
 | H : ?A -> ?B |- _ =>
   first [let E := constr:(ltac:(simple_premise):A) in specialize (H E)
         | let E := constr:(ltac:(symmetry;assumption):A) in specialize (H E)]
 | H : ?P |- _ =>
   let t := eval hnf in P in
   lazymatch t with _ /\ _ => change t in H;destruct H end
 end.

Ltac ground_integer :=
 lazymatch goal with |- context[?f ?xs] =>
   let a:=type of xs in constr_eq a (list Z);
   let b:=type of (f xs) in constr_eq b Z;
   let x:=eval vm_compute in (f xs) in
   lazymatch x with Z0 => idtac | Zpos _ => idtac | Zneg _ => idtac end;
   progress change (f xs) with x;lia end.
Ltac typed_side := first [simple_premise | solve [ground_integer] | split; simple_premise].
Ltac match_visible :=
 lazymatch goal with
 | |- @eq _ _ _ => fail
 | |- (_<=_)%Z => fail
 | |- (_<_)%Z => fail
 | |- (_>=_)%Z => fail
 | |- (_>_)%Z => fail
 | |- _ /\ _ => fail
 | |- _ => eassumption
 end.
Ltac visible_step rule :=
 unshelve (eapply rule; first [match_visible | shelve]);
 first [lazymatch goal with |- Z => shelve | |- (list Z) => shelve end |
    lazymatch goal with |- @eq Z ?t ?x =>
      is_evar x;
      let v:=eval vm_compute in t in
      lazymatch v with Z0 => idtac | Zpos _ => idtac | Zneg _ => idtac end;
      unify x v; reflexivity end | typed_side].
Ltac related_term :=
 match goal with
 | |- context[Znth ?i ?xs ?d] =>
    is_var i;
    lazymatch xs with @cons Z _ _ => idtac end;
    match goal with
    | |- context[?c] =>
       lazymatch c with @cons Z _ _ => idtac end;
       tryif constr_eq c xs then fail else idtac;
       let E:=fresh in
       assert (E:Znth i xs d = Znth i c d) by (split_index;first[lia|reflexivity]);
       rewrite E; derived_relation visible_step
    end
 end.
Ltac project_fact term depth :=
 let rec keep t :=
   let p:=type of t in
   tryif match goal with H:p |- _ => idtac end then idtac
   else (let H:=fresh in pose proof t as H) in
 lazymatch depth with S ?n =>
  let P:=type of term in let Q:=eval hnf in P in
  lazymatch Q with
   | _ /\ _ =>
     let part t := let u:=eval cbv beta in t in keep u; try project_fact u n in
     part constr:(proj1 term);part constr:(proj2 term)
   | ?A -> ?B =>
      let h:=constr:(ltac:(first [typed_side|symmetry; assumption]):A) in
      let t:=constr:(term h) in keep t; try project_fact t n
  end
 end.
Ltac reveal :=
 repeat match goal with
 | H : ?P |- _ =>
     let Q:=eval hnf in P in
     lazymatch Q with ?A /\ ?B =>
       tryif match goal with _ : A, _ : B |- _ => idtac end then fail else (progress project_fact H 15%nat) end
 end.
Ltac prepare_view :=
 repeat match goal with
 | H: (?x <= ?t)%Z |- _ =>
   is_var x; let E:=fresh in assert(E:x=t)by lia; progress rewrite E in *;clear E x
 end.
Ltac derive_bundle :=
 let rec pick fuel :=
   lazymatch fuel with S ?n =>
      first [solve [eapply proj1; derived_tuple visible_step]
         | eapply proj2; first [solve [derived_tuple visible_step] | pick n]]
   end in pick 8%nat.
Ltac relation_goal :=
 lazymatch goal with
 | |- @eq _ _ _ => fail
 | |- (_<=_)%Z => fail
 | |- (_<_)%Z => fail
 | |- (_>=_)%Z => fail
 | |- (_>_)%Z => fail
 | |- _ /\ _ => fail
 | |- _ => idtac
 end.
Ltac domain_frame :=
 first [assignment_frame
       | lazymatch goal with |- ?f ?p ?a ?b ?l |-- ?f ?p ?a ?c ?k =>
          replace c with b by lia; assignment_frame end
       | match goal with |- ?src |-- ?dst =>
            match dst with context[?f ?u ?v] =>
            let t:=type of (f u v) in constr_eq t Assertion; is_const f;
            lazymatch src with context[f] => fail | _ => idtac end;
            let expanded:=eval unfold f in (f u v) in
            let exp:=eval cbv beta in expanded in let head:=get_head exp in
            lazymatch src with context[head] => change (f u v) with exp; assignment_frame end end end
       ].
Ltac choose_retire :=
 repeat lazymatch goal with |- ?src |-- ?dst =>
   match dst with context [naive_C_Rules.coq_prop ?T] =>
     has_evar T;
     lazymatch T with
     | Zlength ?x = ?r =>
       is_evar x; match goal with H : Zlength ?xs = r |- _ => unify x xs end
     end end end;
 repeat match goal with H : @eq Z ?x ?y |- _ =>
   is_var x;is_var y; progress rewrite H in *;clear H x end.
Ltac align_output :=
 repeat match goal with
 | |- context[naive_C_Rules.coq_prop (@eq Z ?x ?y)] =>
    is_var x; is_var y; tryif constr_eq x y then fail else idtac;
    let h:=fresh in assert(h:x=y)by(derived_scalar visible_step); rewrite h in *;clear h x
 end.
Ltac forget_view :=
 lazymatch goal with |- ?src |-- ?dst =>
 let drop seg undef unused forget merge :=
   match src with context [seg ?p 0%Z ?mid ?xs] =>
    match dst with context C [undef p ?hi] =>
      let lemma := fresh in
      let pre := constr:(seg p 0%Z mid xs ** unused p mid hi) in
      assert (lemma : pre |-- undef p hi) by
       (eapply derivable1_trans;
        [apply derivable1_sepcon_mono;[apply forget|apply derivable1_refl]|];
        let H:=fresh in
        pose proof (merge p 0%Z mid hi ltac:(lia)) as H;
        repeat first [rewrite Z.mul_0_l in H | rewrite Z.add_0_r in H | rewrite Z.sub_0_r in H];exact H);
      let D:=context C[pre] in
      let rec rel :=
        lazymatch goal with |- ?a |-- ?a => apply derivable1_refl | |- _ ** _ |-- _ ** _ => apply derivable1_sepcon_mono;rel | _ => exact lemma end in
      eapply derivable1_trans with (y:=D);[ |rel]
    end end in
 first [ERASE_STEPS]
 end.
Ltac use_index k xs :=

 try (let P:=fresh in assert (P:0 < k) by (derived_scalar visible_step));
 repeat match goal with H : forall x:Z,_ -> _ |- _ =>
   let T:=type of (H k) in
   lazymatch T with ?guard -> ?Q =>
     lazymatch Q with context [Znth k xs _] =>
      tryif match goal with _ : Q |- _ => idtac end then fail
      else (let p:=fresh in pose proof (H k ltac:(lia)) as p; try project_fact p 8%nat)
     end end end.
Ltac normalized_step :=
 first [solve [rewrite sublist_split_app_l by lia; rewrite sublist_self by lia; assumption]
      | solve [rewrite app_Znth2 by lia;match goal with |- Znth ?d _ _ = _ => replace d with 0 by lia;reflexivity end]
      | solve [rewrite Znth_replace_Znth_Same by lia;reflexivity]
      | solve [match goal with |- context[sublist 0 ?k (replace_Znth ?k ?v ?xs)] =>
           replace (sublist 0 k (replace_Znth k v xs)) with (sublist 0 k xs);
           [assumption|apply (proj2 (list_eq_ext _ _ 0%Z));
            rewrite !Zlength_sublist by (rewrite ?Zlength_replace_Znth;lia);split;[lia|intros];
            repeat rewrite Znth_sublist by lia;rewrite Znth_replace_Znth_Diff by lia;reflexivity]
           end]].
Ltac one_more :=
 lazymatch goal with |- forall d : Z, _ -> _ =>
   let d:= fresh in let h:=fresh in intros d h;
   first [solve [f_equal; lia] |
    lazymatch type of h with
    | context[(_ < ?k + 1)%Z] =>
      destruct (Z.eq_dec d k);
      [subst d;first [assumption | symmetry; assumption | f_equal;lia] |
       match goal with H : forall x:Z, _ -> _ |- _ => apply (H d);lia end]
    end]
 end.
Ltac exclude_point a b :=
 destruct (Z.eq_dec a b);[|lia];
 exfalso;
 match goal with
 | H: Znth ?x ?xs ?d = Znth ?y ?xs ?d, B:Znth ?j ?xs ?d = ?v,
   N : forall k:Z,_ -> Znth k ?xs ?d <> ?v |- _ =>
    let test l r :=
       let E:=fresh in assert(E:l=j)by lia; apply(N r ltac:(lia));congruence in
    first [solve [test x y]|test y x]
 end.
Ltac guarded_pair :=
 let h:=fresh in intro h;
 let strict := ltac:(idtac;lazymatch goal with |- (?a < ?b)%Z => exclude_point a b end) in
 lazymatch goal with |- ?P /\ ?Q =>
   let t:=fresh in assert(t:P) by strict; split; [exact t|strict]
 end.
Ltac relation_parts :=
 let rec visit :=
  lazymatch goal with
    | |- _ /\ _ => split; visit
    | |- forall _ : Z, _ => first [solve [intros;lia]| one_more]
    | |- _ -> _ => guarded_pair
    | |- _ \/ _ => first [left;visit | right;visit]
    | _ => first [simple_premise | solve [normalized_step] | solve [relation_goal;derived_relation visible_step] |
            solve [progress split;visit]]
    end in visit.
Ltac goal_project :=
 let rec find term fuel :=
   let T := type of term in
   first [exact term |
      lazymatch fuel with S ?n =>
       let t:=eval hnf in T in
       lazymatch t with _ /\ _ => first [find constr:(proj1 term) n |find constr:(proj2 term) n] end
      end] in
 lazymatch goal with |- ?G =>
 let f:=get_head G in
 match goal with H : ?P |- _ =>
  let t:=eval hnf in P in
  lazymatch t with context[f] => find H 8%nat end end
 end.

Ltac guarded_post :=
 first [simple_premise
       | solve [relation_goal; goal_project]
       | solve [derived_scalar visible_step]
       | solve [relation_parts]
       | solve [relation_goal; hnf; let rec base := first [simple_premise|split;base|left;base|intros;lia] in base]
       | solve [related_term]
       | solve [derive_bundle]
       | solve [intros;derived_relation visible_step]
       | solve [derive_premises;simple_premise]].
Ltac read_expansion :=
 first [match goal with H : context[Znth ?k ?xs _] |- _ =>
      is_var xs;is_ground k;reveal;use_index k xs end |reveal].
Ltac verify_arm bind :=
 enter_domain;
 repeat rewrite Z.sub_0_r in *; prepare_view; align_output;
 read_expansion; repeat match goal with H : _ /\ _ |- _ => clear H end;
 assignment_check_using bind ltac:(repeat forget_view; domain_frame) guarded_post.
"""
