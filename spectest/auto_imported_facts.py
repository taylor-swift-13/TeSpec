"""Index proof candidates by the symbols of the obligation, never by file or strategy.

The index is only a search heuristic. Every selected proof is compiled on
the unmodified goal, including the original hypotheses and assumption audit.
"""

import re
from functools import lru_cache

from .auto_definitions import _REQUIRE, PRELUDE, _modules, frozen_bytes
from .auto_fibers import TACTICS as FIBERS
from .auto_guard_views import ALIGNED, GUARDS
from .auto_induction import induction_tactics
from .auto_spatial_rules import spatial_tactics
from .certificates import strip_comments
from .lemma_index import applied_symbols, ranked
from .predicate_imports import _normalized_commands

_CONSTRUCTORS = r"""
(* A constructor can quantify an intermediate index which the conclusion
   does not determine. Try an observed endpoint of a weak inequality. A
   choice is useful only if all subsequent premises close with that choice. *)
Ltac pin_boundary :=
  let pin x y := is_evar x; is_ground y; unify x y; lia in
  lazymatch goal with
  | |- (?x >= ?y)%Z => first [pin x y | pin y x]
  | |- (?x <= ?y)%Z => first [pin x y | pin y x]
  end.
Ltac derive_relation depth :=
  first [pin_boundary | solve [certify]
        | lazymatch depth with
          | S ?d => solve [econstructor; derive_relation d]
          end].
Ltac constructor_image :=
  try lazymatch goal with |- _ \/ _ => right end;
  intros; normalize_context;
  lazymatch goal with
  | |- TT && emp |-- _ => entailer!; derive_relation 5%nat
  end.
"""

_SHARED = r"""
(* An imported model may imply a permutation of a uniform sequence.
   Its payload is then fixed. Project the fact without destructing the
   model, and prove both index bounds before excluding a strict order. *)
Ltac extract_uniform H ys :=
 let rec focus p fuel :=
 let t := type of p in
 lazymatch t with
 | Coq.Sorting.Permutation.Permutation (?x :: ?tail) ys =>
   let xs := constr:((x::tail)%list) in
   let n := eval vm_compute in (List.length xs) in
   is_ground n;
   let E := fresh in assert (E : ys = repeat x n) by
      (apply Coq.Sorting.Permutation.Permutation_repeat; symmetry; exact p);
   subst ys
 | _ =>
    lazymatch fuel with S ?n =>
    let u := eval hnf in t in
    lazymatch u with
    | _ /\ _ => first [focus constr:(proj1 p) n | focus constr:(proj2 p) n]
    end
    end
 end in focus H 16%nat.
Ltac collapse_uniform :=
 match goal with
 | B : (Znth ?i ?xs ?def < Znth ?j ?xs ?def)%Z |- _ =>
   is_var xs;
   match goal with
   | H : ?P |- _ =>
      lazymatch P with context [xs] => idtac end;
      extract_uniform H xs
   end;
   rewrite !Znth_repeat_lt in B by (cbn;lia); lia
 end.
(* A transparent operation may write the old value back at an index
   fixed by the path. Reduce it locally so other conjuncts can still
   use the original witness with imported lemmas. *)
Ltac project_updates :=
 match goal with
 | |- context[?f ?x] =>
    is_ground (f x);
    let g := get_head (f x) in
    let body := eval unfold g in (f x) in
    lazymatch body with context [replace_Znth _ _ _] =>
      change (f x) with body; progress repeat rewrite replace_Znth_Znth;
      first [assumption | solve [open_conjunctions; repeat split; assumption]]
    end
 end.
(* Instantiate all the witnesses by unifying the entire spatial tail
   with the source. Do this before attempting any of the guards.
   Prove pure conjuncts left to right so later ones can reuse a derived
   relation. The original implication is rebuilt on the same memory. *)
Ltac shared_pure :=
 first [assumption | reflexivity | solve [lia] |
  solve [first [apply Z.quot_pos | apply Z.quot_le_upper_bound | apply Z.quot_lt_upper_bound]; lia] |
  solve [join_relations] | solve [imported_step] |
  solve [open_conjunctions; assumption] | solve [project_updates] |
  solve [vm_compute; easy]].
Ltac shared_conditions discharge :=
 lazymatch goal with |- ?lhs |-- ?rhs =>
   let rec same_tail x :=
     lazymatch x with
     | naive_C_Rules.andp _ ?rest => same_tail rest
     | _ => unify x lhs
     end in same_tail rhs
 end;
 let rec cache q :=
   lazymatch q with
   | naive_C_Rules.andp ?a ?b => cache a; cache b
   | naive_C_Rules.coq_prop ?P =>
      first [match goal with H : P |- _ => idtac end |
        let H := fresh in assert (H : P) by discharge]
   | _ => idtac
   end in
 lazymatch goal with |- _ |-- ?target => cache target end;
 let s := fresh in let m := fresh in intros s m;
 let rec check :=
   lazymatch goal with
   | |- naive_C_Rules.andp _ _ s => split;check
   | |- naive_C_Rules.coq_prop ?P s => change P; first [assumption | reflexivity]
   | |- ?r s => exact m
   end in check.
Ltac aligned_path :=
 (* A ground path needs no reasoning about symbolic data. Test the
    outer binder before normalizing a potentially large closed heap. *)
 try lazymatch goal with |- _ \/ _ => left end;
 lazymatch goal with
 | |- forall _ : ?T, _ =>
   let sort := type of T in tryif constr_eq sort Prop then fail else idtac
 end;
 intros.
Ltac match_aligned discharge :=
 progress open_witnesses; shared_conditions discharge.
Ltac close_aligned :=
 aligned_path; normalize_context; list_context; repeat fixed_integer;
 repeat rewrite Z.sub_0_r in *;
 try lazymatch goal with |- _ |-- naive_C_Rules.orp _ _ =>
   eapply derivable1_trans;[ |apply derivable1_orp_intros1]
 end;
 first [solve [collapse_uniform] |
   match_aligned shared_pure].
(* Preserve symbolic indices. Prove a read at a segment boundary once and
   rewrite both guards and resources before choosing the shared witnesses. *)
Ltac align_reads :=
 repeat rewrite Z.sub_0_r in *;
 repeat match goal with
 | H : Zlength ?xs = ?i, K : context[Znth ?i (?xs ++ (?v :: nil)) ?d] |- _ =>
   let E := fresh in
   assert (E : Znth i (xs ++ (v :: nil)) d = v) by
    (rewrite app_Znth2 by lia; replace (i - Zlength xs)%Z with 0%Z by lia; reflexivity);
   rewrite E in *; clear E
 end;
 repeat match goal with
 | H : Zlength ?xs = ?i |- context[replace_Znth ?i ?w (?xs ++ (?v :: nil))] =>
   rewrite replace_Znth_app_r by lia; rewrite replace_Znth_nothing by lia;
   replace (i - Zlength xs)%Z with 0%Z by lia; change (replace_Znth 0 w (v::nil)) with (w::nil)
 end.
Ltac choose_aligned finish :=
 let rec choose :=
   lazymatch goal with
   | |- _ |-- naive_C_Rules.orp _ _ =>
      let inject rule := eapply derivable1_trans; [ |apply rule]; choose in
      first [solve [inject derivable1_orp_intros1] | inject derivable1_orp_intros2]
   | _ => finish
   end in choose.
Ltac aligned_guards discharge :=
 aligned_path; align_reads; choose_aligned ltac:(match_aligned discharge).
"""

_RESOURCE_SLOT = r"""
(* Matching an unchanged typed slot proposes its value. A consequent
   may mention that value in a relation with a second unknown column.
   Reuse the entire relation as a hypothesis instead of reconstructing
   either column or assuming that one determines the other. *)
Ltac bind_resource_slot :=
 lazymatch goal with
 | |- ?source |-- ?target =>
   match target with
   | context[?f ?v] =>
     is_evar v; let t := type of (f v) in unify t Assertion;
     match source with context[f ?w] => unify v w end
   end
 end.
"""

_TRANSPORT = r"""
Ltac bind_relation_pair :=
 lazymatch goal with
 | |- _ |-- ?target =>
   match target with
   | context[naive_C_Rules.coq_prop ?P] =>
     has_evar P;
     let p := eval hnf in P in
     lazymatch p with
     | @List.Forall2 _ _ _ _ _ => match goal with H : ?Q |- _ => unify P Q end
     end
   end
 end.
(* A client may observe rows through a transparent map while its
   callee relates the original rows. Check the map and both endpoints
   by conversion, including any computation on a closed endpoint. *)
Ltac transfer_permutation xs :=
 let rec project term fuel :=
   lazymatch term with
   | @List.map _ _ ?f ?s =>
      match goal with H : ?Q |- _ =>
        let q := eval hnf in Q in
        lazymatch q with
        | @Coq.Sorting.Permutation.Permutation _ _ _ =>
            first [exact (Coq.Sorting.Permutation.Permutation_map f H) |
                   exact (Coq.Sorting.Permutation.Permutation_map f (Coq.Sorting.Permutation.Permutation_sym H))]
        end
      end
   | _ =>
      lazymatch fuel with S ?k =>
       let g := get_head term in
       let body := eval unfold g in term in project body k
      end
   end in project xs 8%nat.
Ltac from_relations :=
 first [assumption | reflexivity |
   lazymatch goal with |- ?P =>
      let p := eval hnf in P in
      lazymatch p with
      | _ /\ _ => split; from_relations
      | @Coq.Sorting.Permutation.Permutation _ ?xs ?ys =>
         first [apply Coq.Sorting.Permutation.Permutation_sym; assumption |
                transfer_permutation xs | transfer_permutation ys]
      | _ => lia
      end
   end].

(* Every pure fact and the entire residual heap use the same witnesses.
   Exact cancellation may rearrange disjoint atoms but cannot drop any. *)
Ltac prove_parts :=
 lazymatch goal with
 | |- _ |-- naive_C_Rules.andp _ _ => simple apply _derivable1_andp_intros; prove_parts
 | |- _ |-- naive_C_Rules.coq_prop ?P => apply (derivable1s_coq_prop_r P); from_relations
 | |- _ |-- _ => solve [reflexivity|sepcon_assoc_change; cancel]
 end.
Ltac close_recombined :=
 try lazymatch goal with |- _ \/ _ => left end;
 intros; normalize_context;
 open_witnesses;
 repeat bind_resource_slot;
 repeat bind_relation_pair;
 prove_parts.
"""

_FOLD_INVERSION = r"""
(* A fold that only builds constructors can return an empty constructor
   only on its empty input. Prove this property for the actual operation
   before substituting a path. In particular, a reset step invalidates it. *)
Ltac invert_empty_fold :=
 let invert H x f p t :=
   is_ground x; is_var p;
   let P := type of p in let q := eval hnf in P in
   lazymatch q with
   | list ?A =>
     let y := eval vm_compute in x in is_constructor y;
     let B := type of y in let l := fresh "l" in let a := fresh "a" in
     let E := fresh "E" in let IH := fresh "IH" in let U := fresh in
     assert (U : forall (l : list A) (acc : B), y = f l acc -> l = nil /\ acc = y) by
       (clear; induction l as [|a l IH]; intros acc E;
        [cbn in E; auto |
         destruct a; cbn in E; apply IH in E; destruct E; discriminate]);
     specialize (U p t H); destruct U; subst p
   end in
 match goal with
 | H : ?x = ?f ?p ?t |- _ => invert H x f p t
 | H : ?f ?p ?t = ?x |- _ => symmetry in H; invert H x f p t
 end.
Ltac fold_preimage :=
 try lazymatch goal with |- _ \/ _ => left end;
 intros; invert_empty_fold; cbn in *; normalize_context;
 repeat match goal with H : ?a = ?b |- _ =>
   is_ground a; progress injection H; clear H; intros; subst
 end;
 cbn in *; Intros; subst;
 first [solve [exfalso; match goal with N : _ <> _ |- _ => apply N; reflexivity end]
       | solve [congruence | lia]
       | solve [unshelve (open_witnesses; repeat link_model_slot; entailer!; try lia)]
       | solve [fold_views]].
"""


OPEN_WITNESSES = r"""
Ltac open_witnesses :=
  repeat lazymatch goal with
  | |- _ |-- @naive_C_Rules.exp _ _ => apply naive_C_Rules.exp_exp_right; eexists
  end.
"""


_TACTICS = r"""
Lemma tespec_empty_interval {A: Type} (l: list A) i j :
 (j <= i)%Z -> sublist i j l = nil.
Proof.
 intro H. unfold sublist. apply skipn_all2.
 rewrite firstn_length. lia.
Qed.
Ltac open_conjunctions_to limit :=
 let rec step fuel :=
   lazymatch fuel with
   | O => idtac
   | S ?n => try match goal with
     | H : ?P |- _ =>
       let Q := eval hnf in P in
       lazymatch Q with
       | _ /\ _ => change Q in H; destruct H; step n
       end
     end
   end in step limit.
Ltac open_conjunctions := open_conjunctions_to 24%nat.
Ltac rewrite_lengths :=
 repeat match goal with
 | H : Zlength ?xs = Zlength ?ys |- context[Zlength ?ys] =>
    is_var ys; is_ground xs; progress rewrite <- H; clear H
 | H : Zlength ?xs = Zlength ?ys |- context[Zlength ?xs] =>
    is_var xs; is_ground ys; progress rewrite H; clear H
 end.
INDUCTION_RULES
(* QCP can leave a purely logical branch after cancelling the heap.
   A relation near the end often binds a witness used by earlier bounds.
   Check both conjuncts with the same metavariables and keep the emp proof. *)
Ltac check_pure_tail m h discharge :=
  lazymatch goal with
  | |- naive_C_Rules.andp _ _ m =>
    split; [idtac | check_pure_tail m h discharge]; check_pure_tail m h discharge
  | |- naive_C_Rules.coq_prop ?P m => change P; discharge
  | |- emp m => exact (proj2 h)
  end.
""" + OPEN_WITNESSES + r"""Ltac pure_tail_with prepare discharge :=
  try lazymatch goal with |- _ \/ _ => right end;
  intros;
  lazymatch goal with
  | |- TT && emp |-- _ =>
    prepare;
    let m := fresh in let h := fresh in intros m h; check_pure_tail m h discharge
  end.
Ltac pure_tail :=
  pure_tail_with ltac:(open_witnesses)
    ltac:(first [eassumption | reflexivity | solve [rewrite Zlength_replace_Znth; lia]
                | solve [imported_step] | progress (repeat fixed_integer); imported_step]).
Ltac finish_leaf :=
 first [
        solve [repeat split; repeat rewrite tespec_empty_interval by lia;
               first [assumption|lia|reflexivity|constructor]] |
        solve [imported_step] | solve [split_index; first [reflexivity|lia|vm_compute; easy]]].
Ltac expand_simple :=
 try left; intros; normalize_context;
 try solve [lazymatch goal with
   | |- naive_C_Rules.derivable1 _ (naive_C_Rules.andp (naive_C_Rules.coq_prop _) (naive_C_Rules.coq_prop _)) =>
     entailer!; split_index; vm_compute; easy
   end];
 open_conjunctions; normalize_context; repeat fixed_integer;
 repeat rewrite replace_Znth_Znth;
 try match goal with
 | |- naive_C_Rules.derivable1 (?F ?v) (@naive_C_Rules.exp ?T _) =>
     let t:=type of v in unify t T; Exists v
 end;
 entailer!; try solve [finish_leaf].
"""


def _outer_declarations(data):
    """Use the same string- and comment-aware sentences as the import resolver.

    Only a matching End restores file scope. Module aliases do not open a
    scope. Leave signatures, private lemmas and functor results to Rocq.
    """
    stack, outer = [], []
    for command in _normalized_commands(data):
        if command.startswith("Module "):
            module = re.match(r"Module (?:Type |Import |Export )?([A-Za-z_][\w']*)(?=\s|:|$)", command)
            if not module:
                return ()
            if ":=" not in command:
                stack.append(module[1])
        elif stack:
            if command == "End " + stack[-1]:
                stack.pop()
        else:
            outer.append(command)
    return () if stack else outer


@lru_cache(maxsize=32)
def _module_index(data):
    """Share syntax only. The caller authenticates the bytes for every VC."""
    commands = _outer_declarations(data)
    source = ".\n".join((*commands, ""))

    def symbols(text):
        return frozenset(re.findall(r"\b\w+\b", text))

    definitions = {
        name: symbols(body)
        for name, body in re.findall(
            r"(?ms)^\s*(?:Definition|Fixpoint)\s+([A-Za-z_]\w*)\b[^.]*?:=(.*?)\.(?=\s|$)",
            source,
        )
    }
    lemmas, exports = [], []
    for command in commands:
        dep = _REQUIRE.fullmatch(command)
        if dep and dep[2] == "Export":
            exports.extend(_modules(dep))
        match = re.fullmatch(
            r"\s*(?:Theorem|Lemma|Corollary)\s+([A-Za-z_]\w*'*)(?=\s|:)(.*)",
            command,
            re.DOTALL,
        )
        if match:
            name, statement = match.groups()
            lemmas.append((name, statement, symbols(statement)))
    # Only suggest constructor search for relations in scope. No strings
    # from the definition or constructor names enter the proof program.
    relations = frozenset(re.findall(
        r"(?ms)^\s*Inductive\s+([A-Za-z_]\w*)\b[^.]*?\bProp\s*:=", source
    ))
    return definitions, tuple(lemmas), tuple(exports), relations


def _suggestions(manifest, direct, names, arguments=()):
    """Follow explicit re-exports and the finite closure of referenced definitions."""
    providers = {
        d["module"]: d
        for field in ("coq_dependencies", "generated_coq_dependencies", "runtime_dependencies")
        for d in manifest.get(field, ())
    }
    definitions, lemmas, relations = {}, [], set()
    queue, visited = list(direct), set()
    for module in queue:
        if module in visited or module not in providers or module in PRELUDE:
            continue
        visited.add(module)
        dep = providers[module]
        data = frozen_bytes(dep.get("staged") or dep["source"], dep["sha256"])
        edges, facts, public, inductives = _module_index(data)
        relations.update(inductives)
        queue.extend(public)
        for name, references in edges.items():
            definitions.setdefault(name, set()).update(references)
        lemmas.extend((module + "." + n, statement, refs) for n, statement, refs in facts)

    # Direct matches have priority. Hints are qualified even when several
    # providers use the same short name. Stop on recursive dependencies.
    # A higher-order term may pass a definition to another operation
    # without ever invoking it in the printed VC. A bare local variable
    # should not pull in every lemma whose binder happens to use that name.
    relevant = names | (definitions.keys() & arguments)
    frontier = relevant & definitions.keys()
    while frontier:
        linked = set().union(*(definitions[n] for n in frontier))
        frontier = (linked & definitions.keys()) - relevant
        relevant.update(frontier | (linked & relations))
    candidates = [(n, text, refs) for n, text, refs in lemmas if refs & relevant]
    candidates.sort(key=lambda item: not bool(item[2] & names))
    # A definition may hide an existential model of another assertion.
    # The text index can only enable search on the original proposition.
    scope = relevant & definitions.keys()
    hidden_model = any(
        "EX" in definitions[n] and (definitions[n] - {n}) & scope for n in scope
    )
    # A lookup only enables proof search. Rocq must still unify a real
    # assumption and discharge every branch of the original obligation.
    aligned = any("Forall2" in definitions[n] for n in scope)
    folds = {n for n in scope if {n, "nil"} <= definitions[n] and "EX" not in definitions[n]}
    return ([(n, statement) for n, statement, _ in candidates],
            hidden_model, bool(relevant & relations), aligned, folds)


def _shared_fold(folds, terms):
    for name in folds:
        args = re.findall(rf"\b{re.escape(name)}\s*\(\s*(\w+)\s*,", terms)
        if len(set(args)) < len(args):
            return True
    return False


def imported_tactics(manifest, raw, vc):
    """Suggest only qualified lemmas from the frozen goal's import scope."""
    header = strip_comments(raw.decode()).split("Definition ", 1)[0]
    if "From SimpleC.Verification Require Import VCPrelude." not in header:
        return ""
    if not re.search(r"(?m)^Import naive_C_Rules\.\s*$", header):
        return ""
    direct = [
        name
        for command in re.split(r"\.(?=\s|$)", header)
        if (match := _REQUIRE.fullmatch(" ".join(command.split())))
        for name in _modules(match)
        if name not in PRELUDE
    ]
    if not direct:
        return ""
    terms = vc.get("path", "") + " " + vc.get("goal", "")
    names = applied_symbols(terms)
    arguments = re.findall(r"(?<=[(,])\s*([a-zA-Z_]\w*)\s*(?=[,)])", terms)
    steps, hidden_model, inductive, aligned, folds = _suggestions(manifest, direct, names, arguments)
    steps = ranked(steps, vc.get("goal", ""), vc.get("path", ""))
    fold = ""
    path = vc.get("path", "")
    # A hidden model can be opened from an abstract source even when
    # there is no literal address to drive cell-by-cell folding.
    source = re.split(r"\bSEP\s*\[", path)[-1]
    symbols = set(re.findall(r"\b([a-zA-Z_]\w*)\s*\(", source))
    align = hidden_model and bool(symbols - {"store", "has_permission"})
    if align or (hidden_model and re.search(r"\bstore\(\s*\(?\s*-?\d+\b", path)):
        from .auto_spatial_folding import fold_tactics

        fold = fold_tactics()
    rules = _TACTICS.replace("INDUCTION_RULES", induction_tactics(steps, names))
    search = "solve [timeout 2 fold_views] | " if fold else ""
    if hidden_model and re.search(rb"\|--\s*(?:TT\s*&&\s*)?emp\b", raw):
        from .auto_spatial_base import BASE_TACTICS

        rules += BASE_TACTICS
        search = "solve [timeout 1 empty_model] | " + search
    runtime = {dep["module"] for dep in manifest.get("runtime_dependencies", ())}
    resource, priority = spatial_tactics(
        steps, vc, hidden_model, align=align, fold=bool(fold), runtime=runtime
    )
    rules += resource
    if fold and "EX " in vc.get("goal", "") and "==" in vc["goal"]:
        # Shared fold equations suggest an inductive inversion. Run that
        # proof and the existing seed before opening arbitrary witnesses.
        if _shared_fold(folds, terms):
            rules += _FOLD_INVERSION
        else:
            priority = "solve [timeout 2 seed_model] | " + priority
    shared = bool(steps) and "EX " in vc.get("goal", "")
    views = b"Znth" in raw and b"Zlength" in raw
    if views or (shared and b"Znth" in raw) or (b"TT" in raw and re.search(rb"\bTT\s*&&\s*emp\s*\|--", raw)):
        rules += FIBERS
    if views:
        rules += GUARDS
        if shared:
            from .auto_domain_steps import registrations

            rules += registrations(steps)
    if shared or (aligned and "EX " in vc.get("goal", "")):
        rules += _RESOURCE_SLOT
    if shared:
        rules += _SHARED
        if views:
            rules += ALIGNED
        search = "solve [timeout 1 (unshelve close_aligned)] | " + search
    if aligned and "EX " in vc.get("goal", ""):
        rules += _TRANSPORT
        search = "solve [timeout 1 (unshelve close_recombined)] | " + search
    if inductive:
        rules += _CONSTRUCTORS
        search += "solve [timeout 1 constructor_image] | "
    if "Ltac forward_chain " in rules and "safeExec" in names:
        from .auto_transitions import transition_rules

        rules += transition_rules(steps, manifest, direct, names)
    return fold + rules + (
        f"Ltac expand_target := first [{priority}solve [timeout 1 (unshelve pure_tail)] | "
        f"{search}solve [timeout 2 induction_step] | expand_simple].\n"
    )
