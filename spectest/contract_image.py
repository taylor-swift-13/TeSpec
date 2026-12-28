"""Factor an exit through a visible representation of an abstract input.

An image certificate covers the original declaration, across every depth
and every hidden interpretation. Pins only restrict its domain. Negative
certificates instead describe a specific input and require pin checking.
"""

import re

from .auto_definitions import ID, require
from .contract_branch import checked_branch
from .contract_terms import Terms
from .heap_encoding import Unsupported


def _admit(c, rules):
    from .contract_query import _checked_symbol, _validate_names

    _validate_names(c)
    (a,), (b,) = c["require"], c["ensure"]
    pre, post = checked_branch(a), checked_branch(b)
    require(
        c.get("heap_mode", "exact") == "exact"
        and not c["type_parameters"]
        and rules.layout["architecture_bits"] == 32
        and pre.atoms
        and post.atoms,
        "unsupported_image_scope",
    )
    ret = c["result"]
    require(
        (ret is None) == (c["return_type"] == "void")
        and (
            not ret
            or c["return_binder"]["symbol"] == ret
            and c["return_binder"]["type"] == "Z"
        ),
        "unresolved_image_return",
    )
    shared = [d["symbol"] for d in c["args"] + c.get("globals", []) + c["with"]]
    outputs = list(post.names) + ([ret] if ret else [])
    names = shared + list(pre.names) + outputs
    require(
        len({_checked_symbol(s) for s in names}) == len(names)
        and not set(outputs).intersection(re.findall(ID, a["text"]))
        and not set(pre.names).intersection(re.findall(ID, b["text"])),
        "ambiguous_image_binder",
    )


def derive(c, rules):
    from . import (
        contract_abstract_image,
        contract_guarded_fold,
        contract_inductive_transport,
        contract_interval,
        contract_relational_image,
        contract_representatives,
        contract_sequence_image,
    )

    try:
        _admit(c, rules)
    except (Unsupported, ValueError, KeyError, TypeError):
        return
    # Raw indexed stores need neither a ghost input nor a library. The
    # other image rules transport a value through an imported relation.
    transports = (
        (
            contract_guarded_fold.derive,
            contract_inductive_transport.derive,
            contract_abstract_image.derive,
            contract_relational_image.derive,
            contract_sequence_image.derive,
            contract_representatives.derive,
        )
        if rules.context[0] and c["with"]
        else ()
    )
    for prove in (contract_interval.derive, *transports):
        scope = Terms(rules.layout, *rules.context[:3], {})
        proof = prove(c, scope)
        if proof and proof.get("uniform") is True:
            evidence = scope.context[-1]
            if "address_interpretation" in evidence:
                proof.setdefault(
                    "layout",
                    evidence["address_interpretation"]["generated_layout_sha256"],
                )
            proof.setdefault("definitions", evidence.get("definitions", {}))
            return proof


def cover(c, rules):
    if proof := derive(c, rules):
        return [
            {
                "require_branch": 0,
                "alternatives": [{"ensure_branch": 0, "image": proof}],
            }
        ]


def common(total):
    """Only the single-arm uniform introduction rule licenses this transfer."""
    block = total.get("bounds", {}).get("relation", {})
    if block.get("decision") != "synthesis" or len(block["cover"]) != 1:
        return
    choices = block["cover"][0]["alternatives"]
    if (
        len(choices) == 1
        and (w := choices[0].get("image"))
        and w.get("uniform") is True
    ):
        return {"decision": "uniform_image", "image": w}


def refute(c, rules):
    from . import contract_abstract_image, contract_capacity

    if proof := contract_capacity.refute(c, rules):
        return proof
    try:
        _admit(c, rules)
    except (Unsupported, ValueError, KeyError, TypeError):
        return
    if not rules.context[0] or not c["with"]:
        return
    return contract_abstract_image.refute(
        c, Terms(rules.layout, *rules.context[:3], {})
    )


def exclude(c, case, record, rules):
    if (
        record.get("check") != "total"
        or record.get("entry") != "SAT"
        or case.arguments
        or case.values
        or case.types
        or case.memory is not None
        or case.externals
    ):
        return False
    if proof := refute(c, rules):
        record.setdefault("bounds", {})["relation"] = {
            "decision": "capacity",
            "exclusion": proof,
        }
        record.update(
            status="FAIL", relation="ADMITTED", stage="complete", reason="empty_fiber"
        )
        return True
    return False
