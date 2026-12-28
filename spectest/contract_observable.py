"""Infer values determined by visible inputs on the original declaration.

Compute a closure of typed loads. Each load must follow a fixed address
and a fixed decoder on both heaps. Recursive steps may read from the
ambient heap because the individual footprints are separated subgraphs.
"""

import re
from collections import Counter

from . import qcp_import as qcp
from .auto_definitions import ID, require, unparen
from .contract_branch import checked_branch
from .contract_rethread import _Call, _Open, _Rows, _slot, _Use
from .contract_terms import _fields
from .heap_encoding import Unsupported

_DECLINE = (ValueError, KeyError, IndexError, TypeError, OSError, RecursionError)


def _ground(term, known):
    # No free coordinates besides those already known to be equal.
    return (
        bool(re.fullmatch(r"[\w\s+*()\-]+", term))
        and set(re.findall(r"\b[a-zA-Z_]\w*", term)) <= known
    )


def _cells(atoms, known):
    cells = []
    for atom in atoms:
        if isinstance(atom, str):
            op, (address, value, ty) = qcp.call(atom)
            require(op == "store", "not_load")
            qcp.scalar_type(ty)
            cells.append((address, unparen(value)))
    while True:
        new = {v for addr, v in cells if re.fullmatch(ID, v) and _ground(addr, known)}
        if new <= known:
            return {unparen(a) for a, _ in cells}
        known.update(new)


def _recursive(lib, name, occupied, actual):
    """The base and step must be distinguishable in *any* common ambient heap."""
    summary = _Rows(lib, name).infer()
    b, s = summary.base, summary.step
    (child,) = [x for x in s.cells if isinstance(x, _Call)]
    seq = summary.parameter
    require(
        not b.cells and len(actual) == summary.arity and seq is not None,
        "nonlinear_observation",
    )
    keys = {f"arg{i}" for i in range(summary.arity) if i != seq}
    known = set(keys)
    locations = _cells(s.cells, known)
    require(
        "head" in known
        and all(
            _ground(child.values[i], known) for i in range(summary.arity) if i != seq
        ),
        "hidden_payload_or_link",
    )
    for eq in b.pure:
        root, stop = map(unparen, eq.split(" == "))
        if root not in keys:
            continue
        fixed_end = stop in keys and unparen(child.values[int(stop[3:])]) == stop
        if (
            stop == "0" or (fixed_end and unparen(actual[int(stop[3:])]) == "0")
        ) and f"({root}) != 0" in s.pure:
            return seq
        # A non-null sentinel is itself owned separately at offset zero.
        if (
            stop in keys
            and child.values[int(stop[3:])] in (stop, "(" + stop + ")")
            and unparen(actual[int(stop[3:])]) in occupied
            and any(_slot(a) == (root, 0) for a in locations)
        ):
            return seq
    raise Unsupported("ambiguous_constructor_tag")


def _read(lib, name, args, visible):
    d = lib.defs[name]
    require(
        len(d.args) == len(args) and name in lib.visible and d.result == "Assertion",
        "unknown_signature",
    )
    indexes = [i for i, (_, ty) in enumerate(d.args) if ty == "list Z"]
    fixed = {
        f"arg{i}"
        for i, t in enumerate(args)
        if i not in indexes and _ground(t, visible)
    }
    if d.recursive:
        require(len(fixed) + 1 == len(args), "unknown_root")
        return [_recursive(lib, name, set(), args)]
    require(
        len(indexes) <= 1 and all(ty in ("list Z", "Z") for _, ty in d.args),
        "unsupported_wrapper",
    )
    red = _Open(lib.defs, lib.layout, d.visible)
    red.field_notation = d.field_notation
    red.list_scope = name in lib.list_scope
    env = {
        x: ("input",) if i in indexes else f"arg{i}" for i, (x, _) in enumerate(d.args)
    }
    (row,) = red.formula(d.body, env, 0)
    require(row.exact, "inexact_wrapper")
    locations = _cells(row.cells, fixed)
    determined = [i for i in range(len(args)) if f"arg{i}" in fixed]
    if indexes:
        parts = set()
        for item in row.cells:
            if isinstance(item, _Use):
                idx = _recursive(
                    lib,
                    item.name,
                    locations
                    | {r for a in locations for r, k in [_slot_or_none(a)] if k == 0},
                    item.values,
                )
                require(
                    all(
                        isinstance(v, str) and _ground(v, fixed)
                        for i, v in enumerate(item.values)
                        if i != idx
                    ),
                    "hidden_argument",
                )
                piece = item.values[idx]
                require(isinstance(piece, tuple) and len(piece) == 1, "ambiguous_split")
                parts.add(piece[0])
        if "input" in parts or any(
            isinstance(g, tuple)
            and any(a == ("input",) and set(b) <= parts for a, b in (g, g[::-1]))
            for g in row.pure
        ):
            determined.extend(indexes)
    return determined


def _slot_or_none(a):
    m = re.fullmatch(r"\((\w+)\) \+ (\d+)", a)
    return (m[1], int(m[2])) if m else (a, None)


def _array(c, rules, op, a, pre, known):
    module, _, method = op.partition(".")
    require(method in ("full", "seg"), "not_full")
    if module in qcp.ARRAYS:
        require(len(a) == (3 if method == "full" else 4), "unknown_extent")
        # For an entire single array the byte count fixes the length.
        if (
            method == "full"
            and len(pre.atoms) == 1
            and _ground(a[0], known)
            and re.fullmatch(ID, a[1])
        ):
            known.add(a[1])
    elif (
        module.endswith("Array2")
        and not module.endswith("PtrArray2")
        and module[:-1] in qcp.ARRAYS
    ):
        require(method == "full" and len(a) == 4, "not_matrix")
    else:
        from .contract_products import _load

        lib = _load(c, *rules.context[:3], rules.layout, rules.context[-1])
        row = lib.rows[module][0]
        require(
            len(a) == 3
            and method == "full"
            and {field[1] for field in row.fields}
            == set(range(len(lib.types[row.sort][1]))),
            "lossy_product",
        )
    return all(_ground(t, known) for t in a[:-1])


def determine(c, case, rules):
    """Transfer pointwise totality along the visible projection."""
    if c.get("result") and c["result"] != (c.get("return_binder") or {}).get("symbol"):
        return
    if set(c["type_parameters"]) - case.types.keys():
        return
    roots = c["args"] + c.get("globals", [])
    fixed = {v["symbol"] for v in c["with"] if v["name"] in case.values}
    known = fixed | {v["symbol"] for v in roots}
    hidden = {v["symbol"] for v in c["with"]} - known
    used = hidden & set(re.findall(ID, " ".join(a["text"] for a in c["ensure"])))
    if not used:
        return {"decision": "fixed_projection", "fixed": sorted(fixed)}
    try:
        pres = [checked_branch(a) for a in c["require"]]
        posts = [checked_branch(a) for a in c["ensure"]]
        symbols = known | hidden
        require(
            len(symbols) == len(roots) + len(c["with"])
            and all(not symbols.intersection(p.names) for p in pres + posts),
            "ambiguous_names",
        )
        if all(
            any(
                not q.names
                and not p.names
                and set(q.facts) <= set(p.facts)
                and Counter(q.atoms) == Counter(p.atoms)
                and c["result"] not in set(re.findall(ID, q.match.string))
                for q in posts
            )
            for p in pres
        ):
            return {"decision": "identity_heap"}
        (pre,) = pres
        calls = list(pre.calls())
        steps = []
        for _ in range(len(calls) + 1):
            old = set(known)
            for atom, op, a in calls:
                before = set(known)
                try:
                    if op == "store" and len(a) == 3:
                        qcp.scalar_type(a[2])
                        if _ground(_fields(a[0], rules.layout), known) and re.fullmatch(
                            ID, a[1]
                        ):
                            known.add(a[1])
                    elif "." in op and a[-1] in hidden:
                        if _array(c, rules, op, a, pre, known):
                            known.add(a[-1])
                    elif rules.context[0] and "." not in op and op != "has_permission":
                        for i in _read(rules.library(), op, a, known):
                            v = a[i]
                            if re.fullmatch(ID, v):
                                known.add(v)
                            elif m := re.fullmatch(
                                rf"cons\{{Z\}}\(({ID}), ({ID})\)", v
                            ):
                                known.update(m.groups())
                except _DECLINE:
                    continue
                if known - before:
                    steps.append({"atom": atom, "determines": sorted(known - before)})
            if used <= known:
                return {
                    "decision": "visible_key",
                    "needs": sorted(used),
                    "steps": steps,
                    "definitions": rules.context[-1].get("definitions", {}),
                }
            if old == known:
                break
    except _DECLINE:
        return None
