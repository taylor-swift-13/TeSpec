"""Reify complete frozen entailments using the same typed projection as Auto.

Only data extraction happens in Rocq. No lemma, witness choice or successful
tactic is required for admission. Every disjunct has its own countermodel.
"""

import re
import time
from itertools import count

import z3

from .auto_definitions import ID, require, write_branch
from .auto_original_arm import _compile_original
from .auto_projection import _QUOTE, _decode_branches, frozen_goal
from .heap_encoding import encode
from .paired_entry import Projection
from .qcp_import import assertions

# Revert the entire context after substitution. Any remaining unsupported
# type or premise fails the quotation, even when the conclusion looks easy.
_ROOT = r"""

Lemma tsp_branches (P Q : Prop) : P -> Q -> P \/ Q.
Proof. auto. Qed.
Ltac tsp_arm :=
 lazymatch goal with
 | |- forall _ : ?T, _ =>
    let K := type of T in
    let h := fresh "tespecH" in
    lazymatch K with
    | Prop => idtac "guard"; tsp_p T; intro h
    | _ => unify T Z; intro h; idtac "binder" h
    end; tsp_arm
 | |- naive_C_Rules.derivable1 ?l ?r =>
    idtac "left"; tsp_go l; idtac "right"; tsp_go r
 end.
Ltac tsp_root :=
 lazymatch goal with
 | |- ?P \/ ?Q => apply (tsp_branches P Q); [tsp_root|tsp_root]
 | _ =>
   intros; subst;
   idtac "arm";
   lazymatch goal with
   | H : False |- _ => idtac "top"
   | |- naive_C_Rules.derivable1 _ naive_C_Rules.truep => idtac "top"
   | _ => let rec reset := lazymatch goal with
          | H : _ |- _ => revert H; reset
          | _ => tsp_arm end in reset
   end
 end.
"""


def _arm(lines, layout, address_scope):
    if lines == ["top"]:
        return z3.BoolVal(False)
    require(lines.count("left") == lines.count("right") == 1, "missing_entailment")
    split, end = lines.index("left"), lines.index("right")
    require(split < end, "invalid_entailment")
    variables = {}
    guards = []
    serial = count()
    for line in lines[:split]:
        if line.startswith("binder "):
            name = line[7:]
            require(
                re.fullmatch(r"tespecH\d*", name) and name not in variables,
                "invalid_parent_variable",
            )
            variables[name] = name
        elif line == "guard":
            guards.append(["prop"])
        else:
            require(guards, "unexpected_guard")
            guards[-1].append(line)
    addresses = set()

    def decode(tokens, *, allow_pure=False):
        return _decode_branches(
            tokens, variables, serial, allow_pure=allow_pure, addresses=addresses
        )

    pre = decode(lines[split + 1 : end])
    facts = []
    for guard in guards:
        (constraint,) = decode(guard, allow_pure=True)
        facts.extend(constraint.pure)
    post = decode(lines[end + 1 :], allow_pure=True)
    # CNotation.addr_of_LE_var_not_zero is the only address fact we use.
    # Distinct labels may alias unless separated by owned resources.
    facts.extend(f"{name} != 0" for name in sorted(addresses))
    for branch in pre:
        branch.pure.extend(facts)
    require(len({b.exact for b in post}) == 1, "mixed_spatial_postcondition")
    mode = "exact" if post[0].exact else "frame"
    for branch in post:
        branch.exact = True  # A pure conclusion has an empty footprint plus a frame.
    enc = encode(
        {
            "layout": layout,
            "mode": mode,
            "pre": [a for b in pre for a in assertions(write_branch(b))],
            "post": [a for b in post for a in assertions(write_branch(b))],
        }
    )
    free = [
        enc.owned,
        enc.memory,
        enc.initialized,
        *(v for name, v in enc.variables.items() if name not in addresses),
        *enc.witnesses.values(),
    ]
    replacements = [(v, z3.FreshConst(v.sort())) for v in free]
    for name, value in enc.variables.items():
        if name in addresses:
            # LE_var denotes one fixed parameter throughout a parent formula.
            if name not in address_scope:
                address_scope[name] = z3.FreshConst(value.sort())
            replacements.append((value, address_scope[name]))
    return z3.substitute(enc.query, *replacements)


def _root(text, layout):
    lines = text.splitlines()
    cuts = [i for i, s in enumerate(lines) if s == "arm"]
    require(cuts and cuts[0] == 0 and len(cuts) <= 64, "invalid_disjunction")
    # ~(A \/ B) requires both negations, with fresh environments for the
    # independently quantified arms, even if the printer reused all names.
    address_scope = {}
    return z3.And(
        *(
            _arm(lines[i + 1 : j], layout, address_scope)
            for i, j in zip(cuts, cuts[1:] + [len(lines)])
        )
    )


def finite_roots(case, seconds=12, *, groups=None, evidence=None):
    """Return one counterexample formula per VC, including every owned root."""
    vc = case["vc"]
    target = case["target_layout"]
    raw = frozen_goal(case, target)
    layout = {k: target[k] for k in ("architecture_bits", "byte_order", "memory_rules")}
    require(
        layout["memory_rules"] == "naive_C_Rules" and not vc.get("opaque_imports"),
        "unsupported_projection_environment",
    )
    if groups is None:
        groups = [item["proof_roots"] for item in case["vc_results"]]
    names = [name for group in groups for name in group]
    require(
        names and all(groups) and len(names) == len(set(names)), "invalid_root_groups"
    )
    require(
        len(raw) <= 131072 and len(names) <= 64,
        f"projection_budget:goal_bytes={len(raw)}/131072 roots={len(names)}/64",
    )
    program = [_QUOTE, _ROOT]
    for i, name in enumerate(names):
        require(re.fullmatch(ID, name), "invalid_root")
        program.append(
            f'Goal {name}. Proof. unfold {name}. idtac "ROOT_{i}". '
            f'tsp_root. idtac "END_{i}". Abort.\n'
        )
    log = _compile_original(
        vc,
        case.get("auto_guard_recheck"),
        raw,
        "".join(program),
        time.monotonic() + seconds,
        compiler_evidence=evidence,
        request=Projection(tuple(map(tuple, groups))),
    )
    queries = {}
    for i, name in enumerate(names):
        hits = re.findall(rf"(?ms)^ROOT_{i}\n(.*?)^END_{i}$", log)
        require(len(hits) == 1 and len(hits[0]) <= 65536, "ambiguous_root")
        queries[name] = _root(hits[0], layout)
    return [z3.Or(*(queries[name] for name in group)) for group in groups]
