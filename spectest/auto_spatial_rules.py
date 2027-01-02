"""Compose checked entailments from the goal's imported separation-logic library.

Rule text ranks suggestions. Matching and proofs use the actual theorem types.
Only qualified identifiers from the frozen import index enter the tactic.
"""

import re


def _head(expression):
    match = re.match(r"\s*([A-Za-z_]\w*)\b", expression)
    return match[1] if match else None


def _laws(lemmas):
    for name, statement in lemmas:
        if statement.count("|--") != 1 or "||" in statement or len(statement) > 8192:
            continue
        pre, post = statement.split("|--")
        # Avoid splitting QCP field selectors written with an arrow.
        pre = re.split(r"\s+->\s+", pre.partition(",")[2])[-1].strip()
        yield name, pre, post, _head(pre), _head(post)


def _candidates(laws, source, target):
    """Look for a source view to expose, or compatible packing and join laws."""
    opening, packing, joining = [], [], []
    for name, pre, post, pred, result in laws:
        if result == "EX" and pred in source & target and "**" not in pre:
            opening.append(name)
        if result not in source or "**" in post or "**" not in pre:
            continue
        if "|->" in pre:
            packing.append(name)
        elif pre.count("**") == 1 and pred == result == _head(pre.split("**")[1]):
            joining.append(name)
    return opening, packing, joining


_COMMON = r"""
(* A matching atom proposes its payload, even for symbolic addresses
   and non-scalar payloads. No atom is consumed until full cancellation. *)
Ltac access_field :=
  lazymatch goal with
  | |- ?src |-- ?rhs =>
    match rhs with context [?p ?a ?x] =>
      is_evar x; is_ground a;
      let T := type of (p a x) in unify T Assertion;
      match src with context [p ?b ?v] =>
        is_ground v; unify a b; unify x v
      end
    end
  end.
Ltac align_resources :=
  repeat lazymatch goal with
  | |- _ |-- @naive_C_Rules.exp ?T _ =>
    let w := open_constr:(_ : T) in rexists w
  end;
  repeat access_field.
Ltac resource_steps action :=
  let rec go fuel :=
    lazymatch fuel with
    | S ?n => try (action; go n)
    | O => idtac
    end in go 8%nat.
Ltac resource_close :=
  align_resources; entailer!; first [eassumption | reflexivity | lia].
Ltac resource_open law :=
  lazymatch goal with |- _ |-- @naive_C_Rules.exp _ _ => idtac end;
  eapply derivable1_trans; [apply law; first [assumption | discriminate | lia]|];
  repeat lazymatch goal with
  | |- @naive_C_Rules.exp _ _ |-- _ => let u := fresh in Intros u
  end;
  resource_close.
"""

_ALIGN = r"""
(* Expose only the outer model on each side. Keep recursive subresources
   opaque while matching the two sets of binders. *)
Ltac expose_models :=
  lazymatch goal with
  | |- ?l |-- ?r =>
    first [lazymatch l with @naive_C_Rules.exp _ _ => idtac end |
           let z := eval red in l in
           lazymatch z with @naive_C_Rules.exp _ _ => change (z |-- r) end | idtac];
    repeat lazymatch goal with
    | |- @naive_C_Rules.exp _ _ |-- _ => let y := fresh in Intros y
    end;
    lazymatch goal with
    | |- ?src |-- ?rhs =>
      first [lazymatch rhs with @naive_C_Rules.exp _ _ => idtac end |
             let v := eval red in rhs in
             lazymatch v with @naive_C_Rules.exp _ _ => change (src |-- v) end]
    end
  end.
Ltac close_models :=
  entailer!; first [assumption | reflexivity | lia | fold_views].
Ltac match_models :=
  expose_models; align_resources;
  first [solve [close_models] | local_cut close_models].
"""


_JOIN = r"""
(* Try both atoms with one set of metavariables before asking sep_apply
   to rearrange the heap. No permutation or remainder is assumed. *)
Ltac resource_join law :=
  let rec specialize_rule t :=
    lazymatch type of t with
    | forall _, _ => let next := open_constr:(t _) in specialize_rule next
    | ?p ** ?q |-- _ =>
      match goal with |- ?src |-- _ =>
        match src with context [?f ?a] =>
          unify p (f a);
          match src with context [?g ?b] =>
            unify q (g b); is_ground t; sep_apply t
          end
        end
      end
    end in specialize_rule law.
Ltac resource_pack law :=
  sep_apply law;
  first [lazymatch goal with |- _ |-- _ => idtac end |
         solve [assumption | reflexivity | discriminate | lia]].
Ltac resource_compose :=
  resource_steps ltac:(PACK);
  resource_steps ltac:(JOIN);
  repeat rewrite List.app_assoc;
  (* Delay the match until the bounded step. A missing list equation
     leaves the spatial composition available for the closing search. *)
  resource_steps ltac:(idtac; match goal with
  | H : _ = _ ++ _ |- _ => progress rewrite <- H
  end);
  first [solve [resource_close] |
         lazymatch goal with |- ?src |-- ?p =>
           let q := eval red in p in change (src |-- q)
         end; resource_close].
"""


def _symbols(vc, field):
    return set(re.findall(r"\b([a-zA-Z_]\w*)\s*\(", vc.get(field, "")))


def _resources(laws, vc, hidden_model, *, align=False):
    source, target = _symbols(vc, "path"), _symbols(vc, "goal")
    opening, packing, joining = _candidates(laws, source, target)
    actions, support = [], ""
    if re.search(r"\bEX\s", vc.get("goal", "")):
        actions.extend(f"solve [resource_open {name}]" for name in opening[:4])
    if hidden_model and packing and joining and "store" in source:

        def choose(op, names):
            return "first [" + " | ".join(f"{op} {n}" for n in names[:4]) + "]"

        support = _JOIN.replace("PACK", choose("resource_pack", packing)).replace(
            "JOIN", choose("resource_join", joining)
        )
        actions.append("solve [resource_compose]")
    if align:
        support += _ALIGN
        actions.append("solve [unshelve match_models]")
    if not actions:
        return ""
    choices = " | ".join(actions)
    return _COMMON + support + r"""
Ltac imported_resource :=
  let attempt dummy := intros; normalize_context; first [ACTIONS] in
  lazymatch goal with
  | |- _ \/ _ => first [solve [left; attempt true] | right; attempt true]
  | _ => attempt true
  end.
""".replace("ACTIONS", choices)


_SAFE_STEP = r"""
(* A spatial join fixes a proposed new abstract state or return value.
   Unfold one loop iteration in the hypothesis.  Check the selected
   transition for the same precondition and continuation as the goal. *)
Module SafeStep := MonadLib.StateRelMonad.safeexec_lib.
Module StepOp := MonadLib.StateRelMonad.StateRelBasic.
Ltac check_loop_body fuel :=
 lazymatch fuel with
 | S ?k =>
   lazymatch goal with |- SafeStep.hs_eval ?c _ _ _ =>
     lazymatch c with
     | MonadLib.Monad.ret _ => apply SafeStep.highret_eval2
     | MonadLib.Monad.bind (StepOp.test' _) _ =>
        SafeStep.abs_test_step; [solve [assumption | reflexivity | lia] | check_loop_body k]
     | StepOp.choice _ _ =>
        first [apply SafeStep.hsevalchoice_left_derive; check_loop_body k |
               apply SafeStep.hsevalchoice_right_derive; check_loop_body k]
     | match ?x with _ => _ end =>
        is_var x; destruct x; cbn beta iota zeta; check_loop_body k
     | _ => let p := eval red in c in
            progress change c with p; check_loop_body k
     end
   end
 end.
Ltac safe_loop_step :=
 let rec expose c n cont :=
   lazymatch c with
   | StepOp.repeat_break _ _ => cont c
   | MonadLib.Monad.ret _ => cont c
   | _ => lazymatch n with S ?k =>
      let p := eval red in c in expose p k cont end
   end in
 match goal with
 | H: SafeStep.safeExec ?P ?src ?X |- SafeStep.safeExec ?P ?target ?X =>
   expose src 4%nat ltac:(fun loop =>
     lazymatch loop with
     | StepOp.repeat_break ?body _ =>
       change (SafeStep.safeExec P loop X) in H;
       rewrite (MonadLib.StateRelMonad.FixpointLib.repeat_break_unfold _ _) in H;
       let step x := refine (SafeStep.highstepbind_derive _ _ _ x P _ X H) in
       expose target 4%nat ltac:(fun t =>
         lazymatch t with
         | StepOp.repeat_break body ?s => step uconstr:(MonadLib.Monad.by_continue s)
         | MonadLib.Monad.ret ?a => step uconstr:(MonadLib.Monad.by_break a)
         end);
       check_loop_body 8%nat
     end)
 end.
"""

_EQUATION = r"""
(* A continuation can name the execution graph itself, possibly followed
   by a program accepting the unchanged result and state. *)
Ltac view_graph :=
  lazymatch goal with
  | |- SafeStep.safeExec _ _ _ =>
    let a := fresh in let b := fresh in let K := fresh in
    exists tt; split; [exact I | intros a b K;
      first [exact K | exists a,b; split; [exact K | split; reflexivity]]]
  end.
Ltac view_expose f c n :=
  lazymatch n with S ?k =>
    lazymatch c with
    | f _ => constr:(c)
    | MonadLib.Monad.bind ?m ?a =>
      let t := view_expose f m k in constr:(MonadLib.Monad.bind t a)
    | _ => let t := eval red in c in view_expose f t k
    end
  end.
(* Prove a graph obligation by reduction of its source program. The graph
   supplies a candidate, never an assumption about the program's image. *)
Ltac view_reduce law :=
  lazymatch type of law with
  | ?rel ?f (?body ?g) =>
    constr_eq f g;
    lazymatch goal with |- ?R ?c ?b =>
      let l := view_expose f c 5%nat in
      change (R l b); rewrite (SafeStep.program_para_equiv law);
      cbv beta iota zeta delta [body]; try rewrite StepOp.bind_ret_left
    end
  end.
Ltac view_from_graph law discharge :=
  lazymatch type of law with
  | ?rel ?f (?body ?g) =>
    constr_eq f g;
    lazymatch goal with |- SafeStep.safeExec ?P ?dst ?X =>
      match X with context[f ?x] =>
        refine (SafeStep.safeExec_proequiv (f x) dst P X _ _);
        [view_reduce law; first [reflexivity | GRAPH_STEP] | discharge]
      end
    end
  end.
(* A return may state the same two equalities in opposite directions.
   Check both inclusions against the original state and result. *)
Ltac view_return :=
  match goal with H: SafeStep.safeExec ?P ?s ?X |- SafeStep.safeExec ?P ?t ?X =>
    refine (SafeStep.safeExec_proequiv _ _ _ _ _ H);
    let R := fresh in let S := fresh in
    intros ? ? ?; split; intros [R S]; split;
    first [exact R | exact S | symmetry; assumption]
  end.
(* A checked fixed-point equation f == body f permits one unfolding below
   bind. Prove that the two continuations compose to the identity pointwise
   before cancelling them, including at symbolic results. *)
Ltac view_equation law :=
  lazymatch type of law with
  | ?rel ?f (?body ?g) =>
    constr_eq f g;
    match goal with
    | H : SafeStep.safeExec ?P ?src ?X |- SafeStep.safeExec ?P ?dst ?X =>
      let s := view_expose f src 4%nat in
      change (SafeStep.safeExec P s X) in H;
      rewrite (SafeStep.program_para_equiv law) in H;
      cbv beta iota zeta delta [body] in H;
      try rewrite StepOp.bind_ret_left in H;
      first [exact H |
        solve [rewrite StepOp.bind_assoc in H;
          refine (SafeStep.safeExec_proequiv _ _ _ _ _ H);
          etransitivity; [ |apply StepOp.bind_ret_right];
          apply StepOp.bind_equiv; [reflexivity|];
          let x := fresh in intro x;
          let close u :=
            lazymatch goal with
            | |- ?equiv (MonadLib.Monad.bind ?a ?b) _ =>
              let v := eval red in a in change a with v;
              rewrite StepOp.bind_ret_left; reflexivity
            end in
          first [close true | destruct x; close true]] |
        let t := view_expose f dst 4%nat in
        change (SafeStep.safeExec P t X);
        rewrite (SafeStep.program_para_equiv law);
        exact H]
    end
  end.
"""

_CHAIN = r"""
(* A constructor index can expose a guard on the address of its predicate. *)
Ltac view_indices :=
 match goal with H : ?x <> ?y |- ?lhs |-- _ =>
   match lhs with context [?p ?v] =>
      is_var v;
      let T := type of v in tryif unify T Z then fail else idtac;
      let S := type of (p v) in unify S Assertion;
      let rec base f :=
        lazymatch f with ?g ?arg => first [is_const g; constr_eq arg x | base g] end in
      base p;
      destruct v; try solve [cbn; Intros; contradiction]
   end
 end.
Ltac view_apply law :=
 lazymatch type of law with
 | ?P -> _ => let H := fresh in assert (H : P) by
    solve [assumption | reflexivity | discriminate | lia | split; lia];
    view_apply constr:(law H)
 | _ |-- _ =>
   first [eapply derivable1_trans; [exact law |] |
     eapply derivable1_trans; [ | eapply derivable1_trans;
       [eapply derivable1_sepcon_mono; [exact law | apply derivable1_refl] | ] ];
       [sepcon_assoc_change; cancel; reflexivity | sepcon_assoc_change]]
 end.
(* A missing atom may have a checked neutral instance. Prove that
   this instance consumes precisely emp before using it for a join. *)
Ltac neutral_view q :=
  lazymatch q with ?f ?v =>
    is_evar v; is_ground f;
    let T := type of v in let w := constr:((ltac:(constructor 1)) : T) in
    unify v w;
    let K := fresh in assert (K : emp |-- q) by
      (cbn; entailer!; first [reflexivity|discriminate|lia]);
    eapply derivable1_trans; [apply derivable1_sepcon_emp_r|];
    eapply derivable1_trans; [eapply derivable1_sepcon_mono;[apply derivable1_refl|exact K]|]
  end.
(* Instantiate the entire antecedent before applying a law. A proposed
   match can reuse the same atom twice. Exact cancellation cannot. *)
Ltac view_route law allow :=
 let rec specialize_rule t :=
   let rec premise ty :=
     lazymatch ty with
     | _ -> ?u => premise u
     | ?pre |-- _ =>
       lazymatch goal with |- ?src |-- _ =>
         let rec pick r q cont :=
           lazymatch r with
           | ?a ** ?b => first [pick a q cont | pick b q cont]
           | _ => unify q r; cont true
           end in
         let rec match_all q cont :=
           lazymatch q with
           | ?a ** ?b => match_all a ltac:(fun _ => match_all b cont)
           | _ => first [pick src q cont | constr_eq allow true; neutral_view q; cont true]
           end in match_all pre ltac:(fun _ => is_ground t; view_apply t)
       end
     end in
   lazymatch type of t with
   | ?a -> ?b => premise (a -> b)
   | forall _, _ => let tm := open_constr:(t _) in specialize_rule tm
   | ?ty => premise ty
   end in specialize_rule law.

Ltac view_match law := view_route law false.
Ltac view_neutral law := view_route law true.
Ltac view_intros :=
  repeat lazymatch goal with |- ?src |-- _ =>
    lazymatch src with context[@naive_C_Rules.exp _ _] => let x := fresh in Intros x end
  end;
  Intros.
Ltac view_finish :=
  view_intros; align_resources; entailer!;
  first [eassumption | reflexivity | TRANSITION lia |
    rewrite <- List.app_assoc; first [reflexivity | assumption] |
    match goal with H : ?l ++ ?r = _ |- context [?l ++ ?r] => rewrite H; reflexivity end |
    match goal with H : ?x = ?y |- context[?y] =>
      progress rewrite <- H; cbn;
      repeat first [reflexivity | solve [normalize_context; reflexivity] | solve [lia]
                   | match goal with |- context [match ?d with _ => _ end] => destruct d end]
    end].
"""

_HIDDEN = r"""
(* A hidden model may join an observed component with an empty component.
   Keep observed predicates folded. Only add a missing neutral instance
   after proving its entailment from emp, then check the whole frame. *)
Ltac view_hidden :=
  entailer!;
  lazymatch goal with |- ?src |-- ?p =>
    let q := eval red in p in
    lazymatch q with @naive_C_Rules.exp _ _ => change (src |-- q) end
  end;
  align_resources;
  lazymatch goal with |- _ |-- ?rhs =>
    match rhs with context [?p ?v] =>
      is_evar v; let A := type of (p v) in unify A Assertion;
      neutral_view constr:(p v)
    end
  end;
  resource_close.
"""

_MODEL = r"""
(* A projection can expose a representation indexed by s. The target
   hides that index behind an existential. Keep the equation linking
   the two descriptions until the projected resource has been matched. *)
Ltac view_representation :=
  view_intros; align_resources; sepcon_assoc_change; cancel;
  lazymatch goal with
  | |- ?f ?s |-- ?rhs =>
    let p := eval red in rhs in
    lazymatch p with
    | @naive_C_Rules.exp ?T _ =>
      let U := type of s in unify U T;
      change (f s |-- p);
      first [match goal with H: ?l = ?r |- _ =>
               unify l s; change (f l |-- p); rewrite H; Exists r
             end | Exists s]
    end
  end;
  entailer!;
  tryif lazymatch goal with |- _ |-- _ => idtac end then fail else idtac;
  clear; cbv; intros;
  repeat match goal with |- context [if ?b then _ else _] => destruct b; subst end;
  repeat first [
    solve [congruence | contradiction | reflexivity | exact I] |
    progress intros | split |
    match goal with h: ex _ |- _ => destruct h
                  | h: _ /\ _ |- _ => destruct h
                  | h: _ \/ _ |- _ => destruct h
    end | progress subst; cbn in * |
    lazymatch goal with |- ex _ => eexists | |- _ \/ _ => left end |
    progress cbn in * ].
Ltac view_identify :=
  repeat match goal with
  | H : (?x >= ?y)%Z |- _ =>
    is_var x; let E := fresh in assert (E : x = y) by lia; subst x
  end.
"""


_INITIAL = r"""
(* At an empty cut, use a known index of the expected type. Check both
   the complete conjunction and the exact folded heap after substitution. *)
Ltac view_initial :=
  tryif match goal with x : _ |- ?s |-- _ =>
    lazymatch s with context [x] => idtac end end then fail else idtac;
  lazymatch goal with |- _ |-- @naive_C_Rules.exp ?T _ =>
    let E := eval hnf in T in lazymatch E with list ?U => Exists (@nil U) end end;
  match goal with H: _ = ?x |- _ |-- @naive_C_Rules.exp ?T _ =>
      let K := type of x in unify K T; Exists x
  end; normalize_context; align_resources;
  simple apply _derivable1_andp_intros; [intros;repeat split;reflexivity | fold_views].
"""


_PREFIX = r"""
(* An unknown prefix of a concrete list is either empty or starts with
   the specified head. Every surviving branch has to prove the same VC. *)
Ltac view_prefix :=
  let expose l xs H :=
    is_var l; cut_target xs; destruct l; cbn [app] in H;
    try discriminate; try injection H; intros; normalize_context in
  match goal with
  | H : ?xs = @app _ ?l _ |- _ => expose l xs H
  | H : @app _ ?l _ = ?xs |- _ => expose l xs H
  end;
  try solve [lia | exfalso; match goal with H : ?P |- False =>
    let t := eval hnf in P in
    lazymatch t with _ /\ _ => change t in H; destruct H; lia end
  end].
"""


def _view_hints(path, goal):
    """Invert a source index only when a compound target hides witnesses.

    A bare target variable can be assigned directly without inversion.
    This printer-level hint only schedules a proof on the original goal.
    """
    from .core import JobError, _consume_balanced, _split_top_level

    def views(text):
        for part in re.findall(r"\bSEP\s*\[([^\]]*)\]", text) or [text]:
            end = 0
            for m in re.finditer(r"\b([a-zA-Z_]\w*)\s*\(", part):
                if m.start() < end:
                    continue
                try:
                    terms, end = _consume_balanced(part, m.end() - 1, "(", ")")
                except JobError:
                    break
                if m[1] not in {"store", "has_permission"}:
                    args = _split_top_level(terms, ",")
                    if len(args) >= 2:
                        yield (m[1], *args[:-1]), args[-1]

    source, target = list(views(path)), list(views(goal))
    opened = {key[0] for key, _ in source}
    hidden = bool(opened and any(key[0] not in opened for key, _ in target))
    holes = set(" ".join(re.findall(r"\bEX[ \t]+([\w \t]+)", goal)).split())
    seen = {key for key, index in source if index.isidentifier()}
    invert = any(
        key in seen and not index.isidentifier() and holes.intersection(re.findall(r"\w+", index))
        for key, index in target
    )
    return invert, hidden


def _chains(laws, vc, *, fold, runtime, lemmas):
    source, target = _symbols(vc, "path"), _symbols(vc, "goal")
    path = vc.get("path", "")
    cons = re.search(r"\bcons\s*[{(]", path)
    split = cons and re.search(r"\bapp\s*[{(]", path)
    packs, joins, base, projects, opens = [], [], [], [], []
    intermediate, combine = [], []
    for name, lhs, rhs, p, q in laws:
        if q == "EX" and p in source:
            (projects if "**" in lhs else opens).append(name)
        elif p in source and "**" not in lhs and re.search(r"\bemp\b", rhs):
            base.append(name)
        elif "**" in lhs and "**" not in rhs:
            if "|->" in lhs and "store" in source:
                if q in target:
                    packs.append(name)
                if q in source:
                    intermediate.append(name)
            elif p in source:
                if q in target:
                    joins.append(name)
                elif q in source:
                    combine.append(name)

    def choose(names, tactic="view_match"):
        return "first [" + " | ".join(f"{tactic} {n}" for n in names[:4]) + "]"

    def saturate(names):
        return f"resource_steps ltac:({choose(names)}); " if names else ""

    # Only the state relation library has the hs_eval rules used here.
    # A similarly named assertion in another monad cannot enable them.
    safe = r"\bsafeExec\s*[{(]"
    state = "MonadLib.StateRelMonad.StateRelMonad" in runtime and re.search(safe, vc.get("goal", ""))
    transition = state and re.search(safe, path)
    equations = [name for name, text in lemmas if "==" in text][:6] if state else []
    actions = []
    prefix = f"try ({choose(base)}; Intros; normalize_context; try rewrite List.app_nil_r); " if base else ""
    finish = "solve [safe_loop_step] | " if transition else ""
    graph = ""
    if equations:
        reduce = " | ".join(f"solve [view_reduce {law}; reflexivity]" for law in equations)
        graph = _EQUATION.replace("GRAPH_STEP", f"first [{reduce}]")
        routes = " | ".join(f"solve [view_from_graph {law} discharge]" for law in equations)
        graph += f"\nLtac graph_source discharge := first [{routes}].\n"
        projections = " | ".join(f"solve [use {law}]" for law in equations)
        graph += f"\nLtac graph_equations use := first [{projections}].\n"
        finish += "solve [view_graph] | solve [graph_source ltac:(solve [view_graph])] | "
        if transition:
            finish += "solve [view_return] | "
        finish += "".join(f"solve [view_equation {law}] | " for law in equations)
        if base:
            actions.append(prefix + "view_finish")
        if transition and "EX " in vc.get("goal", ""):
            actions.append("view_indices; view_finish")
    support = graph + _CHAIN.replace("TRANSITION ", finish)
    # First try the unchanged symbolic prefix. A base view can discharge an
    # impossible branch, or leave one pack and two consecutive joins.
    bridge = split and base and intermediate and combine and joins
    if base and cons:
        actions.append(f"{choose(base)}; Intros; congruence")
    if bridge:
        actions.append(f"{prefix}{choose(intermediate)}; {choose(combine)}; {choose(joins)}; view_finish")
    if joins and packs:
        actions.append(f"{choose(packs)}; {choose(joins)}; view_finish")
        if fold:
            support += _INITIAL
    if split and (projects or joins or base):
        support += _PREFIX
        tail = ["lia"]
        if base:
            tail.append(f"{choose(base)}; Intros; discriminate")
        if intermediate and joins:
            tail.append(saturate(intermediate) + saturate(combine) + saturate(joins) + "view_finish")
        actions.append("view_prefix; first [" + " | ".join(f"solve [{x}]" for x in tail) + "]")
    propose_cut = "EX " in vc.get("goal", "") and re.search(r"\bapp\s*[{(]", vc["goal"])
    if propose_cut and laws:
        actions.append("align_resources; local_cut ltac:(entailer!; cbn; entailer!)")
    if projects and intermediate and target - source:
        # Only pack an intermediate atom that a projection could return.
        exposed = set().union(*(
            set(re.findall(r"\b\w+\b", rhs))
            for name, _, rhs, _, _ in laws if name in projects
        ))
        matched = [n for n, _, _, _, q in laws if n in intermediate and q in exposed]
        if matched:
            support += _MODEL
            peel = f"resource_steps ltac:({choose(base)}; Intros; normalize_context); " if base else ""
            actions.append(
                f"view_identify; {peel}try view_indices; try {choose(matched)}; "
                f"{choose(projects, 'view_neutral')}; view_representation"
            )
    if projects and packs:
        if opens:
            actions.append(f"view_indices; {choose(packs)}; {choose(projects)}; view_finish")
        actions.append(f"{prefix}{choose(packs)}; {choose(projects)}; view_finish")
    if projects or opens:
        actions.append(f"{choose(projects + opens)}; view_finish")
    if joins and (base or transition):
        actions.append(f"{prefix}{choose(joins)}; view_finish")
    if projects and base:
        neutral = choose(projects, "view_neutral")
        actions.append(f"resource_steps ltac:({choose(base)}; Intros; normalize_context); {neutral}; view_finish")
    if transition or equations:
        support = _SAFE_STEP + support
        actions.append("view_finish")
    # Preserve cut priority. Direct inversion needs a shared prefix and
    # hidden joins need an existing folded component to supply the witness.
    invert, hidden = _view_hints(path, vc.get("goal", ""))
    if invert and not (transition and equations):
        actions.append("view_indices; view_finish")
    if fold and hidden and "store" in source:
        support += _HIDDEN
        actions.append("unshelve view_hidden")
    if not actions:
        return ""
    attempts = " | ".join(f"solve [normalize_context; {a}]" for a in actions)
    initial = "solve [left; intros; view_initial] | " if _INITIAL in support else ""
    prefer_full = bridge or (propose_cut and not split)
    order = ("left", "right") if prefer_full else ("right", "left")
    return support + r"""
Ltac imported_chain :=
  let step dummy := intros; first [ACTIONS] in
  lazymatch goal with
  | |- _ \/ _ => first [INITIALsolve [PRIMARY; step true] | SECONDARY; step true]
  | _ => step true
  end.
""".replace("INITIAL", initial).replace("ACTIONS", attempts).replace(
        "PRIMARY", order[0]).replace("SECONDARY", order[1])


def spatial_tactics(lemmas, vc, hidden_model, *, align, fold, runtime=()):
    """Rank short framed derivations ahead of recursive model exposure."""
    laws = tuple(_laws(lemmas))
    resources = _resources(laws, vc, hidden_model, align=align)
    chains = _chains(laws, vc, fold=fold, runtime=runtime, lemmas=lemmas)
    support = resources or (_COMMON if chains else "")
    priority = "solve [timeout 2 imported_chain] | " if chains else ""
    if resources:
        priority += "solve [timeout 2 imported_resource] | "
    return support + chains, priority
