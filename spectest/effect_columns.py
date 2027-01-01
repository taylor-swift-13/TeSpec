"""Propose a typed substitution for mixed spatial and relational calls.

The selector is a search heuristic. Every surviving substitution requires a
fresh native execution and a complete call entailment in its original scope.
"""

import json
import re
from pathlib import Path

from . import core, qcp_import
from .auto_definitions import frozen_bytes, require
from .auto_original_arm import _compile_original
from .heap_encoding import Unsupported
from .relation_candidates import _diagnostic, freeze, plans, propose

TACTIC = (
    Path(__file__).resolve().parents[1] / "runtime" / "tespec" / "Projection.v"
).read_text()


def claim(row):
    terms = row["pre"] + row["post"]
    require(
        row["pre"]
        and row["post"]
        and all(re.fullmatch(r"[A-Za-z0-9_@%()= .-]+", term) for term in terms),
        "unsafe_projection",
    )
    return "(" + r" /\ ".join(terms) + ")"


def program(prop, tactic):
    return (
        f"\n{TACTIC}\nLemma checked_projection : {prop}.\n"
        f"Proof. {tactic}. Qed.\nPrint Assumptions checked_projection.\n"
    )


def alternatives(choices):
    prop = r" \/ ".join([*map(claim, choices), "False"])
    require(len(prop) <= 1_048_576, "projection_budget")
    return prop


def atoms(texts):
    for text in texts:
        for part in core._split_top_level(text, "&&"):
            for atom in core._split_top_level(part, "*"):
                try:
                    yield qcp_import.call(atom.strip().replace("::", "."))
                except Unsupported:
                    pass


def extend(source, target, spec, args, values, error, choice, inline):
    f, s, _, _ = _diagnostic(error)
    (decl,) = [d for d in core._function_specs(source, f) if (d.name or "default") == s]
    types = core._with_analysis(decl.body, core._extern_logic_signatures(source)).values
    body = core._find_function_spec(source, target, spec).body
    start, end = core._require_span(body)
    scope = args | values
    inputs = dict(choice["with"])
    for phase, context in (
        ("require", body[start:end]),
        ("ensure", body[end + len("Ensure") :]),
    ):
        known = list(atoms([context]))
        for head, xs in atoms(choice["unprojected"][phase]):
            for i, x in enumerate(xs):
                if x not in types:
                    continue
                found = {
                    freeze(scope[ys[i]], types[x])
                    for name, ys in known
                    if name == head and len(ys) == len(xs) and ys[i] in scope
                }
                if not found:
                    continue
                if len(found) != 1 or (
                    x in inputs and freeze(inputs[x], types[x]) not in found
                ):
                    raise Unsupported("ambiguous_anchor")
                inputs[x] = found.pop()
    if inputs.keys() != types.keys():
        raise Unsupported("missing_anchor: " + str(types.keys() - inputs.keys()))
    return {
        p + ":" + k: json.dumps(v, separators=(",", ":"))
        for p, group in [("I", inputs), ("O", choice["exists"] if inline else {})]
        for k, v in group.items()
    }


def hints(vc, source, target, case, error, deadline, *, inline):
    """Close one incomplete transfer. Only inline chooses exit columns."""
    models = list(plans(source, error))
    if len(models) != 1:
        return {}
    choices = list(propose(models, case.values, exits=inline))
    if not choices:
        return {}
    if len(choices) == 1:
        chosen = choices[0]
    elif not inline:
        # An arbitrary exit cannot establish a modular continuation.
        chosen = choices[0]
        require(
            all(c["with"] == chosen["with"] for c in choices), "ambiguous_input_columns"
        )
    else:
        raw = frozen_bytes(vc["files"]["goal"], vc["immutable_sha256"]["goal"])
        query = program(alternatives(choices), "select_closed")
        log = _compile_original(vc, None, raw, query, deadline)
        arm = re.fullmatch(
            r"CLOSED_ARM ([0-9]+)(?:%nat)?\s+Closed under the global context",
            log.strip(),
        )
        require(arm and int(arm[1]) < len(choices), "unselected_transfer")
        chosen = choices[int(arm[1])]
    return extend(
        source, target, case.spec, case.arguments, case.values, error, chosen, inline
    )
