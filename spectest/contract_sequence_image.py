"""Lift a proved relation on nonempty sequences to a physical output.

Match the conclusion of a closed implication to an abstract postcondition.
Its premises can hold directly or after choosing a permutation. A separate
size and origin analysis of the witness function pays for the output, even
when the relation itself gives no size bound.
"""

import re

import z3

from . import contract_order as order
from . import qcp_import as qcp
from .auto_definitions import ID, require, unparen
from .contract_branch import checked_branch
from .contract_extended_cover import _MISS, _compare, _each, _laws_of
from .contract_folds import _ID, _header, _match, _parts
from .contract_library import checked_layout
from .contract_synthesis import Arm


def _fold(commands, fn, sort):
    """A list homomorphism with a recursive step on the accumulator.

    The step may discard any prefix before emitting previously read values.
    Infer lower and upper length bounds on *every* path, treating tests as
    nondeterministic. Only the immediate tail enables a recursive call.
    """

    def definition(name):
        (cmd,) = [s for s in commands if re.match(rf"Fixpoint {name}(?![\w'])", s)]
        require(re.search(rf":\s*list {sort}\s*:=", cmd), "untyped_sequence_fold")
        return _header(name, cmd)

    # In a list pattern a nullary constructor is a test, not a binder.
    reserved = {"nil", "cons", "tt", "true", "false", "None", "O"}
    (xs,), body = definition(fn)
    arg, arms = _match(body)
    (pat, cons), (base, nil) = sorted(arms, key=lambda x: "::" not in x[0])
    head, tail = pat.split(" :: ")
    step, x, rec = _parts(cons)
    require(
        arg == xs
        and not {head, tail, xs, fn, step} & (reserved | {"_"})
        and x == head
        and _parts(rec) == [fn, tail]
        and base in ("_", "nil", "[]")
        and nil in ("nil", "[]")
        and len({head, tail, xs, fn, step}) == 5
        and (arms[0][0] == pat or base != "_")
        and all(re.fullmatch(_ID, s) for s in [head, tail, step]),
        "not_structural_fold",
    )
    (payload, stack), body = definition(step)
    n = z3.FreshInt("length")
    branches = []
    require(
        len({step, payload, stack}) == 3 and not {payload, stack} & (reserved | {"_"}),
        "ambiguous_step",
    )

    def visit(t, lists, elements, guards, depth=0):
        t = unparen(t)
        require(len(branches) < 64 and depth < 12, "step_budget")
        if t.startswith("match "):
            subject, arms = _match(t)
            if subject in lists:
                bound = lists[subject]
                (pattern, nonempty), (last, empty) = sorted(
                    arms, key=lambda x: "::" not in x[0]
                )
                require(
                    last in ("_", "nil", "[]")
                    and (arms[0][0] == pattern or last != "_"),
                    "partial_stack_match",
                )
                a, b = pattern.split(" :: ")
                names = [x for x in (a, b) if x != "_"]
                require(
                    len(set(names)) == len(names)
                    and all(re.fullmatch(_ID, x) for x in names)
                    and not set(names) & (lists.keys() | elements | reserved | {step}),
                    "step_shadow",
                )
                visit(
                    nonempty,
                    lists | ({b: bound - 1} if b != "_" else {}),
                    elements | ({a} if a != "_" else set()),
                    [*guards, bound > 0],
                    depth + 1,
                )
                visit(empty, lists, elements, [*guards, bound == 0], depth + 1)
            else:
                require(
                    {p for p, _ in arms} == {"left _", "right _"} and len(arms) == 2,
                    "unsupported_case",
                )
                for _, v in arms:
                    visit(v, lists, elements, guards, depth + 1)
            return
        pieces = t.split(" :: ")
        require(set(pieces[:-1]) <= elements, "invented_element")
        term = unparen(pieces[-1])
        if term in lists or term in ("nil", "[]"):
            lo = hi = lists.get(term, z3.IntVal(0))
        else:
            call, v, ys = _parts(term)
            require(
                call == step and v in elements and ys in lists,
                "unknown_sequence_effect",
            )
            size = lists[ys]
            require(order._entailed(z3.Implies(z3.And(guards), size < n)), "no_descent")
            lo, hi = z3.If(size > 0, 2, 1), size + 1
        k = len(pieces) - 1
        goal = z3.And(lo + k >= z3.If(n > 0, 2, 1), hi + k <= n + 1)
        require(order._entailed(z3.Implies(z3.And(guards), goal)), "unpaid_output")
        branches.append(k)

    visit(body, {stack: n}, {payload}, [n >= 0])
    return {"fold": fn, "step": step, "paths": len(branches), "lower_cap": 2, "rate": 1}


def _ordered_source(laws, lib, sort, guard, ordered):
    """First choose a minimum, then sort the remainder within its carrier."""
    (a, xs), types, k, s = order._relation(lib, ordered)
    m = re.fullmatch(
        rf"forall ({ID}) ({ID}) ({ID}), 0 <= \1 < \2 -> \2 < Zlength {xs} -> ({ID}) {a} \(Znth \1 {xs} \3\) \(Znth \2 {xs} \3\) <= 0",
        s,
    )
    require(
        types == [sort, "list " + sort]
        and k == "Prop"
        and m
        and len({a, xs, *m.groups(), "Znth", "Zlength"}) == 8,
        "open_order",
    )
    evidence = _compare(laws, lib, sort, (m[4], None, True), guard)
    # A minimum of the nonempty input precedes every other element.
    # Prepend the remainder to its singleton in any order, then restrict
    # to that prefix. This works for either order of traversal.
    (le,) = [
        m[1]
        for law in laws
        if (
            m := re.fullmatch(
                rf"({ID}) #0 #1 -> {guard} #0 #2 -> {guard} #0 \(#1 :: #2\)", law
            )
        )
    ]
    return evidence + [
        laws[s]
        for s in (
            f"{le} #0 #1 \\/ {le} #1 #0",
            f"{le} #0 #1 -> {le} #1 #2 -> {le} #0 #2",
            f"{guard} #0 [#0]",
            f"{le} #0 #1 -> {guard} #0 #2 -> {guard} #0 (#1 :: #2)",
            f"0 <= #2 <= #3 -> #3 <= Zlength #1 -> {guard} #0 #1 -> {guard} #0 (sublist #2 #3 #1)",
        )
    ]


def _bag(lib, op, sort):
    return "" in lib.permutation_scopes and lib.functions.get(op, ())[:3] == (
        "",
        f"list {sort} -> list {sort} -> Prop",
        "@Permutation " + sort,
    )


def _witness(laws, lib, relation, sort, head, xs, pre):
    """Resolve a theorem proving R u (f (rev u)), u = x :: l."""
    for statement, lemma in laws.items():
        *hypotheses, conclusion = statement.split(" -> ")
        m = re.fullmatch(
            rf"{relation} \(#0 :: #1\) \(({ID}) \(rev \(#0 :: #1\)\)\)", conclusion
        )
        if not m:
            continue
        fn = m[1]
        try:
            support = [lemma]
            premises = set(hypotheses) - {"#1 <> []"}
            if head:
                given = {
                    f"{name} #0 #1" if a == (head, xs) else f"{name} #0 (rev #1)"
                    for name, a in order._calls(pre.facts)
                    if a in ((head, xs), (head, f"rev{{{sort}}}({xs})"))
                }
                require(premises <= given, "open_premise")
            else:
                (guard,) = [
                    m[1]
                    for s in premises
                    if (m := re.fullmatch(rf"({ID}) #0 \(rev #1\)", s))
                ]
                (ordered,) = [
                    m[1] for s in premises if (m := re.fullmatch(rf"({ID}) #0 #1", s))
                ]
                require(len(premises) == 2, "unmet_premise")
                support += _ordered_source(laws, lib, sort, guard, ordered)
                (transfer,) = [
                    name
                    for s, name in laws.items()
                    if (
                        m := re.fullmatch(
                            rf"({ID}) #0 #1 -> {relation} #1 #2 -> {relation} #0 #2", s
                        )
                    )
                    and _bag(lib, m[1], sort)
                ]
                support.append(transfer)
            (commands,) = [
                cmds
                for cmds in lib.providers.values()
                if any(re.match(rf"Fixpoint {fn}(?![\w'])", s) for s in cmds)
            ]
            return support, _fold(commands, fn, lib.aliases.get(sort, sort))
        except _MISS:
            continue
    raise ValueError("unresolved_sequence_image")


def _output_buffer(lib, module):
    """An uninitialized record must provide all fields used by its decoder."""
    row, store, size, commands = lib.rows[module]
    require(
        {i for _, i, _ in row.fields} == set(range(len(lib.types[row.sort][1]))),
        "lossy_product",
    )
    (undef,) = [
        m[1]
        for s in commands
        if (
            m := re.fullmatch(
                rf"Definition undefstoreA \(base : addr\) \(lo : Z\) : Assertion := ({ID}) \(base \+ lo \* {size}\)",
                s,
            )
        )
    ]
    (p, _), _, kind, body = order._relation(lib, store)
    (q,), terms, k, free = order._relation(lib, undef)
    require(kind == k == "Assertion" and terms == ["addr"] and p == q, "untyped_buffer")
    expected = [a.partition(" |-> ")[0] + " |->_)" for a in body.split(" ** ")]
    require(sorted(free.split(" ** ")) == sorted(expected), "unpaid_record")
    return store, row


def _reorder(lib, arm, sort, xs, ys, remaining):
    if xs == ys:
        return
    order_by = []
    for fact in list(remaining):
        try:
            f, a = qcp.call(fact)
        except ValueError:
            continue
        if tuple(a) == (xs, ys) and _bag(lib, f, sort):
            remaining.remove(fact)
        elif tuple(a) == (ys,):
            if f"{f}({xs})" in arm.pre.facts and _each(lib, f, sort):
                remaining.remove(fact)
                continue
            (x,), types, k, s = order._relation(lib, f)
            m = re.fullmatch(rf"({ID}) {x} 0 \(Zlength {x} - 1\)", s)
            require(
                m
                and k == "Prop"
                and types == ["list " + sort]
                and order._ordered(lib, m[1], construct=True) == (0, (1, 2), 3)
                and order._relation(lib, m[1])[1] == ["list " + sort, "Z", "Z"],
                "unknown_order",
            )
            order_by.append(f)
            remaining.remove(fact)
    require(len(set(order_by)) <= 1, "multiple_orders")
    return order_by


def _fold_size(arm, length, head):
    """Establish the input domain before assuming any output bounds."""
    total = length + int(head is not None)
    require(arm.entails(total >= 2), "empty_tail")
    k = z3.FreshInt("result_length")
    arm.guards.extend([2 <= k, k <= total])
    return k


def _derive(c, rules):
    from .contract_query import _range

    (a,), (b,) = c["require"], c["ensure"]
    pre, post = checked_branch(a), checked_branch(b)
    ret = c["result"]
    require(
        not pre.names and ret and c["return_layout"]["kind"] == "basic", "open_result"
    )
    before, after = list(pre.calls()), list(post.calls())
    ((_, seg, (target, zero, length, out)),) = [
        t for t in after if t[1].endswith(".seg")
    ]
    raw = out
    reverse = re.fullmatch(rf"rev\{{({ID})\}}\(({ID})\)", raw)
    if reverse:
        out = reverse[2]
    module = seg[:-4]
    require(
        zero == "0"
        and length == ret
        and out in post.names
        and re.fullmatch(ID, module),
        "absent_prefix",
    )
    ((_, _, (base, n, xs)),) = [t for t in before if t[1] == module + ".full"]
    ((_, _, (ptr, count, ys)),) = [t for t in after if t[1] == module + ".full"]
    visible = {d["symbol"] for d in c["args"]}
    require(
        (base, n) == (ptr, count)
        and {target, base, n} <= visible
        and set(post.names) == ({ys, out} if ys != xs else {out})
        and ys != out,
        "open_source",
    )
    arm = Arm(c, rules, pre)
    sort = arm.sorts[xs]
    require(
        all("".join(d["type"].split()) == f"list({sort})" for d in b["exists"]),
        "wrong_post_sort",
    )
    arm.sequence_scope(sort)
    lib = arm.product()
    store, row = _output_buffer(lib, module)
    require(
        lib.aliases.get(sort, sort) == row.sort
        and not (arm.shared | set(post.names) | {ret})
        & (lib.functions.keys() | {"cons", "rev", "Zlength"}),
        "ambiguous_image",
    )
    require(arm.entails(arm.env[n] == arm.lengths[xs]), "unknown_length")
    remaining = [f for f in post.facts if f not in pre.facts]
    state = any(f.startswith("safeExec{") for f in remaining)
    head = None
    ghosts = {xs}
    if state:
        from . import contract_state_effect

        require(not reverse or reverse[1] == sort, "wrong_reversal")
        heads = [d["symbol"] for d in c["with"] if d["type"] == sort]
        if heads:
            (head,) = heads
        src = xs if head is None else f"cons{{{sort}}}({head}, {xs})"
        x, relation, actions, k, arm.guards = contract_state_effect.derive(
            arm, lib, remaining, sort, head, xs, out
        )
        ghosts.add(x)
        evidence, bound = [], {"actions": actions}
        remaining = [
            f.replace(f"Zlength{{{sort}}}({raw})", f"Zlength{{{sort}}}({out})")
            for f in remaining
        ]
    else:
        require(not reverse, "unproved_reversal")
        ((relation, (src, _)),) = [
            (f, vals)
            for f, vals in order._calls(remaining)
            if len(vals) == 2 and vals[1] == out
        ]
        remaining.remove(f"{relation}({src}, {out})")
        if src != xs:
            m = re.fullmatch(rf"cons\{{{sort}\}}\(({ID}), {xs}\)", src)
            require(m, "unknown_carrier")
            head = m[1]
        evidence, bound = _witness(
            _laws_of(rules, lib), lib, relation, sort, head, xs, pre
        )
        k = _fold_size(arm, arm.env[n], head)
    if head:
        ghosts.add(head)
        require(
            any(
                op == store
                and args[1] == head
                and args[0] in visible
                and len(args) == 2
                for _, op, args in before
            )
            and {d["symbol"]: d["type"] for d in c["with"]}.get(head) == sort,
            "unobserved_value",
        )
    require(
        # Extra scalar coordinates may occur in unchanged frames. They
        # cannot influence the choice, address or size of either rewrite.
        {d["symbol"] for d in c["with"] if d["type"] != "Z"} == ghosts,
        "unknown_binding",
    )
    arrangement = _reorder(lib, arm, sort, xs, ys, remaining)
    # Cancel frames by multiplicity. Only the output prefix is initialized.
    old = [(op, args) for _, op, args in before]
    new = [(op, args) for _, op, args in after]
    old.remove((module + ".full", (base, n, xs)))
    new.remove((module + ".full", (base, n, ys)))
    new.remove((seg, (target, "0", ret, raw)))
    for t in list(new):
        if t in old:
            old.remove(t)
            new.remove(t)
    ((suffix, (p, start, cap)),) = new
    require(
        (suffix, p, start) == (module + ".undef_seg", target, ret)
        and old
        in (
            [(module + ".undef_seg", (target, "0", cap))],
            [(module + ".undef_full", (target, cap))],
        )
        and set(re.findall(ID, cap)) <= visible,
        "different_storage",
    )
    arm.env[ret] = k
    arm.lengths[out] = k
    arm.lengths[ys] = arm.lengths[xs]
    arm.sorts[out] = arm.sorts[ys] = sort
    require(
        arm.entails(
            _range(k, c["return_layout"], 32),
            k >= 0,
            k <= arm.expression(cap),
            *[arm.expression(f) for f in remaining],
        ),
        "unproved_exit",
    )
    checked_layout(rules.layout, rules.context[-1])
    return {
        "rule": "state_image" if state else "sequence_image",
        "uniform": True,
        "source": src,
        "target": out,
        "relation": relation,
        "lemmas": evidence,
        "effect": bound,
        "width": row.stride,
        "capacity": cap,
        "permutation_order": arrangement,
    }


def derive(c, rules):
    try:
        return _derive(c, rules)
    except _MISS:
        return None
