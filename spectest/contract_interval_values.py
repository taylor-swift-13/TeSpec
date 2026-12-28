"""Attainment without enumeration.

A bounded nonempty set of *integer scores* attains both extrema, even
when the search space is not finite. Prove a bound on every score and
produce one admissible argument independently. For an outer max (min),
the seed's score is also a lower (upper) bound on the result.
"""

import re
from dataclasses import dataclass, field

import z3

from .auto_definitions import ID, require
from .contract_ground import (
    _ARITH,
    _COMPARE,
    _EXTREMA,
    _and,
    _distinct,
    _parameters,
)


def is_op(t, *ops):
    return isinstance(t, tuple) and t and t[0] in ops


def replace(t, env):
    if t in env:
        return env[t]
    if isinstance(t, tuple):
        return tuple(replace(x, env) for x in t)
    return t


def occurs(x, t):
    return x == t or isinstance(t, tuple) and any(occurs(x, u) for u in t)


def guarded(node):
    _, axes, body = node
    test = []
    while is_op(body, "->"):
        test.extend(_and(body[1]))
        body = body[2]
    return axes, test, list(_and(body))


def interval(terms, v):
    """Normalize an exact conjunction to the half-open interval [a,b)."""
    lo, hi = [], []
    for op, a, b in terms:
        if op in (">", ">="):
            op, a, b = ("<" if op == ">" else "<="), b, a
        require(op in ("<", "<="), "noninterval")
        if a == v and not occurs(v, b):
            hi.append(b if op == "<" else ("+", b, 1))
        else:
            require(b == v and not occurs(v, a), "unrelated_interval_bound")
            lo.append(a if op == "<=" else ("+", a, 1))
    (a,), (b,) = lo, hi
    return a, b


@dataclass
class Domain:
    ctx: object
    env: dict = field(default_factory=dict)
    guards: tuple = ()

    def bind(self, env):
        return Domain(self.ctx, self.env | env, self.guards)

    def assume(self, *facts):
        return Domain(self.ctx, self.env, self.guards + facts)

    def prove(self, *goals):
        return self.ctx.prove(z3.Implies(z3.And(*self.guards), z3.And(*goals)))

    def term(self, t):
        if type(t) is int:
            return z3.IntVal(t)
        if t in self.env:
            return self.env[t]
        if isinstance(t, str):
            return self.ctx.env[t]
        op, *args = t
        if op == "Zlength":
            (seq,) = args
            return self.ctx.lengths[seq]
        a, b = args
        if op == "Z.pow":
            require(type(a) is int and a >= 1, "unknown_power")
            exp = self.term(b)
            # Fresh on every evaluation would lose equal occurrences. The
            # integer function abstracts all positive exponents jointly.
            power = z3.Function(
                "interval.power", z3.IntSort(), z3.IntSort(), z3.IntSort()
            )
            return z3.If(exp < 0, 0, z3.If(exp == 0, 1, 1 + z3.Abs(power(a, exp))))
        return (_ARITH | _COMPARE)[op](self.term(a), self.term(b))

    def inside(self, seq, lo, hi):
        require(
            seq in self.ctx.bounds
            and self.prove(0 <= lo, lo < hi, hi <= self.ctx.lengths[seq]),
            "unproved_interval",
        )

    def sum_range(self, seq, count):
        lower, upper = self.ctx.bounds[seq]
        return z3.simplify(count * z3.If(lower < 0, lower, 0)), z3.simplify(
            count * z3.If(upper > 0, upper, 0)
        )


def _seed_list(d, v, atoms, index):
    """Check an empty or singleton candidate. No assumptions about the
    comparison of input elements are necessary on vacuous pair domains."""
    chosen = [] if index is None else [index]
    env = {("Zlength", v): z3.IntVal(len(chosen))}
    sub = d.bind(env)

    def prove(atom, scope):
        if is_op(atom, "NoDup") and atom[1:] == (v,):
            return True
        if is_op(atom, "Forall") and atom[3] == v:
            _, var, p, _ = atom
            return all(prove(t, scope.bind({var: j})) for j in chosen for t in _and(p))
        if is_op(atom, "forall"):
            axes, conditions, _ = guarded(atom)
            local = scope.bind({k: z3.FreshInt("index") for k in axes})

            def guard(t):
                if is_op(t, "In") and t[2] == v:
                    return z3.Or([local.term(t[1]) == j for j in chosen])
                return local.term(t)

            return local.prove(z3.Not(z3.And([guard(t) for t in conditions])))
        if is_op(atom, "=") and is_op(atom[1], "Znth") and atom[1][2] == v and chosen:
            return scope.prove(
                scope.term(atom[1][1]) == 0, index == scope.term(atom[2])
            )
        return scope.prove(scope.term(atom))

    return all(prove(a, sub) for a in atoms)


def _selections(d, var, guard, metric):
    atoms = list(_and(guard))
    ((_, idx, condition, _),) = [t for t in atoms if is_op(t, "Forall") and t[3] == var]
    lo, hi = map(d.term, interval(_and(condition), idx))
    require(
        d.prove(lo <= hi) and (("NoDup", var) in atoms or _distinct(var, atoms)),
        "unbounded_selection",
    )
    count = hi - lo
    if metric == ("Zlength", var):
        # Prefer a singleton if it is needed to prove a positive lower bound.
        if d.prove(count > 0) and _seed_list(d, var, atoms, hi - 1):
            return (0, count), 1, "distinct_indices"
        require(_seed_list(d, var, atoms, None), "empty_selection_domain")
        return (0, count), 0, "distinct_indices"
    require(is_op(metric, "sum") and is_op(metric[1], "map"), "unknown_metric")
    _, x, read, items = metric[1]
    require(
        items == var
        and is_op(read, "Znth")
        and read[1] == x
        and read[2] in d.ctx.bounds
        and d.prove(0 <= lo, hi <= d.ctx.lengths[read[2]])
        and _seed_list(d, var, atoms, None),
        "open_weight_domain",
    )
    return d.sum_range(read[2], count), 0, "distinct_weights"


def _attained_bound(d, var, guard):
    """An attained universal bound is itself the optimum. Its singleton
    image has identical min and max, whichever operator surrounds it."""
    facts = list(_and(guard))
    (witness,) = [f for f in facts if is_op(f, "exists")]
    facts.remove(witness)
    require(d.prove(*(d.term(t) for t in facts)), "failed_side_condition")
    _, (x,), body = witness
    terms = list(_and(body))
    (comparison,) = [f for f in terms if is_op(f, "forall")]
    (value,) = [t for t in terms if is_op(t, "=") and t[1] == var]
    terms.remove(comparison)
    terms.remove(value)
    _, _, read = value
    require(
        is_op(read, "Znth") and read[1] == x and type(read[3]) is int, "not_projection"
    )
    (i,), conditions, (goal,) = guarded(comparison)
    lo, hi = interval(terms, x)
    require(
        interval(conditions, i) == (lo, hi)
        and is_op(goal, "<=", ">=")
        and goal[1:] == (replace(read, {x: i}), var),
        "unattained_bound",
    )
    d.inside(read[2], d.term(lo), d.term(hi))
    return d.ctx.bounds[read[2]], None, "attained_bound"


def _base(ctx, atom, x):
    """Unconditional constructor of an indexed proposition, with the
    same parameters. Its last argument supplies the attainment witness."""
    _, name, *args = atom
    (kind, _, groups, ty, body), _ = ctx.owners[name].declarations[name]
    names = list(_parameters(groups))
    require(
        kind == "Inductive"
        and ty == "Z -> Prop"
        and args[-1] == x
        and len(args) == len(names) + 1
        and not occurs(x, tuple(args[:-1]))
        and name not in names,
        "opaque_domain",
    )
    for part in body.split("|"):
        m = re.fullmatch(rf"{ID} : {name} ((?:{ID} )*)(-?\d+)", part.strip())
        if m and m[1].split() == names:
            return int(m[2])
    raise ValueError("missing_base")


def _score(d, var, guard, metric):
    if isinstance(var, tuple):
        a, b = var
        require(
            is_op(metric, "sum")
            and is_op(metric[1], "sublist")
            and metric[1][1:3] == (a, b),
            "unknown_interval_metric",
        )
        seq = metric[1][3]
        length = d.ctx.lengths[seq]
        i, j = z3.Ints("interval.low interval.high")
        terms = list(_and(guard))
        path = d.bind({a: i, b: j})
        path.assume(*(path.term(t) for t in terms)).inside(seq, i, j)
        # An explicit nonempty interval is enough, even with additional
        # constraints on the endpoints. Verify its guard independently.
        for u, v in [(0, 1), (0, length), (length - 1, length)]:
            seed = d.bind(
                {
                    a: z3.IntVal(u) if type(u) is int else u,
                    b: z3.IntVal(v) if type(v) is int else v,
                }
            )
            if d.prove(*(seed.term(t) for t in terms)):
                return d.sum_range(seq, length), None, "interval_sum"
        raise ValueError("no_interval_seed")
    if is_op(metric, "Znth") and metric[1] == var:
        lo, hi = interval(_and(guard), var)
        d.inside(metric[2], d.term(lo), d.term(hi))
        return d.ctx.bounds[metric[2]], None, "range_projection"
    if metric == var and is_op(guard, "exists"):
        _, (items,), body = guard
        atoms = list(_and(body))
        (eq,) = [a for a in atoms if is_op(a, "=") and a[1] == var]
        atoms.remove(eq)
        require(
            not occurs(var, tuple(atoms)) and not occurs(var, eq[2]), "circular_score"
        )
        # Eliminate the locally defined objective coordinate.
        source = atoms.pop()
        for f in atoms:
            source = ("/\\", f, source)
        return _selections(d, items, source, eq[2])
    if metric == var and any(is_op(t, "exists") for t in _and(guard)):
        return _attained_bound(d, var, guard)
    if metric == var:
        facts = list(_and(guard))
        (relation,) = [a for a in facts if is_op(a, "inductive")]
        facts.remove(relation)
        seed = _base(d.ctx, relation, var)
        lo, hi = map(d.term, interval(facts, var))
        require(d.prove(lo <= seed, seed < hi), "excluded_base")
        return (lo, hi - 1), seed, "bounded_filter"
    return _selections(d, var, guard, metric)


def extremum(d, expr):
    op, variable, guard, metric = expr
    require(op in _EXTREMA, "unknown_order")
    (lo, hi), seed, rule = _score(d, variable, guard, metric)
    value = z3.FreshInt("attained")
    facts = [lo <= value, value <= hi]
    if seed is not None:
        facts.append(value >= seed if _EXTREMA[op] is max else value <= seed)
    return (
        value,
        facts,
        {"order": "max" if _EXTREMA[op] is max else "min", "domain": rule},
    )
