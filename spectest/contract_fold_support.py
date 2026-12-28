"""Transport a witnessed relation through an unchanged typed array.

Outside the C return interval, check that the fold stays at its nil value
on every cons, and that this value refutes the relation at every length.
Thus every entry witness for the relation is a representable result.
"""

import re

import z3

from . import auto_definitions as defs
from . import qcp_import
from .auto_definitions import require
from .contract_branch import checked_branch
from .contract_fold_range import _Integers, _parse, _proved, checked_scope
from .contract_folds import _match
from .contract_pure import _PRIMITIVES
from .heap_encoding import boolean, type_info


class _Observation(_Integers):
    """Suspend only the exact recursive application at the induction hypothesis."""

    def __init__(self, call, base, sequence=None):
        super().__init__()
        self.call = call
        self.base = self.name(base)
        self.sequence = sequence
        self.length = z3.FreshInt("length")

    def _term(self, t, env, depth):
        parts = defs._application_parts(t)
        if parts == self.call:
            return self.base
        if self.sequence and len(parts) == 2 and parts[0] == "Z.of_nat":
            arg = defs._application_parts(defs.unparen(parts[1]))
            if arg in (["length", self.sequence], ["List.length", self.sequence]):
                return self.name(self.length)
        return super()._term(t, env, depth)


def _parameters(d, reserved):
    types = [t for _, t in d.args]
    names = [n for n, _ in d.args]
    require(
        sorted(types) == ["Z", "list Z"]
        and len(set(names)) == 2
        and not set(names) & reserved
        and "__fsm_" not in d.body
        and not re.search(r"\b(let|fun|forall|exists)\b", d.body),
        "unsupported_fold_parameters",
    )
    return names[types.index("Z")], names[types.index("list Z")]


def _support(relation, lib, reserved, elem_type, layout, bits):
    from .contract_query import _range

    pred = lib.defs[relation]
    require(
        not pred.recursive and pred.result == "inferred", "unsupported_fold_relation"
    )
    reserved = reserved | defs.RESERVED | _PRIMITIVES | {"_"}
    key, seq = _parameters(pred, reserved)
    (name,) = [
        n
        for n in pred.visible & set(re.findall(defs.ID, pred.body))
        if n in lib.defs and lib.defs[n].recursive
    ]
    fold = lib.defs[name]
    require(fold.result == "Z" and name in lib.list_scope, "unsupported_scalar_fold")
    param, source = _parameters(fold, reserved)
    target, arms = _match(defs.unparen(fold.body))
    require(
        target == source and len(arms) == 2 and arms[0][0] == "nil",
        "incomplete_fold_shape",
    )
    pattern = re.fullmatch(r"(\w+)\s*::\s*(\w+)", arms[1][0])
    require(
        pattern
        and len(set(pattern.groups())) == 2
        and not set(pattern.groups()) & (reserved | {param, source}),
        "ambiguous_fold_names",
    )
    head, tail = pattern.groups()

    def call(k, xs):
        return [name] + [k if t == "Z" else xs for _, t in fold.args]

    w, e = z3.FreshInt("witness"), z3.FreshInt("element")
    outside = z3.Not(_range(w, layout, bits))
    initial = _Integers()
    base = initial.evaluate(arms[0][1], {param: w})
    step = _Observation(call(param, tail), base)
    value = step.evaluate(arms[1][1], {param: w, head: e})
    ty = type_info(elem_type, bits)
    guards = [outside, *initial.guards]
    require(
        _proved([*guards, ty.lower <= e, e <= ty.upper, *step.guards], value == base),
        "nonstationary_fold",
    )
    check = _Observation(call(key, seq), base, seq)
    text = check.term(pred.body, {key: check.name(w)}, 0)
    claim = boolean(_parse(text, check.values))
    require(
        _proved([*guards, check.length >= 0, *check.guards], z3.Not(claim)),
        "unbounded_fold_support",
    )
    return name


def cover(contract, rules):
    """Prove totality by returning an existential witness from Require."""
    from .contract_query import _checked_symbol, _type

    try:
        (entry,), (exit_,) = contract["require"], contract["ensure"]
        pre, post = checked_branch(entry), checked_branch(exit_)
        (witness,) = entry["exists"]
        ret = contract["return_binder"]
        if (
            not ret
            or ret["type"] != "Z"
            or ret["symbol"] != contract["result"]
            or contract["return_layout"]["kind"] != "basic"
            or witness["type"] != "Z"
            or post.names
            or pre.atoms != post.atoms
        ):
            return None
        w, out = witness["symbol"], ret["symbol"]
        params = contract["with"] + contract["args"] + contract.get("globals", [])
        symbols = {_checked_symbol(d["symbol"]) for d in [*params, witness, ret]}
        if len(symbols) != len(params) + 2:
            return None
        (fact,) = post.facts
        relation, args = qcp_import.call(fact)
        ((_, op, terms),) = pre.calls()
        module, _, method = op.partition(".")
        if method != "full" or module not in qcp_import.ARRAYS:
            return None
        _, _, sequence = terms
        if (
            sequence not in {d["symbol"] for d in params if _type(d) == "list Z"}
            or {w, out} & set(re.findall(defs.ID, post.atoms[0]))
            or out in set(re.findall(defs.ID, entry["text"]))
            or relation in symbols
        ):
            return None
        lib, reserved, definitions = checked_scope(rules)
        if relation not in lib.visible or symbols & reserved:
            return None
        signature = lib.defs[relation].args
        if args != [out if t == "Z" else sequence for _, t in signature]:
            return None
        needed = re.sub(r"\b" + re.escape(out) + r"\b", w, fact)
        if needed not in pre.facts:
            return None
        fold = _support(
            relation,
            lib,
            reserved,
            qcp_import.ARRAYS[module],
            contract["return_layout"],
            rules.layout.get("architecture_bits", 32),
        )
        return {
            "rule": "stationary_fold",
            "relation": relation,
            "fold": fold,
            "sequence": sequence,
            "witness": w,
            "definitions": definitions,
        }
    except (ValueError, KeyError, TypeError, OSError, RecursionError, z3.Z3Exception):
        return None
