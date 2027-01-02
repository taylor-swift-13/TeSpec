"""Admit a concrete input by checking its entire heap against the bound Require."""

import re
import subprocess
import time
from pathlib import Path

from .auto_decide import (
    _TACTICS,
    _audited_program,
    check_original_decision,
    frozen_bytes,
    record_inconclusive,
)
from .auto_definitions import require
from .core import JobError, _coq_required_modules, _sha256, _write_resolved_binds
from .itp_schedule import admitted_instance
from .layout import IDENTIFIER, generate_layout_source, target_layout_digest
from .paired_entry import admission
from .retry_policy import StatementOutsidePolicy, preflight
from .resource_slots import slot_tactics

_STORES = {
    "void*": "ptr",
    "char": "char",
    "unsigned char": "uchar",
    "short": "short",
    "unsigned short": "ushort",
    "int": "int",
    "unsigned int": "uint",
    "long long": "int64",
    "unsigned long long": "uint64",
}


def _layout_sizes(layout):
    """Use the same unique aggregate identities as the layout resolver."""
    generate_layout_source(layout)
    require(
        layout["architecture_bits"] == 32 and layout["memory_rules"] == "naive_C_Rules",
        "unsupported_memory_model",
    )
    names = {}
    sizes = {}
    for record in layout["aggregates"]:
        if record["defined"] and record["size"] > 0:
            sizes[record["id"]] = record["size"]
        names.setdefault(record["name"], set()).add(record["id"])
    for alias in layout["aliases"]:
        descriptor = alias["type"]
        identity = (
            descriptor.get("id") if descriptor["kind"] in {"struct", "union"} else None
        )
        names.setdefault(alias["name"], set()).add(identity)
    return {
        name: sizes[next(iter(ids))]
        for name, ids in names.items()
        if name and IDENTIFIER.fullmatch(name) and len(ids) == 1 and ids <= sizes.keys()
    }


# Peel only the exact precondition witness shape emitted by QCP. Retain the
# quantifiers and binding equations, and require the assertion at the *same*
# state as the cells that will be supplied to the executor.
_MATCH = r"""
Ltac required_at state body :=
  lazymatch body with
  | @ex ?A ?k =>
    let v := fresh "w" in refine (@ex A _); intro v;
    let r := eval cbv beta in (k v) in required_at state r
  | ~ (naive_C_Rules.derivable1 ?p (naive_C_Rules.coq_prop False)) =>
    exact (p state)
  end.
(* If a list relation excludes every cons, instantiate its index with nil.
   Follow only conjunctions and existential witnesses of that relation. *)
Ltac force_nil :=
  let rec refute H :=
    let P := type of H in let Q := eval hnf in P in
    let K := fresh in
    lazymatch Q with
    | _ /\ _ => destruct H as [H K]; first [refute H | refute K]
    | @ex _ _ => destruct H as [K H]; refute H
    | _ => discriminate H
    end in
  match goal with
  | xs : list _ |- _ => match goal with H : context [xs] |- _ =>
    let E := fresh in
    assert (E : xs = nil) by (destruct xs; [reflexivity | refute H]);
    subst xs end
  end.
(* Propagate information from a single-element list, independently of
   which predicates supplied the length, membership and concatenation. *)
Ltac singleton_facts :=
  repeat match goal with
  | H : Zlength ?xs = 1%Z |- _ =>
      is_var xs;
      let h := fresh in let t := fresh in
      destruct xs as [|h t]; [discriminate H|];
      destruct t; [clear H | repeat rewrite Zlength_cons in H;
                             pose proof (Zlength_nonneg t); lia]
  | H : List.concat (?x :: nil) = _ |- _ =>
      cbn [List.concat] in H; rewrite app_nil_r in H
  | H : ?x = _ |- _ => is_var x; subst x
  | H : _ = ?x |- _ => is_var x; subst x
  | H : List.In _ (_ :: nil) |- _ => destruct H as [H | []]
  | H : ?P |- _ =>
    let Q := eval hnf in P in
    lazymatch Q with
    | _ /\ _ => destruct H
    | exists _, _ => destruct H
    | _ \/ _ => change Q in H; destruct H as [H | H]; [ | solve [destruct H]]
    end
  end.
(* Try a measured witness for a bound. Its score must be the requested
   value and the comparison must hold for every alternative. *)
Ltac measured_witness :=
  hnf; eexists; split; [ | reflexivity ]; split.
Ltac finite_using xs :=
  first [solve [reflexivity | discriminate | left; reflexivity]
        | solve [hnf; repeat split; first [reflexivity | discriminate
                                          | solve [repeat constructor; discriminate]]]
        | hnf; lazymatch goal with
          | |- exists _ : list (list Z), _ => exists (xs :: nil)%list; finite_using xs
          | |- exists _ : list Z, _ => exists xs; finite_using xs
          | |- _ /\ _ => split; finite_using xs
          | |- forall _, _ => intros; singleton_facts; first [reflexivity | lia]
          end].
Ltac bound_pure :=
  first [solve [reflexivity]
        | solve [hnf; exists tt; split; [exact I | hnf; intros; assumption]]
        | solve [hnf; eexists; split; [reflexivity | hnf; intros; assumption]]
        | solve [measured_witness; let xs := constr:((ELEMENTS)%list : list Z) in finite_using xs]
        | solve [hnf; exists (@nil _); certify]
        | solve [hnf; exists 0%Z, 1%Z; certify]
        | solve [lazymatch goal with
                 | |- forall i : Z, _ => let i := fresh in let H := fresh in
                   intros i H; normalize_context; split_index; certify
                 end]
        | solve [hnf; intros; normalize_context; split_index; try split_index; certify]
        | solve [hnf; intros; force_nil; repeat split; intros; first [lia | certify]]
        | solve [hnf; repeat split; try solve [reflexivity | reflected];
                 intros; normalize_context; repeat fixed_integer;
                 repeat match goal with
                 | H : (?i + ?d <= ?n)%Z |- _ =>
                    is_ground d; let k := eval vm_compute in d in progress change d with k in H
                 end;
                 first [solve [certify] | split_index; certify]]
        | certify].
(* A pointer existential may be several separating conjunctions deep.
   Probe its use as a stored value, then propose the value of the very
   same concrete slot. Exists and entailer still check every conjunct. *)
(* Keep a fresh variable through reduction. A literal sentinel could also
   occur as a concrete payload in a different slot. *)
Ltac scalar_slot cells k finish :=
  let marker := fresh in pose (marker := 0%Z);
  let probe := eval cbv beta iota zeta delta
    [Z.add Z.mul Z.sub Z.opp Z.pos_sub Z.double Z.succ_double Z.pred_double Pos.sub Pos.add Pos.mul Pos.succ] in (k marker) in
  match probe with
  | context [?store ?a ?tag] =>
      constr_eq tag marker; is_ground a; let ty := type of store in unify ty (Z -> Z -> Assertion);
      match cells with
      | context [store ?addr ?v] => unify a addr; clear marker; finish v
      end
  end.
Ltac pointer_witness :=
  match goal with
  | |- ?lh |-- ?rh =>
      match rh with
      | context [@naive_C_Rules.exp _ ?k] => scalar_slot lh k ltac:(fun v => Exists v)
      end
  end.
Ltac list_witness :=
  lazymatch goal with
  | |- _ |-- ?rhs =>
    lazymatch rhs with
    | context [@naive_C_Rules.exp (list Z) _] =>
      (Exists (ELEMENTS)%list; try Exists (@nil Z))
      + (Exists (@nil Z); try Exists (ELEMENTS)%list)
    end
  end.
(* Cancel identical cells in order. The remaining suffix, including any
   pure obligations and uninitialized cells, still requires entailment. *)
Lemma tespec_assoc : forall x y z, (x ** y) ** z |-- x ** (y ** z).
Proof. intros; entailer!. Qed.
Ltac cancel_ordered :=
  lazymatch goal with
  | |- (_ ** _) ** _ |-- _ =>
    eapply derivable1_trans; [apply tespec_assoc | cancel_ordered]
  | |- ?x ** _ |-- ?x ** _ =>
    apply derivable1_sepcon_mono; [reflexivity | cancel_ordered]
  | |- _ |-- (_ ** _) ** _ =>
    eapply derivable1_trans; [ | apply derivable1_sepcon_assoc1 ]; cancel_ordered
  | _ => entailer!
  end.
(* Inspect the head of a folded assertion before reducing its recursive
   body. A nullary constructor is a proposal only. The full existential,
   representation relation and all heap cells must still be proved. *)
Ltac constructor_view :=
  match goal with
  | |- ?cells |-- ?rhs =>
    first [lazymatch rhs with
           | ?a ** ?b => let r := eval red in b in change (cells |-- a ** r)
           end
          | let r := eval red in rhs in change (cells |-- r)];
    match goal with
    | |- _ |-- ?rr => match rr with
      | context [@naive_C_Rules.exp ?T _] =>
        let w := constr:(ltac:(solve [constructor 1]) : T) in Exists w
      end
    end;
    cbv beta iota zeta delta
      -[naive_C_Rules.sepcon naive_C_Rules.emp naive_C_Rules.andp
        naive_C_Rules.exp naive_C_Rules.coq_prop naive_C_Rules.derivable1 STORES];
    entailer!;
    intros; repeat split; intros;
    repeat match goal with
    | H : exists _, _ |- _ => destruct H
    | H : _ /\ _ |- _ => destruct H
    end; first [contradiction | discriminate | reflexivity | lia]
  end.
Ltac entry_leaf := bound_pure.
Ltac entry_fact := entry_leaf.
Ltac entry_guard parts := entry_fact.
Ltac fold_observed_cells := fail.
Ltac entry_resource := fold_observed_cells.
Ltac match_entry m mem :=
  lazymatch goal with
  (* The printer quantifies defaults for partial selectors. A constructor
     supplies the default, and the original goal checks every use of it. *)
  | |- @ex (Inhabited ?A) _ =>
      first [solve [let w := constr:(ltac:(solve [constructor 1]) : A) in
                    exists w; match_entry m mem] | eexists; match_entry m mem]
  | |- @ex _ _ => eexists; match_entry m mem
  | |- @naive_C_Rules.exp Z ?k m =>
      first [LOCAL_WITNESSES solve [
          let marker := fresh in pose (marker := 0%Z);
          let probe := eval cbv beta in (k marker) in
          match probe with
          | context [naive_C_Rules.store_ptr _ ?tag] =>
            constr_eq tag marker; clear marker;
            let source := type of mem in
            match source with
            | context [naive_C_Rules.store_ptr _ ?v] =>
              solve [exists v; match_entry m mem]
            end
          end]
            |solve [exists 1%Z; match_entry m mem]
            |solve [exists 0%Z; match_entry m mem]
            |eexists; match_entry m mem]
  | |- @naive_C_Rules.exp ?T _ m =>
      first [LOCAL_WITNESSES solve [let w := constr:(ltac:(solve [constructor 1]) : T) in
                    exists w; match_entry m mem] | eexists; match_entry m mem]
  | |- naive_C_Rules.andp ?p ?q m =>
      let parts := constr:(naive_C_Rules.andp p q) in
      let rec conjuncts :=
        lazymatch goal with
        | |- naive_C_Rules.andp _ _ m => split; conjuncts
        | |- naive_C_Rules.coq_prop ?P m => change P; entry_guard parts
        | _ => match_entry m mem
        end in conjuncts
  | |- naive_C_Rules.orp _ _ m =>
      first [solve [left; match_entry m mem] | right; match_entry m mem]
  | |- naive_C_Rules.coq_prop ?P m => change P; entry_fact
  | |- ?p m =>
      let source := type of mem in
      lazymatch source with
      | ?cells m =>
      let unfold_cells u :=
         let q := eval cbv beta iota zeta delta
           -[Z.add Z.mul Z.sub Z.opp sizeof_front_end_type naive_C_Rules.sepcon
             naive_C_Rules.emp naive_C_Rules.andp naive_C_Rules.exp naive_C_Rules.coq_prop STORES] in p in
         change (cells |-- q);
         repeat match goal with K : (sizeof_front_end_type _ = _) |- _ => progress rewrite K end;
         try rewrite !sizeof_char; try rewrite !sizeof_uchar; try rewrite !sizeof_int; try rewrite !sizeof_ptr;FP_WIDTHS
         cbv beta iota zeta delta [Z.add Z.mul Z.sub Z.opp Z.pos_sub Z.double Z.succ_double Z.pred_double Pos.sub Pos.add Pos.mul Pos.succ];
         first [reflexivity
               | solve [cancel_ordered]
               | solve [repeat pointer_witness;
                 try (list_witness; cbv beta iota; repeat pointer_witness);
                 entailer!; try solve [discriminate | apply derivable1_truep_intros]]] in
      let H := fresh in assert (H : cells |-- p) by
        (* Transparent reduction cannot compute sizes of opaque layout aliases.
           Try the checked width equations before flattening a concrete fold. *)
        (first [solve [constructor_view]
               | solve [lazymatch goal with _ : sizeof_front_end_type _ = _ |- _ =>
                        timeout 2 (unfold_cells tt) end]
               | solve [entry_resource] | unfold_cells tt]);
      exact (H m mem)
      end
  end.
"""

_RESOURCES = r"""
(* Expose scalar byte widths by conversion. Rewriting under a long
   separating conjunction builds a large congruence proof for every cell. *)
Local Transparent sizeof_front_end_type.
Ltac resource_fact := first [solve [reflexivity]
  | solve [lazymatch goal with
           | |- forall i : Z, _ =>
             intros; match goal with
             | |- context [Z.rem ?a ?p] =>
               let H := fresh in pose proof (Z.rem_bound_abs a p ltac:(lia)) as H; lia
             | |- context [Z.modulo ?a ?p] =>
               let H := fresh in pose proof (Z.mod_pos_bound a p ltac:(lia)) as H;
               lia
             end
           end]
  | solve [relation_closure] | solve [bound_pure]].
(* Match two streams of cells with a common empty suffix. The only
   resources removable without matching a cell must hold on emp. *)
Lemma tespec_suffix : forall a b, a ** emp |-- b ** emp -> a |-- b.
Proof. intros a b H; eapply derivable1_trans; [apply derivable1_sepcon_emp_r |eapply derivable1_trans; [exact H|apply derivable1_sepcon_emp_l]]. Qed.
Lemma tespec_guard : forall a b c, emp |-- b -> a |-- c -> a |-- b ** c.
Proof.
  intros a b c Q H.
  eapply derivable1_trans; [apply derivable1_sepcon_emp_r | ].
  eapply derivable1_trans; [apply derivable1_sepcon_comm | ].
  apply derivable1_sepcon_mono; assumption.
Qed.
Lemma tespec_l : forall a b c d, a ** (b ** c) |-- d -> (a ** b) ** c |-- d.
Proof. intros. eapply derivable1_trans; [apply tespec_assoc|assumption]. Qed.
Lemma tespec_r : forall a b c d, d |-- a ** (b ** c) -> d |-- (a ** b) ** c.
Proof. intros. eapply derivable1_trans; [|apply derivable1_sepcon_assoc1]; assumption. Qed.
Ltac empty_view m e :=
  lazymatch goal with
  | |- naive_C_Rules.andp _ _ m => split; [empty_view m e | empty_view m e]
  | |- naive_C_Rules.coq_prop ?P m => change P; entry_fact
  | _ => exact e
  end.
Lemma tespec_require : forall a b c (P : Prop), P -> a |-- b ** c -> a |-- (“P” && b) ** c.
Proof. intros a b c P Q H; eapply derivable1_trans; [|apply derivable1_coq_prop_andp_sepcon_r]; intros m M; split; [exact Q|apply H; exact M]. Qed.
Lemma tespec_exists : forall a c (T : Type) (k : T -> Assertion) (x : T),
    a |-- k x ** c -> a |-- (@naive_C_Rules.exp T k) ** c.
Proof.
  intros a c T k x H. eapply derivable1_trans; [exact H|].
  apply derivable1_sepcon_mono; [intros m E; exists x; exact E|reflexivity].
Qed.
""" + slot_tactics(_STORES.values()) + r"""
Ltac reduced_view p :=
  eval cbv beta iota zeta delta
    -[naive_C_Rules.sepcon naive_C_Rules.emp naive_C_Rules.andp naive_C_Rules.orp naive_C_Rules.truep
      naive_C_Rules.exp naive_C_Rules.coq_prop STORES] in p.
Ltac reduce_view :=
  lazymatch goal with
  | |- ?cells |-- ?p => let q := reduced_view p in change (cells |-- q)
  end.
(* Only the new existential body acquired a value. Preserve any
   matching folded regions in its frame across this reduction. *)
Ltac reduce_head :=
  lazymatch goal with
  | |- ?cells |-- ?p ** ?frame =>
      let q := reduced_view p in change (cells |-- q ** frame)
  end.
Lemma prepend_cell : forall a b c, b |-- c -> a ** b |-- a ** c.
Proof. intros; apply derivable1_sepcon_mono; [reflexivity|assumption]. Qed.
Lemma inject_cell : forall (P:Prop) x y, P -> x ** y |-- (“P” && x) ** y.
Proof. intros; apply tespec_require; [assumption|reflexivity]. Qed.

Ltac quote_pure_guard g :=
  lazymatch g with
  | naive_C_Rules.coq_prop ?P => constr:(P)
  | naive_C_Rules.andp ?a ?b =>
      let u := quote_pure_guard a in let v := quote_pure_guard b in uconstr:(u /\ v)
  end.
Ltac quote_cell_stream t :=
  lazymatch t with
  | ?a ** ?b =>
     let x := quote_cell_stream a in let y := quote_cell_stream b in
     uconstr:(@TeSpecCellStream.pair Assertion x y)
  | naive_C_Rules.andp ?guard ?r =>
     let P := quote_pure_guard guard in
     let y := quote_cell_stream r in
     uconstr:(@TeSpecCellStream.guard Assertion P y)
  | naive_C_Rules.emp => uconstr:(@TeSpecCellStream.empty Assertion)
  | _ => uconstr:(@TeSpecCellStream.cell Assertion t)
  end.

(* Reify only the goal. Its source must agree exactly with the computed
   stream. In particular, no trace value can replace the contents of a slot. *)
Ltac checked_stream :=
  lazymatch goal with
  | |- ?lhs |-- ?rhs =>
    let syntax := quote_cell_stream rhs in
    let t := constr:(syntax : @TeSpecCellStream.tree Assertion) in
    let check backward :=
      let want := eval cbv [TeSpecCellStream.unpack TeSpecCellStream.collect] in
        (TeSpecCellStream.unpack emp
          (TeSpecCellStream.collect naive_C_Rules.sepcon backward t None)) in
      constr_eq lhs want;
      refine (@TeSpecCellStream.sound Assertion naive_C_Rules.sepcon emp
          (fun P a => “P” && a) backward naive_C_Rules.derivable1
          derivable1_refl derivable1_trans prepend_cell derivable1_sepcon_assoc1
          derivable1_sepcon_comm derivable1_sepcon_emp_r derivable1_sepcon_emp_l
          inject_cell t _);
      cbn [TeSpecCellStream.conditions]; repeat split; solve [ground_leaf] in
    lazymatch lhs with
    | (_ ** _) ** _ => check true
    | _ ** (_ ** _) => check false
    | _ => first [check true | check false]
    end
  end.

(* Keep a folded frame atomic if it already matches. Only expand a closed,
   small residual range whose concrete cells might match the current source. *)
Ltac checked_range :=
  lazymatch goal with
  | |- ?lhs |-- ?rhs =>
      is_ground lhs; is_ground rhs;
      match rhs with
      | context [?range ?base ?lo ?hi] =>
          let signature := type of range in
          unify signature (Z -> Z -> Z -> Assertion);
          small_width lo hi;
          let atom := constr:(range base lo hi) in
          let expanded := reduced_view atom in
          progress change atom with expanded; checked_stream
      end
  end.

Ltac consume_cells :=
  lazymatch goal with
  | |- (_ ** _) ** _ |-- _ => apply tespec_l; consume_cells
  | |- _ |-- (_ ** _) ** _ => apply tespec_r; consume_cells
  (* A folded source can contribute pure guards on an empty heap.
     Project its spatial part on the left. Target guards still need proof. *)
  | |- (naive_C_Rules.andp _ _) ** _ |-- _ =>
      eapply derivable1_trans;
      [apply derivable1_sepcon_mono; [apply derivable1_andp_elim2|reflexivity]
      |consume_cells]
  | |- emp ** _ |-- _ =>
      eapply derivable1_trans; [apply derivable1_sepcon_comm|];
      eapply derivable1_trans; [apply derivable1_sepcon_emp_l|consume_cells]
  | |- _ |-- (naive_C_Rules.orp _ _) ** _ =>
      let choose inject :=
        eapply derivable1_trans;
        [ |apply derivable1_sepcon_mono; [apply inject|reflexivity]];
        consume_cells in
      first [solve [choose derivable1_orp_intros1] | choose derivable1_orp_intros2]
  | |- ?cells |-- (@naive_C_Rules.exp (list Z) ?k) ** _ =>
      let finish xs := apply tespec_exists with (x:=xs); reduce_head; consume_cells in
      first [solve [sequence_witness cells k finish] | finish (@nil Z)]
  | |- ?cells |-- (@naive_C_Rules.exp ?T ?k) ** _ =>
      unify T Z;
      scalar_slot cells k ltac:(fun v =>
        apply tespec_exists with (x:=v); reduce_head; consume_cells)
  | |- _ |-- (naive_C_Rules.andp (naive_C_Rules.coq_prop _) _) ** _ => apply tespec_require; [entry_fact | consume_cells]
  | |- _ |-- (naive_C_Rules.andp _ _) ** _ => apply tespec_guard; [let m := fresh in let e := fresh in intros m e; empty_view m e | consume_cells]
  | |- _ |-- TT ** _ => apply tespec_guard; [apply derivable1_truep_intros | consume_cells]
  | |- _ |-- emp ** _ => apply tespec_guard; [reflexivity | consume_cells]
  | |- ?x ** _ |-- ?x ** _ => apply derivable1_sepcon_mono; [reflexivity | consume_cells]
  | |- _ |-- _ ** _ => eapply tespec_take; [take_cell | consume_cells]
  | _ => first [reflexivity | apply derivable1_sepcon_emp_l]
  end.
"""

# Selecting cells to infer a local witness must not change the matcher
# for other goals in the batch. Install this search only on a bound view.
_ENTRY_RESOURCE = r"""
Ltac permute_observed := fail.
Ltac fold_observed_cells ::=
  lazymatch goal with
  | |- _ |-- ?q => is_ground q;
      timeout 4 (reduce_view;
        first [solve [checked_stream] | solve [permute_observed]
              | cbv beta iota zeta delta
                 [Z.add Z.mul Z.sub Z.opp Z.pos_sub Z.double Z.succ_double Z.pred_double
                  Pos.sub Pos.add Pos.mul Pos.succ];
                apply tespec_suffix; consume_cells])
  end.
"""


_ENTRY_GUARDS = r"""
(* Siblings are witness proposals, never hypotheses. Unify under one
   substitution and prove each use, including the proposing conjunct. *)
Ltac extra_guard :=
  lazymatch goal with
  | |- ?P =>
      let no := fresh in let H := fresh in
      tryif (assert (no : ~P) by (intro H; timeout 1 (refute_ground_atom H)))
      then fail
      else (idtac "TESPEC_OPEN_GUARD"; fail)
  end.
Ltac prove_sibling parts :=
  lazymatch parts with
  | naive_C_Rules.andp ?a ?b => first [prove_sibling b | prove_sibling a]
  | naive_C_Rules.coq_prop ?P =>
      lazymatch goal with
      | |- ?goal => has_evar goal; is_ground P; unify goal P; solve [entry_fact]
      end
  end.
Ltac compose_entry parts :=
  lazymatch goal with
  | |- exists _, _ => eexists; compose_entry parts
  | |- _ /\ _ => split; compose_entry parts
  | _ => prove_sibling parts
  end.
Ltac entry_guard parts ::= first [
    solve [reflexivity]
  | solve [hnf; lazymatch goal with |- exists _, _ => compose_entry parts end]
  | solve [timeout 2 entry_fact]
  | solve [timeout 1 (hnf; finite_closure)]
  | solve [extra_guard] ].
"""


_ENTRY = r"""
Lemma checked_0 : FACTS forall state, THE_HEAP state ->
  ltac:(let r := eval unfold THE_ROOT in THE_ROOT in required_at state r).
Proof. INTRO intros state mem; BIND match_entry state mem. Qed.
"""


def _store_symbols():
    return " ".join(
        f"naive_C_Rules.{prefix}store_{ty}"
        for ty in _STORES.values()
        for prefix in ("", "undef_")
    )


def _witness_terms(witnesses):
    """Print only a bounded tuple of closed integers and integer sequences."""
    if not witnesses or len(witnesses) > 32:
        return ""
    terms = []
    for witness in witnesses:
        sequence = isinstance(witness, list)
        items = witness if sequence else [witness]
        if len(items) > 128 or any(
            type(v) is not int or not -(2**63) <= v < 2**64 for v in items
        ):
            return ""
        zs = [f"({v})%Z" for v in items]
        terms.append("(" + " :: ".join([*zs, "(@nil Z)"]) + ")%list" if sequence else zs[0])
    return ", ".join(terms)


def _witness_attempt(witnesses):
    terms = _witness_terms(witnesses)
    return f"solve [exists {terms}; match_entry m mem] |" if terms else ""


def _matcher(values=(), *, witnesses=(), floating=False):
    stores = _store_symbols()
    widths = ""
    if floating:
        stores += (
            " naive_C_Rules.store_float naive_C_Rules.undef_store_float"
            " naive_C_Rules.store_double naive_C_Rules.undef_store_double"
        )
        widths = " try rewrite !sizeof_float; try rewrite !sizeof_double;"
    return (
        _MATCH.replace("STORES", stores)
        .replace("FP_WIDTHS", widths)
        .replace("ELEMENTS", " :: ".join([*values, "nil"]))
        .replace("LOCAL_WITNESSES", _witness_attempt(witnesses))
    )


def _cell_fold(body):
    """Prefer the checked entry matcher when a cut groups concrete stores."""
    source, turnstile, target = body.partition(r"\/")[0].partition("|--")
    return bool(turnstile and "EX " not in target and "**" in target
                and source.count("|->") > target.count("|->")
                and re.search(r"\(\d+\) # \w+ +\|-> (?:-?\d+|\(-?\d+\))", source))


_CALL_IMAGES = r"""
(* safeExec chooses one initial state, even for a relation with no successors. *)
Lemma tespec_residual {S A B : Type}
    (P : S -> Prop) (m : S -> A -> S -> Prop) (X : B -> S -> Prop) :
  (exists s, P s) ->
  MonadLib.StateRelMonad.safeexec_lib.safeExec P
    (MonadLib.StateRelMonad.StateRelBasic.StateRelMonad.bind m
      (fun a s b t => MonadLib.StateRelMonad.safeexec_lib.result_state P m a s -> X b t)) X.
Proof.
  intros [v Hv]. exists v. split; [assumption|].
  intros b t [a [s [H K]]]. apply K. now exists v.
Qed.
Ltac call_image :=
  lazymatch goal with
  | |- MonadLib.StateRelMonad.safeexec_lib.safeExec ?P ?m ?X =>
    lazymatch X with
    | MonadLib.StateRelMonad.safeexec_lib.result_state _ _ =>
        apply MonadLib.StateRelMonad.safeexec_lib.safeExec_result_state
    | _ => lazymatch m with
           | _ ?prefix _ => apply (tespec_residual P prefix X)
           end
    end;
    first [solve [exists tt; exact I] | solve [eexists; reflexivity]
          | solve [eexists; eassumption]]
  end.
(* A least relation is an indexed union. Choose one finite approximant
   on the positive side only. The abstract source run must still be used
   at its original state and result, or the target proved independently. *)
Ltac relation_member edge fuel :=
  lazymatch fuel with
  | S ?k =>
    first [solve [exact edge] |
      hnf; lazymatch goal with
      | |- @eq _ _ _ => reflexivity
      | |- exists _ : nat, _ =>
          lazymatch goal with |- context [Init.Nat.iter _ _ _] =>
            exists 8%nat; relation_member edge k end
      | |- exists _ : unit, _ => exists tt; relation_member edge k
      | |- exists _, _ => eexists; relation_member edge k
      | |- _ /\ _ => split; relation_member edge k
      | |- _ \/ _ => first [solve [left; relation_member edge k] | right; relation_member edge k]
      | _ => solve [exact I | assumption | discriminate | lia]
      end]
  end.
Ltac construct_observation :=
  let r := fresh in let t := fresh in let edge := fresh in
  first [exists tt; split; [exact I|] | eexists; split; [solve [reflexivity | eassumption]|]];
  intros r t edge; relation_member edge 96%nat.
(* A return can supply a concrete pair of equalities or a continuation
   waiting for evidence of the preceding run. In both cases discharge
   the missing premise at the observed state. *)
Ltac image_unfold edge := fail.
Ltac image_observe :=
  lazymatch goal with |- MonadLib.StateRelMonad.safeexec_lib.safeExec _ _ _ =>
    let r := fresh in let t := fresh in let edge := fresh in
    exists tt; split; [exact I | intros r t edge;
      first [solve [eapply edge; rel_run 96%nat]
            | solve [destruct edge; subst; rel_run 96%nat]
            | image_unfold edge]]
  end.
Ltac image_cut :=
 let check tt :=
   intros;
   lazymatch goal with
   | |- ?p |-- ?q =>
       let h := fresh in let F := fresh in intros h F;
       repeat lazymatch goal with
       | |- naive_C_Rules.andp _ _ h => split
       | |- naive_C_Rules.coq_prop ?P h => change P; first [assumption | reflexivity | call_image | image_observe]
       | |- _ h => first [exact F | exact (proj2 F)]
       end
   end in
 first [solve [right; check tt] | solve [left; check tt] | check tt].
Ltac image_step := fail.
Ltac entry_fact ::= first [
  solve [lazymatch goal with
         | |- MonadLib.StateRelMonad.safeexec_lib.safeExec _ _ ?X =>
              first [solve [call_image] | lazymatch X with
                | MonadLib.StateRelMonad.safeexec_lib.result_state _ _ =>
                    first [solve [image_step] | construct_observation]
                | _ => first [solve [construct_observation] | image_step]
              end]
         end]
  | entry_leaf].
"""


def bound_post_program(
    roots, final, bindings, sizes, *, imported="", returned=None, check_return=True,
    guided=False, raw=b"", batch_seconds=None, entry=None, namespace="", refolds=(), manifest=None,
):
    """Recover witnesses from the original VC or propose terms from concrete cells."""
    from .auto_finite_views import finite_views, try_finite
    from .auto_post_views import size_checks, witness_tactic
    from .auto_root_witnesses import propose_bodies, pure_projection, root_bodies
    from .auto_spatial_folding import frame_rules, with_frame

    facts = "".join(f"pose proof {identity}. " for identity, _, _ in sizes.values())
    tactics = (
        size_checks(sizes)
        + _matcher()
        + witness_tactic(final, bindings)
        + r"""
(* Try all alternatives with a single assignment before enumerating
   witnesses within one branch. Every scalar must have a typed source. *)
Ltac read_observed m mem :=
  lazymatch goal with
  | |- @naive_C_Rules.exp Z ?k m =>
    let cells := type of mem in
    scalar_slot cells k ltac:(fun v => exists v; read_observed m mem)
  | |- @naive_C_Rules.exp ?T _ m =>
    let w := constr:(ltac:(solve [constructor 1]) : T) in
    is_ground w; exists w; read_observed m mem
  | _ => match_entry m mem
  end.
Ltac bound_arm visit :=
  lazymatch goal with
  | |- _ \/ _ => first [solve [left; bound_arm visit] | right; bound_arm visit]
  | |- naive_C_Rules.derivable1 _ _ =>
    normalize_context;
    let m := fresh "state" in let mem := fresh "cells" in intros m mem;
    visit m mem
  | |- forall _, _ => intro; bound_arm visit
  end.
Ltac bound_post :=
  let direct m mem :=
    lazymatch goal with
    | |- @naive_C_Rules.exp _ _ m => read_observed m mem
    end in
  let search m mem := observed_views m mem 3%nat in
  first [solve [lazymatch goal with
         | |- _ \/ _ => timeout 2 (bound_arm direct)
         end] | bound_arm search].
"""
    )
    from .auto_observed import observed_tactics
    from .auto_symbolic import SYMBOLIC

    tactics += observed_tactics(final, bindings, returned, _store_symbols())
    tactics += SYMBOLIC + imported + frame_rules(raw)
    from .auto_decide import _last_attempt, fair_search, proof_search

    # The left-hand heap of a local entailment is also a source of
    # witnesses. Its own cells may differ from both ends of the trace.
    inspect = guided or any(marker in raw for marker in (b"TT", b"EX ", b"naive_C_Rules.truep", b"|->"))
    bodies = root_bodies(raw, roots) if inspect else {}
    state_library = b"MonadLib.StateRelMonad.safeexec_lib.result_state" in raw
    images = {
        r for r, b in bodies.items()
        if state_library and re.search(r"\bsafeExec\b", b.partition("|--")[2])
    }
    if images:
        tactics += _CALL_IMAGES
        if "Ltac graph_equations " in imported:
            tactics += r"""
(* Factor a positive recursive run through the given continuation.
   Use the checked fixed-point equation, then synthesize only the
   missing prefix. The suffix must be convertible to the observed run. *)
Ltac image_unfold ::= fun edge =>
 let use law :=
   lazymatch type of law with
   | ?rel ?f (?body ?g) =>
     constr_eq f g;
     lazymatch goal with |- f ?x ?s ?r ?t =>
       apply (proj2 (law x s r t)); eexists; exists tt;
       split; [rel_run 96%nat | exact edge]
     end
   end in cbv beta; graph_equations use.
"""
        via = [
            f"solve [{step} ltac:(solve [call_image])]"
            for step in ("apply_visible", "graph_source") if f"Ltac {step} " in imported
        ]
        if via:
            tactics += "\nLtac image_step ::= first [" + " | ".join(via) + "].\n"
    finite_tactics, finite = finite_views(raw, roots, bodies)
    tactics += finite_tactics
    local = {
        root for root, body in bodies.items()
        if "EX " in body and "|->" in body and "|--" in body
    }
    from .auto_word_constraints import TACTICS as word_tactics, eligible as word_goal

    words = {root for root, body in bodies.items() if word_goal(body)}
    from .auto_indexed import proposals as index_proposals

    indexed_rules, indexed = index_proposals(bodies, imported)
    from .auto_assignment import advancing, applicable

    # Backward application only needs the selected premises and the
    # disjunction chooser. A forward induction rule may be unavailable.
    mixed = {r for r, body in bodies.items() if applicable(body)}
    assignments = mixed if "Ltac forward_chain " in imported else set()
    advancing_roots = set()
    if "Ltac choose_aligned " in imported and "Ltac rewrite_visible " in imported:
        advancing_roots = {r for r in mixed if advancing(bodies[r])}
    shared_frame = assignments or indexed or advancing_roots
    # An entry cut already has a successful binding. Keep its direct
    # matcher ahead of searches that re-enumerate the same partition.
    observed = {r for r, body in bodies.items() if _cell_fold(body)} - set(refolds)
    refolds = set(refolds) | observed
    support = ""
    needs_exit = guided or local or words or assignments
    if observed or needs_exit or shared_frame:
        from .auto_exit import SUPPORT, exit_tactics

        support = SUPPORT
        tactics += _RESOURCES.replace("STORES", _store_symbols())
        if guided or observed:
            tactics += _ENTRY_RESOURCE
    if needs_exit:
        # A block of more than 64 cells contains at least 64 joins.
        # Avoid elaborating the induction proof for every short query.
        tactics += exit_tactics(_store_symbols(), large_block=not raw or raw.count(b"**") >= 64)
        if guided and check_return and entry:
            from .auto_exit_rows import proposals

            tactics += proposals(entry, bindings)
        tactics += r"""
(* Collapse only slices with proved full extent before checking whether
   permutation and order determine a symbolic output. *)
Ltac ordered_context ::=
  try match goal with
  | _ : Coq.Sorting.Permutation.Permutation _ _ |- _ =>
    repeat match goal with
    | L : ?n = Zlength ?xs, H : context [sublist 0 ?n ?xs] |- _ =>
        let E := fresh in
        assert (E : sublist 0 n xs = xs) by (apply sublist_self; exact L);
        rewrite E in *; clear E
    end;
    normalize_order
  end.
Ltac exit_match ::= first [reflexivity | solve [checked_stream] | solve [checked_range]
                          | solve [exit_descending] | solve [apply tespec_suffix; consume_cells]].
"""
    if observed:
        if not needs_exit:
            from .auto_cell_permutation import CELL_PERMUTATION

            tactics += CELL_PERMUTATION
        tactics += "\nLtac permute_observed ::= exit_permute.\n"
    if words:
        tactics += word_tactics
    cuts = {}
    if guided or local:
        from .auto_path_guards import projections

        definitions, cuts = projections(bodies)
        tactics += definitions
    folds = set()
    if local and not guided:
        from .auto_spatial_search import SPATIAL_SEARCH, can_bind_fold

        folds = {root for root in local if can_bind_fold(bodies[root])}
        if folds:
            tactics += SPATIAL_SEARCH
    schedule = dict(
        structural=True, imported=imported, observed=check_return, symbolic=True, guided=guided,
        roots=roots, batch_seconds=batch_seconds,
    )
    proof = proof_search(**schedule)
    refold = proof_search(**schedule, prefer_cells=True) if refolds else None
    candidates = propose_bodies(bodies)
    from .auto_interval_views import intervals, OBSERVED_FACTS

    interval_rules, interval_roots = intervals(bodies)
    if interval_rules and "Ltac imported_step " not in imported:
        tactics += "\nLtac imported_step := fail.\n"
    tactics += interval_rules
    if candidates and "Ltac apply_visible " in imported:
        tactics += OBSERVED_FACTS
    if candidates and not guided:
        tactics += r"""
(* Preserve matching opaque resources across a swap before expanding definitions. *)
Ltac entry_resource ::=
  first [solve [forget_contents]
        | solve [eapply derivable1_trans; [apply derivable1_sepcon_comm | forget_contents]]
        | fold_observed_cells].
"""
    instances = {}
    quotients = {r for r, body in bodies.items() if "÷" in body or "Z.quot " in body}
    if quotients or (batch_seconds is not None and len(bodies) >= 3):
        from .auto_parametric import TACTICS, proposals as family_proposals

        definitions, instances = family_proposals(bodies, namespace)
        if instances or quotients:
            tactics += TACTICS + definitions
    if shared_frame:
        from .auto_assignment import ASSIGNMENT, FRAME_CHECK, PREMISES
        from .auto_spatial_search import SPATIAL_MATCH

        if not folds:
            tactics += SPATIAL_MATCH
        quotient = "tespec_symbolic_quot; lia" if quotients else "fail"
        tactics += ASSIGNMENT.replace("ASSIGN_QUOTIENT", quotient) if assignments else FRAME_CHECK
        if advancing_roots:
            tactics += PREMISES
        tactics += indexed_rules
    from . import auto_segments, auto_transitions

    segments = {r for r in local if auto_segments.eligible(bodies[r])}
    # A fully instantiated split can require exactly the same typed
    # cell conversion as an existential segment. Reuse that proof only
    # where the batch already supplies the spatial tactics.
    closed_segments = {
        r for r, b in bodies.items()
        if needs_exit and "EX " not in b and auto_segments.eligible(b, require_witness=False)
    }
    states = bool(assignments) and "Ltac transition_steps " in imported
    transitions, packages = set(), {}
    if states:
        transitions = {r for r, b in bodies.items() if auto_transitions.eligible(b)}
        tactics += auto_transitions.TRANSITIONS
    if segments or closed_segments:
        from .auto_segment_guards import segment_guards

        if not shared_frame:
            from .auto_assignment import WITNESS_CHECK
            from .auto_imported_facts import OPEN_WITNESSES

            if "Ltac open_witnesses " not in imported:
                tactics += OPEN_WITNESSES
            tactics += WITNESS_CHECK
        tactics += auto_segments.tactics() + segment_guards(
            states, closed="Ltac guard_closed " in imported
        )
        if states:
            extra, packages = auto_segments.packages(roots, bodies, segments, namespace, facts)
            tactics += extra
    paths = set()
    if shared_frame and images and "Ltac graph_equations " in imported:
        paths = {r for r in (images & local) - segments if "TT && emp" not in bodies[r]}
        if paths:
            from .auto_transitions import PATHS

            tactics += PATHS
    observations = {}
    if instances and (guided or local):
        from .auto_path_guards import observations_first

        # A family in the batch enables a generic attempt even on unrelated
        # goals. Do not let it consume a closed test's entire root budget.
        others = bodies.keys() - instances.keys() - quotients
        extra, observations, cuts = observations_first(bodies, others, cuts)
        tactics += extra
    alternatives = {}
    if shared_frame and "Ltac derived_scalar " in imported:
        from .auto_domain_steps import expand

        extra, alternatives = expand(bodies)
        if alternatives:
            tactics += extra
    reuse = {}
    if batch_seconds is not None and len(roots) > 1:
        if (shared_frame and b"||" in raw and "Ltac apply_visible " in imported
                and "Ltac open_conjunctions_to " in imported):
            from .auto_branches import proposals as branch_proposals

            extra, reuse = branch_proposals(bodies, namespace)
            tactics += extra
        seen = {}
        for i, root in enumerate(roots):
            if body := bodies.get(root):
                previous = seen.setdefault(body, i)
                if previous != i:
                    reuse[root] = f"exact checked_{previous}"
    from .auto_array_views import proposals as array_views, readback

    reading = set()
    if _last_attempt.get() and b"Import naive_C_Rules." in raw:
        rule, reading = readback(bodies, _store_symbols())
        tactics += rule
    from .auto_products import proposals as product_views

    extra, products = product_views(manifest, bodies, sizes, _TACTICS)
    tactics += extra
    extra, replay = array_views(manifest, bodies, sizes, _TACTICS)
    tactics += extra
    lemmas = []
    for i, root in enumerate(roots):
        search = refold if root in refolds else proof
        if pure_projection(bodies.get(root, "")):
            # Check the original proposition before spatial normalization
            # can introduce extensionality for an unchanged empty heap.
            search = f"first [solve [timeout 1 original] | {search}]"
        if root in local and not guided:
            search = f"first [solve [timeout 4 guided_return] | {search}]"
        direct = None
        for selection, count, branch, choices in reversed(candidates.get(root, ())):
            steps = " ".join(_witness_attempt(ws) for ws in choices).rstrip(" |")
            if 0 < len(steps) <= 32768:
                arm = f"{selection}; " if selection else ""
                if count:
                    arm += f"do {count} intro; normalize_context; "
                select = f"{branch}; " if branch else ""
                enter = (f"{arm}let m := fresh in let mem := fresh in "
                         f"intros m mem; {select}")
                attempt = f"{enter}first [{steps}]"
                search = f"first [solve [timeout 4 ({attempt})] | {search}]"
                # Inversion already ranked these assignments using this
                # branch's equations and slots. Spend one attempt on the
                # leading tuple before asking the fold to rediscover it.
                if root in folds and (terms := _witness_terms(choices[0])):
                    direct = f"{enter}exists {terms}; unshelve (local_check m mem)"
        if root in folds:
            search = f"first [solve [timeout 2 (unshelve local_entailment)] | {search}]"
        if root in finite:
            search = try_finite(search)
        if root in cuts:
            search = f"first [solve [{cuts[root]}] | {search}]"
        search = with_frame(search, bodies.get(root, ""), imported)
        if root in words:
            search = f"first [solve [timeout 3 finite_words] | {search}]"
        if instances or root in quotients or (quotients and root in local):
            arm = "left; " if r"\/" in bodies.get(root, "") else ""
            fallback = "tespec_symbolic_prove" if root in quotients else "tespec_instance"
            proposal = instances.get(root, arm + fallback)
            attempt = f"solve [timeout 1 ({proposal})]"
            search = f"first [{attempt} | {search}]"
        if "Ltac fold_preimage" in imported and "EX " in bodies.get(root, ""):
            search = ("first [solve [timeout 3 fold_preimage] | solve [timeout 3 seed_model] | "
                      + search + "]")
        if root in observations:
            search = f"first [solve [{observations[root]}] | {search}]"
        if root in interval_roots:
            search = f"first [solve [timeout 2 interval_views] | {search}]"
        if root in assignments:
            # A path exclusion can discharge the entire entailment without
            # constructing a tuple. Preserve that search and its time share.
            proposal = "solve [timeout 2 (unshelve assign_resources)]"
            if root in cuts:
                search = f"first [{search} | {proposal}]"
            else:
                search = f"first [{proposal} | {search}]"
        # Guard projection can consume the first slice before relational
        # assignment even starts. Rotate candidates on the last funded pass.
        indexed_first = root in indexed and _last_attempt.get()
        if root in indexed and not indexed_first:
            search = f"first [solve [timeout 1 (unshelve assign_indexed)] | {search}]"
        if root in transitions:
            search = f"first [solve [timeout 2 (unshelve transition_search)] | {search}]"
        if root in segments and not packages:
            offer = "solve [timeout 1 (unshelve segment_assignment)]"
            # A specialized observation can prove the whole return. Keep
            # this cheap route ahead of a fresh expansion of the same heap.
            if guided or root in cuts or root in transitions:
                search = f"first [{search} | {offer}]"
            else:
                search = f"first [{offer} | {search}]"
        if root in advancing_roots:
            search = f"first [solve [timeout 1 (unshelve assign_premises)] | {search}]"
        if direct:
            search = f"first [solve [timeout 1 ({direct})] | {search}]"
        preferred = ""
        if root in alternatives and root not in reuse:
            from .auto_fibers import eligible as cancelled

            if cancelled(bodies[root]):
                # Existing cancellation handles a pure tail before projecting
                # more facts. A residual heap needs a joint assignment first.
                search = f"first [solve [timeout 1 ({alternatives[root]})] | {search}]"
            else:
                preferred = alternatives[root]
        if root in images and root not in local:
            # Check the proposed relation before searching for alternative witnesses.
            search = f"first [solve [timeout 1 bound_post] | {search}]"
        for enabled, tactic in (
            # An unchanged heap can discharge a pure image guard directly.
            (root in images and "TT && emp" in bodies[root], "image_cut"),
            (indexed_first, "unshelve assign_indexed"),
            (root in replay, "array_replay"),
            (root in closed_segments, "unshelve segment_assignment"),
            (root in reading, "unshelve reconstruct_rows"),
            (root in products, "unshelve product_replay"),
            (root in paths, "unshelve image_path"),
        ):
            if enabled:
                preferred = f"first [solve [{tactic}] | {preferred}]" if preferred else tactic
        # A projection has already paid for reconstruction. Never spend
        # the remaining root budget rediscovering its cells first.
        if packages and root in segments:
            link = packages.get(root, "unshelve segment_assignment")
            preferred = link if not preferred else f"first [solve [{link}] | {preferred}]"
        search = fair_search(
            search, roots, batch_seconds, body=bodies.get(root, ""),
            imported=imported, preferred=preferred,
            preferred_seconds=2 if root in replay or root in reading else 1,
        )
        if root in reuse:
            search = f"first [solve [{reuse[root]}] | {search}]"
        lemmas.append(f"Lemma checked_{i} : {root}.\nProof. unfold {root}. {facts}{search}. Qed.\n")
    return support + _audited_program(_TACTICS + tactics, lemmas, len(roots), extra_names=sizes)


def _global_fields(case, memory):
    """Keep the original symbolic global address in the heap lemma.

    Resolve field offsets from the frontend layout. Replay uses the C
    lvalue and must independently reproduce every pinned numeric address.
    """
    if not memory.lvalues:
        return {}
    source = Path(case["generated_source"]).read_text()
    goal = Path(case["vc"]["files"]["goal"]).read_text()
    result, bases = {}, {}
    for address, name in memory.lvalues.items():
        var, field = name.split(".")
        tags = re.findall(rf"\bstruct\s+(\w+)\s+{var}\s*;", source)
        symbols = set(re.findall(rf'&\(\s*"({var}_spec_[0-9]+)"\s*\)', goal))
        require(len(tags) == len(symbols) == 1, "ambiguous_global_object")
        fields = [
            f
            for r in case["target_layout"]["aggregates"]
            if r["name"] == tags[0] and r["kind"] == "struct" and r["defined"]
            for f in r["fields"]
            if f["name"] == field and f["computational"]
        ]
        require(len(fields) == 1, "ambiguous_global_field")
        offset = fields[0]["offset"]
        require(
            bases.setdefault(var, address - offset) == address - offset,
            "inconsistent_global_addresses",
        )
        result[address] = f'(( &( "{symbols.pop()}" ) ) + {offset})'
    return result


def _finite_data(value):
    """Only structural values can bound an eager unfold. Rocq terms can
    denote functions even when the term itself contains no free variable.
    """
    if isinstance(value, list):
        return all(_finite_data(x) for x in value)
    if isinstance(value, dict):
        return set(value) == {"ctor", "args"} and _finite_data(value["args"])
    return type(value) in (int, bool)


def _cell_assertion(address, ctype, value, *, checks=None):
    """Preserve exact floating storage, including the sign bit of zero."""
    width = {"float": 32, "double": 64}.get(ctype)
    require(width or ctype in _STORES, f"unsupported_entry_cell:{ctype}")
    store = "store_" + (ctype if width else _STORES[ctype])
    if value is None:
        return f"(naive_C_Rules.undef_{store} ({address}))"
    if width:
        require(
            isinstance(value, str)
            and re.fullmatch(rf"fp{width}:0x[0-9a-f]{{{width // 4}}}", value),
            "invalid_floating_cell",
        )
        word = int(value.split(":")[1], 16)
        value = f"fp{width}_of_bits {word}"
        if checks is not None:
            from .ieee_witness import finite_term

            if term := finite_term(width, word):
                value = term
                check = (
                    f"Goal SimpleC.SL.FloatLib.bits_of_fp{width} {value} = {word}. "
                    "Proof. vm_compute; reflexivity. Qed.\n"
                )
                checks[check] = None
    else:
        require(type(value) is int, "non_integer_cell")
    return f"(naive_C_Rules.{store} ({address}) ({value}))"


# Derive a finite inductive cover for a pair of indices. Exhausting fuel,
# an open successor or an unprovable state abandons this candidate.
_FINITE_COVER = r"""
Fixpoint tespec_states_cover {A B: Type} (seen : list (A * B)) (x : A) (y : B) : Prop :=
  match seen with
  | nil => False
  | (a,b) :: rest => (x = a /\ y = b) \/ tespec_states_cover rest x y
  end.
Ltac expose_states :=
  repeat match goal with
  | H : tespec_states_cover _ _ _ |- _ => cbn [tespec_states_cover] in H
  | H : _ \/ _ |- _ => destruct H
  | H : _ /\ _ |- _ => destruct H
  | H : ?x = _ |- _ => is_var x; subst x
  end.
Ltac contains_state := first [left;split;reflexivity |right; contains_state].
Ltac check_state :=
  first [contradiction | solve [cbn [tespec_states_cover]; contains_state]
        | solve [vm_compute in *;
            first [discriminate | contradiction
                  | match goal with H : ?n <> ?n |- _ => exfalso; exact (H eq_refl) end
                  | contains_state]]].
Ltac state_loop deriv x y A B seen fuel :=
  (* One induction step proposes a missing ground pair. The implication
     used to explore the constructors is discarded before proving closure. *)
  let candidate := open_constr:(_ : (A * B)%type) in
  let candidate := (eval cbv beta in candidate) in
  let probe := fresh in let weaken := fresh in
  assert (probe : (forall a b, tespec_states_cover seen a b) -> tespec_states_cover seen x y) by
    (intro weaken; clear - weaken deriv; induction deriv; expose_states;
      first [solve [clear weaken; check_state]
            | lazymatch goal with |- tespec_states_cover _ ?x1 ?y1 =>
                tryif is_evar candidate then
                   (let v := eval vm_compute in (x1,y1) in is_ground v; unify candidate v)
                else idtac; apply weaken
              end]);
  clear probe;
  tryif is_evar candidate then
    (unify candidate (x,y);
     let C := fresh in assert (C : tespec_states_cover seen x y) by
        (induction deriv; expose_states; check_state);
     clear deriv; expose_states; first [contradiction | solve [vm_compute; intuition discriminate]])
  else
    (lazymatch fuel with
    | O => fail
    | S ?n => let candidate := (eval cbv beta in candidate) in let next := constr:((candidate :: seen)%list) in
              state_loop deriv x y A B next n
    end).
Ltac explore_states :=
  let x := fresh in let y := fresh in let deriv := fresh in
  intros x y; hnf; intro deriv; clear - deriv;
  let A := type of x in let B := type of y in
  let empty := constr:(@nil (A * B)%type) in
  state_loop deriv x y A B empty 12%nat.
Ltac finite_invariants :=
  hnf;
  lazymatch goal with
  | |- _ /\ _ => split; finite_invariants
  | |- forall (_ : _), forall (_ : _), _ => explore_states
  | |- _ => solve [vm_compute; intuition discriminate]
  end.
"""


def _program(roots, memory, sizes, *, addresses=None, finite=True, extended=False,
             bound_witnesses=()):
    (root,) = roots
    cells = []
    checks = {}
    # A table of addresses usually precedes the resources reached through
    # those addresses. This orders proof search only, never the C memory.
    for address, (ctype, value) in sorted(
        memory.cells.items(), key=lambda slot: (finite and slot[1][0] != "void*", slot[0])
    ):
        require(type(address) is int, "non_integer_cell")
        address = (addresses or {}).get(address, address)
        cells.append(_cell_assertion(address, ctype, value, checks=checks))
    # Array predicates unfold to a right-associated chain.
    heap = (
        "("
        + (
            " ** (".join(cells) + ")" * (len(cells) - 1)
            if cells
            else "naive_C_Rules.emp"
        )
        + ")"
    )
    facts = "".join(
        f'(sizeof_front_end_type (FET_alias "{name}"%string) = {size}) -> '
        for name, size in sizes.items()
    )
    witnesses = _witness_terms(bound_witnesses)
    require(not bound_witnesses or witnesses, "unsupported_entry_witnesses")
    lemma = (
        _ENTRY.replace("BIND ", f"exists {witnesses}; " if witnesses else "")
        .replace("THE_HEAP", heap)
        .replace("INTRO", "intro; " * len(sizes))
        .replace("THE_ROOT", root)
        .replace("FACTS", facts)
    )
    values = [
        f"({value})"
        for _, (ty, value) in sorted(memory.cells.items())
        if ty == "int" and value is not None
    ]
    tactics = _TACTICS + "".join(checks) + _matcher(
        values, witnesses=memory.local_witnesses, floating=bool(checks)
    )
    if not finite:
        return _audited_program(tactics, [lemma], 1)
    from .auto_entry_decide import GROUND_REFUTATION

    tactics += _RESOURCES.replace("STORES", _store_symbols()) + _ENTRY_RESOURCE
    # Extend only the entry checker. Return matching can still have unfilled
    # witnesses, which must not be committed by the closed entry solver.
    tactics += "\nLtac entry_fact ::= resource_fact.\n"
    tactics += "\nLtac refute_ground_atom H := fail.\n" + GROUND_REFUTATION + _ENTRY_GUARDS
    support = "GroundIntervals GroundRelations"
    if extended:
        support += " OutputWitnesses"
        tactics += _FINITE_COVER
        tactics += ("\nLtac extra_guard ::= first [solve [timeout 2 prove_observation] "
                    "| solve [timeout 2 finite_invariants]].\n")
    return f"\nRequire Import {support}.\n" + _audited_program(tactics, [lemma], 1)


def has_logic_inputs(case):
    return any(
        isinstance(x, dict) and "rocq" in x for x in case.get("bindings", {}).values()
    )


def _closed_terms(case):
    """Elaborate values outside the scope of the With and C binders.
    Use QCP's actual Rocq types, including its names for type constructors.
    """
    if not has_logic_inputs(case):
        return ""
    vc = case["vc"]
    raw = frozen_bytes(vc["files"]["goal"], vc["immutable_sha256"]["goal"]).decode()
    checks = []
    for name, item in case["bindings"].items():
        if not isinstance(item, dict) or "rocq" not in item:
            continue
        term = item["rocq"].strip()
        types = set(
            re.findall(rf"(?m)^exists\s+\({re.escape(name)}:\s*(.+)\)\s*,", raw)
        )
        require(len(types) == 1 and term in raw, "missing_logic_input")
        checks.append(
            f"Goal True. let t := constr:(({term}) : {types.pop()}) in "
            "is_ground t; exact I. Qed.\n"
        )
    return "".join(checks)


def check_logic_inputs(case, timeout_ms):
    """Native execution only sees opaque constants. Check their printed
    equations in the original namespace before reporting a concrete test.
    A matched heap already has this check in its original entry proof.
    """
    if (
        not has_logic_inputs(case)
        or not case.get("instance", {}).get("entry_branch")
        or case.get("entry_match", {}).get("status") == "MATCHED"
    ):
        return
    from .auto_original_arm import _compile_original

    try:
        vc = case["vc"]
        digest = vc["immutable_sha256"]["goal"]
        raw = frozen_bytes(vc["files"]["goal"], digest)
        _compile_original(
            vc,
            case.get("auto_guard_recheck"),
            raw,
            _closed_terms(case),
            time.monotonic() + timeout_ms / 1000,
        )
        case["logic_input_check"] = {"status": "checked", "goal_sha256": digest}
    except (
        OSError,
        ValueError,
        JobError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
    ) as error:
        check = case["logic_input_check"] = {"status": "unknown"}
        record_inconclusive(check, error)
        case.update(
            status="UNKNOWN",
            overall="UNKNOWN",
            satisfied=None,
            test_result="UNKNOWN",
            reason="unchecked_logic_input",
            precondition_result="UNKNOWN",
        )
        case["phases"]["precondition"] = "UNKNOWN"
        # Keep the raw execution for diagnostics, but exclude this case
        # from the admitted execution and automatic proof queues.
        case["instance"] = dict(case["instance"], complete=False)
        if "entry_confirmed" in case["instance"]:
            case["instance"]["entry_confirmed"] = False


def _eligible(case):
    return (
        case.get("status") == "UNKNOWN"
        and case.get("reason") == "concrete_entry_unavailable"
        and case.get("precondition_result") == "UNKNOWN"
        and not case.get("executor_error")
        and case.get("instance", {}).get("entry_branch") == 0
        and len(case.get("preconditions", [])) == 1
        and case["preconditions"][0]["status"] == "UNKNOWN"
    )


def _check(case, memory, deadline, *, bound_witnesses=(), probe=True):
    layout = case["target_layout"]
    sizes = _layout_sizes(layout)
    require(memory.bits == layout["architecture_bits"], "inconsistent_address_width")
    root = case["preconditions"][0]["goal"]
    record = {"check_mode": "exact", "layout": layout, "vc": {"proof_roots": [root]}}
    addresses = _global_fields(case, memory)
    terms = _closed_terms(case)
    finite = all(_finite_data(value) for value in case.get("bindings", {}).values())

    # Each arm classifies the preflight transcript independently. A blocked
    # statement never produces an entry proof.
    if probe and _eligible(case):
        preflight(case, record, deadline)

    @admission()
    def prove(extended):
        return check_original_decision(
            case,
            record,
            deadline,
            lambda roots: terms + _program(
                roots, memory, sizes, addresses=addresses, finite=finite, extended=extended,
                bound_witnesses=bound_witnesses,
            ),
        )

    try:
        proof = prove(False)
    except subprocess.CalledProcessError as error:
        # A tactic marker can only schedule another proof of the same root.
        # A failed spatial match alone never loads the larger arithmetic library.
        if not finite or b"TESPEC_OPEN_GUARD" not in (error.stdout or b"").splitlines():
            raise
        proof = prove(True)
    if scope := case.get("entry_scope"):
        resolved = proof["compiler"].get("resolved_symbols", {})
        require(
            all(resolved.get(name) == [order[-1]] for name, order in scope.items()),
            "ambiguous_predicate_reference",
        )
        proof["entry_scope"] = scope
    return {
        "proof": proof,
        "layout_premises": sizes,
        "target_layout_sha256": target_layout_digest(layout),
        "original_manifest": case["vc"]["manifest"],
        "original_source": case["generated_source"],
        "original_source_sha256": case["generated_source_sha256"],
    }


def _validate_dependencies(original, result, *, check_imports=False):
    if check_imports or original.get("entry_scope"):
        # Matching the dependency set alone does not preserve shadowing.
        def imports(case):
            vc = case["vc"]
            raw = frozen_bytes(vc["files"]["goal"], vc["immutable_sha256"]["goal"])
            return _coq_required_modules(raw.decode())

        require(imports(original) == imports(result), "changed_entry_import_order")

    def inventory(case, group):
        return {
            (d["module"], d["sha256"], d.get("compiled_sha256"))
            for d in case["vc"][group]
        }

    for key in (
        "coq_dependencies",
        "generated_coq_dependencies",
        "runtime_dependencies",
    ):
        require(
            inventory(original, key) == inventory(result, key),
            "changed_entry_dependencies",
        )


def _validate_run(original, result, memory, *, check_imports=False):
    require(
        result.get("status") != "ERROR" and "generated_source_sha256" in result,
        result.get("reason", "replay_error"),
    )
    for case in (original, result):
        require(
            _sha256(Path(case["generated_source"])) == case["generated_source_sha256"],
            "changed_entry_source",
        )
    for key in ("target_layout", "arguments", "bindings", "type_bindings", "spec"):
        require(original[key] == result[key], "changed_entry_context")
    require(original.get("externals") == result.get("externals"), "changed_entry_context")
    _validate_dependencies(original, result, check_imports=check_imports)
    require(
        result["precondition_result"] == "SAT"
        and result["instance"]["entry_branch"]
        and (admitted_instance(result) or result["status"] in {"UNKNOWN", "CRASH"})
        and memory.matches(result["instance"]["initial_memory"]),
        "unconfirmed_execution",
    )


def _admit(original, pending, timeout_ms, *, law_hints=None):
    execute, folder, initial, alternatives = pending
    deadline = time.monotonic() + timeout_ms / 1000
    attempts = []
    # Scoped resolution is evidence for this fixed input and its original VC.
    if original.get("entry_scope"):
        alternatives = []
    for index, candidate in enumerate([initial, *alternatives]):
        _, _, memory = candidate
        # A skipped view can leave a synthesized heap incomplete. For an
        # observed heap it only limits inference. The entire snapshot must
        # still entail the original entry and match the subsequent readback.
        if (
            memory is None
            or (memory.skipped and not memory.fixed)
            or time.monotonic() >= deadline
        ):
            continue
        attempt = {"candidate": index}
        attempts.append(attempt)
        try:
            case = (
                original
                if not index
                else execute(
                    candidate[0], folder / f"candidate-{index}", candidate=candidate
                )
            )
            # A different logical view of a recorded input may already
            # satisfy the native entry checker. Commit that view even if
            # the resulting execution fails or still has open obligations.
            if index and memory.fixed and case.get("precondition_result") == "SAT":
                require(
                    case.get("status") != "ERROR"
                    and case["instance"]["entry_branch"]
                    and memory.matches(case["instance"]["initial_memory"])
                    and initial[2].cells == memory.cells
                    and all(case[k] == original[k] for k in (
                        "arguments", "type_bindings", "spec", "target_layout"
                    ))
                    and case.get("externals") == original.get("externals"),
                    "changed_entry_context",
                )
                attempt["reason"] = "native_exact_bound_heap"
                return {**case, "entry_match": {"status": "MATCHED", "attempts": attempts}}
            require(_eligible(case), "not_an_unresolved_entry")
            owned = None
            try:
                attempt.update(_check(case, memory, deadline))
            except subprocess.CalledProcessError as error:
                # A failed match may reflect caller storage outside Require.
                # The footprint is a proposal. Prove the very same root on
                # that subheap before exposing any cells to the execution.
                search = case.get("memory_search", {})
                if (search.get("memory_scope") != "caller"
                        or b"TESPEC_OPEN_GUARD" in (error.stdout or b"").splitlines()
                        or (owned := memory.projected_footprint()) is None):
                    raise
                require(
                    search.get("plan") == memory.receipt()
                    and memory.from_binding(memory.bits, candidate[0].memory).snapshot()
                    == memory.snapshot(),
                    "changed_caller_memory",
                )
                record_inconclusive(attempt.setdefault("full_heap", {}), error)
                attempt.update(_check(case, owned, deadline, probe=False))
            # The first established Require commits the input. Never select
            # candidates according to the return value or the postcondition.
            result = execute(
                candidate[0], folder / "bound", candidate=candidate,
                replay_layout=case["target_layout"], replay_vc=case["vc"], replay_owned=owned,
            )
            attempt["execution_source"] = result.get("generated_source")
            if result.get("error"):
                attempt["execution_error"] = result["error"]
            if result.get("status") == "ERROR" and result.get("executor_error"):
                attempt["executor_error"] = result["executor_error"]
            _validate_run(case, result, owned or memory, check_imports=owned is not None)
            if owned is not None:
                frame = memory.check_frame(result["instance"])
                require(
                    result["memory_search"].get("caller_frame") == frame,
                    "changed_caller_frame",
                )
                attempt.update(owned_cells=owned.snapshot(), caller_frame=frame)
            attempt["reason"] = "exact_bound_heap"
            if result.get("execution_strategy") == "modular" and result.get("status") == "UNKNOWN":
                from .auto_entry_cut import retry_cut

                result = retry_cut(case, result, execute, folder, candidate, owned, attempt, deadline)
            result["entry_match"] = {"status": "MATCHED", "attempts": attempts}
            return result
        except StatementOutsidePolicy as error:
            # A later binding may even have a native match. Never transfer
            # this diagnosis to a different declaration or candidate.
            record_inconclusive(attempt, error)
            continue
        except (
            JobError,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            RecursionError,
            subprocess.SubprocessError,
        ) as error:
            record_inconclusive(attempt, error)
            if (
                "proof" in attempt
                or attempt["reason"] != "compiler_rejected"
                or "logical path" in attempt.get("compiler_message", "")
                or "several files in path" in attempt.get("compiler_message", "")
            ):
                break
    # A missing witness does not refute Require. When logical slots were
    # inferred, also refute the weaker query without their equalities.
    remaining = int((deadline - time.monotonic()) * 1000)
    generated = original.get("generated_inputs")
    if (
        remaining > 0
        and not any(a["candidate"] == 0 and "preflight" in a for a in attempts)
        and (generated == [] or (
            generated and original.get("memory_search", {}).get("fixed") is True
            and attempts and all(a.get("reason") == "compiler_rejected" for a in attempts)
        ))
        and not original.get("entry_scope")
        and not any("proof" in attempt for attempt in attempts)
    ):
        entry, = original["preconditions"]
        target = "proof_of_" + entry["goal"]
        if generated:
            from .auto_entry_domain import refute_input

            try:
                decision = refute_input(original, initial[2], deadline)
            except (JobError, OSError, ValueError, TypeError, KeyError,
                    RecursionError, subprocess.SubprocessError) as error:
                record_inconclusive(attempts[0].setdefault("domain", {}), error)
                decision = None
        else:
            from .auto_entry_decide import decide_entry

            decision = decide_entry(
                original, {target}, remaining,
                refute_ground=bool(original.get("memory_search", {}).get("fixed")),
            )
        if (decision and decision.get("status") == "UNSAT"
                and decision.get("certificate") == "KERNEL_CHECKED"
                and decision.get("targets") == [target]):
            return {
                **original,
                "entry_match": {"status": "REJECTED", "proof": decision, "attempts": attempts},
                "status": "INVALID", "overall": "INVALID",
                "reason": "input_violates_require" if generated else "bindings_violate_require",
                "test_result": None,
                "precondition_result": "UNSAT",
                "phases": {**original["phases"], "precondition": "UNSAT"},
                "preconditions": [{**entry, "status": "UNSAT", "proof": "auto-decide"}],
            }
    result = {**original, "entry_match": {"status": "UNKNOWN", "attempts": attempts}}
    if attempts and attempts[-1].get("proof", {}).get("certificate") == "KERNEL_CHECKED":
        # Require was proved for the proposed heap. Until the executor reads
        # that heap back we must not count an admission or a concrete test.
        reason = attempts[-1]["reason"]
        result["reason"] = ("execution_timeout_after_entry_proof"
                            if reason == "qcp_timeout" else "unconfirmed_entry_replay")
    elif attempts and "preflight" in attempts[0]:
        # Spend only the remaining admission time. An implication about an
        # imported law cannot be used as an unconditional entry refutation.
        from .auto_resource_laws import explain

        explain(original, attempts, deadline, hints=law_hints)
    return result


def admit_entries(native, pending, timeout_ms, output, *, credits=None):
    """Keep native artifacts intact, including their original resolved binds."""
    if not pending:
        return native
    results = []
    # Local to this arm and this job. Only the names of promising laws
    # cross input boundaries. Their applications are checked at each root.
    law_hints = {}
    for case in native["results"]:
        attempt = pending.get(case["id"])
        if callable(attempt):
            case = attempt(case, timeout=timeout_ms / 1000)
        elif attempt and _eligible(case):
            started = time.monotonic_ns()
            case = _admit(case, attempt, timeout_ms, law_hints=law_hints)
            # Charge all attempts, including the native readback. A match
            # established entirely by native execution creates no allowance.
            admission = case.get("entry_match", {})
            attempts = admission.get("attempts", ())
            proved = any(a.get("proof", {}).get("certificate") == "KERNEL_CHECKED" for a in attempts)
            if credits is not None and (proved or any("preflight" in a for a in attempts)):
                credits.charge(case["id"], "entry", 1, started,
                               earned=proved and admission["status"] == "MATCHED")
        results.append(case)
    report = {**native, "results": results, "summary": dict(native["summary"])}
    report["summary"]["concrete_executions"] = sum(
        case.get("instance", {}).get("complete") is True for case in results
    )
    report["resolved_binds"] = _write_resolved_binds(output, results)
    return report
