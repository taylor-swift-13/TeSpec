"""A maximizing interval can supply both a scalar length and a stored slice."""

import re

import z3

from .auto_definitions import ID, require
from .contract_ground import Var, _and
from .contract_interval_values import Domain, guarded, is_op, occurs, replace


def join_suffix(ctx, calls):
    """Reassemble a prefix and its disjoint uninitialized suffix. Delay
    payment for the prefix until the selected length is known."""
    if not ctx.ret or not ctx.post.names:
        return calls, None
    for prefix in calls:
        _, op, args = prefix
        if (
            not op.endswith(".full")
            or len(args) != 3
            or ctx.ret not in re.findall(ID, args[1])
        ):
            continue
        ptr, size, contents = args
        m = re.fullmatch(
            rf"app\{{Z\}}\(({ID}), cons\{{Z\}}\((-?\d+), nil\{{Z\}}\)\)", contents
        )
        if m:
            name, tail = m[1], int(m[2])
        else:
            name, tail = contents, None
        require(
            tuple(ctx.post.names) == (name,) and not ctx.inputs & {name}, "open_prefix"
        )
        (suffix,) = [
            t
            for t in calls
            if t[1] == op[:-5] + ".undef_seg" and t[2][:2] == (ptr, size)
        ]
        _, _, cap = suffix[2]
        rest = list(calls)
        rest.remove(suffix)
        rest.remove(prefix)
        rest.append(("", op, (ptr, cap, name)))
        return rest, (size, tail)
    return calls, None


def _alpha(t, bound=()):
    if isinstance(t, Var) and t in bound:
        return ("local", bound.index(t))
    if is_op(t, "forall"):
        return ("forall", len(t[1]), _alpha(t[2], bound + t[1]))
    if isinstance(t, tuple):
        return tuple(_alpha(x, bound) for x in t)
    return t


def _check_constraint(d, f):
    if is_op(f, "forall"):
        vs, gates, body = guarded(f)
        scope = d.bind({x: z3.FreshInt("idx") for x in vs})
        local = scope.assume(*(scope.term(t) for t in gates))
        for t in body:
            _check_constraint(local, t)
    elif is_op(f, "=") and is_op(f[1], "Znth") and is_op(f[2], "Znth"):
        _, a, b = f
        require(
            a[2:] == b[2:] and d.prove(d.term(a[1]) == d.term(b[1])),
            "unproved_equal_reads",
        )
    else:
        require(d.prove(d.term(f)), "invalid_segment_seed")


def select(ctx, facts):
    """Admit explicit argmax only if the comparison ranges over exactly
    the same predicate as the chosen witness, modulo bound variable names."""
    answer, out = ctx.ret, ctx.out
    require(
        out and ctx.inputs == ctx.bounds.keys() and ctx.src is None,
        "unavailable_prefix",
    )
    top = list(facts)
    top.remove(("=", answer, ("Zlength", out)))
    (claim,) = [t for t in top if is_op(t, "exists")]
    top.remove(claim)
    _, (start,), body = claim
    atoms = list(_and(body))
    (value,) = [t for t in atoms if is_op(t, "=") and t[1] == out]
    _, _, (op, lo, hi, src) = value
    require(
        op == "sublist"
        and lo == start
        and hi == ("+", start, answer)
        and src in ctx.bounds,
        "open_slice",
    )
    atoms.remove(value)
    (best,) = [
        t
        for t in atoms
        if is_op(t, "forall")
        and len(t[1]) == 2
        and is_op(t[2], "->")
        and t[2][2] == ("<=", t[1][1], answer)
    ]
    atoms.remove(best)
    a, b = best[1]
    domain = best[2][1]
    require(
        not any(occurs(x, domain) for x in (start, answer, out))
        and [_alpha(t) for t in atoms]
        == [_alpha(t) for t in _and(replace(domain, {a: start, b: answer}))],
        "different_objective_domains",
    )
    d = Domain(ctx)
    # One admissible point establishes nonemptiness independently of
    # the upper bound. Compare all reads symbolically at that point.
    seed = d.bind({start: z3.IntVal(0), answer: z3.IntVal(1)})
    for f in atoms:
        _check_constraint(seed, f)
    i, k = z3.FreshInt("start"), z3.FreshInt("count")
    point = d.bind({start: i, answer: k})
    any_point = point.assume(*(point.term(f) for f in atoms if not is_op(f, "forall")))
    require(
        any_point.prove(0 <= i, 0 <= k, i + k <= ctx.lengths[src]), "unbounded_slice"
    )
    # Every eligible length is in [0,n], so a maximum is attained.
    # The witness chosen at the maximum pays for the exact prefix.
    witness = any_point.assume(k >= 1).bind({("Zlength", out): k})
    size, tail = ctx.prefix
    lower, upper = ctx.storage
    l, h = ctx.bounds[src]
    require(tail is None or lower <= tail <= upper, "untyped_trailer")
    used = witness.term(ctx.ast(size))
    require(
        witness.prove(
            used == k + int(tail is not None),
            used <= ctx.size,
            lower <= l,
            h <= upper,
            ctx.layout[0] <= k,
            k <= ctx.layout[1],
            *(witness.term(t) for t in top),
        ),
        "unpaid_prefix",
    )
    return {
        "source": src,
        "output": out,
        "trailer": tail,
        "length": size,
        "seed": [0, 1],
    }
