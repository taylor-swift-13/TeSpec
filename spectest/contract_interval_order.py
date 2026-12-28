"""Prove a symbolic sequence image by sorting an interval of occurrences.

A permutation of the interval can send any one occurrence to an endpoint
and sort the others. At every other position the sequence stays unchanged.
Compile the goals at arbitrary integer coordinates, then instantiate just
the read laws of this construction at the resulting finite set of indices.
No concrete length, elements, or distinctness assumptions are needed.
"""

from itertools import combinations

import z3

from .auto_definitions import require
from .contract_ground import _ARITH, _COMPARE, _EXTREMA, Var, _and
from .heap_encoding import Unsupported


def _op(t):
    return t[0] if isinstance(t, tuple) else None


def _both(t):
    if _op(t) == "=":
        yield t[1], t[2]
        yield t[2], t[1]


def _within(x, bounds):
    lo, hi = bounds
    return z3.And(lo <= x, x <= hi)


class _Observation:
    """Universal coordinates are local to each positive goal. Require
    may be instantiated at any of them, including the extremum's index.
    Implication guards are restricted to quantifier-free scalar formulas.
    """

    def __init__(self, ctx):
        self.ctx = ctx
        self.result = None
        self.values = {
            s: z3.FreshConst(z3.ArraySort(z3.IntSort(), z3.IntSort()))
            for s in (ctx.src, ctx.out)
        }
        self.coords = [z3.FreshInt("index") for _ in range(8)]
        self.indices = set()
        self.slices = []

    def expr(self, t, env):
        if type(t) is int:
            return z3.IntVal(t)
        if isinstance(t, Var):
            return env[t]
        if isinstance(t, str):
            if self.result is not None and t == self.ctx.ret:
                t = self.result
            else:
                return self.ctx.env[t]
        op, *args = t
        if op == "Zlength":
            (seq,) = args
            return self.ctx.lengths[seq]
        if op == "Znth":
            index, seq, default = args
            i = self.expr(index, env)
            # Znth is nth (Z.to_nat index) and a default at the upper end.
            i = z3.simplify(z3.If(i < 0, 0, i))
            self.indices.add(i)
            return z3.If(
                i < self.ctx.size, self.values[seq][i], self.expr(default, env)
            )
        if op == "Z.quot":
            a, b = (self.expr(x, env) for x in args)
            b = z3.simplify(b)
            require(z3.is_int_value(b) and b.as_long() != 0, "unknown_divisor")
            d = abs(b.as_long())
            quot = z3.If(a < 0, -((-a) / d), a / d)
            return quot if b.as_long() > 0 else -quot
        fn = (
            _ARITH.get(op)
            or _COMPARE.get(op)
            or {"/\\": z3.And, "\\/": z3.Or, "->": z3.Implies, "~": z3.Not}.get(op)
        )
        require(fn, "unsupported_observation")
        return fn(*(self.expr(x, env) for x in args))

    def scalar(self, t):
        """An interval or extracted position must be fixed before writing."""
        if _op(t) in _ARITH or _op(t) == "Z.quot":
            return all(self.scalar(x) for x in t[1:])
        return (
            type(t) is int
            or t in self.ctx.env
            or _op(t) == "Zlength"
            and t[1] in self.values
        )

    def segment(self, t, env):
        if _op(t) == "sublist":
            _, l, r, seq = t
            require(
                seq in self.values and self.scalar(l) and self.scalar(r), "open_slice"
            )
            return self.expr(l, env), self.expr(r, env), seq
        require(t in self.values, "unknown_sequence")
        return z3.IntVal(0), self.ctx.size, t

    def goal(self, t, env, post):
        op = _op(t)
        if op == "/\\":
            return z3.And(*(self.goal(x, env, post) for x in t[1:]))
        if op == "->":
            return z3.Implies(self.expr(t[1], env), self.goal(t[2], env, post))
        if op == "forall":
            _, vs, body = t
            require(
                len(set(vs) - env.keys()) == len(vs)
                and len(env) + len(vs) <= len(self.coords),
                "invalid_indices",
            )
            loc = {v: self.coords[len(env) + i] for i, v in enumerate(vs)}
            return self.goal(body, env | loc, post)
        for term, answer in _both(t):
            if _op(term) in _EXTREMA:
                kind, v, guard, projection = term
                require(
                    isinstance(v, Var) and v not in env and len(env) < len(self.coords),
                    "invalid_extremum",
                )
                loc = env | {v: self.coords[len(env)]}
                a = self.expr(answer, env)
                f = self.expr(projection, loc)
                bound = z3.Implies(
                    self.expr(guard, loc),
                    f <= a if kind == "max_value_of_subset" else f >= a,
                )
                if not post:
                    return bound
                # Domination alone does not prove an attained extremum.
                chosen = self.result if answer == self.ctx.ret else answer
                require(_op(chosen) == "Znth", "missing_arg_extremum")
                loc = env | {v: self.expr(chosen[1], env)}
                return z3.And(
                    bound, self.expr(guard, loc), self.expr(projection, loc) == a
                )
        if (
            op == "Permutation"
            or op == "="
            and any(_op(s) == "sublist" or s in self.values for s in t[1:])
        ):
            require(post and not env, "nested_slice")
            _, x, y = t
            l, r, x = self.segment(x, env)
            a, b, y = self.segment(y, env)
            if x != y:
                self.slices.append((l, r, op == "Permutation"))
            return z3.And(0 <= l, l <= r, r <= self.ctx.size, l == a, r == b)
        return self.expr(t, env)

    def frame(self, left, right):
        """A slice disjoint from the modified interval is identical. A
        slice containing it preserves all multiplicities."""
        yield z3.And(0 <= left, left <= right, right <= self.ctx.size)
        for a, b, perm in self.slices:
            stable = z3.Or(b <= left, right <= a, a == b, left == right)
            yield z3.Or(stable, z3.And(a <= left, right <= b)) if perm else stable

    def laws(self, left, right, anchor, direction):
        src, dst = self.values[self.ctx.src], self.values[self.ctx.out]
        for i in self.indices:
            yield z3.Implies(
                i < self.ctx.size, _within(dst[i], self.ctx.bounds[self.ctx.src])
            )
            yield z3.Implies(z3.Or(i < left, right <= i), src[i] == dst[i])
        if anchor is not None:
            i, side = anchor
            if side == "last":
                right = right - 1
                yield dst[right] == src[i]
            else:
                yield dst[left] == src[i]
                left = left + 1
        for i, j in combinations(self.indices, 2):
            inside = z3.And(left <= i, i < right, left <= j, j < right)
            yield z3.Implies(
                inside,
                z3.If(
                    i < j,
                    direction * dst[i] <= direction * dst[j],
                    direction * dst[j] <= direction * dst[i],
                ),
            )


def derive(ctx):
    require(
        ctx.out and ctx.src and ctx.inputs == {ctx.src} and ctx.src != ctx.out,
        "not_reordering",
    )
    post = [x for f in ctx.post.facts for x in _and(ctx.ast(f))]
    # A named occurrence can both supply the return and be moved, even
    # when other elements have the same value.
    obs = _Observation(ctx)
    positions = {}
    for atom in post:
        for x, y in _both(atom):
            if _op(y) != "Znth" or y[2] != ctx.src:
                continue
            if x == ctx.ret:
                obs.result = y
            elif _op(x) != "Znth" or x[2] != ctx.out:
                continue
            _, index, _, default = y
            require(obs.scalar(index) and obs.scalar(default), "open_extraction")
            positions[index] = obs.expr(index, {})
    require(not ctx.ret or obs.result is not None, "unbound_return")
    goals = [obs.goal(t, {}, True) for t in post]
    intervals = dict.fromkeys((l, r) for l, r, p in obs.slices if p)
    require(intervals, "no_permutation")
    assumptions = []
    for f in ctx.pre.facts:
        try:
            assumptions.append(obs.goal(ctx.ast(f), {}, False))
        except (KeyError, Unsupported):
            continue
    if obs.result is not None:
        goals.append(_within(obs.expr(obs.result, {}), ctx.layout))
    for x in ctx.bounds[ctx.src]:
        goals.append(_within(x, ctx.storage))
    require(len(obs.indices) <= 24, "observation_budget")
    src = obs.values[ctx.src]
    for i in obs.indices:
        assumptions.append(
            z3.Implies(i < ctx.size, _within(src[i], ctx.bounds[ctx.src]))
        )
    for left, right in intervals:
        if not ctx.prove(*obs.frame(left, right)):
            continue
        anchors = [None]
        for k in positions.values():
            if ctx.prove(left <= k, k < right):
                anchors.extend([(k, "last"), (k, "first")])
        for anchor in anchors:
            for direction in (-1, 1):
                laws = list(obs.laws(left, right, anchor, direction))
                if ctx.prove(z3.Implies(z3.And(assumptions + laws), z3.And(goals))):
                    return {
                        "orientation": "descending" if direction < 0 else "ascending",
                        "interval": [str(z3.simplify(x)) for x in (left, right)],
                        "extracted": [str(anchor[0]), anchor[1]] if anchor else None,
                        "reads": len(obs.indices),
                    }
    raise Unsupported("unproved_ordered_interval")
