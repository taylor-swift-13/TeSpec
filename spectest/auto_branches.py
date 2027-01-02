"""Prioritize branch witnesses shared by several original obligations."""

from collections import Counter, defaultdict
from functools import lru_cache

from .auto_definitions import split_operator, unparen
from .auto_root_witnesses import _header, _resources
from .core import JobError
from .heap_encoding import Unsupported


def _arms(text):
    pair = split_operator(unparen(text), "||", stop_at_binder=True)
    if not pair:
        yield unparen(text)
        return
    yield from _arms(pair[0])
    yield from _arms(pair[1])


def _normalize(text):
    return " ".join(text.split())


def choice(body):
    if "||" not in body or "EX " not in body or body.count("|--") != 1:
        return None
    if body.count("||") > 32 or len(body) > 65536:
        return None
    return _choice(body)


@lru_cache(32)
def _choice(body):
    try:
        left, rhs = unparen(body).split("|--")
        left = _normalize(left)
        _, heap, _ = _header(left)
        pre = Counter(_resources(heap))
        arms = list(_arms(rhs))
        if not pre or len(arms) < 2:
            return
        scores = []
        for arm in arms:
            arm = _normalize(arm)
            if arm.startswith("EX "):
                _, arm = split_operator(arm[3:], ",")
            post = Counter(_resources(arm))
            scores.append(sum((pre - post).values()) + sum((post - pre).values()))
        best = min(scores)
        if scores.count(best) == 1:
            pos = scores.index(best)
            return (left, _normalize(arms[pos])), (len(arms) - 1 - pos, pos)
    except (JobError, Unsupported, ValueError, TypeError, IndexError, RecursionError):
        return


def shared(bodies):
    groups = defaultdict(list)
    for name, body in bodies.items():
        if suggestion := choice(body):
            key, branch = suggestion
            groups[key].append((name, *branch))
    return [rows for rows in groups.values() if len(rows) > 1]


def checkpoint(bodies, records, indices, width):
    """Count one search per class, with a share reserved for per-root checking."""
    groups = shared(bodies)
    if not groups:
        return
    from .auto_fibers import eligible
    from .auto_segments import eligible as readback

    family = {name for rows in groups for name, _, _ in rows}
    direct = family | {
        name for name, body in bodies.items() if eligible(body) or readback(body)
    }

    def roots(i):
        return records[i]["vc"]["proof_roots"]

    def key(i):
        names = roots(i)
        return (
            not family.issuperset(names),
            not direct.issuperset(names),
            sum(len(bodies[n]) for n in names),
        )

    ready = {n for i in indices if direct.issuperset(roots(i)) for n in roots(i)}
    if not family <= ready or len(ready) < width or len(bodies) - len(ready) > width:
        return
    # One attempt per shared proof, plus space for the proof of each injection.
    cost = (
        len(groups) + len({bodies[n] for n in ready - family}) + (len(ready) + 15) // 16
    )
    if cost <= width:
        return sorted(indices, key=key), len(ready)


def proposals(bodies, namespace=""):
    definitions, calls = [], {}
    for i, rows in enumerate(shared(bodies)):
        lemma = f"tespec_branch_{i}"
        first, depth, index = rows[0]
        source = namespace + first
        definitions.append(
            f"Definition {lemma} := ltac:(first ["
            f"let t := eval unfold {source} in {source} in "
            f"let P := constr:(ltac:(shared_type t {depth}%nat {index}%nat) : Prop) in "
            f"let V := constr:(ltac:(timeout 1 (unshelve check_simple)) : P) in "
            "is_ground V; exact V | exact Coq.Init.Datatypes.tt]).\n"
        )
        for root, k, pos in rows:
            calls[root] = f"inject_simple {lemma} {k}%nat {pos}%nat"
    return TACTICS + "".join(definitions) if calls else "", calls


# The host parser only suggests a path. Rocq re-reads a subterm from
# the original proposition. A mismatched parse or a failed proof produces
# tt and every original obligation still has its ordinary proof attempt.
TACTICS = """
(* Instantiate an imported rule before splitting its side conditions. *)
Ltac easy_guard := first [eassumption | reflexivity | solve [lia]].
Ltac same_guard :=
 first [easy_guard | solve [apply_visible easy_guard] |
     solve [apply_visible ltac:(first [easy_guard | open_conjunctions_to 24%nat; easy_guard])]].
Ltac check_simple :=
 repeat lazymatch goal with |- forall _, _ => intro end;
 assignment_check_with assignment_frame same_guard.
(* QCP emits a left-associated disjunction. All binders are preserved. *)
Ltac shared_type t k idx :=
 lazymatch t with
 | forall x : ?A, @?B x =>
   refine (forall x:A, _);
   let u := eval cbv beta in (B x) in shared_type u k idx
 | ?lhs |-- ?rhs =>
   let rec focus n a :=
    lazymatch n with
    | S ?m => lazymatch a with naive_C_Rules.orp ?l _ => focus m l end
    | O =>
      lazymatch idx with
      | O => exact (lhs |-- a)
      | _ => lazymatch a with naive_C_Rules.orp _ ?r => exact (lhs |-- r) end
      end
    end in focus k rhs
 end.
Ltac inject_simple src k idx :=
 let rec bind src :=
   lazymatch goal with
   | |- forall _, _ => let x := fresh in intro x; bind constr:(src x)
   | |- _ |-- _ =>
      let m := fresh in let h := fresh in intros m h;
      let rec focus n :=
       lazymatch n with
       | S ?u => left; focus u
       | O => lazymatch idx with O => idtac | _ => right end
       end in focus k; exact (src m h)
   end in bind src.
"""
