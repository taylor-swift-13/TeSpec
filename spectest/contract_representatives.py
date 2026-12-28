"""Images of nonempty finite sequences modulo a decidable equivalence.

Take one occurrence per class, followed by all the remaining occurrences.
A finite nonempty prefix also has a minimum under any total preorder. No
compatibility between the class relation and the order is necessary: the
minimum is chosen only after the representatives have been selected.
"""

import operator
import re

import z3

from . import contract_order as order
from . import qcp_import as qcp
from .auto_definitions import ID, require, unparen
from .contract_branch import checked_branch
from .contract_extended_cover import _MISS, _each, _laws_of
from .contract_folds import _parts
from .contract_library import checked_layout
from .contract_synthesis import Arm
from .heap_encoding import type_info

_OPS = {
    "=": operator.eq,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}
_RESERVED = {"Zlength", "Znth", "Forall", "Permutation", "_"}


class _Prefix:
    """Check goals relative to a permutation and a symbolic cut and minimum.

    Local witnesses of representative lookups are constrained by their
    interval, never guessed from the definition of the caller's loop.
    """

    def __init__(self, lib, sort, xs, ys, n, cut, pivot, guards):
        self.lib, self.sort = lib, sort
        self.xs, self.ys = xs, ys
        self.n, self.cut, self.pivot = n, cut, pivot
        self.guards = guards
        self.equiv = self.order = None
        self.steps = 512
        self.opened = set()
        self.reserved = _RESERVED | lib.functions.keys() | lib.selectors.keys()

    def entails(self, context, *goals):
        require(
            order._entailed(z3.Implies(z3.And(self.guards + context), z3.And(goals))),
            "unverified_interval",
        )

    def law(self, fn, classes):
        selected = self.equiv if classes else self.order
        if selected:
            require(fn == selected, "inconsistent_relations")
            return
        _, types, k, _ = order._relation(self.lib, fn)
        require(types == [self.sort] * 2 and k == "Prop", "open_comparison")
        cmp = order._Comparison(self.lib)
        if classes:
            a, b, c = (cmp.symbol(self.sort) for _ in range(3))

            def same(x, y):
                return cmp.term(f"{fn} #a #b", {"#a": x, "#b": y})

            require(
                order._entailed(
                    z3.And(
                        same(a, a),
                        z3.Implies(same(a, b), same(b, a)),
                        z3.Implies(z3.And(same(a, b), same(b, c)), same(a, c)),
                    )
                ),
                "unproved_equivalence",
            )
            self.equiv = fn
        else:
            order._preorder(cmp, self.sort, fn + " #a #b", {})
            self.order = fn

    def value(self, text, env):
        text = unparen(text)
        if text in env:
            return env[text]
        if re.fullmatch("-?[0-9]+", text):
            return z3.IntVal(text)
        op, x = _parts(text)
        require(
            op == "Zlength"
            and isinstance(env[x], str)
            and env[x] in {self.xs, self.ys},
            "unknown_length",
        )
        return self.n

    def interval(self, parts, env):
        tests = []
        last = None
        start = 0
        for i, op in enumerate([*parts, None]):
            if op in _OPS or op is None:
                x = self.value(" ".join(parts[start:i]), env)
                require(z3.is_int(x), "noninteger_bound")
                if start:
                    tests.append(_OPS[parts[start - 1]](last, x))
                start, last = i + 1, x
        require(tests, "missing_inequality")
        return z3.And(tests)

    def pair(self, parts, env):
        fn, a, b = parts

        def read(arg):
            op, index, seq, _ = _parts(arg)
            require(
                op == "Znth" and isinstance(env[seq], str) and env[seq] == self.ys,
                "wrong_source",
            )
            v = self.value(index, env)
            require(z3.is_int(v), "noninteger_index")
            return v

        return fn, read(a), read(b)

    def lookup(self, body, env, local, context):
        """The representative can be anywhere in the prefix. Prove that
        the requested witness range covers that entire interval."""
        terms = _parts(body)
        require(
            not {"\\/", "->", "exists", "forall"}.intersection(terms), "open_lookup"
        )
        start = 0
        required = []
        pairs = []
        for i, op in enumerate([*terms, None]):
            if op in ("/\\", None):
                atom = _parts(" ".join(terms[start:i]))
                if set(atom) & _OPS.keys():
                    required.append(self.interval(atom, env))
                else:
                    pairs.append(self.pair(atom, env))
                start = i + 1
        ((fn, x, y),) = pairs
        self.law(fn, True)
        if y.eq(local):
            x, y = y, x
        require(x.eq(local) and not y.eq(local), "unbound_representative")
        self.entails(context, y >= 0, y < self.n)
        self.entails(context + [local >= 0, local < self.cut], *required)

    def unfold(self, fn, args, context=None):
        params, types, k, body = order._relation(self.lib, fn)
        require(
            k == "Prop"
            and len(params) == len(set(params))
            and not self.reserved.intersection(params),
            "open_predicate",
        )
        for v, ty in zip(args, types, strict=True):
            require(
                (
                    isinstance(v, str)
                    and v in {self.xs, self.ys}
                    and ty == "list " + self.sort
                )
                or (z3.is_int(v) and ty == "Z"),
                "bad_application",
            )
        self.opened.add(fn)
        self.check(body, dict(zip(params, args, strict=True)), context or [])

    def check(self, text, env, context):
        self.steps -= 1
        require(self.steps > 0, "unfold_budget")
        t = unparen(text)
        if t.startswith(("forall ", "exists ")):
            header, body = t.split(", ", 1)
            quant, *names = header.split()
            require(
                names
                and len(set(names)) == len(names)
                and all(
                    re.fullmatch(ID, k) and k not in self.reserved | env.keys()
                    for k in names
                ),
                "shadowed_index",
            )
            local = {k: z3.FreshInt("index") for k in names}
            if quant == "exists":
                (v,) = local.values()
                return self.lookup(body, env | local, v, context)
            return self.check(body, env | local, context)
        tokens = _parts(t)
        # Quantifier bodies consume the remainder. Accept one exposed
        # connective per level, including right-associated chains.
        connectors = []
        for i, x in enumerate(tokens):
            if x in ("forall", "exists"):
                break
            if x in ("/\\", "\\/", "->"):
                connectors.append((i, x))
        if connectors:
            i, op = connectors[0]
            require(all(kind == op for _, kind in connectors), "mixed_precedence")
            lhs, rhs = tokens[:i], " ".join(tokens[i + 1 :])
            if op == "/\\":
                self.check(" ".join(lhs), env, context)
            elif op == "->":
                context = context + [self.interval(lhs, env)]
            else:
                # One established side suffices. A failed side must not
                # choose a relation or contribute to the certificate.
                require(lhs and rhs, "empty_disjunction")
                before = self.equiv, self.order, self.opened.copy()
                try:
                    return self.check(" ".join(lhs), env, context)
                except _MISS:
                    self.equiv, self.order, self.opened = before
            return self.check(rhs, env, context)
        if set(tokens) & _OPS.keys():
            self.entails(context, self.interval(tokens, env))
        elif tokens[0] == "@Permutation":
            _, sort, x, y = tokens
            require(
                sort == self.sort and {env[x], env[y]} <= {self.xs, self.ys},
                "different_multiset",
            )
        elif tokens[0] == "~" or re.search(r"\bZnth\b", t):
            distinct = tokens[0] == "~"
            fn, x, y = self.pair(tokens[int(distinct) :], env)
            self.law(fn, distinct)
            self.entails(
                context,
                x >= 0,
                x < self.cut,
                y >= 0,
                y < self.cut,
                x != y if distinct else x == self.pivot,
            )
        else:
            self.unfold(tokens[0], [self.value(a, env) for a in tokens[1:]], context)


def _derive(c, rules):
    from .contract_query import _range

    (entry,), (out,) = c["require"], c["ensure"]
    pre, post = checked_branch(entry), checked_branch(out)
    ret = c["result"]
    require(
        not pre.names
        and not c.get("globals")
        and c["return_layout"]["kind"] == "basic"
        and ret
        and c["return_binder"]["symbol"] == ret,
        "open_result",
    )

    def slots(branch):
        ((_, op, (p, n, x)), (_, store, (q, y, t))) = sorted(
            branch.calls(), key=lambda a: a[1] == "store"
        )
        require(op.endswith(".full") and store == "store", "unresolved_frame")
        return (op, p, n, q, t), x, y

    src, xs, v = slots(pre)
    dst, ys, index = slots(post)
    op, p, n, q, t = src
    args = {a["symbol"] for a in c["args"]}
    arm = Arm(c, rules, pre)
    sort = arm.sorts[xs]
    require(
        src == dst
        and {p, n, q} <= args
        and {x["symbol"] for x in c["with"]} == {xs, v}
        and v in arm.scalar
        and v not in args
        and set(post.names) == {ys, index}
        and {x["symbol"]: "".join(x["type"].split()) for x in out["exists"]}
        == {ys: f"list({sort})", index: "Z"},
        "unseen_slot",
    )
    arm.sequence_scope(sort)
    lib = arm.product()
    _laws_of(rules, lib)
    row = lib.arrays[op]
    require(
        row.sort == lib.aliases.get(sort, sort)
        and "" in lib.permutation_scopes
        and {i for _, i, _ in row.fields} == set(range(len(lib.types[row.sort][1])))
        and not (arm.shared | {ret, ys, index})
        & (lib.functions.keys() | lib.selectors.keys() | _RESERVED),
        "lossy_view",
    )
    n0 = arm.env[n]
    require(arm.entails(n0 >= 1, n0 == arm.lengths[xs]), "nonempty_input")
    cut, pivot = z3.FreshInt("count"), z3.FreshInt("minimum")
    arm.env.update({ret: cut, index: pivot})
    arm.sorts[ys] = sort
    arm.lengths[ys] = n0
    arm.guards.extend([1 <= cut, cut <= n0, 0 <= pivot, pivot < cut])
    ty = type_info(qcp.scalar_type(t), 32)
    require(
        arm.entails(
            _range(cut, c["return_layout"], 32), ty.lower <= pivot, pivot <= ty.upper
        ),
        "unrepresentable_size",
    )
    checker = _Prefix(lib, sort, xs, ys, n0, cut, pivot, arm.guards)
    env = arm.env | {xs: xs, ys: ys}
    for fact in post.facts:
        m = re.fullmatch(rf"({ID})\((.*)\)", fact)
        if m:
            fn, items = m[1], qcp.split_top(m[2])
            if items == [ys] and f"{fn}({xs})" in pre.facts and _each(lib, fn, sort):
                continue
            checker.unfold(fn, [env[x] for x in items])
        else:
            require(arm.entails(arm.expression(fact)), "unproved_postcondition")
    require(checker.equiv, "unused_prefix")
    checked_layout(rules.layout, rules.context[-1])
    return {
        "rule": "representatives",
        "uniform": True,
        "source": xs,
        "target": ys,
        "size": ret,
        "minimum": index,
        "equivalence": checker.equiv,
        "order": checker.order,
        "unfolded": sorted(checker.opened),
        "width": row.stride,
    }


def derive(c, rules):
    try:
        return _derive(c, rules)
    except _MISS:
        return None
