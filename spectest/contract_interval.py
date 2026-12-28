"""Symbolic array domains. Indices are mathematical integers, never samples.

Every owned segment has a visible shape and one buffer of exactly that
shape on exit. Rewriting it creates an obligation at every active slot.
All other slots may keep their old value or receive a representable default.
"""

import itertools
import re
from dataclasses import dataclass

import z3

from . import auto_definitions as defs
from . import qcp_import as qcp
from .auto_definitions import ID, require, unparen
from .contract_branch import checked_branch
from .contract_extended_cover import _MISS
from .contract_ground import _BUILTINS, _EXTREMA, Ground, Var, _and, _parts
from .contract_interval_values import (
    Domain,
    extremum,
    guarded,
    interval,
    is_op,
    occurs,
    replace,
)
from .contract_sequence_entry import _scope, _view
from .contract_synthesis import Arm
from .heap_encoding import type_info

_EXTRA = {"app", "cons", "map", "NoDup", "Z.abs"}


class Syntax(Ground):
    """Use the same binder identities as ground evaluation. Keep projections
    of product indices separate so both coordinates can be quantified."""

    def _operator(self, name, args, imports):
        if name in {"NoDup", "Z.abs"}:
            require(
                "Coq.Lists.List" in imports and len(args) == 1,
                "unverified_list_law",
            )
            return (name, *args)
        return super()._operator(name, args, imports)

    def _parse(self, text, env, scope):
        t = unparen(text)
        if m := re.fullmatch(
            r"(forall|exists) ((?:[A-Za-z_][A-Za-z_0-9']* )*[A-Za-z_][A-Za-z_0-9']*), (.+)",
            t,
        ):
            names = m[2].split()
            require(
                len(set(names)) == len(names) <= 5
                and not set(names) & (_BUILTINS | _EXTRA | self.declarations.keys()),
                "ambiguous_index",
            )
            local = {name: self._fresh() for name in names}
            self.budget -= 1
            require(self.budget >= 0, "binder_budget")
            return (m[1], tuple(local.values()), self._parse(m[3], env | local, scope))
        if t.startswith("map "):
            f, lam, xs = _parts(t)
            m = re.fullmatch(rf"\(fun ({ID}) => (.+)\)", lam)
            require(
                f == "map"
                and m
                and not ({"map", m[1]} & (env.keys() | _BUILTINS))
                and "Coq.Lists.List" in scope,
                "unknown_mapping",
            )
            v = self._fresh()
            return (
                "map",
                v,
                self._parse(m[2], env | {m[1]: v}, scope),
                self._parse(xs, env, scope),
            )
        if t.partition(" ")[0] in _EXTREMA and "let '" in t:
            op, order, domain, score, answer = _parts(t)
            require(order == "Z.le" and op not in env, "unverified_product_order")
            pair = (self._fresh(), self._fresh())

            def project(lam):
                m = re.fullmatch(
                    rf"\(fun ({ID}) : Z \* Z => let '\(({ID}), ({ID})\) := \1 in (.+)\)",
                    lam,
                )
                require(
                    m
                    and len(set(m.groups()[:3])) == 3
                    and not set(m.groups()[:3]) & (_BUILTINS | env.keys() | _EXTRA)
                    and m[1] not in re.findall(ID, m[4]),
                    "open_projection",
                )
                return self._parse(m[4], env | dict(zip(m.groups()[1:3], pair)), scope)

            ext = self._operator(op, [pair, project(domain), project(score)], scope)
            return ("=", ext, self._parse(answer, env, scope))
        return super()._parse(text, env, scope)


def _limits(ty):
    t = type_info(ty, 32)
    return t.lower, t.upper


@dataclass(frozen=True)
class Buffer:
    key: tuple
    name: str | None
    size: object
    bounds: tuple


def _buffers(branch, ctx):
    result = {}
    arm = ctx.arm
    calls = list(branch.calls())
    if branch is ctx.post:
        from .contract_interval_slice import join_suffix

        calls, ctx.prefix = join_suffix(ctx, calls)
    for _, op, args in calls:
        if "." not in op:
            module, measure, _ = _view(ctx.owners[op], op)
            ptr, name = args
            key = (op, ptr, name)
            require(
                name in ctx.inputs and key not in result and ptr in arm.args,
                "unobserved_view",
            )
            ctx.used.extend([op, measure])
            result[key] = Buffer(
                key, name, arm.lengths[name], _limits(qcp.ARRAYS[module])
            )
            continue
        module, field = op.split(".")
        ty = qcp.ARRAYS[module]
        require(
            ty != "ptr" and field in ("full", "undef_full", "seg", "undef_seg"),
            "untyped_segment",
        )
        if field.startswith("undef_"):
            name = None
        else:
            *args, name = args
            require(re.fullmatch(ID, name), "open_contents")
        if field.endswith("full"):
            ptr, end = args
            start = "0"
        else:
            ptr, start, end = args
        key = (module, ptr, start, end)
        require(
            ptr in arm.args
            and key not in result
            and set(re.findall(ID, start + " " + end)) <= arm.args.keys(),
            "hidden_buffer",
        )
        size = z3.simplify(arm.expression(end) - arm.expression(start))
        require(z3.is_int(size), "noninteger_size")
        result[key] = Buffer(key, name, size, _limits(ty))
    return result


class Context:
    def __init__(self, c, rules):
        from .contract_query import _scalar_kind, _type

        (entry,), (exit_,) = c["require"], c["ensure"]
        self.c, self.pre, self.post = c, checked_branch(entry), checked_branch(exit_)
        self.ret = c["result"]
        require(
            not self.pre.names
            and not c.get("globals")
            and all(_type(d) == "list Z" for d in c["with"] + exit_["exists"])
            and all(
                _type(a) == "Z" and a["layout"]["kind"] in {"basic", "pointer"}
                for a in c["args"]
            )
            and (not self.ret or c["return_layout"]["kind"] == "basic"),
            "interval_signature",
        )
        self.layout = _limits(_scalar_kind(c["return_layout"])) if self.ret else None
        self.inputs = {d["symbol"] for d in c["with"]}
        require(
            all(
                op.partition(".")[0] in qcp.ARRAYS or "." not in op
                for _, op, _ in self.pre.calls()
            ),
            "not_integer_arrays",
        )
        self.arm = arm = Arm(c, rules, self.pre)
        self.env, self.lengths = arm.env, arm.lengths
        self.owners = _scope(rules, Syntax)
        self.names = arm.shared | set(self.post.names) | {self.ret}
        require(
            not self.names & (self.owners.keys() | _EXTRA | _BUILTINS)
            and not _EXTRA & self.owners.keys(),
            "ambiguous_interval_op",
        )
        self.used = []
        self.ids = itertools.count()
        for owner in set(self.owners.values()):
            require("AUXLib.ListLib" in owner.imports, "unverified_sequence_operators")
            owner.budget = 8192
            owner.used = self.used
            owner.count = self.ids
        self._cache = {}
        self._solver = None
        before, after = _buffers(self.pre, self), _buffers(self.post, self)
        require(before and before.keys() == after.keys(), "different_array_frame")
        self.bounds = {}
        self.outputs = {}
        self.origins = {}
        for key, src in before.items():
            dst = after[key]
            arm.guards.append(src.size >= 0)
            if src.name:
                require(
                    src.name in self.inputs and src.name not in self.bounds,
                    "repeated_segment",
                )
                self.bounds[src.name] = tuple(map(z3.IntVal, src.bounds))
                arm.guards.append(self.lengths[src.name] == src.size)
            if dst.name != src.name:
                require(
                    dst.name in self.post.names and dst.name not in self.outputs,
                    "nonlocal_write",
                )
                self.lengths[dst.name] = dst.size
                self.outputs[dst.name] = dst
                self.origins[dst.name] = src.name
        require(self.outputs.keys() == set(self.post.names), "unresolved_output")
        self.out = next(iter(self.outputs)) if len(self.outputs) == 1 else None
        if self.out:
            self.src = self.origins[self.out]
            self.size = self.lengths[self.out]
            self.storage = self.outputs[self.out].bounds
        if self.prefix:
            # Only unconditional scalar equalities from the entry may
            # determine the length of a source behind an encoding.
            for f in self.pre.facts:
                try:
                    t = self.ast(f)
                    if is_op(t, "=") and is_op(t[1], "Zlength") and t[2] in self.env:
                        arm.guards.append(self.lengths[t[1][1]] == self.env[t[2]])
                except _MISS:
                    continue

    def prove(self, *goals):
        if self._solver is None:
            self._solver = z3.Solver()
            self._solver.set(timeout=200)
            self._solver.add(*self.arm.guards)
        return self._solver.check(z3.Not(z3.And(*goals))) == z3.unsat

    def ast(self, text):
        if text not in self._cache:
            self._cache[text] = self._qcp(text, {})
        return self._cache[text]

    def _qcp(self, text, scope):
        s = unparen(text)
        if s in scope:
            return scope[s]
        if s in self.names:
            return s
        if re.fullmatch(r"-?\d+", s):
            return int(s)
        if s in ("INT_MIN", "INT_MAX", "UINT_MAX"):
            return {"INT_MIN": -(2**31), "INT_MAX": 2**31 - 1, "UINT_MAX": 2**32 - 1}[s]
        if m := re.fullmatch(rf"forall \(({ID}) : Z\), (.+)", s):
            v = Var(str(next(self.ids)))
            require(
                m[1] not in self.names | _BUILTINS | self.owners.keys(),
                "binder_capture",
            )
            return ("forall", (v,), self._qcp(m[2], scope | {m[1]: v}))

        def sub(a):
            return self._qcp(a, scope)

        for op in ("->", "&&", "==", "<=", ">=", "<", ">", "+", "-", "*"):
            if ab := defs.split_operator(s, " " + op + " "):
                a, b = ab
                require(
                    not any(
                        defs.split_operator(x, " " + k + " ")
                        for x in (a, b)
                        for k in (
                            ("+", "-")
                            if op in {"+", "-"}
                            else ("*",)
                            if op == "*"
                            else ()
                        )
                    ),
                    "ambiguous_arithmetic",
                )
                return ({"==": "=", "&&": "/\\"}.get(op, op), sub(a), sub(b))
        if s.startswith("- "):
            return ("-", 0, sub(s[2:]))
        if m := re.fullmatch(rf"({ID})\[(.+)\]", s):
            return ("Znth", sub(m[2]), sub(m[1]), 0)
        if m := re.fullmatch(rf"Zlength\{{Z\}}\(({ID})\)", s):
            return ("Zlength", sub(m[1]))
        op, args = qcp.call(s)
        require(
            op in self.owners and op not in scope,
            "unresolved_interval_function",
        )
        owner = self.owners[op]
        return owner._operator(op, [sub(a) for a in args], owner.imports)


def _inputs(ctx, d, facts):
    """An array known only through its relation can still be read at every
    index. Project a universally quantified table at singleton intervals."""
    decoders = {}
    for xs in sorted(ctx.inputs - ctx.bounds.keys()):
        n = ctx.lengths[xs]
        # The length must itself be visible. An arbitrary hidden bound
        # cannot define a common family of projections.
        require(
            any(
                is_op(a, "=")
                and a[1] == ("Zlength", xs)
                and a[2] in ctx.env
                and d.prove(n == ctx.env[a[2]])
                for a in facts
            ),
            "unobservable_length",
        )
        for clause in facts:
            if xs in decoders:
                break
            if not is_op(clause, "forall"):
                continue
            axes, gate, body = guarded(clause)
            for eq in body:
                if xs in decoders:
                    break
                if not (
                    is_op(eq, "=") and is_op(eq[1], *_EXTREMA) and is_op(eq[2], "Znth")
                ):
                    continue
                _, (_, v, p, score), (_, index, table, _) = eq
                if not (
                    table in ctx.bounds
                    and is_op(score, "Znth")
                    and score[1:3] == (v, xs)
                ):
                    continue
                lo, hi = interval(_and(p), v)
                probe = z3.FreshInt("read")
                for axis in axes:
                    at = d.bind({a: probe if a == axis else z3.IntVal(0) for a in axes})
                    slot = at.term(index)
                    if not at.assume(0 <= probe, probe < n).prove(
                        *(at.term(t) for t in gate),
                        at.term(lo) == probe,
                        at.term(hi) == probe + 1,
                        slot >= 0,
                        slot < ctx.lengths[table],
                    ):
                        continue
                    ctx.bounds[xs] = ctx.bounds[table]
                    decoders[xs] = {
                        "source": table,
                        "axis": axes.index(axis),
                        "arity": len(axes),
                    }
                    break
        require(xs in decoders, "unobservable_contents")
    return decoders


def _ranges(ctx, d, facts):
    """Strengthen a read only if the guard covers every valid subscript."""
    for clause in facts:
        if not is_op(clause, "forall") or len(clause[1]) != 1:
            continue
        (x,), gate, body = guarded(clause)
        for f in body:
            if not is_op(f, "<=", ">="):
                continue
            a, b = f[1:] if f[0] == "<=" else f[:0:-1]
            rd, term = (a, b) if is_op(a, "Znth") else (b, a)
            if not (is_op(rd, "Znth") and rd[1] == x and rd[2] in ctx.bounds):
                continue
            xs = rd[2]
            i = z3.FreshInt("read")
            try:
                value = z3.simplify(d.term(term))
                at = d.bind({x: i})
                if not z3.is_int_value(value) or not at.assume(
                    0 <= i, i < ctx.lengths[xs]
                ).prove(*(at.term(t) for t in gate)):
                    continue
                lo, hi = ctx.bounds[xs]
                if rd == a and value.as_long() < hi.as_long():
                    ctx.bounds[xs] = lo, value
                if rd == b and value.as_long() > lo.as_long():
                    ctx.bounds[xs] = value, hi
            except _MISS:
                continue


def _slot(d, axes, index, length):
    """A mixed-radix map is injective by unique Euclidean division.
    Prove the range of each digit before relying on the product rule."""
    if len(axes) == 1:
        (i,) = axes
        k = d.term(index)
        require(d.prove(k >= 0, k < length), "out_of_bounds")
        j = z3.FreshInt("other")
        # It suffices that the other tuple can reach this slot only at i.
        other = d.bind({i: j}).term(index)
        require(d.prove(z3.Implies(k == other, d.term(i) == j)), "colliding_slots")
        return 1
    require(is_op(index, "+") and is_op(index[1], "*"), "unknown_stride")
    (_, row, width), digit = index[1:]
    require(
        digit in axes
        and not any(occurs(x, width) for x in axes)
        and not occurs(digit, row),
        "variable_stride",
    )
    w = d.term(width)
    require(d.prove(w > 0, 0 <= d.term(digit), d.term(digit) < w), "invalid_digit")
    # Use an upper bound on the number of complete rows. When a product
    # is symbolic, cancel the identical width before asking the solver.
    factors = list(length.children()) if z3.is_mul(length) else []
    for n, factor in enumerate(factors):
        if z3.eq(factor, z3.simplify(w)):
            rows = z3.Product(factors[:n] + factors[n + 1 :])
            break
    else:
        rows = length / w
    return 1 + _slot(d, tuple(x for x in axes if x != digit), row, rows)


def _box(ctx, path, axes, body):
    """Intersect independent lower/upper cuts with the C storage interval.

    A nonempty integer interval contains its largest lower endpoint.
    Prove all conjuncts at that endpoint under the active guard. This
    also handles one-sided cuts, equalities and an empty index domain.
    """
    (target,) = {
        arg
        for t in body
        for arg in t[1:]
        if is_op(arg, "Znth") and arg[2] in ctx.outputs
    }
    _, index, name, _ = target
    rank = _slot(path, axes, index, ctx.lengths[name])
    lo, hi = ctx.outputs[name].bounds
    value = z3.IntVal(lo)
    for op, a, b in body:
        require(op in ("=", "<", "<=", ">", ">="), "noninterval_cut")
        if a == target:
            op, a, b = {"=": "=", "<": ">", "<=": ">=", ">": "<", ">=": "<="}[op], b, a
        if b == target and op in ("=", "<", "<="):
            lower = path.term(a) + int(op == "<")
            value = z3.If(lower > value, lower, value)
    at = path.bind({target: value})
    require(at.prove(value <= hi, *(at.term(t) for t in body)), "empty_slot")
    return name, {"rank": rank, "domain": "interval_intersection"}


def _column(ctx, d, clause):
    axes, guards, body = guarded(clause)
    path = d.bind({x: z3.FreshInt("axis") for x in axes})
    path = path.assume(*(path.term(t) for t in guards))
    constraints = [
        t for t in body if (is_op(t, "=") and is_op(t[1], *_EXTREMA)) or is_op(t, "<->")
    ]
    if not constraints:
        return _box(ctx, path, axes, body)
    (eq,) = constraints
    body.remove(eq)
    if eq[0] == "=":
        _, source, target = eq
        value, conditions, proof = extremum(path, source)
    else:
        # Any input predicate can be encoded by a false and a true value.
        _, test, source = eq
        require(
            is_op(test, "<>", "=")
            and type(test[2]) is int
            and is_op(source, "inductive"),
            "unproved_indicator",
        )
        target = test[1]
        value = z3.FreshInt("indicator")
        conditions = []
        proof = {"domain": "characteristic"}
    require(
        not any(occurs(x, source) for x in (*ctx.outputs, ctx.ret) if x),
        "circular_image",
    )
    require(is_op(target, "Znth") and target[2] in ctx.outputs, "unowned_target")
    _, index, name, _ = target
    lo, hi = ctx.outputs[name].bounds
    rank = _slot(path, axes, index, ctx.lengths[name])
    if eq[0] == "<->":
        a = test[2]
        require(lo <= a <= hi and lo < hi, "unrepresentable_indicator")
        b = lo if a != lo else hi
        conditions = [z3.Or(value == a, value == b)]
        proof["codes"] = [a, b]
    at = path.bind({target: value}).assume(*conditions)
    require(
        at.prove(lo <= value, value <= hi, *(at.term(t) for t in body)), "unpaid_column"
    )
    return name, {"rank": rank, **proof}


def _arrays(ctx, facts):
    pre = []
    for fact in ctx.pre.facts:
        try:
            pre.extend(_and(ctx.ast(fact)))
        except _MISS:
            continue
    d = Domain(ctx)
    decode = _inputs(ctx, d, pre)
    _ranges(ctx, d, pre)
    fields = {}
    numeric = []
    result = None
    for f in facts:
        if is_op(f, "forall"):
            _, guards, _ = guarded(f)
            # Lengths are fixed by visible capacities before any write.
            gate = replace(tuple(guards), {("Zlength", k): 0 for k in ctx.outputs})
            require(
                not any(occurs(x, gate) for x in (*ctx.outputs, ctx.ret) if x),
                "circular_domain",
            )
            name, rule = _column(ctx, d, f)
            require(name not in fields, "multiple_slot_definitions")
            fields[name] = rule
        elif ctx.ret and is_op(f, "=") and f[2] == ctx.ret and is_op(f[1], *_EXTREMA):
            require(
                result is None
                and not any(occurs(k, f[1]) for k in (*ctx.outputs, ctx.ret)),
                "circular_result",
            )
            value, conditions, result = extremum(d, f[1])
            d = d.bind({ctx.ret: value}).assume(*conditions)
        else:
            numeric.append(f)
    require(result or fields, "no_interval_image")
    goals = [d.term(t) for t in numeric]
    if ctx.ret:
        require(result, "missing_return")
        lo, hi = ctx.layout
        goals.extend([lo <= value, value <= hi])
    require(d.prove(*goals), "unproved_interval_post")
    return {
        "decoders": decode,
        "return": result,
        "columns": fields,
        "default": sorted(ctx.outputs.keys() - fields.keys()),
    }


def _derive(c, rules):
    from . import contract_interval_order
    from .contract_library import checked_layout

    ctx = Context(c, rules)
    facts = [t for f in ctx.post.facts for t in _and(ctx.ast(f))]
    if ctx.prefix:
        from .contract_interval_slice import select

        proof = {"selection": select(ctx, facts)}
    elif any(is_op(t, "Permutation") for t in facts):
        require(ctx.out and ctx.inputs == {ctx.src}, "open_permutation")
        proof = {"permutation": contract_interval_order.derive(ctx)}
    else:
        proof = _arrays(ctx, facts)
    checked_layout(rules.layout, rules.context[-1])
    return {
        "rule": "interval",
        "uniform": True,
        "expanded": sorted(set(ctx.used)),
        **proof,
    }


def derive(c, rules):
    try:
        # The rule must store or observe an integer segment. Reject other
        # proof shapes before resolving any library imports.
        if not any(
            op.partition(".")[0] in qcp.ARRAYS
            for _, op, _ in checked_branch(c["ensure"][0]).calls()
        ):
            return None
        return _derive(c, rules)
    except _MISS:
        return None
