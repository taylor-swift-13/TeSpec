"""Upper-bound dependencies from multiset, frame and order constraints.

At the first differing index of two permutations with a common fixed
exterior, each value occurs later in the other interior. Comparing the
two positions in both directions contradicts antisymmetry. Neither
totality nor existence of a sorted permutation is required.
"""

import operator
import re

import z3

from . import auto_definitions as defs
from . import core
from . import qcp_import as qcp
from .auto_definitions import ID, require, unparen
from .contract_dependencies import _conjuncts, _declarations
from .contract_products import _DECISIONS, _PRIMITIVES, Products, _args, _load
from .predicate_imports import _commands, _provider
from .rocq_predicates import _application_parts


def _scope(rules, product=None):
    modules, source, config, record = rules.context
    if product or "product_reductions" in record:
        lib = product or _load({}, modules, source, config, rules.layout, record)
        # Imported notation and projection resolution are trusted only for
        # checked copies of the bundled definitions.
        bodies = []
        for module in modules:
            if module in defs.PRELUDE:
                continue
            logical, path, _ = _provider(module, source, config)
            original = core._runtime_coq_module(logical, core.bundled_qcip_root())
            digest = record["definitions"][logical]
            if original:
                require(core._sha256(original) == digest, "unverified_order_source")
            commands = [
                " ".join(c.split()) for c in _commands(defs.frozen_bytes(path, digest))
            ]
            if any(
                re.match(
                    rf"(?:Record |Notation {ID} := {ID}$|Definition {ID}\s*:\s*Type\s*:=\s*\(Z\s*\*)",
                    c,
                )
                for c in commands
            ):
                bodies.append(commands)
        (commands,) = bodies
    else:
        info = record["functional_dependencies"]
        (module,) = modules
        name, path, _ = _provider(module, source, config)
        raw = defs.frozen_bytes(path, info["definitions"][name])
        _declarations(raw)
        commands = [" ".join(c.split()) for c in _commands(raw)]
        lib = Products()
        lib.declare(commands)
    imports = set()
    for cmd in commands:
        if cmd.startswith(("Definition ", "Inductive ", "Fixpoint ")):
            break
        if "Require Import " in cmd:
            imports.update(core._coq_required_modules(cmd + "."))
    require(
        "AUXLib.ListLib" in imports
        and imports & {"Permutation", "Coq.Sorting.Permutation"},
        "missing_order_primitives",
    )
    return lib, commands


def _relation(lib, name):
    groups, kind, body, scope = lib.functions[name]
    require(
        not scope and name not in lib.unsafe_arithmetic, "unverified_order_arithmetic"
    )
    args = _args(groups)
    types = []
    for group in re.findall(r"\(([^()]*)\)", groups):
        names, _, ty = group.partition(":")
        types.extend([ty.strip()] * len(names.split()))
    require(
        not set(args) & (lib.functions.keys() | lib.selectors.keys()),
        "shadowed_order_operator",
    )
    return args, types, kind, body


def _entailed(q):
    solver = z3.SolverFor("QF_LIA")
    solver.set(timeout=120)
    solver.add(z3.Not(q))
    return solver.check() == z3.unsat


_OPS = {
    "\\/": z3.Or,
    "/\\": z3.And,
    "=": operator.eq,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
}
_TESTS = {
    "orb": z3.Or,
    "andb": z3.And,
    "Z.eqb": operator.eq,
    "Z.ltb": operator.lt,
    "Z.leb": operator.le,
    **_DECISIONS,
}


class _Comparison:
    """Compile a closed fragment of scalar operations and product projections."""

    def __init__(self, lib):
        self.lib = lib
        self.fuel = 2400

    def term(self, text, env):
        self.fuel -= 1
        require(self.fuel >= 0, "comparison_size")
        s = unparen(text)

        def sub(t):
            return self.term(t, env)

        if s in env:
            return env[s]
        if re.fullmatch(r"-?\d+", s):
            return z3.IntVal(s)
        if s in ("true", "false"):
            return z3.BoolVal(s == "true")
        if s.startswith("let "):
            expr, body = defs.split_operator(s[4:], " in ")
            v, _, rhs = expr.partition(" := ")
            require(
                re.fullmatch(ID, v) and v not in env and v not in _PRIMITIVES,
                "comparison_let",
            )
            return self.term(body, env | {v: sub(rhs)})
        if s.startswith("if "):
            m = re.fullmatch(r"if ([^;]+?) then (-?[0-9]+) else (.+)", s)
            require(m and not re.search(r"\b(?:let|if|match)\b", m[1]), "comparison_if")
            return z3.If(sub(m[1]), sub(m[2]), sub(m[3]))
        parts = _application_parts(s)
        require(
            not {"if", "let", "match", "forall", "exists", "fun"}.intersection(parts),
            "comparison_scope",
        )
        for level in (
            ("\\/",),
            ("/\\",),
            ("=", "<", "<=", ">", ">="),
            ("+", "-"),
            ("*",),
        ):
            matches = [i for i, a in enumerate(parts) if a in level]
            if matches:
                i = matches[-1]
                require(
                    i and (len(level) != 5 or len(matches) == 1), "comparison_chain"
                )
                left, right = sub(" ".join(parts[:i])), sub(" ".join(parts[i + 1 :]))
                require(z3.is_expr(left) and z3.is_expr(right), "comparison_operand")
                return _OPS[parts[i]](left, right)
        fn = parts[0]
        require(fn not in env, "shadowed_order_function")
        args = [sub(a) for a in parts[1:]]
        if fn in _TESTS:
            require(
                len(args) == 2 and all(z3.is_expr(x) for x in args), "comparison_test"
            )
            return _TESTS[fn](*args)
        if fn in self.lib.selectors or fn in ("fst", "snd"):
            ((sort, fields),) = args
            if fn in self.lib.selectors:
                ty, i = self.lib.selectors[fn]
                require(ty == sort, "comparison_field_sort")
            else:
                require(sort in self.lib.pairs, "comparison_pair")
                i = int(fn == "snd")
            return fields[i]
        names, types, kind, body = _relation(self.lib, fn)
        require(
            kind in {"Prop", "bool", "Z"}
            and all(
                t in {"Z", "bool"} or self.lib.aliases.get(t, t) in self.lib.types
                for t in types
            ),
            "comparison_sort",
        )
        return self.term(body, dict(zip(names, args, strict=True)))

    def symbol(self, sort):
        if sort == "Z":
            return z3.FreshInt()
        sort = self.lib.aliases.get(sort, sort)
        return sort, tuple(z3.FreshInt() for _ in self.lib.types[sort][1])

    def antisymmetric(self, sort, expression, env):
        a, b = self.symbol(sort), self.symbol(sort)

        def compare(x, y):
            return self.term(expression, env | {"#a": x, "#b": y})

        both = z3.And(compare(a, b), compare(b, a))
        equal = (
            a == b
            if sort == "Z"
            else z3.And([x == y for x, y in zip(a[1], b[1], strict=True)])
        )
        # Abstract each nonlinear monomial by one shared integer. This
        # preserves polynomial identities but only weakens the query.
        goal = z3.simplify(z3.Implies(both, equal), som=True, sort_sums=True)
        nonlinear = {}

        visited = set()

        def visit(t):
            if t in visited:
                return
            visited.add(t)
            if z3.is_mul(t) and sum(not z3.is_int_value(x) for x in t.children()) > 1:
                nonlinear[t] = z3.FreshInt()
            else:
                for child in t.children():
                    visit(child)

        visit(goal)
        return _entailed(z3.substitute(goal, *nonlinear.items()))


def _preorder(cmp, sort, expression, env):
    def le(a, b):
        return cmp.term(expression, env | {"#a": a, "#b": b})

    a, b, c = (cmp.symbol(sort) for _ in range(3))
    require(
        _entailed(
            z3.And(
                z3.Or(le(a, b), le(b, a)),
                z3.Implies(z3.And(le(a, b), le(b, c)), le(a, c)),
            )
        ),
        "unproved_total_preorder",
    )


def _ordered(lib, name, *, construct=False):
    names, types, kind, body = _relation(lib, name)
    require(kind == "Prop", "order_not_proposition")
    m = re.fullmatch(rf"forall ({ID}) ({ID}), (.+)", body)
    require(m, "order_quantifier")
    i, j, rest = m.groups()
    require(
        i != j and not {i, j} & (set(names) | _PRIMITIVES | lib.functions.keys()),
        "shadowed_order_index",
    )
    (xs,) = [k for k, t in zip(names, types) if t.startswith("list ")]
    sort = types[names.index(xs)][5:]
    bounds = []
    if rest.startswith(
        (
            f"0 <= {i} -> {i} <= {j} -> {j} < Zlength {xs} -> ",
            f"0 <= {i} -> {i} < {j} -> {j} < Zlength {xs} -> ",
        )
    ):
        expression = rest.split(" -> ", 3)[3]
    else:
        h = re.fullmatch(
            rf"({ID}) <= {i} -> {i} <=? {j} -> {j} <= ({ID}) -> (.+)", rest
        )
        require(
            h and all(types[names.index(k)] == "Z" for k in h.groups()[:2]),
            "order_domain",
        )
        bounds = list(h.groups()[:2])
        expression = h[3]
    require("#" not in expression, "order_freshness")
    # Resolve lookups only below binders that preserve both index identities.
    bound = set(re.findall(rf"\blet ({ID})\b", expression))
    require(not bound & ({i, j, xs} | _PRIMITIVES | set(names)), "order_capture")
    for index, slot in [(i, "#a"), (j, "#b")]:
        expression = re.sub(rf"\(Znth {index} {xs} (?:{ID}|0)\)", slot, expression)
    # A bare lookup has no hidden enclosing application only when it
    # occupies an entire side of the comparison.
    bare = re.fullmatch(
        rf"Znth ({i}|{j}) {xs} (?:{ID}|0) (<=?|>=?) Znth ({i}|{j}) {xs} (?:{ID}|0)",
        expression,
    )
    if bare:
        slots = {i: "#a", j: "#b"}
        expression = f"{slots[bare[1]]} {bare[2]} {slots[bare[3]]}"
    cmp = _Comparison(lib)
    env = {
        n: cmp.symbol(t) for n, t in zip(names, types) if n != xs and n not in bounds
    }
    if construct:
        # Antisymmetry suffices for uniqueness, but gives no sorted
        # witness. A total preorder is sufficient for a permutation.
        _preorder(cmp, sort, expression, env)
    else:
        require(cmp.antisymmetric(sort, expression, env), "order_not_antisymmetric")
    return names.index(xs), tuple(names.index(k) for k in bounds), len(names)


def _frame(lib, name):
    names, types, kind, body = _relation(lib, name)
    a, b, lo, hi = names
    if (
        kind != "Prop"
        or not types[0].startswith("list ")
        or types != [types[0], types[0], "Z", "Z"]
    ):
        return False
    m = re.fullmatch(
        rf"Zlength {a} = Zlength {b} /\\ forall ({ID}), 0 <= \1 < Zlength {a} -> \1 < {lo} \\/ {hi} < \1 -> Znth \1 {b} ({ID}|0) = Znth \1 {a} \2",
        body,
    )
    return bool(m and m[1] not in set(names) | _PRIMITIVES)


def _split(lib, name, *, construct=False):
    args, types, kind, body = _relation(lib, name)
    if (
        construct
        and len(args) == 4
        and types[0].startswith("list ")
        and types[1:] == ["Z"] * 3
        and kind == "Prop"
    ):
        # A total preorder suffices to put a greatest element last.
        # The right subinterval is empty, irrespective of its test.
        xs, l, r, p = args
        m = re.fullmatch(
            rf"{l} <= {p} <= {r} /\\ Forall \(fun ({ID}) => ({ID}) \1 \(Znth {p} {xs} ({ID}|0)\) <= 0\) \(sublist {l} {p} {xs}\) /\\ Forall \(fun ({ID}) => \2 \(Znth {p} {xs} \3\) \4 <=? 0\) \(sublist \({p} \+ 1\) \({r} \+ 1\) {xs}\)",
            body,
        )
        if m and not {m[1], m[4]} & (set(args) | _PRIMITIVES | lib.functions.keys()):
            _preorder(_Comparison(lib), types[0][5:], m[2] + " #a #b <= 0", {})
            return True
    if types != ["list Z", "Z", "Z", "Z"] or kind != "Prop":
        return False
    xs, l, r, p = args
    left = rf"Forall \(fun ({ID}) => \1 <=? Znth {p} {xs} 0\) \(sublist {l} {p} {xs}\)"
    right = rf"Forall \(fun ({ID}) => Znth {p} {xs} 0 <=? \2\) \(sublist \({p} \+ 1\) \({r} \+ 1\) {xs}\)"
    if construct:
        # Pick p=r in a nondecreasing interval. The suffix is empty,
        # hence a strict suffix test is also allowed. Equal elements
        # in the prefix require the non-strict comparator.
        left = left.replace("<=?", "<=")
    m = re.fullmatch(rf"{l} <= {p} <= {r} /\\ {left} /\\ {right}", body)
    return bool(m and not set(m.groups()) & (set(args) | _PRIMITIVES))


def _inductive(lib, commands, name, *, construct=False):
    """Check each introduction rule preserves all-pairs interval order.

    For i<j the split guard handles i<=p<=j. Each remaining pair must
    lie in a child interval. Endpoint cases need only one recursive call.
    """
    (cmd,) = [c for c in commands if c.startswith(f"Inductive {name} ")]
    m = re.fullmatch(rf"Inductive {name} ((?:\([^()]*\)\s*)+): Prop := \| (.+)", cmd)
    require(m, "unknown_inductive_order")
    xs, l, r = _args(m[1])
    require(not {xs, l, r} & (lib.functions.keys() | {name}), "order_inductive_binders")
    require(
        "Local Open Scope Z_scope" in commands[: commands.index(cmd)],
        "unverified_inductive_scope",
    )
    conclusion = f"{name} {xs} {l} {r}"
    base = step = False
    for arm in m[2].split(" | "):
        constructor, _, rule = arm.partition(" : ")
        require(re.fullmatch(ID, constructor), "order_inductive_arm")
        if rule == f"{l} >= {r} -> {conclusion}":
            base = True
            continue
        binder, _, rest = rule.partition(", ")
        require(re.fullmatch(rf"forall {ID}", binder), "order_inductive_pivot")
        p = binder[7:]
        require(
            p not in {xs, l, r, name} | _PRIMITIVES | lib.functions.keys(),
            "order_inductive_shadow",
        )
        guard, branch, *children, end = rest.split(" -> ")
        require(end == conclusion, "order_inductive_result")
        fn, _, params = branch.partition(" ")
        require(params == f"{xs} {l} {r} {p}" and _split(lib, fn), "missing_partition")
        require(
            set(children)
            <= {f"{name} {xs} {l} ({p} - 1)", f"{name} {xs} ({p} + 1) {r}"},
            "unsupported_recursive_arm",
        )
        # Use the two extremal cases only when their guards exclude the
        # entire missing interval. Unknown premises do not justify coverage.
        require(
            guard in {f"{p} >= {r}", f"{p} <= {l}", f"{l} <= {p} <= {r}"},
            "order_inductive_guard",
        )
        require(
            guard == f"{p} <= {l}" or f"{name} {xs} {l} ({p} - 1)" in children,
            "order_inductive_left",
        )
        require(
            guard == f"{p} >= {r}" or f"{name} {xs} ({p} + 1) {r}" in children,
            "order_inductive_right",
        )
        if construct and guard != f"{p} <= {l}" and _split(lib, fn, construct=True):
            # p=r leaves [l,r-1] and possibly [r+1,r]. Both
            # subgoals are smaller or covered by the base constructor.
            step = True
    require(not construct or (base and step), "missing_order_constructor")
    return 0, (1, 2), 3


def _flat(lib, fn):
    names, _, kind, body = _relation(lib, fn)
    if len(names) != 2 or kind != "Prop":
        return False
    a, b = names
    for fact in _conjuncts(body):
        m = re.fullmatch(rf"({ID}) {a} {b}", fact)
        if not m or m[1] not in lib.functions:
            continue
        ns, _, result, rec = _relation(lib, m[1])
        flat, xs = ns
        # Each head emits a nonempty sequence determined by that head.
        pat = rf"match {xs} with \| nil => {flat} = nil \| ({ID}) :: ({ID}) => exists ({ID}), {flat} = (.+) :: \3 /\\ {m[1]} \3 \2 end"
        h = re.fullmatch(pat, rec)
        if not h or result != "Prop":
            continue
        x, t, s, prefix = h.groups()
        if len({flat, xs, x, t, s}) != 5 or {x, t, s} & (
            lib.functions.keys() | _PRIMITIVES
        ):
            continue
        if all(
            re.fullmatch(rf"{ID} {x}", term)
            and term.split()[0] not in {flat, xs, x, t, s}
            for term in prefix.split(" :: ")
        ):
            return True
    return False


def _calls(facts):
    for f in facts:
        try:
            name, args = qcp.call(f)
        except ValueError:
            continue
        if re.fullmatch(ID, name):
            yield name, tuple(args)


def _dependencies(lib, commands, calls, cache):
    bags = []
    frames = []
    orders = []
    for fn, args in calls:
        if len(args) == 2:
            if (
                fn == "Permutation"
                or fn in lib.functions
                and re.fullmatch(rf"@Permutation {ID}", lib.functions[fn][2])
                and not lib.functions[fn][0]
            ):
                bags.append(args)
            if fn in lib.functions and _flat(lib, fn):
                yield "sequence_fold:" + fn, (args[1],), args[0]
        if len(args) >= 1:
            if fn not in cache:
                try:
                    if fn not in lib.functions:
                        cache[fn] = _inductive(lib, commands, fn)
                    elif len(args) == 4 and _frame(lib, fn):
                        cache[fn] = "frame"
                    else:
                        cache[fn] = _ordered(lib, fn)
                except (ValueError, TypeError, KeyError, IndexError, z3.Z3Exception):
                    cache[fn] = None
            if cache[fn] == "frame" and len(args) == 4:
                frames.append(args)
            elif cache[fn] and cache[fn] != "frame":
                at, positions, n = cache[fn]
                if len(args) == n:
                    orders.append(
                        (
                            fn,
                            args[at],
                            tuple(args[i] for i in positions),
                            args[:at] + args[at + 1 :],
                        )
                    )
    for fn, target, bounds, params in orders:
        for a, b in bags:
            for source, out in [(a, b), (b, a)]:
                if out == target and (
                    not bounds
                    or any(
                        {x, y} == {a, b} and (l, r) == bounds for x, y, l, r in frames
                    )
                ):
                    yield "ordered_interval:" + fn, (source, *params), target


def _guarded(lib, commands, cache, calls, entry):
    """Instantiate a universal postcondition at a shared entry witness.

    An existential on the left need not have a unique solution. Fix one
    solution for both outcomes and require every antecedent to match.
    """
    witness = object()

    def view(fn, args, quantifier):
        names, _, kind, body = _relation(lib, fn)
        m = re.fullmatch(rf"{quantifier} ({ID}), (.+)", body)
        require(
            m
            and kind == "Prop"
            and m[1] not in set(names) | _PRIMITIVES | lib.functions.keys(),
            "guarded_order_binder",
        )
        env = dict(zip(names, args, strict=True))
        require(
            not set(env) & _PRIMITIVES and not set(env) & lib.selectors.keys(),
            "guarded_order_shadow",
        )
        env[m[1]] = witness

        def expr(text):
            s = unparen(text)
            if s in env:
                return env[s]
            op, *items = _application_parts(s)
            require(
                op in lib.functions.keys() | {"cons", "Permutation"} and items,
                "guarded_order_term",
            )
            return op, tuple(expr(t) for t in items)

        return m[2].split(" -> "), expr

    entries = []
    for fn, args in entry:
        if fn not in lib.functions or not lib.functions[fn][2].startswith("exists "):
            continue
        [body], parse = view(fn, args, "exists")
        premises = []
        for g in _conjuncts(body):
            if g.split()[0] in lib.functions:
                premises.append(parse(g))
        entries.append((fn, args, premises))
    for fn, args in calls:
        if fn not in lib.functions or not lib.functions[fn][2].startswith("forall "):
            continue
        if not entries:
            return
        parts, parse = view(fn, args, "forall")
        if len(parts) < 2:
            continue
        *guards, conclusion = parts
        for name, inputs, premises in entries:
            if not all(parse(g) in premises for g in guards):
                continue
            fragments = [parse(g) for g in _conjuncts(conclusion)]
            for tag, key, target in _dependencies(lib, commands, fragments, cache):
                if (
                    key[0] is witness
                    and target in args
                    and all(type(x) is str for x in key[1:])
                ):
                    yield (
                        "guarded:" + name + ":" + fn + ":" + tag,
                        inputs + key[1:],
                        target,
                    )


def order_keys(rules, facts):
    calls = list(_calls(facts))
    if len(calls) < 2 or not any(len(a) == 2 for _, a in calls):
        return []
    try:
        if not hasattr(rules, "_order_scope"):
            rules._order_scope = None
            rules._order_scope = (*_scope(rules), {})
        if not rules._order_scope:
            return []
        lib, commands, cache = rules._order_scope
        result = list(_dependencies(lib, commands, calls, cache))
        entry = getattr(rules, "entry_facts", None)
        if entry and any(len(a) > 3 for _, a in calls):
            result.extend(_guarded(lib, commands, cache, calls, _calls(entry)))
        if result:
            rules.context[-1]["ordered_dependencies"] = sorted(
                set(rules.context[-1].get("ordered_dependencies", ()))
                | {tag for tag, _, _ in result}
            )
        return result
    except (
        core.JobError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OSError,
        RecursionError,
        z3.Z3Exception,
    ):
        return []
