"""Check concrete array views and quantified side conditions on the original heap."""

import re

from .auto_definitions import frozen_bytes
from .auto_imported_facts import _module_index, _outer_declarations
from .lemma_index import _signature
from .predicate_imports import _normalized_commands

_RULES = r"""
(* A universal property of a sequence can contradict an observed element.
   Project it without discarding any other precondition. Enumeration must
   prove its own cover; a bound outside the search window is inconclusive. *)
Ltac array_refute_at p fuel :=
  let t := type of p in let u := eval hnf in t in
  lazymatch u with
  | _ /\ _ =>
    lazymatch fuel with S ?n =>
      first [array_refute_at constr:(proj1 p) n | array_refute_at constr:(proj2 p) n]
    end
  | forall i:Z, (?lo <= i < _)%Z -> _ =>
    let F := fresh in pose proof (p lo) as F;
    repeat lazymatch type of F with _ -> _ => specialize (F ltac:(lia)) end;
    let t := type of F in is_ground t; vm_compute in F; intuition congruence
  end.
Ltac array_refute :=
  match goal with
  | H : ?G, K : (?x < _)%Z |- _ =>
    is_var x; lazymatch G with context [x] => idtac end;
    let h := eval hnf in G in lazymatch h with _ /\ _ => idtac end;
    exfalso; generalize (eq_refl x); split_index;
    solve [lia | array_refute_at H 5%nat]
  end.
Lemma array_conj : forall a b c, (a |-- b) -> (a |-- c) -> (a |-- b && c).
Proof. intros a b c Hb Hc m M; split; [exact (Hb m M)|exact (Hc m M)]. Qed.
Ltac array_compute :=
  lazymatch goal with |- ?g =>
    is_ground g; vm_compute; repeat match goal with |- Forall _ _ => constructor end;
    intuition congruence
  end.
SIDE_HINTS
Ltac array_side := first [assumption | reflexivity | solve [lia] | CONSEQUENCES array_compute].
Ltac array_pure :=
  apply array_conj; [let m := fresh in let F := fresh in intros m F;
    repeat lazymatch goal with
    | |- naive_C_Rules.andp _ _ m => split
    | |- naive_C_Rules.coq_prop ?P m => change P; array_side
    end | idtac].
SPINE
Ltac array_replay :=
  first [solve [try lazymatch goal with |- _ \/ _ => right end; intros; subst;
                array_refute]
        | VIEWS
          try lazymatch goal with |- _ \/ _ => right end; intros; subst;
          array_pure; first [STRATEGIES fail]].
"""

_EXPAND = r"""solve [
  cbv [ARRAYS store_array store_undef_array SIZES];
  repeat match goal with H : sizeof_front_end_type _ = _ |- _ => progress rewrite H end;
  cbv [Z.to_nat Pos.to_nat Pos.iter store_array_rec store_undef_array_rec FIELDS];
  repeat match goal with H : _ |- _ => clear H end;
  simpl; cancel_ordered] | """

_MERGE = r"""solve [
  lazymatch goal with |- context [VIEW.missing_i ?b ?i _ ?n ?l] =>
    let dd := eval hnf in l in lazymatch dd with (?v::_)%list =>
      eapply derivable1_trans; [|apply (RULE ARGS); lia]
    end
  end;
  cbv [FIELDS]; simpl; entailer!] | """


def _merge(view, rule, statement):
    """Bind an imported reconstruction lemma by argument roles, never its name."""
    quant = re.match(r"\s*:\s*forall\s+([\w\s]+),", statement)
    read = re.search(r"\bZnth\s+(\w+)\s+(\w+)\s+(\w+)\b", statement)
    hole = re.search(rf"\b{view}\.missing_i\s+(\w+)\s+(\w+)\s+0\s+(\w+)\s+(\w+)\b", statement)
    if not (quant and hole and read and "|--" in statement):
        return ""
    if (hole[2], hole[4]) != (read[1], read[2]):
        return ""
    args = dict(zip((*hole.groups(), read[3]), "binlv"))
    binders = quant[1].split()
    if len(args) != 5 or set(args) != set(binders):
        return ""
    return (_MERGE.replace("VIEW", view).replace("RULE", rule)
            .replace("ARGS", " ".join(args[x] for x in binders)))


def proposals(manifest, bodies, sizes, support):
    """Only suggest views from the entry's already validated layout module."""
    if not sizes or not manifest or "Ltac split_index :=" not in support:
        return "", set()
    providers = {name.rpartition(".")[0] for name, _, _ in sizes.values()}
    roots = {r: b for r, b in bodies.items() if ".full " in b and "|--" in b and "@cons " in b}
    if not roots or len(providers) != 1:
        return "", set()
    module, = providers
    dep = next((d for d in manifest["coq_dependencies"] if d["module"] == module), None)
    if not dep:
        return "", set()
    data = frozen_bytes(dep["staged"], dep["sha256"])
    text = "\n".join(roots.values())
    commands = tuple(_normalized_commands(data))
    if not any(re.fullmatch(r"From SimpleC\.SL Require (?:Import|Export) (?:\w+ )*ArrayLib(?: \w+)*", cmd)
               or re.fullmatch(r"Require (?:Import|Export) SimpleC\.SL\.ArrayLib", cmd)
               for cmd in commands):
        return "", set()
    if any(re.match(r"Module (?:Type )?ArrayLib\b", cmd) for cmd in commands):
        return "", set()
    views = [m[1] for cmd in commands
             if (m := re.fullmatch(r"Module (\w+) := ArrayLib\s*\(\s*\w+\s*\)", cmd))
             and re.search(rf"(?<![\w.]){m[1]}\.full ", text)]
    if len(views) != 1:
        return "", set()
    view, = views
    roots = {r: b for r, b in roots.items() if re.search(rf"(?<![\w.]){view}\.full ", b)}
    text = "\n".join(roots.values())
    fields, aliases = [], []
    for cmd in _outer_declarations(data):
        m = re.match(r"Definition (\w+)\b.+?:=\s*(.+)", cmd)
        if not m:
            continue
        if "|->" in m[2] and "->ₛ" in m[2]:
            fields.append(module + "." + m[1])
        if m[2].startswith("sizeof_front_end_type "):
            aliases.append(module + "." + m[1])
    if not fields:
        return "", set()
    consequence, strategies = [], []
    for name, statement, _ in _module_index(data)[1]:
        rule = module + "." + name
        if view + ".missing_i " in text and ".missing_i " in statement:
            strategies.append(_merge(view, rule, statement))
        elif "Zlength" in statement and statement.count("->") == 1 and "|--" not in statement:
            sig = _signature(statement)
            if sig and sig[0] and sig[0] in text and not sig[2] and "Zlength" in sig[3]:
                consequence.append(f"solve [apply {rule}; array_compute] | ")
    arrays = " ".join(view + "." + kind for kind in ("full", "undef_full")
                     if view + "." + kind + " " in text)
    strategies.append(_EXPAND.replace("ARRAYS", arrays).replace("SIZES", " ".join(aliases)))
    spine, tactics, side, helpers = _spine(view, module, data, text)
    rules = (_RULES.replace("CONSEQUENCES", "".join(consequence[:8]) + side)
             .replace("SIDE_HINTS", helpers).replace("SPINE", spine).replace("VIEWS", tactics)
             .replace("STRATEGIES", "".join(strategies)).replace("FIELDS", " ".join(fields)))
    return rules, set(roots)


# The two orientations share the same witness equations. The producer of
# an existential can be the current full array or the source of a slice.
_FILL = r"""
Ltac array_bind :=
  repeat lazymatch goal with
  | |- _ |-- @naive_C_Rules.exp _ _ => apply naive_C_Rules.exp_exp_right; eexists
  end;
  repeat match goal with
  | |- context [naive_C_Rules.coq_prop (?x = ?y)] => is_evar x; unify x y
  end;
  SEGMENT
  match goal with |- ?src |-- ?dst =>
    match src with context [VIEW.full _ _ ?xs] =>
      let ys := lazymatch xs with sublist _ _ ?zs => constr:(zs) | _ => constr:(xs) end in
      match dst with context [Zlength ?a] => is_evar a; unify a ys end
    end
  end;
  repeat match goal with
  | K: (?x >= ?n)%Z, U: (?x <= ?n)%Z |- _ =>
    is_var x; let E := fresh in assert (E:x=n) by lia; subst x
  end.
"""

_SEG = r"""repeat match goal with
  | |- ?src |-- ?dst =>
    match dst with context [VIEW.seg ?b ?lo ?hi ?ys] =>
      is_evar ys; match src with context [VIEW.seg b lo hi ?xs] => unify ys xs end
    end
  end;"""

# Reading through a quantified equality must establish both the guard of
# the relation and the in-range condition for changing a default element.
_PEEK = r"""
Ltac array_peek :=
  match goal with
  | H : Znth ?i ?xs ?d = _ |- context [Znth ?i ?xs ?e] =>
    rewrite (Znth_indep xs i e d) by lia; rewrite H; reflexivity
  end.
Ltac array_slice :=
  first [SLICE fail].
"""

_SPLIT = r"""
Ltac array_uncons :=
  try lazymatch goal with |- _ |-- _ || _ => Right end;
  array_bind;
  match goal with F : ?g |- _ =>
    let hh := eval hnf in g in
    lazymatch hh with _ /\ (forall _:Z, _) =>
      let H := fresh in
      pose proof (proj2 F 0 ltac:(first [lia|array_compute]) ltac:(lia)) as H;
      lazymatch type of H with Znth _ _ _ = _ => idtac end
    end
  end;
  array_pure;
  match goal with
  | F: Znth 0 ?ys ?d = ?v |- context [VIEW.full ?b ?n ?ys] =>
    rewrite (VIEW.full_split_to_full b 1 n ys ltac:(lia));
    replace (sublist 0 1 ys) with (v::nil)%list by
      (rewrite <- F; symmetry; apply (sublist_single d 0 ys); lia)
  end;
  unfold VIEW.full at 1; unfold store_array at 1; cbn [store_array_rec];
  repeat match goal with H : _ |- _ => clear H end; entailer!.
"""

# To rejoin, reconstruct the missing head by record extensionality and
# prove the entire list equation before transporting any postcondition.
_JOIN = r"""
Ltac array_cons :=
  EXTENT
  array_bind;
  match goal with |- context [VIEW.full _ _ (sublist 1 ?n ?xs)] =>
  match goal with |- context [CELL ?b ?p] =>
    let E := fresh in
    assert (E : (p :: sublist 1 n xs)%list = xs) by
     (match goal with H : context [Znth 0 xs ?d] |- _ =>
        let F := fresh in
        assert (F : p = Znth 0 xs d) by
          first [reflexivity | ETA fail];
        let G := fresh in pose proof (sublist_split 0 n 1 xs ltac:(lia) ltac:(lia)) as G;
        rewrite (sublist_self xs n ltac:(lia)) in G;
        replace (sublist 0 1 xs) with (p::nil)%list in G by
          (rewrite F; symmetry; apply (sublist_single d 0 xs); lia);
        symmetry; exact G
      end);
    try match goal with H : ?R (p::sublist 1 n xs) ?out |- _ =>
      lazymatch type of H with @eq _ _ _ => fail | _ => idtac end;
      let H' := fresh in pose proof H as H'; rewrite E in H'
    end;
    array_pure;
    replace (VIEW.full b n xs) with (VIEW.full b n (p::sublist 1 n xs)) by
      (rewrite E; reflexivity);
    rewrite <- (PACK b n p (sublist 1 n xs) ltac:(lia));
    rewrite Z.mul_1_l;
    repeat match goal with |- context [(?a - ?c)%Z] =>
       let e := constr:((a-c)%Z) in is_ground e;
       let q := eval vm_compute in e in change e with q
    end;
    repeat match goal with H : _ |- _ => clear H end;
    entailer!; try (rewrite logic_equiv_sepcon_comm; reflexivity)
  end end.
"""


def _spine(view, module, data, text):
    if "EX " not in text or "sublist " not in text or "Znth " not in text:
        return "", "", "", ""
    join = None
    index, side, eta = [], [], []
    for name, statement, _ in _module_index(data)[1]:
        rule = module + "." + name
        sig = _signature(statement)
        if not sig:
            continue
        head, outputs, premises, inputs = sig
        if "|--" in statement:
            if head == "full" and view in inputs and "::" in statement.rpartition("|--")[2]:
                m = re.match(r"\s*:\s*forall\s+\w+\s+\w+\s+\w+\s+\w+,.*?->\s*(\w+)\s+\w+\s+\w+\s*\*\*", statement)
                if m and m[1] in text and m[1] in _module_index(data)[0]:
                    join = module + "." + m[1], rule
            continue
        if re.fullmatch(r"\s*:\s*forall (\w+), [^=]*\(.+\) = \1", statement):
            eta.append(f"solve [rewrite <- ({rule} (Znth 0 xs d)); f_equal; symmetry; assumption] | ")
        if "Zlength" in outputs and "In" in premises and "1 <= Zlength" in statement:
            side.append(f"solve [apply Z.le_ge; match goal with H : ?R (_::_)%list _ |- _ => "
                        f"eapply {rule}; [|exact H]; left; reflexivity end] | ")
        if not head or head not in text or any(p not in text for p in premises):
            continue
        if head in premises and len(premises) == 2 and statement.count("->") == 2:
            side.append(f"solve [eapply {rule}; [|eassumption]; assumption] | ")
        if "sublist" in outputs | inputs and statement.count("->") <= 4:
            index.append(f"solve [eapply {rule}; first [reflexivity | assumption | lia]] | ")
        if "rev" in outputs and premises == {head} and statement.count("->") == 1:
            side.append(f"solve [apply {rule}; array_slice] | ")
    if not index and not join:
        return "", "", "", ""
    helpers = _PEEK.replace("SLICE", "".join(index[:8]))
    rules = _FILL.replace("SEGMENT", _SEG if view + ".seg " in text else "")
    calls = []
    if index:
        rules += _SPLIT
        calls.append("array_uncons")
    if join:
        cell, law = join
        extent = "prop_apply VIEW.undef_seg_valid; Intros;" if view + ".undef_seg " in text else ""
        rules += (_JOIN.replace("EXTENT", extent).replace("CELL", cell).replace("PACK", law)
                  .replace("ETA", "".join(eta[:4])))
        calls.append("array_cons")
    tactics = ("solve [try lazymatch goal with |- _ \\/ _ => left end; intros; subst; "
               "first [" + " | ".join(f"solve [{c}]" for c in calls) + "]] | ")
    direct = "solve [rewrite Zlength_sublist by lia; lia] | solve [array_peek] | solve [array_slice] | "
    return rules.replace("VIEW", view), tactics, direct + "".join(side[:12]), helpers


# Reserve the expensive, joint spatial/pure search for a second look at
# unsolved roots. Each placeholder in a row is fresh for that occurrence.
_READBACK = r"""
Ltac reconstruct_rows :=
(* Only the constructor spine survives. Each field is a new witness. *)
let rec fresh_product a :=
  lazymatch a with
  | ?f ?v =>
      let head := fresh_product f in
      let t := type of v in let e := open_constr:(_ : t) in constr:(head e)
  | _ => constr:(a)
  end in
let rec fresh_list example count :=
  let t := type of example in
  lazymatch count with
  | O => constr:(@nil t)
  | S ?k =>
      let tail := fresh_list example k in let item := fresh_product example in
      constr:(@cons t item tail)
  end in
let fill_sequence t xs n :=
  is_evar xs; is_ground n;
  let safe := eval vm_compute in (Z.leb n CAPACITY%Z) in constr_eq safe true;
  let count := eval vm_compute in (Z.to_nat n) in
  match goal with
  | |- context [@cons t ?p ?ys] =>
    is_ground p; lazymatch p with _ _ => idtac end;
    let shape := fresh_list p count in unify xs shape
  end in
let align_slots u :=
  repeat lazymatch goal with
  | |- _ |-- @naive_C_Rules.exp _ _ => apply naive_C_Rules.exp_exp_right; eexists
  end;
  repeat match goal with |- context [naive_C_Rules.coq_prop (?x = ?y)] =>
    is_evar x; unify x y
  end;
  repeat match goal with
  | |- context [naive_C_Rules.coq_prop (@Zlength ?t ?xs = ?n)] => fill_sequence t xs n
  | |- context [naive_C_Rules.coq_prop (?n = @Zlength ?t ?xs)] => fill_sequence t xs n
  end in
let flatten u :=
  (* Arithmetic waits for the already checked type sizes. *)
  lazymatch goal with
  | |- ?src |-- ?pure && ?dst =>
    let view := eval cbv beta iota zeta delta
      -[Z.add Z.mul Z.sub Z.opp sizeof_front_end_type naive_C_Rules.sepcon
        naive_C_Rules.emp naive_C_Rules.andp naive_C_Rules.coq_prop STORES] in dst in
    change (src |-- pure && view)
  end;
  repeat match goal with H : sizeof_front_end_type _ = _ |- _ => progress rewrite H end;
  lazymatch goal with
  | |- ?src |-- ?pure && ?dst =>
    let view := eval cbv beta iota zeta delta
      -[naive_C_Rules.sepcon naive_C_Rules.emp naive_C_Rules.andp naive_C_Rules.coq_prop STORES] in dst in
    change (src |-- pure && view)
  end;
  repeat match goal with
  | |- ?src |-- _ && ?dst =>
    match dst with context [?store ?addr ?x] =>
      is_evar x; is_ground addr;
      let ty := type of store in unify ty (Z -> Z -> Assertion);
      match src with context [store ?base ?v] => unify addr base; is_ground v; unify x v end
    end
  end;
  lazymatch goal with |- ?G => tryif has_evar G then fail else idtac end in
(* Normalize logical structure before computing its leaves. Index splits
   and list-length contradictions must close every resulting branch. *)
let rec derive fuel :=
  first [reflexivity | assumption |
    lazymatch fuel with S ?k =>
      lazymatch goal with
      | |- _ /\ _ => split; derive k
      | |- _ \/ _ => first [solve [left; derive k] | right; derive k]
      | |- Forall _ _ => constructor; derive k
      | |- forall _, _ => intros;
          repeat match goal with H : context [Zlength ?xs] |- _ =>
            is_ground xs; let n := eval vm_compute in (Zlength xs) in
            progress change (Zlength xs) with n in H
          end;
          derive k
      | |- ?G =>
          first [
            solve [let h := eval hnf in G in
                   lazymatch h with
                   | _ /\ _ => change h; derive k
                   | _ \/ _ => change h; derive k
                   | Forall _ _ => change h; derive k
                   | forall _:list _, _ => change h; derive k
                   end]
          | solve [is_ground G; vm_compute; first [reflexivity | congruence]]
          | solve [lia]
          | solve [match goal with H : @eq (list _) _ _ |- _ =>
              apply (f_equal (@List.length _)) in H;
              repeat (rewrite length_app in H; simpl in H); lia end]
          | solve [split_index; derive k]
          | progress hnf; derive k]
      end
    end] in
let discharge u :=
  align_slots tt; flatten tt;
  eapply derivable1_trans;
  [| let m := fresh in let F := fresh in intros m F; split;
     [repeat lazymatch goal with
         | |- naive_C_Rules.andp _ _ m => split
         | |- naive_C_Rules.coq_prop ?P m => change P; derive 16%nat
       end
     | exact F]];
  simpl; cancel_ordered in
let prove u := intros; subst; discharge tt in
lazymatch goal with
| |- _ \/ _ => first [solve [left; prove tt] | solve [right; prove tt]]
| _ => solve [prove tt]
end.
"""


def readback(bodies, stores):
    roots = {
        name for name, body in bodies.items()
        if all(fragment in body for fragment in ("EX ", "Zlength", "@cons ", "|->", "|--"))
    }
    if not roots:
        return "", roots
    capacity = min(64, max(bodies[r].count("|->") for r in roots))
    return _READBACK.replace("STORES", stores).replace("CAPACITY", str(capacity)), roots
