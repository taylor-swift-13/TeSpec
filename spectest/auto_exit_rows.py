"""Propose existential witnesses by joining entry and exit applications.

Recover the argument order from the checked Require, even if the exit uses
fresh binder names. An atom can occur in an unselected disjunct. Only its
arguments are candidates. No fact or proof about the entry is imported.
"""

import json
import re

from .auto_definitions import ID, frozen_bytes, unparen
from .auto_root_witnesses import root_bodies
from .errors import JobError


def _rows(entry, bindings):
    from .auto_bound_entry import _witness_terms

    if entry["status"] != "MATCHED" or not bindings:
        return
    attempt = entry["attempts"][-1]
    proof = attempt["proof"]
    if proof["certificate"] != "KERNEL_CHECKED":
        return
    manifest = json.loads(
        frozen_bytes(attempt["original_manifest"], proof["manifest_sha256"])
    )
    if manifest["immutable_sha256"]["goal"] != proof["goal_sha256"]:
        return
    raw = frozen_bytes(manifest["files"]["goal"], proof["goal_sha256"])
    (root,) = proof["proof_roots"]
    body = root_bodies(raw, [root])[root]
    literals = {k: _witness_terms([v]) for k, v in bindings.items()}
    for atom in re.findall("“([^”]+)”", body):
        atom = unparen(atom)
        if not re.fullmatch(rf"{ID}(?:\s+{ID})+", atom):
            continue
        name, *args = atom.split()
        if name in bindings or len(args) > 32:
            continue
        terms = [literals.get(a) for a in args]
        if all(terms):
            yield " ".join((name, *terms))


def proposals(entry, bindings):
    rows = {}
    try:
        for row in _rows(entry, bindings):
            rows[row] = None
            if len(rows) > 32 or sum(map(len, rows)) > 32768:
                return ""
    except (JobError, OSError, ValueError, TypeError, IndexError, KeyError):
        return ""
    if not rows:
        return ""
    choices = " | ".join(f"let row := constr:({r}) in align t row" for r in rows)
    return _PROPOSE.replace("ROWS", choices)


_PROPOSE = r"""
(* Unify argument by argument. Ground observations must agree and repeated
   variables have one value across the entire conjunction. Pick a single
   compatible row per atom before checking the whole original body. *)
Ltac exit_proposal P ::= solve [unshelve (
  let q := eval hnf in P in
  lazymatch q with
  | @ex _ _ =>
    change q;
    repeat lazymatch goal with |- exists _, _ => eexists end;
    let rec align t row :=
      lazymatch t with
      | ?f ?a => lazymatch row with ?g ?b => align f g; unify a b end
      | _ => constr_eq t row
      end in
    let rec visit t action :=
      lazymatch t with
      | ?a /\ ?b => visit a action; visit b action
      | _ => try (has_evar t; action t)
      end in
    lazymatch goal with |- ?body =>
      visit body ltac:(fun t =>
        lazymatch t with ?u = ?v =>
          first [is_evar u; is_ground v; unify u v | is_evar v; is_ground u; unify v u]
        end);
      has_evar body;
      visit body ltac:(fun t => first [ROWS]);
      is_ground body;
      let rec finish :=
        lazymatch goal with
        | |- _ /\ _ => split; finish
        | _ => resource_fact
        end in finish
    end
  end)].
"""
