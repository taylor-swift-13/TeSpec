"""Compose imported state-relation steps with a proof of their spatial frame."""

import re
from functools import lru_cache

from .certificates import QUALIFIED

_STATE = {"MonadLib.StateRelMonad.safeexec_lib", "MonadLib.StateRelMonad.StateRelMonad"}


def eligible(body):
    """A predecessor must already occur in the original assertion."""
    left, sep, _ = body.partition("|--")
    return bool(sep and re.search(r"\bsafeExec\b", left))


@lru_cache(maxsize=16)
def _program_aliases(data):
    """Parse one edge, including bare Require, without opening a new import."""
    from .auto_imported_facts import _outer_declarations
    from .core import _coq_required_modules

    commands = _outer_declarations(data)
    imports = {m for cmd in commands if "Require " in cmd for m in _coq_required_modules(cmd + ".")}
    pairs = set()
    for cmd in commands:
        alias = re.fullmatch(
            r"Definition \w+\s*(?::[^=]*\bprogram\b[^=]*)?:=\s*([\w.]+)\.(\w+)", cmd
        )
        if alias:
            pairs.update((m, alias[2]) for m in imports if m == alias[1] or m.endswith("." + alias[1]))
    return frozenset(pairs)


def _alias_triples(manifest, direct):
    """Use only frozen providers. Rocq checks the operation by conversion."""
    from .auto_definitions import frozen_bytes
    from .auto_imported_facts import _module_index

    providers = [d for key in ("coq_dependencies", "generated_coq_dependencies", "runtime_dependencies")
                 for d in manifest.get(key, ())]

    def source(d):
        return frozen_bytes(d.get("staged") or d["source"], d["sha256"])

    aliases = {p for d in providers if d["module"] in direct for p in _program_aliases(source(d))}
    for dep in providers:
        ops = {op for path, op in aliases if dep["module"] == path}
        if ops:
            for name, _, refs in _module_index(source(dep))[1]:
                if "Hoare" in refs and ops & refs:
                    yield dep["module"] + "." + name


def transition_rules(steps, manifest, direct, names):
    """Use the existing visibility index, including equations for intermediate terms."""
    from .auto_imported_facts import _suggestions

    if "safeExec" not in names or not any(
        d["module"] in _STATE for d in manifest.get("runtime_dependencies", ())
    ):
        return ""
    relations = [(n, s) for n, s in steps if len(re.findall(r"\bsafeExec\b", s)) >= 2][:16]
    triples = [n for n, s in steps if re.search(r"\bHoare\b", s)]
    triples.extend(_alias_triples(manifest, direct))
    if not (relations or triples):
        return ""
    # An intermediate state transformer may not occur in the VC. Extend the
    # index one step only, never importing anything new into the proof.
    predicates = " ".join(s for _, s in relations)
    operators = set(re.findall(r"\(\s*(\w+)", predicates))
    # A negative premise can hide a relation that never occurs in the
    # printed VC. Rank its introduction rules before truncating the index.
    negative = set(re.findall(r"~\s*(\w+)", predicates))
    extra, *_ = _suggestions(manifest, direct, operators | negative)
    visible = dict([*steps, *extra])
    groups = {
        "steps": dict(relations),
        "frames": [n for n, s in steps if "**" in s.partition("|--")[2]],
        "triples": dict.fromkeys(triples),
        "rewrites": [n for n, s in visible.items()
                     if " = " in s and "->" not in s and "|--" not in s],
        "guards": [n for n, s in visible.items() if s.count("->") == 1
                   and "|--" not in s and re.search(r" (?:<|>|<=|>=) ", s)],
    }
    if negative:
        def needed(name):
            conclusion = visible[name].rpartition("->")[2]
            return bool(negative.intersection(re.findall(r"~\s*(\w+)", conclusion)))

        groups["guards"].sort(key=needed, reverse=True)
    rules = []
    for family, candidates in groups.items():
        qualified = [n for n in candidates if re.fullmatch(QUALIFIED + "'*", n)][:20]
        choices = " | ".join([*(f"solve [use {n}]" for n in qualified), "fail"])
        rules.append(f"Ltac transition_{family} use := first [{choices}].\n")
    return "".join(rules)


TRANSITIONS = r"""
(* Reassociate a run at intermediate cuts. The product of existentials
   and conjunctions describes a sequence of state transitions. Reuse a
   matching transition before reducing its definition. Only the singleton
   type admits the canonical return here. *)
Ltac rel_product fuel :=
 first [eassumption | reflexivity |
   lazymatch fuel with S ?d =>
     lazymatch goal with |- ?t =>
       let u := eval hnf in t in
       lazymatch u with
       | exists _ : unit, _ => exists tt; rel_product d
       | exists _, _ => eexists; rel_product d
       | _ /\ _ => split; rel_product d
       end
     end
   end].

Ltac transition_seed :=
 lazymatch goal with |- MonadLib.StateRelMonad.safeexec_lib.safeExec ?p ?c ?q =>
   eexists; split; [reflexivity |
     let r := fresh in let s := fresh in let H := fresh in intros r s H;
     let rec expose t n :=
       first [solve [rel_product 12%nat] |
         lazymatch n with S ?d =>
           let u := fresh in let m := fresh in let g := fresh in let h := fresh in
           destruct t as [u [m [g h]]];
           try (let U := type of u in constr_eq U unit; destruct u);
           expose h d
         end] in expose H 3%nat]
 end.

(* An implication can supply the next state when an integer guard
   fixes its index. Unfold just conjunctions, retaining opaque facts. *)
Ltac rel_unpack :=
 repeat match goal with
 | h : ?q |- _ =>
   let t := eval hnf in q in lazymatch t with _ /\ _ => change t in h; destruct h end
 end.
Ltac rel_spine :=
  match goal with H : ?p -> ?q |- ?g =>
    let f := get_head q in let f' := get_head g in constr_eq f f';
    let h := fresh in assert (h : p) by lia;
    let D := fresh in pose proof (H h) as D;
    first [exact D | match goal with
     | E : Zlength ?x = ?n |- _ => rewrite E in D; exact D
     | E : ?n = Zlength ?x |- _ => rewrite <- E in D; exact D
    end]
  end.
Ltac rel_norm_step :=
  match goal with |- ?lhs = ?rhs =>
  let left := eval red in lhs in let right := eval red in rhs in change (left=right);
  let functor := get_head left in
  repeat match goal with |- context [sublist ?i ?j ?s] =>
    closed_fact (sublist i j s); let v := eval vm_compute in (sublist i j s) in
    progress change (sublist i j s) with v
  end;
  cbn [functor]; try f_equal
  end.
Ltac rel_reduce :=
  match goal with H : ?r ?p ?c ?q |- ?r ?p ?d ?q =>
    replace d with c; [assumption | split_index; try reflexivity];rel_norm_step end.
Ltac unit_eta :=
  lazymatch goal with |- ?f ?a = ?g ?b =>
    change (f a = f b); apply f_equal;
    apply Coq.Logic.FunctionalExtensionality.functional_extensionality; intros []; reflexivity
  end.
Ltac rel_observe use :=
  match goal with H : MonadLib.StateRelMonad.safeexec_lib.safeExec ?P ?c ?X |- _ =>
   let W := fresh in
   let v := open_constr:(_ : _) in
   pose proof (MonadLib.StateRelMonad.safeexec_lib.safeExec_ret v P X H) as W;
   let y := fresh in let E := fresh in destruct W as [y [E W]];
   change (X v y) in W; cbv beta in W;
   let T := eval hnf in (P y) in change T in E; try subst y; use W
  end.
Ltac rel_hclose :=
  first [eassumption|reflexivity|discriminate|solve [repeat match goal with |- context [?a] => is_evar a; unify a tt end; assumption]
        | lazymatch goal with |- ?q => closed_fact q;
          let t := eval hnf in q in lazymatch t with Forall ?R ?xs =>
           change (Forall R xs);
           repeat first [apply Forall_cons; [cbn; lia |] | apply Forall_nil]
          end end].
(* Instantiate the triple with the actual transition. Only project the
   postcondition after proving the precondition on this initial state. *)
Ltac rel_ground_domain :=
 first [assumption|reflexivity
       |lazymatch goal with |- ?t =>
        closed_fact t;let f:=eval hnf in t in
        lazymatch f with
        | _ /\ _ => split;rel_ground_domain
        | ex _ => repeat eexists; reflexivity
        | _ => vm_compute; intuition discriminate
        end end].
Ltac rel_project term :=
 let rec go h depth :=
   first [exact h | lazymatch depth with S ?d =>
     first [go constr:(proj1 h) d|go constr:(proj2 h) d|left;go h d|right;go h d]
   end] in go term 4%nat.
Ltac rel_from_using select run rule :=
 let rec go h :=
   lazymatch type of h with
   | MonadLib.StateRelMonad.StateRelHoare.Hoare ?P ?c ?Q =>
      lazymatch type of run with ?op ?x ?r ?y =>
       select op c; unify op c;
       let pr := constr:(ltac:(cbv beta; rel_ground_domain) : P x) in
       let post := constr:(h x r y pr run) in rel_project post
      end
   | forall _, _ => let next := open_constr:(h _) in go next
   end in go rule.
Ltac rel_from run rule := rel_from_using ltac:(fun x y => idtac) run rule.
Ltac rel_direct :=
 let same op c := let f := get_head op in let g := get_head c in constr_eq f g in
 let use run :=
   let check rule := rel_from_using same run rule in transition_triples check
 in rel_observe use.
Ltac rel_finish :=
 let use run :=
   let check rule := first [solve [eapply rule; rel_hclose]|rel_from run rule] in
   transition_triples check in rel_observe use.

(* When QCP cancels all cells it may still leave an abstract resource
   on the left. A case split is useful only if every constructor proves
   the entire residual entailment, including any impossible branch. *)
Ltac rel_terminal :=
 let check :=
   let m := fresh in let F := fresh in intros m F;
   first [solve [cbn in F; let D := fresh in destruct F as [D _]; exfalso; apply D; reflexivity]
         | repeat lazymatch goal with
           | |- naive_C_Rules.andp _ _ m => split
           | |- naive_C_Rules.coq_prop ?p m => change p
           end;
           first [assumption | reflexivity | exact (proj2 F) | rel_direct]] in
 first [solve [check] |
        lazymatch goal with |- ?g ?idx |-- _ =>
          is_var idx; destruct idx; check
        end].

(* Split a symbolic list only at a proved nonempty end. Retain the
   predecessor expression until a rule has matched its occurrence. *)
Ltac rel_last :=
  match goal with |- ?src |-- _ =>
    match src with context [?f ?xs] =>
      is_var xs;
      let T := type of xs in
      lazymatch T with list ?A =>
        let E := fresh in let x := fresh "last" in let ys := fresh "front" in
        assert (E : exists l,l = rev xs) by (eexists;reflexivity);destruct E as [[|x ys] E];symmetry in E;
        apply (f_equal (@rev A)) in E; rewrite rev_involutive in E;
        cbn [rev] in E; subst xs;
        [rewrite !Zlength_nil in *;lia|pose proof (Zlength_app_cons (rev ys) x)]
      end
    end
  end.
Ltac rel_len :=
 repeat first [rewrite Zlength_app in *|rewrite Zlength_cons in *|rewrite Zlength_nil in *].
Ltac rel_bounds := first [lia | rel_len; lia].
Ltac prefix_facts :=
 multimatch goal with
 | H : ?p (?xs ++ ?ys) |- _ =>
   let d := eval hnf in (p (xs ++ ys)) in
   lazymatch d with Forall ?u _ =>
     change (Forall u (xs ++ ys)) in H; apply Forall_app in H; destruct H
   end
 end.
Ltac rel_read_last :=
  repeat first [rewrite app_Znth1 by rel_bounds |rewrite app_Znth2 by rel_bounds];
  lazymatch goal with |- Znth ?i (_ :: nil) _ = _ =>
    replace i with 0%Z by rel_bounds; reflexivity end.
Ltac rel_eq :=
 match goal with
 | |- Znth ?i ?xs ?d = Znth ?j ?xs ?e =>
    first [constr_eq i j | replace i with j by rel_bounds]; apply Znth_indep; rel_bounds
 | |- _ => first [reflexivity | lia | solve [rel_read_last]
                 | progress rewrite app_Znth1 by rel_bounds; rel_eq | progress f_equal; rel_eq]
 end.
Ltac rel_bridge :=
 let check rule :=
  match goal with H : ?r ?x ?z |- ?r ?y ?z =>
   let p := fresh in
   assert (p : x = y) by (rewrite rule; rel_eq); rewrite <- p; exact H
  end in transition_rewrites check.
Lemma rel_suffix_snoc {A : Type} (xs ys : list A) i :
 i = Zlength xs -> sublist i (Zlength (xs ++ ys)) (xs ++ ys) = ys.
Proof.
 intro H. subst i. rewrite sublist_split_app_r with (len := Zlength xs)
   by (try reflexivity; rewrite Zlength_app; pose proof (Zlength_nonneg ys); lia).
 rewrite Z.sub_diag. apply sublist_self. rewrite Zlength_app; lia.
Qed.
Ltac rel_ranges :=
  repeat first [rewrite rel_suffix_snoc by lia
               | rewrite sublist_self by (rel_len; lia)].
(* Updates at a right boundary commute with restricting the view to
   a suffix. The prefix is stable only when the split stays in range. *)
Lemma rel_suffix_append {A : Type} (xs ys : list A) i :
 0 <= i <= Zlength xs ->
 sublist i (Zlength (xs ++ ys)) (xs ++ ys) = sublist i (Zlength xs) xs ++ ys.
Proof.
 intro H. rewrite sublist_split with (mid:=Zlength xs)
   by (rewrite ?Zlength_app; pose proof (Zlength_nonneg ys); lia).
 rewrite sublist_split_app_l by lia. rewrite rel_suffix_snoc by reflexivity. reflexivity.
Qed.
Lemma rel_singleton_slice {A : Type} (xs : list A) (d : A) i :
 0 <= i -> i + 1 = Zlength xs ->
 sublist i (Zlength xs) xs = (Znth i xs d :: nil)%list.
Proof. intros H E. rewrite <- E. apply sublist_single. lia. Qed.
Lemma rel_suffix_head {A : Type} (xs : list A) (d : A) i :
 0 <= i < Zlength xs ->
 rev (sublist i (Zlength xs) xs) =
 (Znth (Zlength xs - 1) xs d :: rev (sublist i (Zlength xs - 1) xs))%list.
Proof.
 intro H. rewrite sublist_split with (mid:=Zlength xs - 1) by lia.
 rewrite (rel_singleton_slice xs d (Zlength xs - 1)) by lia.
 rewrite rev_app_distr. reflexivity.
Qed.
Ltac rel_align_right H :=
 let t := type of H in
 match t with context [Znth ?i ?xs ?d] =>
   match goal with |- context [Znth i xs ?e] =>
    progress rewrite (Znth_indep xs i e d) by rel_bounds
   end end.
Ltac rel_align_left H next :=
 let t := type of H in
 match t with context [Znth ?i ?xs ?d] =>
   let signature := type of next in
   match signature with context [Znth _ _ ?e] =>
    is_ground e; progress rewrite (Znth_indep xs i d e) in H by rel_bounds
   end end.
Ltac rel_equality w :=
 lazymatch type of w with ?a = ?b =>
  (* A local equation can determine the symbolic index. Without one,
     constrain the index by conversion and let rel_premise prove it. *)
  let tp := type of w in
  first [match goal with H : ?t |- _ => unify t tp; unify H w end | unify a b]
 end.
Ltac starts_in :=
  match goal with
  | |- In (Znth ?i ?xs ?d) ?xs =>
    assert (0 <= i < Zlength xs) by (rel_len;lia);
    unfold Znth; apply nth_In; rewrite Zlength_correct in *; lia
  | |- ?P (Znth ?i ?xs ?d) =>
    let H := fresh in assert (H:Forall P xs) by assumption;
    apply Forall_forall with (x:=Znth i xs d) in H;[exact H|starts_in]
  | |- ?P =>
    let t := eval hnf in P in
    lazymatch t with Forall ?f (?xs ++ ?ys) =>
    change (Forall f (xs ++ ys));apply Forall_app; split;
     first [eassumption | apply Forall_cons;
      [first [eassumption|apply_visible ltac:(solve [assumption|lia])|starts_in]|constructor]]
    end end.
Ltac rel_premise :=
  rewrite ?Z.add_simpl_r; repeat rewrite Zlength_sublist by lia; repeat rewrite Znth_sublist by lia;
  first [eassumption | reflexivity | lia
       | lazymatch goal with |- ?p => closed_fact p;
           vm_compute; solve [easy | intuition discriminate] end
       | solve [rel_bridge]
       | transition_guards ltac:(fun rule => eapply rule; rel_bridge)].
Ltac rel_out h :=
 let align := first [exact h | rel_align_right h; try rel_align_right h; exact h] in
 first [solve [align] | rewrite !Z.add_simpl_r in h; align
       | let use eqn := rewrite eqn in h; exact h in transition_rewrites use].

(* A late relational premise determines the earlier indices. Instantiate
   from that premise, try the remaining equalities, then check every guard. *)
Ltac rel_advance_using select rule :=
 match goal with
 | H : MonadLib.StateRelMonad.safeexec_lib.safeExec ?s ?c ?q |- MonadLib.StateRelMonad.safeexec_lib.safeExec ?t ?d ?q =>
   let rec go h prev todo :=
     lazymatch type of h with
     | MonadLib.StateRelMonad.safeexec_lib.safeExec _ ?before _ -> _ =>
        let a := get_head c in let b := get_head before in constr_eq a b;
        try rel_align_left H h; let x := constr:(h H) in go x prev todo
     | ?p -> ?z =>
        let w := open_constr:(_ : p) in
        let next := constr:(h w) in
        go next ltac:(fun k => try rel_equality w;prev k) ltac:(fun k => let pr := constr:(ltac:(rel_premise) : p) in unify w pr;todo k)
     | forall _, _ => let next := open_constr:(h _) in go next prev todo
     | MonadLib.StateRelMonad.safeexec_lib.safeExec _ ?op _ =>
       let f := get_head op in let g := get_head d in constr_eq f g;
       prev tt;select h;todo tt; let u := fresh in pose proof h as u; rel_out u
     end in go rule ltac:(fun k=>idtac) ltac:(fun k => idtac)
 end.
Ltac rel_advance rule := rel_advance_using ltac:(fun h => idtac) rule.
(* A shared prefix and changed suffix can occur in separate arguments of
   one operation. Normalize both in the same local proof. Expose the end
   element only with a checked nonempty suffix and an observed default. *)
Ltac rel_slice :=
 match goal with
 | H : MonadLib.StateRelMonad.safeexec_lib.safeExec _ _ ?X
   |- MonadLib.StateRelMonad.safeexec_lib.safeExec _ _ ?X =>
   rewrite ?Z.sub_add;
   first [rewrite rel_suffix_append by lia; rewrite ?sublist_split_app_l by lia;
          try match goal with |- context[Znth _ _ ?def] =>
            rewrite (rel_singleton_slice _ def) in H |- * by lia end
         |match type of H with context[Zlength (?xs ++ ?v :: nil)] =>
            pose proof (Zlength_app_cons xs v) end;
          rewrite rel_suffix_append in H by lia; rewrite ?sublist_split_app_l in H by lia;
          rewrite rev_app_distr in H;
          match goal with
          | B : context[Znth _ _ ?def] |- context[rev (sublist ?i (Zlength ?xs) ?xs)] =>
            rewrite (rel_suffix_head xs def i) in H |- * by lia
          end];
   cbn [rev List.app] in H |- *; transition_steps rel_advance
 end.
Ltac zero_bound :=
 repeat match goal with H : MonadLib.StateRelMonad.safeexec_lib.safeExec _ (?op ?x) _ |- _ =>
   let z := type of x in constr_eq z Z;
   let E := fresh in assert (E:x = 0%Z) by lia;
   progress rewrite E in H; clear E
 end.
Ltac rel_chains :=
 repeat match goal with |- ?l |-- ?q =>
  match q with context [?cell ?k ?x] =>
   let t := type of (cell k x) in constr_eq t Assertion;
   let d := eval red in (cell k x) in
   lazymatch d with _ ** _ => progress change (cell k x) with d end
  end
 end.

Ltac transition_apply rule :=
 eapply rule; solve [assumption | lia | rel_len; lia].
Ltac rel_frame rule :=
  eapply derivable1_trans; [|apply derivable1_sepcon_assoc1];
  eapply derivable1_sepcon_mono; [apply derivable1_refl | transition_apply rule].
Ltac rel_rearrange rule :=
 eapply derivable1_trans;
 [|first [rel_frame rule|eapply derivable1_sepcon_mono;[rel_frame rule|apply derivable1_refl]]];
 rel_chains; apply tespec_suffix;local_spatial.
Ltac bind_orientation :=
 lazymatch goal with |- ?src |-- ?post =>
  match post with context [rev ?new] => is_evar new;
   match src with context [rev ?old] =>
   first [match src with context [Znth ?i ?l ?d] => unify new (Znth i l d :: old)%list end
         |lazymatch old with _ :: ?t => unify new t end]
   end
  end
 end.
Ltac rel_profile :=
 match goal with |- ?src |-- ?q =>
  match src with context [rev ?xs] => is_var xs;
    let t := fresh in let s := fresh in let ys := fresh in
    destruct xs as [|t [|s ys]];
    try solve [exfalso; cbn [rev] in *;rel_len;try pose proof (Zlength_nonneg (rev ys));lia]
  end
 end;
 try rewrite Z.sub_add; open_witnesses; bind_orientation;cbn [rev] in *;rel_len.

Ltac transition_guard :=
 first [eassumption | reflexivity | solve [lia] | solve [rel_slice]
       | lazymatch goal with |- ?u =>
         let t := eval hnf in u in
         lazymatch t with _ /\ _ => solve [split; transition_guard] end end
       | solve [rel_len; lia]
       | solve [starts_in] | solve [prefix_facts; eassumption]
       | solve [intros; rel_ranges; transition_steps rel_advance]
       | solve [rel_spine]
       | solve [apply_visible ltac:(solve [assumption | reflexivity | lia])]].
Ltac rel_rep rule :=
 eapply derivable1_trans;[|eapply rule; solve [assumption|lia]];
 match goal with |- ?src |-- ?u ** ?tail =>
   let q := eval red in u in
   lazymatch q with _ ** _ =>
    change (src |-- q ** tail); apply tespec_suffix; local_spatial
   end
 end.
Ltac transition_inner :=
 normalize_context;
 try solve [lazymatch goal with |- _ |-- ?rhs =>
    lazymatch rhs with context [naive_C_Rules.emp] => rel_terminal end end];
 lazymatch goal with
 | |- TT && emp |-- _ =>
    rel_unpack; entailer!;
    first [solve [rel_reduce;unit_eta] | transition_guard]
 | |- ?src |-- ?post =>
    first [match post with context [MonadLib.StateRelMonad.safeexec_lib.safeExec _ _ _] =>
     first [match src with context [rev _] =>
        rel_profile;
        assignment_check_with ltac:(transition_frames rel_rearrange)
          ltac:(first [eassumption|reflexivity|lia|solve [starts_in]|
                       solve [prefix_facts;eassumption]|transition_steps rel_advance]) end
     | rel_unpack; repeat rewrite Z.sub_0_r in *;
       first [solve [assignment_check_with ltac:(transition_frames rel_rep) transition_guard]
             | rel_last; zero_bound;
               assignment_check_with ltac:(transition_frames transition_apply) transition_guard]]
    end
    | repeat fixed_integer;
      assignment_check_with ltac:(apply derivable1_refl)
       ltac:(first [assumption | reflexivity | rel_finish])]
 end.
Ltac transition_search :=
 lazymatch goal with
 | |- _ \/ _ => first [solve [right; intros; transition_inner] | left; intros; transition_inner]
 | _ => intros; transition_inner
 end.
"""

# A concrete frame can determine the arguments of a residual program.
# Only the prefix needs a witness. The residual run is arbitrary, so the
# proof covers every possible continuation, even a nondeterministic one.
PATHS = r"""
Ltac path_head c :=
  let u := eval cbv beta iota zeta in c in
  lazymatch u with
  | MonadLib.StateRelMonad.StateRelBasic.repeat_break ?b ?i => constr:(u)
  | _ => let f := get_head u in
         let z := eval cbv beta iota zeta delta [f] in u in constr:(z)
  end.
Ltac path_prefix edge fuel :=
  lazymatch fuel with S ?d =>
    (* The set-library printing of an edge also occurs under bind. *)
    try lazymatch goal with |- ?pred ((?s,?r),?t) ?f => change (f s r t) end;
    cbv beta iota zeta;
    lazymatch goal with |- ?c ?s ?r ?t =>
      let op := path_head c in
      lazymatch op with
      | MonadLib.StateRelMonad.StateRelBasic.repeat_break ?b ?i =>
        first [lazymatch type of edge with ?f _ _ _ =>
                 let z := path_head f in
                 lazymatch z with MonadLib.StateRelMonad.StateRelBasic.repeat_break b ?j =>
                   unify i j; exact edge
                 end
               end |
          apply (proj2 (MonadLib.StateRelMonad.FixpointLib.repeat_break_unfold b i s r t));
          eexists; exists tt; split; [rel_run 96%nat | path_prefix edge d]]
      | _ =>
        let z := eval hnf in (op s r t) in
        lazymatch z with
        | exists _ : unit, _ => exists tt; split; [exact I | path_prefix edge d]
        | exists _ : nat, _ =>
          let use law := lazymatch type of law with ?rel ?f (?body ?g) =>
            constr_eq f g;
            lazymatch c with f ?x =>
              apply (proj2 (law x s r t)); path_prefix edge d
            end
          end in graph_equations use
        | exists _, _ => eexists; exists tt; split; [rel_run 96%nat | path_prefix edge d]
        end
      end
    end
  end.
Ltac path_guard :=
  first [assumption | reflexivity | discriminate |
    lazymatch goal with |- MonadLib.StateRelMonad.safeexec_lib.safeExec _ _ _ =>
      let r := fresh in let t := fresh in let edge := fresh in
      exists tt; split; [exact I | intros r t edge; path_prefix edge 16%nat]
    end].
Ltac image_path :=
  let check := ltac:(intros; assignment_check_using ltac:(idtac)
      ltac:(apply tespec_suffix; local_walk 16%nat) ltac:(solve [path_guard])) in
  first [solve [right; check] | solve [left; check] | check].
"""
