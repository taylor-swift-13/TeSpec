"""A positive, replayable lower bound on the domain of a declaration.

Choose one Require branch, instantiate its structural coordinates, and
compile all its remaining obligations together. No postcondition or sample
heap participates. Failure (including an empty search) implies nothing.
"""

import json
import re
from dataclasses import replace

import z3

from .auto_definitions import require
from .contract_bounds import Bounds, Slice
from .contract_branch import checked_branch
from .contract_domain import variables
from .contract_ir import entry_witness
from .contract_terms import Terms
from .heap_encoding import Unsupported

_EMPTY = {"text": "PROP[]\nLOCAL[]\nSEP[]", "exists": []}
_MISS = (
    Unsupported,
    ValueError,
    KeyError,
    IndexError,
    RecursionError,
    OverflowError,
    TypeError,
    OSError,
    z3.Z3Exception,
)


def _fresh(rules, modules=None):
    roots, source, config, _ = rules.context
    return Terms(
        rules.layout, roots if modules is None else modules, source, config, {}
    )


_WIDE = {"I128": "int128", "U128": "uint128", "long double": "long_double"}
_FLOAT = {"fp32": ("float", "f"), "fp64": ("double", ""), "fp128": ("long_double", "L")}


def _inhabitants(ty):
    if ty == "Z":
        return (0, 1)
    if ty in _FLOAT:
        return tuple({"qcp": str(i) + ".0" + _FLOAT[ty][1]} for i in (0, 1))
    return ()


def _unused(c, rules, case):
    """Closed inhabitants of isolated coordinates require no arithmetic model."""
    text = c["require"][0]["text"]
    keep, values = [], {}
    for d in c["with"]:
        name, ty = d["name"], d["type"]
        candidates = _inhabitants(ty)
        if not candidates or re.search(r"\b" + re.escape(d["symbol"]) + r"\b", text):
            keep.append(d)
            continue
        value = case.values.get(name, candidates[0])
        require(
            type(value) is int if ty == "Z" else value in candidates,
            "unsupported_inhabitant",
        )
        values[name] = value
    if not values:
        return c, {}
    return c | {"with": keep}, {"rule": "inhabitant", "values": values}


def _abi(contract, layout):
    """A by-value aggregate has a local address and exactly its declared fields."""
    from . import qcp_import
    from .contract_library import checked_layout
    from .contract_query import _scalar_kind
    from .heap_encoding import type_info
    from .layout import BASIC_BYTES

    item = contract["require"][0]
    branch = checked_branch(item)
    args = []
    extra = []
    for arg in contract["args"]:
        if arg["layout"]["kind"] != "struct":
            args.append(arg)
            continue
        checked_layout(layout, {})
        (record,) = [
            r
            for r in layout["aggregates"]
            if r["id"] == arg["layout"]["id"] and r["defined"] and r["kind"] == "struct"
        ]
        name = arg["symbol"]
        fields = {f["name"]: f for f in record["fields"]}
        require(
            sum(f["size"] for f in fields.values()) == record["size"],
            "padded_aggregate",
        )
        for _, op, params in branch.calls():
            m = re.fullmatch(r"&\(" + re.escape(name) + r"->(\w+)\)", params[0])
            if m and op == "store":
                f = fields.pop(m[1])
                kind = _scalar_kind(f["type"])
                require(
                    f["computational"]
                    and kind == qcp_import.scalar_type(params[-1])
                    and f["size"] == type_info(kind, 32).size,
                    "invalid_field",
                )
        require(not fields and record["alignment"] > 0, "partial_aggregate")
        args.append(dict(arg, layout={"kind": "pointer", "target": arg["layout"]}))
        extra.extend(
            [
                f"0 < {name}",
                f"{name} <= {2**32 - record['size']}",
                f"({name} % {record['alignment']}) == 0",
            ]
        )
    sizes = BASIC_BYTES | {"long_double": 16}

    def size(m):
        token = _WIDE.get(m[1], m[1].replace(" ", "_"))
        require(token in sizes, "unknown_size")
        return str(sizes[token])

    text = item["text"]
    # Permission alone can be realized with an aligned, uninitialized
    # block. This introduces no decoder or arithmetic on wide values.
    blocks = {}
    for atom, op, params in branch.calls() if "has_permission" in item["text"] else ():
        if op != "has_permission" or len(params) != 2 or params[1] not in _WIDE:
            continue
        ptr, scalar = params
        (arg,) = [a for a in contract["args"] if a["symbol"] == ptr]
        target = {"kind": "basic", "name": _WIDE[scalar]}
        require(
            arg["layout"] == {"kind": "pointer", "target": target}, "permission_type"
        )
        width = sizes[target["name"]]
        blocks[atom] = f"UCharArray.undef_full ({ptr}, {width})"
        extra.extend([f"0 < {ptr}", f"({ptr} % {width}) == 0"])
    if blocks:
        lo, hi = branch.match.span("spatial")
        text = text[:lo] + "; ".join(blocks.get(a, a) for a in branch.atoms) + text[hi:]
    if extra:
        lo, hi = branch.match.span("pure")
        text = text[:lo] + "; ".join((*branch.facts, *extra)) + text[hi:]
    text = re.sub(r"\bsizeof\(([\w ]+)\)", size, text)
    return dict(contract, args=args, require=[dict(item, text=text)])


def _apply(transform, c, rules, case, steps):
    changed, proof = transform(c, rules, case)
    if not proof:
        require(changed == c, "missing_entry_evidence")
        return c, case
    before = {d["name"] for d in c["with"]}
    after = {d["name"] for d in changed["with"]}
    require(
        before - after == proof.get("values", {}).keys() and not after - before,
        "incomplete_entry_binding",
    )
    for k, v in proof.get("values", {}).items():
        if k in case.values:
            require(case.values[k] == v, "changed_entry_binding")
    for k, v in proof.get("types", {}).items():
        if k in case.types:
            require(case.types[k] == v, "changed_entry_type")
    require(
        set(c["type_parameters"]) - set(changed["type_parameters"])
        == proof.get("types", {}).keys(),
        "incomplete_type_binding",
    )
    steps.append(proof)
    return changed, replace(
        case,
        values={k: v for k, v in case.values.items() if k in after},
        types={k: v for k, v in case.types.items() if k in changed["type_parameters"]},
    )


def _alternatives(c, case, rules, layout, errors):
    from .contract_query import _snapshot, _type

    steps = []
    c0 = _abi(c, rules.layout)
    if c != c0:
        steps.append({"rule": "target_layout"})
    c, case = _apply(_unused, c0, rules, case, steps)
    if c["type_parameters"] or any("->" in x["type"] for x in c["with"]):
        from .contract_relational_entry import lower

        c, case = _apply(lower, c, rules, case, steps)
    structured = any(_type(x) not in {"Z", "list Z"} for x in c["with"])
    if structured:
        try:
            from .contract_entry_facts import lower

            c, case = _apply(lower, c, rules, case, steps)
            structured = any(_type(x) not in {"Z", "list Z"} for x in c["with"])
        except _MISS as e:
            errors.append(str(e))
    if not structured:
        yield c, case, rules, steps
        if rules.context[0]:
            try:
                from .contract_entry_facts import project

                roots = project(c, rules)
                if roots and roots != rules.context[0]:
                    yield (
                        c,
                        case,
                        _fresh(rules, roots),
                        [
                            *steps,
                            {
                                "rule": "dependency_slice",
                                "roots": roots,
                                "context": dict(
                                    rules.context[-1].get("definitions", {})
                                ),
                            },
                        ],
                    )
            except _MISS as e:
                errors.append(str(e))
        if any(_type(d) == "list Z" for d in c["with"]) and rules.context[0]:
            from .contract_instances import images

            try:
                for image, sample, locals_ in images(
                    c,
                    case,
                    rules,
                    {},
                    _snapshot(case.memory, layout),
                    {},
                    entry_only=True,
                ):
                    yield (
                        image,
                        sample,
                        rules,
                        [*steps, {"rule": "ground", "locals": locals_}],
                    )
            except _MISS as e:
                errors.append(str(e))
            from .contract_sequence_entry import lower

            try:
                trial = [*steps]
                image, sample = _apply(lower, c, rules, case, trial)
                yield image, sample, rules, trial
            except _MISS as e:
                errors.append(str(e))
    if rules.context[0] and (structured or not c["with"]):
        from .contract_product_entry import lower

        c, case = _apply(lower, c, rules, case, steps)
        yield c, case, rules, steps


def _paths(c, case, rules, layout, budget):
    from .contract_query import (
        _bind,
        _entries,
        _entry_cells,
        _snapshot,
        _validate_names,
    )

    _validate_names(c)
    args, logic, checks, shared, numbers, lists = _bind(c, case, 32)
    before = _snapshot(_entry_cells(case.memory, c, rules.layout, checks), layout)
    bounds = Bounds(budget)
    paths = _entries(
        c["require"],
        bounds,
        rules,
        layout,
        before,
        shared,
        checks,
        Slice(numbers, lists),
    )
    if not paths:
        raise Unsupported(next(iter(bounds.reasons), "no_ground_branch"))
    return args, logic, paths


def _model(path, budget, pin):
    solver = z3.Solver()
    solver.set(timeout=budget)
    solver.add(path.guard)
    # A complete ground valuation also pins the entry-local witnesses.
    symbols = {x.decl().name(): x for x in variables([path.guard]).values()}
    if pin is not None:
        if symbols.keys() != pin.keys() or any(
            type(v) is not int for v in pin.values()
        ):
            return
        solver.add([x == pin[k] for k, x in symbols.items()])
    if solver.check() != z3.sat:
        return
    m = solver.model()
    values = {k: m.eval(x, model_completion=True).as_long() for k, x in symbols.items()}
    if pin is None:
        solver.add([x == values[k] for k, x in symbols.items()])
    return m, values, solver.to_smt2()


def _search(contract, case, rules, layout, budget, errors, expected):
    from .contract_query import _checked_symbol, _validate_names

    require(
        layout["architecture_bits"] == 32
        and not case.externals
        and not contract.get("globals"),
        "entry_scope",
    )
    params = contract["args"] + contract["with"]
    symbols = {_checked_symbol(d["symbol"]) for d in params}
    require(len(symbols) == len(params), "ambiguous_entry")
    for key, given in (("args", case.arguments), ("with", case.values)):
        names = {d["name"] for d in contract[key]}
        require(
            len(names) == len(contract[key]) and given.keys() <= names, "open_binding"
        )
    require(case.types.keys() <= set(contract["type_parameters"]), "open_types")
    for i, item in enumerate(contract["require"]):
        if expected and i != expected["witness"]["require_branch"]:
            continue
        try:
            c = dict(
                contract,
                require=[item],
                ensure=[_EMPTY],
                return_binder=None,
                result=None,
                return_type="void",
                return_layout={"kind": "basic", "name": "void"},
            )
            _validate_names(c)
            require(
                "FP_SPEC[" not in item["text"],
                "function_pointer_contract_requires_environment",
            )
            part = checked_branch(item)
            require(
                not symbols.intersection(part.names)
                and len(part.names) == len(set(part.names)),
                "ambiguous_entry_local",
            )
            for image, sample, red, steps in _alternatives(
                c, case, _fresh(rules), layout, errors
            ):
                try:
                    args, logic, paths = _paths(image, sample, red, layout, budget)
                    for path in paths:
                        result = _model(
                            path, budget, expected["coordinates"] if expected else None
                        )
                        if not result:
                            continue
                        model, pins, smt = result
                        w = entry_witness(model, args, logic, path)
                        w["require_branch"] = i
                        for k in logic:
                            w["values"].setdefault(k, [])
                        for proof in steps:
                            w["values"].update(proof.get("values", {}))
                            if proof.get("types"):
                                w["types"] = proof["types"]
                        require(
                            w["values"].keys() == {d["name"] for d in contract["with"]},
                            "unbound_witness",
                        )
                        receipt = {
                            "witness": w,
                            "coordinates": pins,
                            "steps": steps,
                            "definitions": red.context[-1].get("definitions", {}),
                        }
                        receipt = json.loads(json.dumps(receipt))
                        if expected is None or receipt == expected:
                            return receipt, smt
                except _MISS as e:
                    errors.append(str(e))
        except _MISS as e:
            errors.append(str(e))


def establish(contract, case, rules, layout, budget, expected=None):
    """If expected is supplied, rederive and pin that very certificate."""
    errors = []
    try:
        solution = _search(contract, case, rules, layout, budget, errors, expected)
        if solution:
            return solution
    except _MISS as e:
        errors.append(str(e))
    if expected is None:
        rules.context[-1]["entry_obstacles"] = list(dict.fromkeys(errors))[:6]
    return None


def recover(contract, layout, case, record, output, budget, rules, reason):
    """Keep the entry decision even if the independent exit check is open."""
    from .contract_image import exclude
    from .contract_query import construct_exit

    if case.externals:
        return False
    cache = getattr(rules, "entries", None)
    key = (
        "domain_witness",
        json.dumps(contract, sort_keys=True),
        json.dumps(
            [case.arguments, case.values, case.types, case.memory], sort_keys=True
        ),
    )
    if cache is not None and key in cache:
        answer = cache[key]
    else:
        answer = establish(contract, case, rules, layout, budget)
        if cache is not None and answer and len(cache) < 8:
            cache[key] = answer
    if not answer:
        return False
    receipt, smt = answer
    (output / "entry.smt2").write_text(smt)
    bounds = record.setdefault("bounds", {})
    bounds["entry"] = {"decision": "constructed", "unresolved": [reason]}
    record.update(entry="SAT", stage="relation", entry_proof=receipt)
    if record.get("check") == "total" and (
        conflict := incompatible_stores(contract, case, rules, layout, receipt)
    ):
        record["conditional_conflict"] = conflict
    if record.get("check") == "total" and (proof := construct_exit(contract, rules)):
        bounds["relation"] = proof
        record.update(
            stage="complete", status="PASS", relation="REJECTED", reason="total"
        )
        return True
    if exclude(contract, case, record, rules):
        return True
    bounds["relation"] = {"decision": "gap", "unresolved": [reason]}
    record.update(
        status="UNKNOWN",
        relation="UNKNOWN",
        reason=reason
        if reason.startswith("ambiguous_symbol:")
        else "uncovered_relation:" + reason,
    )
    return True


def _store_type(ty, target, spelling):
    from .contract_query import _scalar_kind
    from .qcp_import import TYPES

    if target["kind"] != "basic":
        return False
    if ty in _FLOAT:
        return _FLOAT[ty][0] == target["name"] == spelling.replace(" ", "_")
    return ty == "Z" and spelling in TYPES and TYPES[spelling] == _scalar_kind(target)


def incompatible_stores(c, case, rules, layout, proof):
    """A separate, conditional check for a common physical outcome.

    Two invisible bindings can impose disjoint observations at the same
    address. Require a direct typed store in EVERY postcondition branch,
    and replay a second witness with the very same machine inputs. This
    check assumes a functional load distinguishing the two typed literals.
    """
    if not c["ensure"]:
        return
    pointer = {a["symbol"]: a for a in c["args"] if a["layout"]["kind"] == "pointer"}
    try:
        posts = [checked_branch(item) for item in c["ensure"]]
        for d in c["with"]:
            name, ty, sym = d["name"], d["type"], d["symbol"]
            values = _inhabitants(ty)
            if not values or name in case.values:
                continue
            first, second = values
            if proof["witness"]["values"].get(name) != first:
                continue
            if not any(
                name in s.get("values", {}) and s["rule"] == "inhabitant"
                for s in proof["steps"]
            ):
                continue
            for addr, decl in pointer.items():
                target = decl["layout"]["target"]
                if c["result"] in (addr, sym) or any(
                    {addr, sym}.intersection(post.names)
                    or not any(
                        op == "store"
                        and len(args) == 3
                        and args[:2] == (addr, sym)
                        and _store_type(ty, target, args[2])
                        for _, op, args in post.calls()
                    )
                    for post in posts
                ):
                    continue
                other = json.loads(json.dumps(proof))
                other["witness"]["values"][name] = second
                for step in other["steps"]:
                    if step["rule"] == "inhabitant":
                        step["values"][name] = second
                fixed = replace(case, values=case.values | {name: second})
                if establish(c, fixed, rules, layout, 2000, expected=other):
                    return {
                        "ghost": name,
                        "first": first,
                        "second": second,
                        "address": proof["witness"]["args"][decl["name"]],
                        "cell": target["name"],
                        "premise": "functional load distinguishes the two stored constants",
                    }
    except _MISS:
        return None
