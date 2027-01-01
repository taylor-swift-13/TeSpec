"""Propose one universally quantified proof for repeated concrete obligations.

The source index only groups candidates. Rocq abstracts an actual proposition
with [pattern], proves its generalization and checks each specialization at its
original root. No text from a proposition is copied into a command.
"""

import re
from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class Family:
    representative: str
    value: str
    instances: tuple


def families(bodies):
    """Anti-unify one varying integer column and all of its repeated uses.

    A varying column is a vector across rows. Equal vectors denote the same
    parameter. Other columns remain fixed within each subgroup, so different
    control states can share a skeleton without sharing a proof.
    """
    shapes = defaultdict(list)
    for name, body in bodies.items():
        if not body or len(body) > 16384 or "|--" not in body:
            continue
        arm = body.partition(r"\/")[0]
        parts = re.split(r"(?<!\w)([0-9]{1,20})(?!\w)", arm)
        if 1 < len(parts) <= 513:
            shapes[tuple(parts[::2])].append((name, parts[1::2]))
    for rows in shapes.values():
        if len(rows) < 3:
            continue
        vectors = list(zip(*(args for _, args in rows)))
        column = max(vectors, key=lambda v: len(set(v)))
        if len(set(column)) < 3:
            continue
        fixed = [i for i, vector in enumerate(vectors) if vector != column]
        partitions = defaultdict(list)
        for (name, args), value in zip(rows, column):
            partitions[tuple(args[i] for i in fixed)].append((name, value))
        for other, group in partitions.items():
            if len({v for _, v in group}) < 3:
                continue
            # [pattern] abstracts every occurrence, so avoid selecting a
            # representative that also uses the numeral as a fixed argument.
            for root, value in group:
                if value not in other:
                    yield Family(root, value, tuple(group))
                    break


def compact(bodies, width):
    """Charge one search per family and reserve time for per-root audits."""
    saved = sum(len(f.instances) - 1 for f in families(bodies))
    return len(bodies) - saved + (len(bodies) + 15) // 16 <= width


def proposals(bodies, namespace=""):
    definitions, uses = [], {}
    for i, family in enumerate(families(bodies)):
        name = f"tespec_family_{i}"
        representative = namespace + family.representative
        definitions.append(
            f"Definition {name} := ltac:(first [tespec_family {representative} "
            f"{family.value}%Z | exact Coq.Init.Datatypes.tt]).\n"
        )
        for root, value in family.instances:
            left = "left; " if r"\/" in bodies[root] else ""
            uses[root] = (
                f"{left}exact ({name} {value}%Z "
                f"(proj1 (Z.leb_le 0 {value}) eq_refl))"
            )
    return "".join(definitions), uses


TACTICS = r"""
(* For a relation with computed indices, constructor unification can fail
   before its recursive premise determines the predecessor. Abstract a
   suffix of indices with fresh metavariables, derive a constructor image,
   then require kernel conversion back to the requested indices. *)
Ltac tespec_step :=
  let rec abstract_suffix f plug :=
    lazymatch f with
    | ?g ?x =>
      let T := type of x in let a := open_constr:(_ : T) in
      let continue p := let q := open_constr:(p a) in plug q in
      first [solve [continue g] | abstract_suffix g continue]
    end in
  let prove q :=
    let H := fresh in
    assert (H : q) by
      (econstructor; [ .. | constructor ]; cbn; try split; lia);
    exact H in
  lazymatch goal with |- ?G => abstract_suffix G prove end.
Ltac tespec_parts :=
  first [solve [reflexivity | assumption | contradiction | discriminate | lia]
        | lazymatch goal with
          | |- @ex _ _ => eexists; tespec_parts
          | |- _ /\ _ => split; tespec_parts
          | |- _ -> _ => intro; tespec_parts
          | _ => first [solve [constructor; lia]
                       | solve [tespec_step]
                       | solve [progress hnf; tespec_parts]]
          end].
Ltac tespec_instantiate m h :=
  lazymatch goal with
  | |- @naive_C_Rules.exp _ _ m => eexists; tespec_instantiate m h
  | |- naive_C_Rules.andp _ _ m => split; tespec_instantiate m h
  | |- naive_C_Rules.coq_prop ?P m =>
      change P;
      (* Leave the frame in the spatial goals. A ground proposition may
         compute without scanning any of the surrounding hypotheses. *)
      first [solve [tespec_parts] | solve [is_ground P; clear; observed_fact]
            | solve [observed_fact]]
  | _ => match_entry m h
  end.
Ltac tespec_instance :=
  intros; normalize_context;
  let a := fresh in let b := fresh in intros a b; tespec_instantiate a b.
Ltac tespec_generalize arm literal :=
  let t := eval pattern literal in arm in
  lazymatch t with
  | ?P _ =>
    let result := constr:(ltac:(cbv beta; solve [timeout 1 tespec_instance])
                           : forall z : Z, 0 <= z -> P z) in
    exact result
  end.
Ltac tespec_family root literal :=
  let t := eval unfold root in root in
  lazymatch t with
  | ?p \/ _ => tespec_generalize p literal
  | _ => tespec_generalize t literal
  end.
(* Derive interval facts about truncating division only where both
   inequalities are provable. Keep the original quotient in every VC. *)
Ltac tespec_symbolic_quot :=
  match goal with
  | |- context [Z.quot ?a ?b] =>
    let L := fresh in let U := fresh in
    assert (L : 0 <= Z.quot a b) by (apply Z.quot_pos; lia);
    assert (U : Z.quot a b < a) by
      (apply Z.quot_lt_upper_bound; nia)
  end.
(* A guarded universal can contradict an indexed constructor instance.
   Instantiate its quantified prefix and prove each premise in this path. *)
Ltac tespec_symbolic_refute :=
  let rec inst f :=
    let T := type of f in let s := eval hnf in T in
    lazymatch s with
    | ?P -> ?Q =>
      let H := fresh in assert (H : P) by tespec_parts;
      let r := open_constr:(f H) in inst r
    | forall x : ?A, _ =>
      let z := open_constr:(_ : A) in let r := open_constr:(f z) in inst r
    | _ => pose proof f; lia
    end in
  match goal with H : ?P -> _ |- _ => inst H end.
(* Both measures must be attained. Cross-instantiate their universal
   bounds and prove their scores equal before replacing a symbolic score.
   Zero is only a candidate whose full characterization must be proved. *)
Ltac tespec_symbolic_bound :=
  match goal with
  | H : ?f ?v |- _ =>
     is_var v; let T := type of v in constr_eq T Z;
     let q := type of H in let k := eval hnf in q in
     lazymatch k with
     | exists _, _ =>
       let E := fresh in assert (E : f 0) by observed_fact;
       let a := fresh in let b := fresh in let M := fresh in
       let Ha := fresh in let Hm := fresh in let Hb := fresh in let Hn := fresh in
       let Ea := fresh in let Eb := fresh in
       pose proof H as M; destruct M as [a [[Ha Hm] Ea]];
       destruct E as [b [[Hb Hn] Eb]];
       specialize (Hm b Hb); specialize (Hn a Ha);
       let e := fresh in assert (e : v = 0) by lia; subst v
     end
  end.
Ltac tespec_symbolic_prove :=
  intros; normalize_context; try tespec_symbolic_quot;
  first [solve [tespec_symbolic_refute] | solve [tespec_instance]
        | solve [tespec_symbolic_bound; tespec_instance]].
"""
