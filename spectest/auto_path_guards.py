"""Factor contradictory observations across paths.

The index only selects candidate implications. Each use needs either
the closed observation itself, or both the relation and the branch test
after rewriting by local equalities. The kernel checks every application.
"""

import re
from collections import defaultdict

from .auto_definitions import ID, split_operator, unparen
from .core import JobError
from .heap_encoding import Unsupported
from .rocq_predicates import _application_parts


def _project(body):
    arms = split_operator(body, r"\/")
    arm = unparen(arms[0] if arms else body)
    if not arm.startswith("forall "):
        return
    header, _ = split_operator(arm[7:], ",")
    env = {}
    for binder in _application_parts(header):
        name, ty = (s.strip() for s in unparen(binder).split(":", 1))
        if not re.fullmatch(ID, name) or name in env:
            return
        env[name] = unparen(ty)
    names = set(env)
    aliases, guards = {}, defaultdict(list)
    for name, clause in env.items():
        guard = re.fullmatch(rf"({ID}) (=|<>|<=|>=|<|>) (-?\d+)", clause)
        if guard and env.get(guard[1]) == "Z":
            guards[guard[1]].append((name, guard[2], guard[3]))
        alias = re.fullmatch(rf"({ID}) = ([\w @()]+)", clause, re.ASCII)
        if alias and alias[1] in names and not names.intersection(re.findall(ID, alias[2])):
            aliases[alias[1]] = (name, alias[2])
    if len(env) > 256:
        return
    ids = {v: f"tespec_arg_{i}" for i, v in enumerate(env)}
    arm_prefix = "left; " if arms else ""
    prefix = arm_prefix + "intros " + " ".join(ids.values()) + "; exfalso; "
    for hyp, rel in env.items():
        # The expression of a branch may already have a closed argument
        # vector. In this case the local test is the entire premise.
        if (re.fullmatch(rf"\({ID} [\w @()]+\) (?:=|<>) (?:{ID}|-?\d+)", rel, re.ASCII)
                and not names.intersection(re.findall(ID, rel))):
            yield (rel, None, None), arm_prefix + "intros; exfalso; ", "", "ltac:(assumption)"
        if not guards or not re.fullmatch(rf"{ID} [\w @()]+", rel, re.ASCII):
            continue
        args = _application_parts(rel)
        free = names.intersection(re.findall(ID, rel))
        for x in sorted(free & guards.keys()):
            others = free - {x}
            if x not in args or others - aliases.keys() or args[0] in names:
                continue
            changes = "".join(
                f"rewrite {ids[aliases[y][0]]} in {ids[hyp]}; " for y in sorted(others)
            )

            substitutions = {y: "(" + aliases[y][1] + ")" for y in others}
            substitutions[x] = "tespec_result"
            term = re.sub(ID, lambda m, terms=substitutions: terms.get(m[0], m[0]), rel)
            for h, op, value in guards[x]:
                yield (term, value, op), prefix, changes, f"{ids[x]} {ids[hyp]} {ids[h]}"


def _finite_observation(body):
    """Select pure conjunctions over explicit data independent of path binders."""
    lhs, _, rhs = body.partition(r"\/")[0].partition("|--")
    if "@cons" not in rhs and "@nil" not in rhs:
        return False
    if not all(re.fullmatch(r"\s*“[^”]*”[\s)]*", part) for part in rhs.split("&&")):
        return False
    variables = set(re.findall(r"\((\w+)\s*:", lhs))
    return variables.isdisjoint(re.findall(r"\w+", rhs))


_CLOSED_OBSERVATION = r"""
(* Prove the whole consequent without scanning the source heap. The
   syntactic filter is a hint; every atom must compute in isolation. *)
Ltac closed_observation :=
  try lazymatch goal with |- _ \/ _ => left end;
  intros;
  let s := fresh "state" in let h := fresh "cells" in intros s h; clear;
  let rec parts :=
    lazymatch goal with
    | |- naive_C_Rules.andp _ _ _ => split; parts
    | |- naive_C_Rules.coq_prop ?P _ => change P; is_ground P; finite_closure
    end in parts.
"""


_DIRECT = "timeout 3 prove_result_test"
_FINITE = "timeout 1 closed_observation"


def observations_first(bodies, candidates, cuts):
    """Prioritize a closed result over unrelated instance search in its batch."""
    early, rest = {}, dict(cuts)
    for root in candidates:
        if _finite_observation(bodies[root]):
            # The negative and quantified alternatives already have a
            # specialized proof. Move it without scheduling it twice.
            early[root] = rest.pop(root) if rest.get(root) == _DIRECT else _FINITE
    return (_CLOSED_OBSERVATION if _FINITE in early.values() else ""), early, rest


def projections(bodies):
    """Emit a proof once per common guard and retain all candidate uses."""
    index = defaultdict(list)
    direct = {}
    for name, body in bodies.items():
        if len(body) > 131072:
            continue
        # An observation recorded at the call itself has no path premises.
        # Prove it on the original root, even if no path repeats it.
        if re.search(r"TT\s*&&\s*emp\s*\|--\s*“\s*(?:~|forall\b)", body):
            direct[name] = _DIRECT
        try:
            for key, prefix, changes, args in _project(body):
                index[key].append((name, prefix, changes, args))
        except (ValueError, TypeError, Unsupported, JobError, RecursionError):
            continue
    definitions = []
    calls = defaultdict(list)
    prefixes = {}
    for (term, value, op), uses in index.items():
        if len(definitions) >= 16:
            break
        # A comparison behind a branch can be the only occurrence of this
        # relation on that side of the cut. Keep its own premises even then.
        if len(term) > 4096 or (len(uses) < 2 and op not in ("<", "<=", ">", ">=")):
            continue
        symbol = f"projected_{len(definitions)}"
        if op is None:
            statement = f"({term}) -> False"
            proof = "intros R; guard_reject R"
        else:
            statement = f"forall tespec_result : Z, ({term}) -> tespec_result {op} ({value}) -> False"
            proof = "intros z R E; try subst z; guard_reject R"
        definitions.append(
            f"Definition {symbol} := ltac:(first [let t := constr:("
            f"ltac:(solve [timeout 3 ({proof})]) : {statement}) "
            "in exact t | exact Coq.Init.Datatypes.tt]).\n"
        )
        for name, prefix, changes, args in uses:
            # A closed use can find its premise by type. If another use needs
            # named arguments it chooses the introduction sequence for both.
            if op is not None or name not in prefixes:
                prefixes[name] = prefix
            calls[name].append(f"{changes}exact ({symbol} {args})")
    if not definitions and not direct:
        return "", {}
    return _PROOFS + "".join(definitions), direct | {
        name: prefixes[name] + "first [" + " | ".join(options) + "]"
        for name, options in calls.items()
    }


_PROOFS = r"""
Lemma reject_bounded (lo hi : Z) (Q : Z -> Prop) :
  (forall i, Q i -> lo <= i < hi) ->
  check_points (Z.to_nat (hi-lo)) lo (fun i => ~Q i) ->
  (exists i, Q i) -> False.
Proof.
  intros K H [i R]. exact (proj1 (interval_points lo hi _) H i (K i R) R).
Qed.

Ltac guard_reject H :=
  let p := type of H in
  first [
    lazymatch p with
    | _ /\ _ => fail
    | _ \/ _ => fail
    | exists _, _ => fail
    | forall _ : Z, _ => fail
    | _ => idtac
    end;
    let q := eval vm_compute in p in
    lazymatch q with
    | _ = _ => change q in H; discriminate H
    | ?x = ?x -> False => apply H; reflexivity
    end
  | lazymatch p with
    | _ /\ _ =>
      let K := fresh in destruct H as [H K]; first [guard_reject H | guard_reject K]
    | _ \/ _ => destruct H as [H|H]; guard_reject H
    | exists i : Z, @?Q i =>
      let rec bounds T :=
        let q := eval hnf in T in
        lazymatch q with
        | ?lo <= 0 < ?hi => guard_cover H Q lo hi
        | ?lo <= 0 <= ?hi => guard_cover H Q lo (hi+1)
        | ?a /\ _ => bounds a
        end in bounds (Q 0)
    | forall i : Z, ?lo <= i < ?hi -> @?Q i =>
        is_ground lo; is_ground hi; small_width lo hi;
        let K := fresh in pose proof (proj2 (interval_points lo hi Q) H) as K;
        let n := eval vm_compute in (Z.to_nat (hi-lo)) in
        change (Z.to_nat (hi-lo)) with n in K; cbn [check_points] in K; guard_reject K
    | forall i : Z, ?lo <= i <= ?hi -> @?Q i =>
        is_ground lo; is_ground hi; small_width lo (hi+1);
        let K := fresh in pose proof (proj2 (interval_points_closed lo hi Q) H) as K;
        let n := eval vm_compute in (Z.to_nat (hi+1-lo)) in
        change (Z.to_nat (hi+1-lo)) with n in K; cbn [check_points] in K; guard_reject K
    | ?x = ?y =>
         first [is_var x; subst x; solve [refute_test]
               | is_var y; subst y; solve [refute_test]]
    | ?x <> ?y => apply H; reflexivity
    | ~_ => apply H; exit_closed
    | _ => progress hnf in H; guard_reject H
    end]
with refute_test :=
  first [match goal with H : _ <> _ |- _ => apply H; reflexivity end |
    match goal with H : ?P |- _ =>
      is_ground P;
      lazymatch P with
      | ?op ?a ?b =>
          first [constr_eq op Z.lt | constr_eq op Z.le |
                 constr_eq op Z.gt | constr_eq op Z.ge];
          vm_compute in H; first [discriminate H | apply H; reflexivity]
      end
    end]
with guard_cover H Q lo hi :=
   is_ground lo; is_ground hi; small_width lo hi;
   refine (reject_bounded lo hi Q _ _ H);
   [clear; intros i G;
    let rec descend H :=
      first [exact H |
        let t := type of H in let q := eval hnf in t in
        lazymatch q with
        | _ <= _ <= _ => change q in H; clear -H; lia
        | _ /\ _ => change q in H; destruct H as [H _]; descend H
        end] in descend G
   |clear H; expose_points lo hi;
    repeat lazymatch goal with
    | |- _ /\ _ => split
    | |- True => exact I
    | |- ~_ => let K:=fresh in intro K; guard_reject K
    end].

Ltac prove_result_test :=
  try left;
  let m := fresh in let cells := fresh in intros m cells;
  lazymatch goal with
  | |- naive_C_Rules.coq_prop ?P m => change P; clear cells m
  end;
  lazymatch goal with
  | |- ~_ => let H := fresh in intro H; guard_reject H
  | |- forall z : Z, _ -> z = 0 =>
    let z := fresh in let H := fresh in let E := fresh in
    intros z H; destruct (Z.eq_dec z 0) as [E|E];
    [exact E | exfalso; guard_reject H]
  end.
"""
