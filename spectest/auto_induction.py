"""Bounded reasoning over closed relations, symbolic lists and heap predicates.

All suggestions use the original entailment and frozen, visible
lemmas. No successful rewrite or witness proposal alone decides a VC.
"""

from .auto_definitions import split_operator, unparen
from .core import JobError
from .heap_encoding import Unsupported
from .rocq_predicates import _application_parts

# Backward application does not invert equations hidden in relation indices,
# e.g. a result R x (i+1) (f i v) with both outputs already concrete. Recover
# the arguments of a forward rule from established premises before checking
# the remaining guards. The continuation delays guards, never assumes them.
_FORWARD = r"""
(* is_ground rules out unresolved evars but allows local variables. *)
Ltac closed_fact P :=
 is_ground P;
 tryif match goal with H : _ |- _ => lazymatch P with context [H] => idtac end end
 then fail else idtac.
Ltac checked_side :=
 first [assumption | reflexivity |
        solve [repeat split; first [reflected | vm_compute; easy | lia]] |
        solve [intros; normalize_context; split_index;
               first [reflexivity | vm_compute; easy | lia]]].
Ltac extend_chain discharge f :=
 let rec step t check :=
   lazymatch type of t with
   | ?P -> ?Q =>
      first [match goal with H : _ |- _ =>
               let next := constr:(t H) in step next check end
            | let w := open_constr:(_ : P) in
              let next := constr:(t w) in
              step next ltac:(fun k =>
                 check k;
                 let pr := constr:(ltac:(discharge) : P) in unify w pr)]
   | forall _, _ => let next := open_constr:(t _) in step next check
   | _ =>
     check true;
     let T := type of t in closed_fact T;
     tryif has_evar t then fail else
     tryif match goal with H : _ |- _ => let U := type of H in unify T U end
     then fail else pose proof t
   end in step f ltac:(fun _ => idtac).
Ltac initial_chain :=
 first [solve [assumption | reflexivity | reflected | lia]
       | solve [imported_step]
       | hnf; lazymatch goal with
         | |- _ /\ _ => split; initial_chain
         | |- _ \/ _ => first [solve [left; initial_chain] | right; initial_chain]
         end].
"""


def _rule_head(statement, names):
    """Identify a repeated relation head and its unchanged input prefix."""
    first = statement.strip().lstrip(":").strip()
    if not first.startswith("forall ") or len(first) > 8192:
        return None
    try:
        head = split_operator(first, ",")
        if not head:
            return None
        _, clause = head
        premises = []
        while pair := split_operator(clause, "->"):
            if len(premises) >= 16:
                return None
            premises.append(_application_parts(unparen(pair[0])))
            clause = pair[1]
        output = _application_parts(unparen(clause))
    except (JobError, Unsupported):
        return None
    if not 2 <= len(output) <= 9 or output[0] not in names:
        return None
    for premise in premises:
        if premise[:1] != output[:1] or len(premise) != len(output):
            continue
        for i, (a, b) in enumerate(zip(premise[1:], output[1:], strict=True)):
            if a != b:
                return output[0], len(output) - 1, i
    return output[0], len(output) - 1, None


def _forward_tactics(lemmas, names):
    """Saturate a small set of closed observations with visible rules.

    Only arities and qualified lemma names enter generated tactics. The
    kernel checks the actual types, every premise and the final observation.
    """
    rules = [(name, head) for name, line in lemmas[:28] if (head := _rule_head(line, names))]
    shapes = {(n, a): k for _, (n, a, k) in rules if k is not None}
    if not shapes:
        return ""
    arms = []
    for arity, fixed in sorted({(a, k) for (_, a), k in shapes.items()}):
        params = " ".join(f"?input{i}" for i in range(fixed))
        args = params.replace("?", "")
        pattern = "_ " * (arity - fixed)
        zeros = "0%Z " * (arity - fixed)
        seeds, advances, matches = [], [], []
        for name, (n, a, k) in rules:
            if a != arity or shapes.get((n, a)) != fixed:
                continue
            action = f"(let rule := constr:({name} {args}) in extend_chain discharge rule)"
            (seeds if k is None else advances).append(action)
            if k is not None:
                matches.append(f"lazymatch type of {name} with context [model] => idtac end")
        initial = "; ".join("try " + s for s in seeds) or (
            f"try (let H := fresh in assert (H : model {args} {zeros}) by initial_chain)"
        )
        # A successful successor can already enable the next step. Defer
        # sibling rules until the first path stalls, keeping the old search
        # as a fallback where more than one successor must be retained.
        layer = "; ".join("try " + step for step in advances)
        advance = f"first [{' | '.join(advances)}]"
        schedule = (f"first [solve [grow ltac:(fun _ => {advance}) 8%nat] | "
                    f"grow ltac:(fun _ => {layer}) 8%nat]" if len(advances) > 1
                    else f"grow ltac:(fun _ => {layer}) 8%nat")
        applies = " | ".join(matches)
        arms.append(f"""solve [lazymatch goal with
         | |- ?model {params} {pattern} =>
           first [{applies}];
           {initial};
           let rec grow expand fuel :=
             first [assumption | lazymatch fuel with
                  | S ?n => progress (expand true); grow expand n
                  end] in {schedule}
         end]""")
    return (
        _FORWARD
        + "Ltac forward_search discharge := match goal with |- ?P => closed_fact P; first ["
        + " | ".join(arms)
        + "] end.\nLtac forward_chain := forward_search checked_side."
    )


_SUM = r"""
Lemma tespec_sum_repeat (x:Z) (n m:nat) :
  sum (firstn m (repeat x n)) = Z.of_nat (Nat.min m n) * x.
Proof.
  revert n; induction m; intros [|n]; try reflexivity.
  change (x + sum (firstn m (repeat x n)) = Z.of_nat (S (Nat.min m n)) * x).
  rewrite IHm, Nat2Z.inj_succ; ring.
Qed.
Ltac const_prefix :=
 match goal with
 | |- context [sum (sublist 0 _ (?x :: ?xs))] =>
   let l := constr:((x :: xs)%list) in is_ground l;
   let n := eval vm_compute in (List.length l) in
   change l with (repeat x n);
   unfold sublist; cbn [Z.to_nat skipn];
   rewrite !tespec_sum_repeat, ?Znth_repeat;
   try rewrite Znth_repeat_lt by (cbn; lia); lia
 end.
"""

_RULES = r"""
(* Recover arithmetic invariants even when one side of a list split
   still contains symbolic elements. *)
Ltac list_context :=
 repeat match goal with
 | H : ?x = ?x |- _ => clear H
 | H : ?P, K : ?P |- _ => clear K
 end;
 repeat match goal with
 | H : ?a = ?b ++ ?c |- _ => is_ground a; symmetry in H
 end;
 try match goal with
 | H : ?a ++ ?b = ?c |- _ =>
   is_ground c;
   let L := fresh in pose proof (f_equal (@Zlength _) H) as L;
   rewrite Zlength_app in L; let n := eval vm_compute in (Zlength c) in
   change (Zlength c) with n in L;
   pose proof (Zlength_nonneg a); pose proof (Zlength_nonneg b)
 end.
Ltac instantiate_bounds :=
 match goal with
 | |- context [Znth ?i ?l ?d] =>
   match goal with
   | H : forall k : Z, _ -> _ |- _ =>
     let R := fresh in pose proof (H i ltac:(lia)) as R;
     lazymatch type of R with context [Znth i l d] => idtac end; lia
   end
 end.
SUM_RULES
Ltac finite_read :=
 match goal with
 | |- context [Znth ?i ?l ?d] =>
   is_ground l; is_var i; split_index;
   match goal with
   | |- context [Znth ?k l d] =>
     is_ground k; let v := eval vm_compute in (Znth k l d) in
     change (Znth k l d) with v; lia
   end
 end.
Ltac simple_step :=
 first [eassumption | reflexivity | solve [lia] | solve [const_prefix] | solve [instantiate_bounds]
       | solve [finite_read]
       | solve [intros; instantiate_bounds]
       | solve [rewrite <-List.app_assoc; cbn [List.app]; first [reflexivity|assumption|symmetry;assumption]]
       | solve [rewrite Zlength_app; cbn; lia]
       | solve [apply store_ptr_undef_store_ptr | apply store_int_undef_store_int]].
(* Instantiate hidden parameters before arithmetic, so that e.g. the
   predecessor witness of a relation comes from an actual hypothesis. *)
Ltac step_premises :=
 rewrite_lengths;
 try solve [match goal with |- ?n <= Zlength _ => is_evar n; apply Z.le_refl end];
 try solve [eassumption]; try solve [apply Z.le_refl]; simple_step.
Ltac apply_visible discharge := LEMMAS.
(* A call may leave several edges with the same source. Do not commit
   to an intermediate value until all premises use that same value.
   Delay matching until eapply has actually opened the premises. *)
Ltac join_premise :=
 multimatch goal with H : ?t |- ?p => unify p t; exact H end.
Ltac join_relations :=
 lazymatch goal with |- ?p => is_ground p end;
 first [match goal with A : ?R ?x ?y, B : ?R ?y ?z |- ?R ?x ?z =>
          transitivity y; [exact A | exact B] end
       | solve [red; match goal with H : ?x = _ |- context[?x] =>
                       rewrite H; assumption end]
       | apply_visible ltac:(idtac; join_premise)].
Ltac imported_step :=
 first [simple_step | apply_visible step_premises | fail].
FORWARD_RULES
Ltac import_bound :=
 match goal with
 | H : ?rel ?xs ?i ?v |- ?term <= _ =>
   lazymatch term with context[v] => idtac end;
   let R := fresh in assert (R : rel xs (i+1) term) by imported_step;
   imported_step
 end.
Ltac extremum :=
 first [import_bound | lazymatch goal with
 | |- ?lo <= ?f ?a ?b =>
    change (lo <= Z.max a b); apply Z.le_trans with a;
    first [simple_step|apply Z.le_max_l]
 | |- ?f ?a ?b <= ?hi =>
    change (Z.max a b <= hi); apply Z.max_lub; first [simple_step|import_bound]
 end].
Ltac solve_fact :=
 first [imported_step | FORWARD_STEP solve [extremum]
       | solve [match goal with H : Coq.Sorting.Permutation.Permutation ?a ?b |- _ =>
           rewrite H; imported_step end]
       | solve [hnf; repeat split; first [imported_step | solve [extremum]|left;split;reflexivity]]
       | solve [intros; try lia; hnf; repeat lazymatch goal with |- ex _ => eexists end; split; [eassumption | lia]]].
(* Prove each conjunct for the SAME memory. The pure branch must
   stand alone; the spatial branch must account for the entire heap. *)
Ltac solve_split :=
 lazymatch goal with
 | |- ?lhs |-- ?rhs =>
     let state := fresh in let mem := fresh in intros state mem;
     let rec check :=
       lazymatch goal with
       | |- naive_C_Rules.orp _ _ state => first [solve [left;check]|right;check]
       | |- naive_C_Rules.andp _ _ state => split;check
       | |- naive_C_Rules.coq_prop ?P state => change P; clear mem state; solve_fact
       | |- ?q state => first [exact mem | let K := fresh in assert (K : lhs |-- q) by
             (clear mem state; entailer!; simple_step); exact (K state mem)]
       end in check
 end.
Ltac list_step_vc :=
 first [solve [solve_split]
       | solve [match goal with
         | H : ?prefix ++ ?x :: ?xs = _ |- ?lhs |-- _ =>
           match lhs with context [?pred ?addr (?f x ?ys)] =>
              Exists (f x ys) (prefix ++ x :: nil)%list xs;solve_split
           end end]
       | solve [match goal with
         | |- ?lhs |-- _ => match lhs with context [?pred 0%Z ?xs] =>
            is_var xs; NULL_RULES; Intros; subst; rewrite ?List.app_nil_r in *; normalize_context;
            first [solve [imported_step] | solve [entailer!;imported_step] |
                  match goal with |- ?residual |-- @naive_C_Rules.exp ?T _ =>
                    match residual with context [?f ?addr ?ys] =>
                       let U := type of ys in unify U T; Exists ys; solve_split
                    end end]
           end end]
       | solve [match goal with
         | H : ?prefix ++ ?x :: ?xs = _, NZ : ?p <> 0%Z |- ?lhs |-- _ =>
           match lhs with context [?seg ?a p prefix] =>
             match lhs with context [naive_C_Rules.store_ptr (p + ?off) ?y] =>
              match lhs with context [?cell (p + ?field) x] =>
               Exists (prefix ++ x::nil)%list xs;
               let K := fresh in
               assert (K : cell (p+field) x ** (p+off) # Ptr |-> y |--
                          seg p y (x::nil)%list) by (SPATIAL_RULES);
               sep_apply K;
               let C := fresh in
               assert (C : seg a p prefix ** seg p y (x::nil)%list |--
                          seg a y (prefix ++ x::nil)%list) by (SPATIAL_RULES);
               sep_apply C; solve_split
             end end end end]].
Ltac induction_step :=
 lazymatch goal with
 | |- _ \/ _ => first [solve [left; induction_step] | right; induction_step]
 | _ => intros; normalize_context; list_context; repeat fixed_integer; list_step_vc
 end.
"""


def induction_tactics(lemmas, names):
    spatial, null, pure = [], [], []
    for name, statement in lemmas:
        if "|--" in statement:
            spatial.append(f"solve [apply {name}; assumption]")
            if "nil" in statement and "NULL" in statement:
                null.append(f"sep_apply ({name} 0 xs eq_refl)")
        else:
            pure.append(f"solve [eapply {name}; discharge]")

    def choices(arms):
        return "first [" + " | ".join([*arms[:28], "fail"]) + "]"

    from .auto_assignment import equations
    from .auto_indexed import projectors

    forward = _forward_tactics(lemmas, names)
    indexed = equations(lemmas) + projectors(lemmas)
    return (
        _RULES.replace("SUM_RULES", _SUM if "sum" in names else "Ltac const_prefix := fail.")
        .replace("LEMMAS", choices(pure))
        .replace("FORWARD_RULES", forward + "\n" + indexed)
        .replace("FORWARD_STEP ", "solve [forward_chain] | " if forward else "")
        .replace("NULL_RULES", choices(null))
        .replace("SPATIAL_RULES", choices(spatial))
    )
