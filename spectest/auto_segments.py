"""Recover structured existential witnesses by inverting typed store views.

All addresses, values and constructors come from the elaborated root. A
syntactic filter can enable a proof attempt, never discharge an obligation.
"""
import re
from string import Template

from .qcp_import import ARRAYS


def eligible(body, *, require_witness=True):
    """Spend a root's first attempt only on a net conversion of cells.

    Ignore pure material and consider alternatives independently. A view
    already present on both sides often denotes an unchanged frame.
    """
    if "|->" not in body or (require_witness and "EX " not in body):
        return False
    heap = re.sub(r'"[^"]*"|“[^”]*”', " ", body)
    for arm in heap.split(r"\/"):
        left, _, post = arm.partition("|--")
        if require_witness and "EX " not in post:
            continue
        before = len(re.findall(r"\.(?:seg|full)\b", left))
        for choice in post.split("||"):
            if (left.count("|->") > choice.count("|->")
                    and before < len(re.findall(r"\.(?:seg|full)\b", choice))):
                return True
    return False


def tactics():
    from .auto_bound_entry import _STORES, _store_symbols

    frames = " ".join(f"{array}.undef_seg" for array in ARRAYS)
    opaque = (f"{frames} naive_C_Rules.derivable1 naive_C_Rules.sepcon naive_C_Rules.emp "
              "naive_C_Rules.andp naive_C_Rules.orp naive_C_Rules.truep naive_C_Rules.exp "
              f"naive_C_Rules.coq_prop {_store_symbols()}")
    weaken = " | ".join(
        f"change_one naive_C_Rules.store_{ty} naive_C_Rules.undef_store_{ty}"
        for ty in _STORES.values()
    )
    return _TACTICS.substitute(opaque=opaque, weaken=weaken)


_TACTICS = Template(r"""
(* Cap construction work before converting a binary integer to a nat. *)
Ltac small_extent n :=
  is_ground n;
  let ok := eval vm_compute in (andb (Z.leb 0 n) (Z.leb n 64)) in
  constr_eq ok true.

(* Instantiate just the list spine and record constructors. Fields are
   metavariables shared between the logical guards and the spatial goal. *)
Ltac known_shape n xs :=
 let rec lay A k w :=
   lazymatch k with
   | O => unify w (@nil A)
   | S ?j => let u := open_constr:(@cons A _ _) in unify w u;
             lazymatch u with @cons _ ?v ?tail =>
               tryif constr_eq A Z then idtac else
               (let c := open_constr:(ltac:(econstructor; shelve) : A) in unify v c);
               lay A j tail end
   end in
 let bind a := let typ := type of a in
    lazymatch typ with list ?A =>
      is_evar a; small_extent n;
      let k := eval vm_compute in (Z.to_nat n) in lay A k a
    end in
 first [bind xs | lazymatch xs with @List.rev _ ?a => bind a end].
Ltac read_shape :=
 lazymatch goal with |- _ |-- ?rhs =>
 match rhs with
 | context [Zlength ?xs = ?n] => known_shape n xs
 | context [?n = Zlength ?xs] => known_shape n xs
 | context [?a ?p ?n ?xs] =>
    let T := type of a in
    lazymatch T with _ -> Z -> list _ -> Assertion => known_shape n xs end
 | context [?a ?b ?lo ?hi ?xs] =>
    has_evar xs; let T := type of a in
    lazymatch T with _ -> Z -> Z -> list _ -> Assertion =>
     known_shape (hi - lo)%Z xs end
 end end.

(* Leave larger primitive frames opaque for cancellation. Resolve record
   layout before reducing multiplications to canonical integer addresses. *)
Ltac open_small_frames :=
 repeat lazymatch goal with
  | |- ?a |-- ?b =>
   match b with
   | context [?op ?p ?lo ?hi] =>
    let ty := type of op in
    lazymatch ty with _ -> Z -> Z -> Assertion =>
     small_extent (hi-lo)%Z;
     let t := eval unfold op in (op p lo hi) in
     let z := eval cbv beta in t in
     progress change (op p lo hi) with z
    end
   end
 end.
Ltac prepare_fold :=
  open_small_frames;
  cbv beta iota zeta delta -[sizeof_front_end_type Z.add Z.mul $opaque];
  repeat match goal with K : (sizeof_front_end_type _ = _) |- _ => progress rewrite K end;
  cbv beta iota zeta delta -[Z.add $opaque];
  cbn [Z.add Z.pos_sub Z.double Z.succ_double Z.pred_double Pos.sub Pos.add Pos.mul Pos.succ Pos.pred_double].

(* Reading a candidate consumes nothing. The final permutation proof
   establishes exact multiplicity, type, extent, contents and frame. *)
Ltac read_slots s t :=
  lazymatch t with
  | ?a ** ?b => read_slots s a; read_slots s b
  | naive_C_Rules.andp _ ?tail => read_slots s tail
  | ?c ?p ?v => tryif is_evar v then match s with context [c p ?w] => unify v w end else idtac
  | _ => idtac
  end.

Ltac drop_slot :=
 lazymatch goal with |- ?s |-- ?t =>
   let change_one value uninit :=
    match t with context [uninit ?p] =>
      match s with context K [value p ?w] =>
        let leaf := constr:(uninit p) in
        let s' := context K [leaf] in
        transitivity s'; [solve [forget_contents]|]
      end
    end in first [$weaken]
 end.
Ltac pack_segments :=
  prepare_fold; try rewrite !Z.add_0_r;
  lazymatch goal with |- ?s |-- ?t => read_slots s t end;
  first [solve [exit_permute] | progress repeat drop_slot; exit_permute].
""")


def package_roots(roots, bodies, segments=None):
    """Keep the original order of observations with an exportable continuation."""
    if segments is None:
        segments = {r for r, body in bodies.items() if eligible(body)}
    return [
        r for r in roots if r in segments and re.search(r"\bsafeExec\b", bodies[r])
        and not re.search(r"\bsafeExec\b", bodies[r].partition("|--")[0])
    ]


def packages(roots, bodies, segments, namespace, facts):
    """Publish a proven VC together with one closed continuation fact.

    Only the fact can be reused in subsequent proofs. A failed package is
    tt, and cannot supply a predecessor or authorize an original obligation.
    The ordinary batch audit follows all transitive proof dependencies.
    """
    active = package_roots(roots, bodies, segments)
    if len(active) < 2:
        return "", {}
    steps, uses, recent = [_CARRY], {}, []
    layout = facts.replace(". ", "; ")
    for root in roots:
        # Keep proof search local even in a large family. The tail of the
        # context is searched first. A missing link leaves the VC open.
        history = "".join(
            f"try (let k := constr:({k}) in pose proof (proj2 k)); " for k in recent[-3:]
        )
        if root not in active:
            if history and root in segments and "safeExec" not in bodies[root]:
                uses[root] = (
                    f"first [solve [unshelve (pack_exit ltac:({history}idtac))] | "
                    "unshelve segment_assignment]"
                )
            continue
        name = f"tespec_package_{len(recent)}"
        source = namespace + root
        steps.append(
            f"Definition {name} := ltac:(first ["
            "let P := open_constr:(_ : Prop) in let G := open_constr:(_ : P) in "
            f"let V := constr:(ltac:(timeout 1 (unfold {source}; {layout}"
            f"unshelve (pack_arm P G ltac:({history}idtac)))) : {source}) in "
            "is_ground V; is_ground G; exact (conj V G) | exact Coq.Init.Datatypes.tt]).\n"
        )
        recent.append(name)
        uses[root] = f"let k := constr:({name}) in exact (proj1 k)"
    return "".join(steps), uses


_CARRY = r"""
(* The observation fixes the result. Reject incompatible transitions
   before searching for proofs of their side conditions. *)
Ltac pack_step rule :=
  let select h := let u := type of h in lazymatch goal with |- ?t => unify u t end in
  first [rel_advance_using select rule |
    (* A preceding transition can expose a constructor spine where the
       next premise has a reversed view. Recover that view once from the
       concrete state. Conversion checks the entire substitution before
       any rule or side condition may use it. *)
    match goal with
    | H : MonadLib.StateRelMonad.safeexec_lib.safeExec (?p ?xs) _ _ |-
          MonadLib.StateRelMonad.safeexec_lib.safeExec (?p (List.rev _)) _ _ =>
        let A := type of xs in lazymatch A with list _ =>
          small_extent (Zlength xs);
          let ys := eval vm_compute in (List.rev xs) in
          change (p xs) with (p (List.rev ys)) in H;
          rel_advance_using select rule
        end
    end].
Ltac pack_use :=
  first [assumption |
    match goal with H : ?r ?p ?c ?q |- ?r ?p ?d ?q =>
      replace d with c; [assumption | first [reflexivity | rel_norm_step; unit_eta]] end
    | solve [transition_steps pack_step]
    | solve [transition_seed]].

(* A continuation is a conditional guarantee. Produce the tail run
   before projecting its result. The initial state and operation in
   the imported triple must be those of this very run. *)
Ltac pack_finish :=
  match goal with
  | H : MonadLib.StateRelMonad.safeexec_lib.safeExec ?P ?c
          (MonadLib.StateRelMonad.safeexec_lib.result_state ?Q ?k) |- _ =>
    let y := fresh in let E := fresh in let W := fresh in
    destruct H as [y [E W]];
    let T := eval hnf in (P y) in change T in E; subst y;
    lazymatch type of W with ?safe ?x _ _ =>
      let U := type of x in let out := open_constr:(_ : U) in
      let proof := constr:(ltac:(rel_product 14%nat) : c x tt out) in
      is_ground proof;
      let D := fresh in pose proof (W tt out proof) as D;
      let init := fresh in let V := fresh in let R := fresh in
      destruct D as [init [V R]];
      let check rule := rel_from R rule in transition_triples check
    end
  end.
Ltac pack_exit old :=
  let check := ltac:(intros; normalize_context; old;
    assignment_check_using ltac:(repeat read_shape) ltac:(pack_segments)
      ltac:(first [assumption | reflexivity | solve [segment_reflect] | solve [pack_finish] | sg_facts])) in
  first [solve [right; check] | solve [left; check] | check].

(* G is created outside all binders. Unification can export a checked
   closed fact, never a local assumption about a particular branch. *)
Ltac pack_guard P G old :=
  lazymatch goal with
  | |- MonadLib.StateRelMonad.safeexec_lib.safeExec ?p ?c ?q =>
    lazymatch goal with |- ?t =>
      let w := constr:(ltac:(clear; old; pack_use) : t) in
      (tryif has_evar P then
        (* Preserve constructor indices before conversion, but keep the
           observed operator when an alias changes the next rule's head. *)
        (let o := eval cbv zeta beta in w in let u := type of o in
         lazymatch u with
         | MonadLib.StateRelMonad.safeexec_lib.safeExec _ ?d _ =>
           let f := get_head c in let g := get_head d in
           tryif constr_eq f g then unify P u else unify P t
         | _ => unify P t
         end; unify G o)
      else idtac); exact w end
  | |- _ -> MonadLib.StateRelMonad.safeexec_lib.safeExec _ _ _ =>
    first [let E := fresh in intro E; vm_compute in E; exfalso; solve [intuition discriminate]
          | is_ground G; intro; pose proof G; transition_steps pack_step
          | sg_facts]
  | _ => sg_facts
  end.
Ltac pack_arm P G old :=
  let check := ltac:(intros; normalize_context;
    assignment_check_using ltac:(repeat read_shape) ltac:(pack_segments)
      ltac:(solve [pack_guard P G old])) in
  first [solve [right; check] | solve [left; check] | check].
"""
