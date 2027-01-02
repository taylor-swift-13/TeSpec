"""Proof proposals for products of pure guards and array views.

The declaration index selects shapes, never the target name. All joins instantiate
Coq evars in the original entailment. Candidate failure is inconclusive.

Supported shapes include framed scalar bounds, array head/tail splits, the
inverse join with a covered prefix, and a missing slot reconstructed from
fields. Only ground permutation sources can justify finite enumeration. All
reads require proved bounds; changing a default requires the same evidence.
An uncovered prefix, an ambiguous layout, or a missing law leaves the goal
to the remaining strategies.
"""
import re

from .certificates import IDENT, QUALIFIED
from .auto_imported_facts import _module_index, _outer_declarations
from .auto_definitions import frozen_bytes
from .lemma_index import _signature
from .predicate_imports import _normalized_commands

_PRE = r"""
Lemma product_guard : forall a b c, (a |-- b) -> (a |-- c) -> (a |-- b && c).
Proof. intros a b c Hb Hc m M; split; [exact (Hb m M)|exact (Hc m M)]. Qed.
Ltac product_guards :=
  apply product_guard; [let m := fresh in let F := fresh in intros m F;
    repeat lazymatch goal with
    | |- naive_C_Rules.andp _ _ m => split
    | |- naive_C_Rules.coq_prop ?P m => change P
    end | idtac].
Ltac product_bound := first [assumption | reflexivity | BOUNDS solve [lia]].
Ltac product_small :=
  intros; product_guards; first [product_bound |
    let m:=fresh in let F:=fresh in intros m F; exact (proj2 F)].
"""
_BIND = r"""
(* Bind equations first. Higher arity relations tend to determine more
   slots together; unification never removes the corresponding guards. *)
Ltac product_relation arity :=
  repeat match goal with
  | |- context [naive_C_Rules.coq_prop ?Q] =>
    has_evar Q; lazymatch Q with @eq _ _ _ => fail | _ => idtac end;
    let rec count q n := lazymatch n with O => idtac | S ?k =>
      lazymatch q with ?f ?a => count f k end end in
    count Q arity;
    match goal with H:?P |- _ => unify P Q end
  end.
Ltac product_bind :=
  repeat lazymatch goal with
  | |- _ |-- @naive_C_Rules.exp _ _ => apply naive_C_Rules.exp_exp_right; eexists
  end;
  repeat match goal with
  | |- context [naive_C_Rules.coq_prop (?x = ?y)] => is_evar x; unify x y
  end;
  let rec connect n := lazymatch n with O => idtac | S ?k =>
    product_relation n; connect k end in
  connect ARITY%nat.
"""
_UNCONS = r"""
Ltac product_read :=
  match goal with F : ?g |- _ =>
    let hh := eval hnf in g in
    lazymatch hh with _ /\ (forall _:Z, _) =>
      let H := fresh in
      pose proof (proj2 F 0 ltac:(lia) ltac:(lia)) as H;
      lazymatch type of H with Znth _ _ _ = _ => idtac end;
      try rewrite Znth_sublist in H by lia;
      try rewrite Z.add_0_r in H
    end
  end.
Ltac product_peek :=
 match goal with
 | H : Znth ?i ?ys ?d = Znth ?i ?xs ?d |- context [Znth ?i ?ys ?e] =>
    rewrite (Znth_indep ys i e d) by lia; rewrite H;
    rewrite (Znth_indep xs i d e) by lia; assumption
 end.
Ltac product_slice := first [SLICES fail].
Ltac product_side := first [assumption | reflexivity |
 solve [rewrite Zlength_sublist by lia; lia] |
 LIFT solve [product_slice] | solve [product_peek] | product_bound].
Ltac product_frame :=
 match goal with
 | H : Znth ?i ?ys ?d = _ |- context [VIEW.full ?b ?n ?ys] =>
    match goal with |- context [CELL b ?p] =>
      rewrite (VIEW.full_split_to_full b 1 n ys ltac:(lia));
      replace (sublist 0 1 ys) with (p::nil)%list by
      (symmetry; transitivity (Znth i ys d::nil)%list;
       [apply (sublist_single d 0 ys); lia|]; rewrite H;
       match goal with H2:context[Znth i ?xs ?e] |- context[Znth i ?xs d] =>
          rewrite (Znth_indep xs i d e) by lia;
          first [reflexivity | ETA fail] end)
    end
 end;
 try match goal with
 | |- context [VIEW.undef_seg ?b _ ?n] =>
   match goal with |- context [VIEW.undef_full b ?m] =>
     rewrite (VIEW.undef_full_split_to_undef_seg b n m ltac:(lia))
   end
 end;
 unfold VIEW.full at 1; unfold store_array at 1; cbn [store_array_rec];
 repeat match goal with H:_ |- _ => clear H end; entailer!.
Ltac product_uncons :=
  product_bind; product_read; product_guards;
  lazymatch goal with |- _ |-- _ => product_frame | _ => product_side end.
"""

_COVER = r"""
(* The first excluded index would have to equal an earlier one. *)
Lemma product_repr_complete : forall (A:Type) (xs:list A) (d:A) n,
  NoDup xs -> 0 <= n <= Zlength xs ->
  (forall k, 0 <= k < Zlength xs -> exists j, 0 <= j < n /\ Znth j xs d = Znth k xs d) ->
  n = Zlength xs.
Proof.
 intros A xs d n ND R K.
 destruct (Z_lt_ge_dec n (Zlength xs)); [|lia].
 destruct (K n ltac:(lia)) as [i [I E]].
 unfold Znth in E. rewrite Zlength_correct in *.
 pose proof (proj1 (NoDup_nth xs d) ND (Z.to_nat i) (Z.to_nat n) ltac:(lia) ltac:(lia) E).
 lia.
Qed.
Ltac product_extract_node H fuel k :=
 let t:=type of H in let h:=eval hnf in t in
 first [k H h |
 lazymatch h with
 | _ /\ _ => lazymatch fuel with S ?n =>
     first [product_extract_node constr:(proj1 H) n k|product_extract_node constr:(proj2 H) n k] end
 end].
Ltac product_complete :=
 match goal with
 | F : ?Q |- _ =>
   product_extract_node F 8%nat ltac:(fun H h => lazymatch h with
   | Permutation ?xs ?ys =>
      is_ground xs; match goal with |- ?src |-- _ => lazymatch src with context [ys] => idtac end end;
      let P:=fresh in pose proof H as P;
      product_extract_node F 8%nat ltac:(fun R r => lazymatch r with
      | forall k:Z, 0 <= k < Zlength ys -> exists j:Z, 0<=j< ?n /\ ?S (Znth j ys ?d) (Znth k ys ?d) =>
       let E:=fresh in
       assert (E:n=Zlength ys) by
       (apply (product_repr_complete _ ys d n);
        [eapply Permutation_NoDup;[exact P|];repeat match goal with |- NoDup _ => constructor end; vm_compute; intuition congruence
        | lia
        | intros k K; destruct (R k K) as [j [J S0]]; exists j;split;[exact J|];
          let u:=type of S0 in let v:=eval hnf in u in change v in S0;
          destruct (Znth j ys d); destruct (Znth k ys d); simpl in S0; intuition congruence]);
       idtac
      end)
   end)
 end.
Ltac product_extra_bound :=
 match goal with
 | F : ?G |- _ =>
  product_extract_node F 8%nat ltac:(fun H h => lazymatch h with
   | 0 <= ?j < ?n =>
     let E:= fresh in pose proof H as E; lia
   end)
 end.
"""
_CONS = r"""
Ltac product_proof_join :=
 product_complete;
 match goal with
 | |- context [VIEW.full _ _ (sublist 1 ?n ?xs)] =>
  match goal with |- context [CELL ?b ?p] =>
    let E := fresh in
    assert (E : (p :: sublist 1 n xs)%list = xs) by
     (match goal with H : context [Znth 0 xs ?d] |- _ =>
        let F := fresh in
        assert (F : p = Znth 0 xs d) by
          first [reflexivity | ETA_JOIN fail];
        let G := fresh in pose proof (sublist_split 0 n 1 xs ltac:(lia) ltac:(lia)) as G;
        rewrite (sublist_self xs n ltac:(lia)) in G;
        replace (sublist 0 1 xs) with (p::nil)%list in G by
          (rewrite F; symmetry; apply (sublist_single d 0 xs); lia);
        symmetry; exact G
      end);
    match goal with H : ?R (p::sublist 1 n xs) ?out |- _ =>
      lazymatch type of H with @eq _ _ _ => fail | _ => idtac end;
      rewrite E in H
    end;
    repeat lazymatch goal with | |- _ |-- @naive_C_Rules.exp _ _ => apply naive_C_Rules.exp_exp_right; eexists end;
    match goal with
    | |- ?src |-- ?dst =>
      match dst with context [VIEW.seg ?b2 ?l ?h ?ys] =>
       is_evar ys;
       match src with context [VIEW.seg b2 l h ?zs] => unify ys zs end end;
      match dst with context [VIEW.full b _ ?ws] => is_evar ws;unify ws xs end
    end
  end end.
Ltac product_xfer :=
  first [TRANSFER fail];
  match goal with
  | P:Permutation ?xs ?ys,H : ?R (sublist 0 ?n ?zs) ?ws |- _ =>
    rewrite (sublist_self zs n ltac:(first [LENGTH lia])) in H;
    eapply Permutation_trans; [exact P|];
    eapply Permutation_trans; [|exact H]; first [PRESERVE fail]
  end.
Ltac product_recell :=
 match goal with
 | E:(?p::sublist 1 ?n ?xs)%list = ?xs |- context [VIEW.full ?b ?m ?xs] =>
   replace (VIEW.full b m xs) with (VIEW.full b n (p::sublist 1 n xs)) by
      (rewrite E;f_equal;lia);
   rewrite <- (PACK b n p (sublist 1 n xs) ltac:(lia));
   rewrite Z.mul_1_l;
   replace n with m by lia;
   rewrite (VIEW.seg_nil b m)
 end;
 match goal with
 | |- context [VIEW.undef_seg ?b ?lo ?mid] =>
    match goal with |- context [VIEW.undef_seg b mid ?hi] =>
       rewrite <- (VIEW.undef_seg_merge_to_undef_seg b lo mid hi ltac:(lia))
    end
 end;
 repeat match goal with H:_ |- _ => clear H end;entailer!.
Lemma prod_assume : forall (P:Prop) A B, (A |-- “ P ”) -> (P -> A |-- B) -> A |-- B.
Proof. intros P A B HP F m M. exact (F (HP m M) m M). Qed.
Lemma prod_left : forall (P:Prop) A B, (A |-- “ P ”) -> A ** B |-- “ P ”.
Proof. intros P A B HA m [a [b [H [Ha Hb]]]]. exact (HA a Ha). Qed.
Lemma prod_right : forall (P:Prop) A B, (B |-- “ P ”) -> A ** B |-- “ P ”.
Proof. intros P A B HA m [a [b [H [Ha Hb]]]]. exact (HA b Hb). Qed.
Ltac product_extent :=
  match goal with |- ?src |-- _ =>
  match src with context [VIEW.undef_seg ?b ?lo ?hi] =>
   eapply (prod_assume (lo<=hi)); [
     let rec go u :=
       lazymatch goal with
       | |- VIEW.undef_seg b lo hi |-- _ => apply VIEW.undef_seg_valid
       | |- _ ** _ |-- _ => first [apply prod_left; go u | apply prod_right; go u]
       end in go ltac:(idtac)
   | intro]
  end end.

Ltac product_cons :=
  lazymatch goal with |- context [VIEW.full _ _ (sublist 1 _ _)] => idtac end;
  try product_extent; product_proof_join; product_guards;
  lazymatch goal with
  | |- _ |-- _ => product_recell
  | _ => first [assumption | reflexivity | apply Zlength_nonneg | solve [lia] | solve [product_xfer]]
  end.
"""

_HOLE = r"""
Ltac product_hole :=
  repeat lazymatch goal with | |- _ |-- @naive_C_Rules.exp _ _ => apply naive_C_Rules.exp_exp_right; eexists end;
  match goal with
  | |- context [VIEW.missing_i _ _ _ _ ?ys] =>
     match ys with context [?l] =>
      is_var l;
      match goal with |- context [Zlength ?a] => is_evar a; unify a l end
     end
  end;
  product_bind;
  IDENTITIES
  ETAS
  product_complete;
  match goal with P:Permutation ?xs ?ys |- context [VIEW.missing_i _ _ _ ?n ?zs] =>
   let R:=fresh in assert (R:Permutation xs zs) by
     first [exact P| eapply Permutation_trans;[exact P|first [PRESERVE fail]]];
   let D:=fresh in assert (D:NoDup zs) by (eapply Permutation_NoDup;[exact R|];repeat match goal with |- NoDup _ => constructor end; vm_compute; intuition congruence);
   let L:=fresh in assert (L:Zlength zs=n) by first [assumption|first [LENGTH fail]];
   idtac
  end.
Ltac product_derive := first [PROPAGATE fail].
Ltac product_piece := first [assumption|reflexivity|lia|
 solve [rewrite Zlength_sublist by lia;lia] |
 DERIVE fail].
Lemma product_sub_empty : forall A (xs:list A) n,
 n = Zlength xs -> sublist n n xs = nil.
Proof. intros. apply length_zero_iff_nil.
 assert (Zlength (sublist n n xs)=0) by (rewrite Zlength_sublist by (pose proof (Zlength_nonneg xs);lia);lia).
 rewrite Zlength_correct in H0. lia.
Qed.
Ltac product_restore :=
  match goal with
  | |- context [VIEW.missing_i ?b ?i _ ?m ?xs] =>
     match goal with
     | |- context [VIEW.full b ?n (sublist _ _ xs)] =>
      replace n with m by lia; rewrite (sublist_self xs m ltac:(lia));
      rewrite (product_sub_empty _ xs m ltac:(lia));
      match goal with |- context [Znth i xs ?d] =>
        rewrite <- (MERGE b i m xs d ltac:(lia))
      end
     end
  end;
  unfold VIEW.seg,CELL; cbn [store_array_rec];
  repeat match goal with H:_ |- _ => clear H end;entailer!.
"""
_FINITE = r"""
Lemma product_separate : forall A (xs:list A) (d:A) i j,
 NoDup xs -> 0<=i<Zlength xs -> 0<=j<Zlength xs -> i<>j -> Znth i xs d <> Znth j xs d.
Proof.
 intros A xs d i j D I J N E.
 unfold Znth in E. rewrite Zlength_correct in *.
 pose proof (proj1 (NoDup_nth xs d) D (Z.to_nat i) (Z.to_nat j) ltac:(lia) ltac:(lia) E).
 lia.
Qed.
Ltac product_injective :=
 split;[lia|];intros i j I J S;
 match goal with
 | S1 : ?R (Znth ?i ?xs ?d) (Znth ?j ?xs ?d) |- False =>
    eapply (product_separate _ xs d i j);[assumption|lia|lia|lia|];
    let u:=type of S1 in let v:=eval hnf in u in change v in S1;
    destruct (Znth i xs d); destruct (Znth j xs d); simpl in S1; intuition congruence
 end.
Lemma prod_member : forall A (xs ys:list A) i d,
 Permutation ys xs -> 0<=i<Zlength xs -> In (Znth i xs d) ys.
Proof.
 intros. eapply Permutation_in; [apply Permutation_sym;exact H|].
 apply nth_In. rewrite Zlength_correct in H0. lia.
Qed.
(* Generalize each observed read using its proved finite support. Record
   a disequality only after proving both bounds, distinct indices and NoDup.
   This deliberately overapproximates tuples, preserving repeated reads. *)
Ltac product_abstract_reads P xs ys :=
  lazymatch goal with
  | |- context [Znth ?i ys ?e] =>
    let q:=fresh in let F:=fresh in
    remember (Znth i ys e) as q eqn:F in |- *;
    let M:=fresh in assert (M:In q xs) by (rewrite F; eapply prod_member;[exact P|lia]);
    repeat match goal with G : ?r = Znth ?j ys ?d |- _ =>
      is_var r;
      tryif match goal with _ : q <> r |- _ => idtac end then fail else
      let N:=fresh in assert (N:q<>r) by
       (rewrite F,G; rewrite (Znth_indep ys j d e) by lia;
        apply product_separate;[assumption|lia|lia|lia])
    end;
    product_abstract_reads P xs ys;
    clear F; generalize dependent q
  | _ => idtac
  end.
Ltac product_finite :=
 try rewrite sublist_self by lia;
 hnf;
 repeat lazymatch goal with
 | |- forall _:Z, _ => intro
 | |- _ -> _ => intro
 end;
 match goal with
 | P: Permutation ?xs ?ys |- context [Znth _ ?ys _] =>
   is_ground xs;
   product_abstract_reads P xs ys;
   clear; intros;
   repeat match goal with H : In _ xs |- _ => simpl in H end;
   repeat match goal with H : _ \/ _ |- _ => destruct H;[subst|] end;
   try contradiction; vm_compute; intuition congruence
 end.
"""
_WITNESS = r"""
Ltac product_get_pre :=
 match goal with
 | F : ?G |- ?Q =>
  product_extract_node F 8%nat ltac:(fun H h =>
   let T:=type of H in
   lazymatch T with ?A ?x ?y ?n =>
    lazymatch Q with A x y ?m =>
      first [exact H | replace m with n by lia; exact H]
    end
   end)
 end.
Ltac product_pre :=
 rewrite sublist_self by lia;
 first [READS fail].
Ltac product_close_hole :=
  lazymatch goal with |- context [VIEW.missing_i _ _ _ _ _] => idtac end;
  product_hole; product_guards;
  lazymatch goal with
  | |- _ |-- _ => product_restore
  | _ => first [solve [product_piece] | solve [product_injective] | solve [product_pre] | solve [product_finite]]
  end.
"""


_EMPTY = ("", frozenset())
# A conjunction that *mentions* a bound cannot be applied directly
# to a single comparison. Only schedule the head our tactic consumes.
_BOUND = re.compile(r"[^<>=/\\]+<=[^<>=/\\]+")
_EMP = re.compile(r"\bTT\s*&&\s*emp\s*\|--\s*“")
_ARRAY = re.compile(r"\bEX\s")
_SINGLETON = re.compile(r"\s*:\s*forall (\w+), [^=]*\(.+\) = \1")
_RETRACTION = re.compile(r"\s*:\s*forall (\w+), (\w+) \1 .+ = \1")
_DEFAULT = re.compile(r"Znth [^()]+(?:\([^)]*\))? (\w+)\)")
_LENGTH = re.compile(r"Zlength \(\w+ .*\) = Zlength \w+$")
_VIEW = re.compile(rf"Module ({IDENT}) := ArrayLib\s*\(\s*{QUALIFIED}\s*\)")


def _layout_data(manifest, sizes):
    """Only accept a unique, hash-checked layout already used by the size checks."""
    providers = {identity.rpartition(".")[0] for identity, _, _ in sizes.values()}
    if len(providers) != 1:
        return None
    module, = providers
    if not re.fullmatch(QUALIFIED, module):
        return None
    matches = [
        d for d in manifest.get("coq_dependencies", ()) if d.get("module") == module
    ]
    if len(matches) != 1:
        return None
    dep, = matches
    return module, frozen_bytes(dep.get("staged") or dep["source"], dep["sha256"])


def _array_symbols(data, module, words):
    """Reject shadowed functors, nested aliases and ambiguous element stores."""
    commands = tuple(_normalized_commands(data))
    if not any(
        re.fullmatch(r"From SimpleC\.SL Require (?:Import|Export) (?:\w+ )*ArrayLib(?: \w+)*", cmd)
        or re.fullmatch(r"Require (?:Import|Export) SimpleC\.SL\.ArrayLib", cmd)
        for cmd in commands
    ):
        return None
    views = []
    depth = 0
    for cmd in commands:
        if re.match(r"Module (?:Type )?ArrayLib\b", cmd):
            return None
        if cmd.startswith("Module ") and ":=" not in cmd:
            depth += 1
        elif depth and cmd.startswith("End "):
            depth -= 1
        elif not depth and (alias := _VIEW.fullmatch(cmd)) and alias[1] in words:
            views.append(alias[1])

    cells = [
        match[1] for cmd in _outer_declarations(data)
        if (match := re.match(rf"Definition ({IDENT})(?=\s|:|\()", cmd))
        and "->ₛ" in cmd and re.search(r"\|->\s", cmd)
    ]
    if len(views) != 1 or len(cells) != 1:
        return None
    return views[0], cells[0]


def _instantiate(template, **roles):
    """Single substitution pass. Identifiers cannot be reinterpreted as slots."""
    def expand(match):
        value = roles.get(match[0], match[0])
        return value if isinstance(value, str) else "".join(value)

    return re.sub(r"\b[A-Z_]+\b", expand, template)


def proposals(manifest, bodies, sizes, support):
    """Return Ltac support and the precise roots eligible for product_replay."""
    if not sizes or not manifest or not bodies or "Ltac split_index :=" not in support:
        return _EMPTY
    pure = {root for root, body in bodies.items() if _EMP.search(body)}
    arrays = {
        root: body for root, body in bodies.items()
        if "|--" in body and _ARRAY.search(body) and ".full " in body and "sublist " in body
    }
    if not pure and not arrays:
        return _EMPTY
    layout = _layout_data(manifest, sizes)
    if not layout:
        return _EMPTY
    module, data = layout
    symbols = {
        root: frozenset(re.findall(r"\b\w+\b", bodies[root]))
        for root in pure | arrays.keys()
    }
    words = frozenset().union(*symbols.values())
    array = _array_symbols(data, module, words) if arrays else None
    if not pure and not array:
        return _EMPTY

    defs, lemmas, *_ = _module_index(data)
    bounds, slices, lifts, eta = [], [], [], []
    packs, transfer, preserve, length, join_eta = [], [], [], [], []
    merges, identities, etas, derive, reads, propagate = [], [], [], [], [], []
    arity = 1
    roots = set()
    for name, statement, _ in lemmas:
        rule = f"{module}.{name}"
        sig = _signature(statement)
        if not sig or not re.fullmatch(QUALIFIED, rule):
            continue
        head, outputs, premises, inputs = sig
        conclusion = statement.split("->")[-1]
        steps = statement.count("->")
        if "|--" in statement:
            if array and set(array) <= inputs and head == "full":
                if "::" in statement.rpartition("|--")[2]:
                    packs.append(rule)
                if {"missing_i", "Znth"} <= inputs:
                    merges.append(rule)
            continue
        if (not head and premises and "exists" not in statement and "<->" not in statement
                and _BOUND.fullmatch(conclusion)):
            applicable = {root for root in pure if premises <= symbols[root]}
            if applicable:
                roots.update(applicable)
                bounds.append(f"solve [eapply {rule}; eassumption] | ")
        if not array:
            continue

        # The theorem type identifies retractions, record eta and guarded index
        # reads. Never splice a theorem statement or goal fragment into Ltac.
        if _SINGLETON.fullmatch(statement):
            join_eta.append(
                f"solve [rewrite <- ({rule} (Znth 0 xs d)); f_equal; symmetry; assumption] | "
            )
            etas.append(f"repeat rewrite {rule};")
            eta.append(f"solve [rewrite <- ({rule} (Znth i xs e)); f_equal; f_equal; assumption] | ")
        if (match := _RETRACTION.fullmatch(statement)) and match[2] in words:
            identities.append(f"try rewrite {rule};")
        if head in words and "Znth" in outputs and premises and steps <= 2:
            match = _DEFAULT.search(statement)
            if match and match[1] in defs and re.fullmatch(IDENT, match[1]):
                default = f"{module}.{match[1]}"
                start = f"solve [rewrite (Znth_indep _ _ _ {default}) by lia; eapply {rule}; "
                reads.extend((start + "[|product_get_pre]; lia] | ", start + "product_get_pre] | "))

        # An operation may preserve a relation hidden inside a conjunction.
        # Search for the operation itself before filtering visible heads.
        if (head and not premises and "Zlength" in inputs and steps
                and (outputs - {head}) & words & defs.keys()):
            preserve.append(f"solve [apply {rule}; first [lia | product_extra_bound]] | ")
        if not premises <= words or head and head not in words:
            continue
        if head and "sublist" in inputs | outputs:
            slices.append(f"solve [eapply {rule}; first [assumption|reflexivity|lia]] | ")
        if head and "rev" in outputs and premises == {head} and steps == 1:
            lifts.append(f"solve [apply {rule}; product_slice] | ")
        if head in premises and len(premises) == 2 and steps == 2:
            transfer.append(f"eapply {rule}; [|eassumption] | ")
        if not head and not premises and not inputs and _LENGTH.search(statement):
            length.append(f"solve [rewrite {rule}; lia] | ")
        if (head and len(premises) == 1 and "Zlength" in inputs
                and ({"Znth", "sublist"} & outputs or head in premises)):
            propagate.append(f"solve [apply {rule}; first [assumption|lia]] | ")
            derive.append(f"solve [apply {rule}; first [assumption|lia|product_derive]] | ")
        if premises or head:
            arity = max(arity, len(re.findall(r"\w+", statement.partition(",")[0])) - 1)

    support = _instantiate(_PRE, BOUNDS=bounds)
    paths = []
    if array:
        view, cell = array
        roles = dict(VIEW=f"{module}.{view}", CELL=f"{module}.{cell}",
                     LENGTH=length, PRESERVE=preserve)
        stores = {
            root for root, body in arrays.items()
            if f"{view}.full " in body and cell in symbols[root]
        }
        holes = {
            root for root, body in arrays.items()
            if f"{view}.full " in body and f"{view}.missing_i " in body
        }
        # Emit helpers only for actual routes. A pure sibling must never incur
        # dependencies on list or array symbols unavailable to its own goal.
        hole_path = holes and len(merges) == 1 and propagate
        join_path = stores and len(packs) == 1 and transfer
        if stores or holes:
            support += _instantiate(_BIND, ARITY=str(min(arity, 8)))
        if preserve and length and (hole_path or join_path):
            support += _COVER
            if hole_path:
                support += _instantiate(
                    _HOLE + _FINITE + _WITNESS, **roles, MERGE=merges,
                    IDENTITIES=identities, ETAS=etas, PROPAGATE=propagate,
                    DERIVE=derive, READS=reads,
                )
                paths.append("product_close_hole")
                roots.update(holes)
            if join_path:
                support += _instantiate(
                    _CONS, **roles, PACK=packs, TRANSFER=transfer, ETA_JOIN=join_eta,
                )
                paths.append("product_cons")
                roots.update(stores)
        if stores and slices and eta:
            support += _instantiate(_UNCONS, **roles, SLICES=slices, LIFT=lifts, ETA=eta)
            paths.append("product_uncons")
            roots.update(stores)
    if not roots:
        return _EMPTY
    branch = "fail"
    if paths:
        choices = " | ".join(f"solve [{path}]" for path in paths)
        support += f"Ltac product_array := first [{choices}].\n"
        branch = "first [solve [Left; product_array] | solve [Right; product_array] | product_array]"
    support += _instantiate(r"""
Ltac product_replay :=
  lazymatch goal with
  | |- _ \/ _ => first [solve [right; product_small] | solve [left; product_small]]
  | |- context [TT && emp |-- _] => product_small
  | _ => intros; subst; BRANCH
  end.
""", BRANCH=branch)
    return support, roots
