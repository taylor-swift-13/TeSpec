"""Project one typed call to a C harness and a concrete QCP input.

C pointer values differ across targets. Allocation order, contents, length,
initialization and pointer edges are explicit. A bind is a proposed entry.
The verifier still has to check Require before comparing outcomes.
"""

import re

from spectest.concrete_memory import Memory
from spectest.contract_branch import checked_branch

SIZES = {"char": 1, "int": 4, "long long": 8, "double": 8, "void*": 4}


def parameters(signature):
    names = {}
    for p in signature.split("(", 1)[1].rstrip(" )").split(","):
        tokens = p.strip().split()
        name = tokens[-1]
        typ = " ".join(t for t in tokens[:-1] if t not in {"const", "*"})
        if typ not in SIZES or name in names or not name.isidentifier():
            raise ValueError("unsupported formal")
        names[name] = (typ, tokens.count("*"), "const" in tokens)
    return names


def vector(v):
    if isinstance(v, str):
        return [*v.encode("ascii"), 0]
    if isinstance(v, dict) and v.keys() == {"capacity"} and 0 <= v["capacity"] <= 4096:
        return [None] * v["capacity"]
    if not isinstance(v, list) or len(v) > 4096:
        raise ValueError("expected an array")
    return v


def project(row, example):
    """Build a single allocation plan, shared by the concrete adapters."""
    args = example["args"]
    params = parameters(row["qcp"]["signature"])
    if args.keys() != params.keys():
        raise ValueError("missing or duplicate input")
    objects = []
    actual = {}
    cursor = 4096

    def allocate(ty, ptr, const, value):
        nonlocal cursor
        if not ptr:
            if type(value) is not int:
                raise ValueError("invalid scalar")
            return value
        if ptr > 2:
            raise ValueError("pointer depth")
        cells = vector(value)
        if ptr == 2:
            cells = [allocate(ty, 1, const, v) for v in cells]
        kind = ty if ptr == 1 else "void*"
        addr = cursor
        cursor += ((len(cells) * SIZES[kind]) // 4096 + 1) * 4096
        if cursor >= 2**32:
            raise ValueError("address space exhausted")
        objects.append(
            {
                "name": f"buf{len(objects)}",
                "address": addr,
                "type": kind,
                "values": cells,
                "element": ty,
                "const": const,
            }
        )
        return addr

    for name, (ty, ptr, const) in params.items():
        actual[name] = allocate(ty, ptr, const, args[name])
    return {"parameters": params, "addresses": actual, "objects": objects}


def call_body(plan, function):
    """Create only storage and a direct call. Never assert a predicted answer."""
    statements = []
    names = {}

    def literal(v):
        if type(v) not in (float, int):
            raise ValueError("expected machine number")
        return repr(v)

    for obj in plan["objects"]:
        elem = obj["element"]
        values = obj["values"]
        if obj["type"] == "void*":
            elem = ("const " if obj["const"] else "") + elem + " *"
            items = [names[v] for v in values]
        else:
            items = [literal(v) for v in values if v is not None]
        if items and len(items) != len(values):
            raise ValueError("partly initialized array")
        n = obj["name"]
        names[obj["address"]] = n
        init = " = {" + ", ".join(items) + "}" if items else ""
        statements.append(f"{elem} {n}[{max(1, len(values))}]{init};")
    args = [
        names[v] if plan["parameters"][name][1] else literal(v)
        for name, v in plan["addresses"].items()
    ]
    statements.append(f"{function}(" + ", ".join(args) + ");")
    return "\n".join(statements)


def bind(plan, contract, ident):
    if [(a["name"], a["ctype"].count("*")) for a in contract["args"]] != [
        (name, t[1]) for name, t in plan["parameters"].items()
    ]:
        raise ValueError("exported formals changed")
    args = plan["addresses"]
    store = {o["address"]: o for o in plan["objects"]}
    logical = {}

    def seq(x):
        obj = store[x]
        return (
            [seq(p) for p in obj["values"]] if obj["type"] == "void*" else obj["values"]
        )

    names = {d["symbol"]: d for d in contract["with"]}
    if len(contract["require"]) != 1:
        raise ValueError("ambiguous entry projection")
    branch = checked_branch(contract["require"][0])
    env = {d["symbol"]: args[d["name"]] for d in contract["args"]}

    def put(k, v):
        if k in logical and logical[k] != v:
            raise ValueError("conflicting input projections")
        logical[k] = v

    for _, _, fields in branch.calls():
        if not fields or fields[0] not in env or env[fields[0]] not in store:
            continue
        address = env[fields[0]]
        obj = store[address]
        for expr in fields[1:]:
            for sym in re.findall(r"\b[A-Za-z_]\w*\b", expr):
                d = names.get(sym)
                if not d or not d["type"].startswith("list("):
                    continue
                value = seq(address)
                if obj["type"] == "void*" and not d["type"].startswith("list(list("):
                    value = obj["values"]
                if obj["type"] == "char" and value and value[-1] == 0:
                    value = value[:-1]
                put(sym, value)
    for _ in range(1 + len(names)):
        before = len(logical)
        for fact in branch.facts:
            equal = fact.split(" == ")
            if len(equal) != 2:
                continue
            for term, k in (equal, equal[::-1]):
                if k not in names or names[k]["type"] != "Z":
                    continue
                if term in env:
                    put(k, env[term])
                elif term in logical and type(logical[term]) is int:
                    put(k, logical[term])
                elif (m := re.fullmatch(r"Zlength(?:\{.*?\})?\((\w+)\)", term)) and m[
                    1
                ] in logical:
                    put(k, len(logical[m[1]]))
        if before == len(logical):
            break
    values = {names[k]["name"]: v for k, v in logical.items()}
    cells = []
    for obj in store.values():
        kind = obj["type"]
        if kind == "double":
            raise ValueError("no typed floating memory binding")
        for i, val in enumerate(obj["values"]):
            cells.append(
                {
                    "address": obj["address"] + i * SIZES[kind],
                    "type": kind,
                    "value": val,
                }
            )
    Memory.from_binding(32, cells)
    return {"id": ident, "args": args, "values": values, "memory": cells}
