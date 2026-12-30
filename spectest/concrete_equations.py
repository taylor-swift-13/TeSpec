"""Propose missing logical sequences by propagating observations through Require.

Each alternative gets a fresh environment. Constructor equations, field loads,
and predicate arguments only suggest values. The original typed precondition
and its complete spatial footprint must still be checked by the executor.
"""

import re
from dataclasses import replace
from itertools import islice

from .concrete_memory import Unrepresentable, _record_views, calls
from .core import (
    JobError,
    _split_top_level,
    _with_analysis,
)
from .core import _strip_outer_parentheses as unwrap
from .record_values import storage_type


def _branches(text, bound=frozenset()):
    text = unwrap(text)
    if re.match(r"forall\b", text):
        return
    if re.match(r"exists\b", text):
        prefix, *body = _split_top_level(text[6:], ",")
        if not body:
            return
        local = _with_analysis("With " + prefix + " Require emp").values
        if local.keys() & bound:
            return
        for more, facts in _branches(",".join(body), bound | local.keys()):
            yield local | more, facts
        return
    for op in ("||", "&&", "*"):
        parts = _split_top_level(text, op)
        if len(parts) <= 1:
            continue
        if op == "||":
            for part in parts:
                yield from _branches(part, bound)
        else:
            acc = [({}, [])]
            for part in parts:
                options = list(islice(_branches(part, bound), 33))
                if len(acc) * len(options) > 32:
                    raise Unrepresentable("too many entry alternatives")
                acc = [
                    (a | b, xs + ys)
                    for a, xs in acc
                    for b, ys in options
                    if not (a.keys() & b.keys())
                ]
            yield from acc
        return
    yield {}, [text]


def _value(term, env):
    term = unwrap(term)
    if term in env:
        return env[term]
    if re.fullmatch(r"-?\d+", term):
        return int(term)
    if re.fullmatch(r"nil(?:\s*:\s*list\s+Z)?", term):
        return []
    fn = re.fullmatch(r"(cons|app|rev)\s*\((.*)\)", term, re.DOTALL)
    if fn:
        args = [_value(part, env) for part in _split_top_level(fn[2], ",")]
        if fn[1] == "rev" and len(args) == 1 and isinstance(args[0], list):
            return args[0][::-1]
        if fn[1] in ("app", "cons") and len(args) == 2 and isinstance(args[1], list):
            h, t = args
            if fn[1] == "cons":
                if type(h) is not int:
                    return
                h = [h]
            if isinstance(h, list) and len(h) + len(t) <= 128:
                return h + t


def _candidate(mem, facts, variables, env, refs, structs, signatures):
    """Resolve local witnesses to a fixed point before exporting free names."""
    seen = set()
    projected_scalars = set()
    by_id = {d["id"]: d for d in structs.values() if "id" in d}

    def assign(name, value):
        name = unwrap(name)
        old = _value(name, env)
        if old is not None and old != value:
            raise Unrepresentable("contradictory projected values")
        if name in variables:
            env[name] = value

    def field(path, name):
        if name not in variables and _value(name, env) is None:
            return
        path = unwrap(unwrap(path).removeprefix("&").strip())
        pointer = re.fullmatch(r"(\w+)\s*->\s*(\w+)", path)
        if pointer:
            origin, member = pointer.groups()
            desc = refs[origin]
        elif path.startswith("field_addr"):
            _, (origin, tag, member) = next(calls(path))
            desc = structs[tag]
        else:
            return
        field = next(f for f in desc["fields"] if f["name"] == member)
        location = env[origin] + field["offset"]
        if not field.get("computational", True) or location not in mem.cells:
            raise Unrepresentable("missing field projection")
        kind = field["type"]
        target = kind.get("target", {})
        ty = storage_type(kind)
        assign(name, mem.read(location, ty))
        seen.add(location)
        projected_scalars.add(name)
        if name in variables and target.get("kind") == "struct":
            refs[name] = by_id[target["id"]]

    def regular(fact):
        pair = _split_top_level(fact, "==")
        if len(pair) == 2:
            for lhs, rhs in (pair, pair[::-1]):
                value = _value(rhs, env)
                if value is not None:
                    assign(lhs, value)
                field(rhs, unwrap(lhs))
            return
        fn, args = next(calls(fact))
        if fn in ("data_at", "store"):
            field(args[0], unwrap(args[-1]))
            return
        sig = signatures.get(fn)
        if not sig or len(sig) < 2 or sig[-1] != "list Z" or len(args) != len(sig):
            return
        base, *ends, seq = args
        if len(ends) > 1 or base not in refs:
            return
        desc = refs[base]
        links = [f for f in desc["fields"] if f["type"]["kind"] == "pointer"]
        if (
            not links
            or any(
                link["type"].get("target") != {"kind": "struct", "id": desc["id"]}
                for link in links
            )
            or (len(links) != 1 and not ends)
        ):
            return
        projected = replace(mem, bindings={}, sources={})
        _record_views(
            projected,
            env[base],
            desc,
            None,
            seq,
            "Z",
            signatures,
            variables.keys(),
            stop=env[ends[0]] if ends and len(links) == 1 else 0,
            previous=env[ends[0]] if len(links) > 1 else None,
        )
        for key, values in projected.bindings.items():
            assign(key, values)
            seen.update(projected.sources[key])
            projected_scalars.add(key)

    for _ in range(1 + len(variables)):
        previous = len(env), len(refs)
        for fact in facts:
            try:
                regular(fact)
            except (KeyError, StopIteration):
                continue
        if previous == (len(env), len(refs)):
            return env, sorted(seen), projected_scalars
    raise Unrepresentable("unstable projections")


def infer_sequences(mem, require, params, args, types, signatures, structs, generated):
    missing = {
        name for name in generated - mem.bindings.keys() if types.get(name) == "list Z"
    }
    if not missing or not structs:
        return
    refs = {}
    for name, param in params.items():
        tag = re.search(r"\bstruct\s+(\w+)\s*\*", param.declaration)
        if tag and tag[1] in structs:
            refs[name] = structs[tag[1]]
    if not refs:
        return
    try:
        branches = _branches(require, types.keys() | args.keys())
        for local, facts in islice(branches, 32):
            try:
                env, seen, scalars = _candidate(
                    mem,
                    facts,
                    types | local,
                    args | mem.bindings,
                    refs.copy(),
                    structs,
                    signatures,
                )
            except (KeyError, ValueError, TypeError, IndexError):
                continue
            if not all(isinstance(env.get(n), list) for n in missing):
                continue
            if local and seen and local.keys() <= env.keys():
                # Preserve binder order. A different existential shape will
                # simply fail to unify when rechecking the original Require.
                mem.local_witnesses = tuple(env[n] for n in local)
            for name in sorted((generated & env.keys()) - mem.bindings.keys()):
                value = env[name]
                if name in missing or (
                    name in scalars
                    and type(value) is int
                    and types.get(name) in (None, "Z", "int")
                ):
                    mem.bind(name, seen, value)
            return
    except (RecursionError, JobError, ValueError):
        return
