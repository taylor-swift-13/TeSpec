"""Lift projected integer models back into exact finite contract branches.

Proposals only restrict the lower relation. A successful proposal must
pass the original mathematical guards, typed stores and observations.
"""

import itertools
import re
from dataclasses import replace

import z3

from . import auto_definitions as defs
from . import qcp_import as qcp
from .auto_definitions import require
from .contract_ground import Ground
from .contract_products import _term
from .contract_quotient import Quotient
from .contract_terms import _guards
from .heap_encoding import Unsupported


class Evaluator:
    def __init__(self, rules):
        self.functions = Ground(*rules.context)
        self.steps = 0
        self.dropped = set()

    def apply(self, name, args):
        if name == "Zlength" and len(args) == 1 and isinstance(args[0], list):
            return len(args[0])
        return self.functions.apply(name, args)

    def check(self, fact, env):
        self.steps += 1
        require(self.steps <= 12000, "finite_assignment_budget")
        t = defs.unparen(fact)
        for op in (" -> ", " || ", " && "):
            if pair := defs.split_operator(t, op):
                left = self.check(pair[0], env)
                if op == " -> ":
                    return not left or self.check(pair[1], env)
                if op == " || ":
                    return left or self.check(pair[1], env)
                return left and self.check(pair[1], env)
        value = _term(self, t, env)
        require(type(value) is bool, "nonpropositional_assignment")
        return value

    def accepts(self, part, env):
        for fact in qcp.split_top(part["pure"], ";"):
            try:
                if fact.startswith("forall "):
                    m = re.match(r"forall \((\w+) : Z\)", fact)
                    require(m and m[1] not in env, "assignment_capture")
                    text = re.sub(
                        r"\b[A-Za-z_]\w*\b",
                        lambda m: (
                            f"({env[m[0]]})" if type(env.get(m[0])) is int else m[0]
                        ),
                        fact,
                    )
                    if not all(self.check(f, env) for f in _guards(text)):
                        return False
                elif not self.check(fact, env):
                    return False
            except Unsupported as exc:
                if self.steps > 12000:
                    raise
                self.dropped.add(str(exc))
                return False
        return True


def _palette(n, env):
    """Basis vectors, constants and permutations of small input values."""
    seen = set()

    def offer():
        for xs in env.values():
            if type(xs) is list and len(xs) == n:
                yield xs
        for k in (0, 1, 2, -1):
            yield [k] * n
        yield list(reversed(range(n)))
        yield list(range(n))
        for i in range(n):
            yield [int(i == j) for j in range(n)]
        for xs in env.values():
            if type(xs) is list and len(xs) == n and n <= 5:
                yield from itertools.islice(itertools.permutations(xs), 24)

    for row in offer():
        key = tuple(row)
        if key not in seen:
            seen.add(key)
            yield list(key)


def _part(item):
    parts = qcp.assertion_parts(item["text"])
    require(len(parts) == 1 and not parts[0]["local"].strip(), "open_assignment")
    p = parts[0]
    require(
        qcp.existential_names(p) == [d["symbol"] for d in item["exists"]],
        "assignment_binders",
    )
    return p


def _extents(lib, p, env):
    lengths = {}
    for cell in qcp.split_top(p["spatial"], ";"):
        op, args = qcp.call(cell)
        module, _, kind = op.partition(".")
        require(
            module in qcp.ARRAYS and kind in {"full", "seg", "undef_full", "undef_seg"},
            "unsupported_assignment_store",
        )
        if kind in {"full", "seg"}:
            n = _term(lib, args[-2], env)
            if kind == "seg":
                n -= _term(lib, args[1], env)
            require(type(n) is int and 0 <= n <= 8, "assignment_extent")
            lengths[args[-1]] = n
    for f in qcp.split_top(p["pure"], ";"):
        if m := re.fullmatch(r"Zlength\{Z\}\((\w+)\) == (.+)", f):
            n = _term(lib, m[2], env)
            require(type(n) is int and 0 <= n <= 8, "assignment_extent")
            lengths[m[1]] = n
    return lengths


def _image(part, local, ret=None):
    subst = {
        k: defs.native_list(list(map(str, v))) if type(v) is list else f"({v})"
        for k, v in local.items()
    }
    spatial = re.sub(
        r"\b[A-Za-z_]\w*\b", lambda m: subst.get(m[0], m[0]), part["spatial"]
    )
    pure = "" if ret is None else f"{ret[0]} == ({ret[1]})"
    return {"text": f"PROP[{pure}] LOCAL[] SEP[{spatial}]", "exists": []}


def _scalars(q, item, scalars, fixed, lists, before):
    solver = z3.Solver()
    solver.set(timeout=45)
    solver.add(q.entry(item, before))
    for k, v in fixed.items():
        solver.add(q.shared[k] == v)
    for k, v in lists.items():
        if v is not None:
            solver.add(q.length(q.shared[k]) == len(v))
    names = sorted(scalars - fixed.keys())
    variables = [q.shared[k] for k in names]
    for bound in range(5):
        box = [z3.And(0 <= x, x <= bound) for x in variables]
        for _ in range(6):
            if solver.check(*box) != z3.sat:
                break
            model = solver.model()
            values = [model.eval(x, model_completion=True).as_long() for x in variables]
            yield fixed | dict(zip(names, values, strict=True))
            if not variables:
                return
            solver.add(z3.Or([x != v for x, v in zip(variables, values, strict=True)]))


def _assignments(env, names, lengths, supplied, digits, *, inputs=False):
    domains = []
    for name in names:
        if name in supplied:
            domain = [supplied[name]]
        elif name in lengths:
            domain = list(_palette(lengths[name], env))
        else:
            domain = digits
        domains.append(domain)
    if inputs:
        # Share an enumeration order, never equality, across input tapes.
        for i in range(max(map(len, domains), default=1)):
            yield {n: d[i % len(d)] for n, d in zip(names, domains, strict=True)}
    else:
        for row in itertools.islice(itertools.product(*domains), 384):
            yield dict(zip(names, row, strict=True))


def images(contract, case, rules, record, before, outcome):
    """Enumerate restricted images, with one shared entry per image."""
    from .contract_query import _bind, _type

    require(
        len(contract["require"]) == len(contract["ensure"]) == 1,
        "assignment_disjunction",
    )
    a, b = contract["require"][0], contract["ensure"][0]
    pre, post = _part(a), _part(b)
    args, logic, _, shared, fixed, lists = _bind(contract, case, 32)
    require(
        lists and rules.context[0] and not contract.get("globals"),
        "no_finite_projection",
    )
    for item in (a, b):
        local = [d["symbol"] for d in item["exists"]]
        require(
            len(set(local)) == len(local)
            and not set(local) & (shared | lists.keys())
            and all(_type(d) in ("list Z", "Z") for d in item["exists"]),
            "open_assignment_local",
        )
    result = contract["result"]
    require(
        not result
        or contract["return_binder"]
        and contract["return_binder"]["symbol"] == result
        and result not in shared | lists.keys() | {d["symbol"] for d in b["exists"]},
        "invalid_assignment_result",
    )

    def typed(item, shape):
        return all(
            (d["symbol"] in shape) == (_type(d) == "list Z") for d in item["exists"]
        )

    scalars = {d["symbol"] for d in args.values() if d["layout"]["kind"] == "basic"} | {
        d["symbol"] for d in logic.values() if _type(d) == "Z"
    }
    q = Quotient(shared, lists)
    lib = Evaluator(rules)
    supplied = {k: list(map(int, v)) for k, v in lists.items() if v is not None}
    info = record["finite_models"] = {"checked": 0}
    candidate = None
    seen = set()
    for env in _scalars(q, a, scalars, fixed, lists, before):
        try:
            shape = _extents(lib, pre, env)
        except Unsupported:
            continue
        require(
            lists.keys() <= shape.keys() and typed(a, shape), "unresolved_input_extent"
        )
        if any(len(v) != shape[k] for k, v in supplied.items()):
            continue
        names = [*lists, *(d["symbol"] for d in a["exists"])]
        digits = list(range(6)) + [-1]
        for inp in _assignments(env, names, shape, supplied, digits, inputs=True):
            values = env | inp
            if not lib.accepts(pre, values):
                continue
            info["checked"] += 1
            if info["checked"] > 96:
                break
            entry = {d["symbol"]: inp[d["symbol"]] for d in a["exists"]}
            shared_data = {k: v for k, v in values.items() if k not in entry}
            shape_out = _extents(lib, post, shared_data)
            exits = []
            locals_ = [d["symbol"] for d in b["exists"]]
            require(
                typed(b, shape_out),
                "unresolved_output_extent",
            )
            if result:
                locals_.append(result)
            for row in _assignments(shared_data, locals_, shape_out, {}, digits):
                if "return" in outcome and result and row[result] != outcome["return"]:
                    continue
                if not lib.accepts(post, shared_data | row):
                    continue
                output = _image(post, row, (result, row[result]) if result else None)
                if output not in exits:
                    exits.append(output)
                if len(exits) >= 3:
                    break
            restriction = replace(
                case,
                arguments=case.arguments
                | {k: env[d["symbol"]] for k, d in args.items() if d["symbol"] in env},
                values={k: shared_data[d["symbol"]] for k, d in logic.items()},
            )
            if not exits:
                exits = [{"text": "PROP[0 == 1] LOCAL[] SEP[]", "exists": []}]
            image = contract | {"require": [_image(pre, entry)], "ensure": exits}
            trial = (image, restriction)
            if candidate is None:
                candidate = trial
                if record.get("vary") and not b["exists"]:
                    yield trial
            if not record.get("vary") or len(exits) > 1:
                yield trial
                if not record.get("vary"):
                    return
            if len(seen) >= 8:
                return
            if len(exits) > 1:
                seen.add(str(shared_data))
        if info["checked"] > 96:
            break
    if lib.dropped:
        info["incomplete"] = sorted(lib.dropped)[:3]
    if candidate is not None:
        yield candidate
