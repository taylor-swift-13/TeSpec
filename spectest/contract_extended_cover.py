"""Guarded permutation witnesses over typed storage and encoded sequences.

Every rearrangement keeps the exterior fixed. A record permutation induces
a permutation of all words emitted by any fixed-width concatenating fold.
Comparison laws can be restricted to the input's carrier. No assumptions
about a particular sort, projection, comparator or library name are used.
"""

import re
from collections import Counter
from dataclasses import replace

import z3

from . import contract_order as order
from . import qcp_import as qcp
from .auto_definitions import ID, require
from .contract_branch import checked_branch
from .contract_entry_facts import checked_source, project
from .contract_products import _visible
from .contract_terms import Terms

_MISS = (
    ValueError,
    KeyError,
    TypeError,
    IndexError,
    StopIteration,
    OSError,
    RecursionError,
    z3.Z3Exception,
)


def _laws(commands):
    """Index closed propositions by their alpha-normalized telescope.

    This recognizer runs only over the digest-checked distribution. It
    ignores admitted statements, local sections and module signatures.
    """
    law = {}
    cmd = list(_visible(commands))
    for i, s in enumerate(cmd):
        m = re.fullmatch(
            rf"(?:Lemma|Theorem|Corollary) ({ID})\s*:\s*forall ([\w ]+), (.+)", s
        )
        if not m or cmd[i + 1 : i + 2] != ["Proof"]:
            continue
        args = m[2].split()
        if len(set(args)) != len(args) or "_" in args or "#" in m[3]:
            continue
        end = next(
            (t for t in cmd[i + 2 :] if t in ("Qed", "Admitted", "Abort", "Defined")),
            None,
        )
        if end != "Qed":
            continue
        text = re.sub(
            r"\b" + ID + r"\b",
            lambda a, args=args: f"#{args.index(a[0])}" if a[0] in args else a[0],
            m[3],
        )
        if all(f"#{j}" in text for j in range(len(args))):
            law[text] = m[1]
    return law


class _Spatial(Terms):
    """Supply the usual rethreading rule with checked external fold summaries."""

    def dependencies(self, facts):
        return []


def _ordered_fold(c, rules, pre, post):
    from .contract_dependencies import _relation, _step
    from .contract_relational_entry import _scope
    from .contract_rethread import transport

    (a, b) = list(order._calls(post.facts))
    (bag, (_xs, ys)), (order_fn, (zs,)) = sorted((a, b), key=lambda x: -len(x[1]))
    require(bag == "Permutation" and ys == zs and len(post.facts) == 2, "open_fold")
    modules, source, config, _ = rules.context
    require(len(modules) > 1, "single_scope")
    commands, digests = _scope(rules, False)
    require(
        any(
            x in commands
            for x in (
                "Require Import Permutation",
                "Require Import Coq.Sorting.Permutation",
            )
        ),
        "missing_permutation",
    )
    for module in modules:
        if not module.startswith("Coq."):
            checked_source(module, rules)
    helpers = {}
    names = Counter()
    info = {"multiset": [bag], "order": {}}
    for cmd in commands:
        if m := re.match(
            rf"(?:Definition|Fixpoint|Inductive|Notation|Parameter|Axiom) ({ID})\b", cmd
        ):
            names[m[1]] += 1
        if rel := _relation(cmd):
            direction = _step(rel, helpers)
            if rel.name == order_fn and direction in ("<=", ">="):
                info["order"][order_fn] = direction
    require(
        info["order"]
        and not names[bag]
        and names[order_fn] == 1
        and all(names[n] == 1 for n, j in helpers),
        "ambiguous_order",
    )
    state = {"functional_dependencies": info}
    scoped = _Spatial(rules.layout, project(c, rules), source, config, state)
    evidence = transport(c, scoped, pre, post)
    require(evidence and "permutation" in evidence, "unresolved_context")
    return {"recursive": evidence}, digests | state.get("definitions", {})


def _encoded(lib, op, sort):
    """Each source element emits a fixed block, independent of its position."""
    names, types, k, body = order._relation(lib, op)
    raw, seq = names
    require(
        types == ["list Z", "list " + sort] and k == "Prop", "incompatible_encoding"
    )
    view = re.fullmatch(
        rf"Zlength {raw} = ([1-9][0-9]*) \* Zlength {seq} /\\ ({ID}) {raw} {seq}", body
    )
    require(view and order._flat(lib, op), "open_encoding")
    _terms, ts, k, rec = order._relation(lib, view[2])
    require(types == ts and k == "Prop", "untyped_block")
    words = rec.split(" = ")[-1].split(" /\\ ")[0].split(" :: ")[:-1]
    require(len(words) == int(view[1]), "inconsistent_width")
    return len(words)


def _each(lib, fn, sort):
    (xs,), ts, k, body = order._relation(lib, fn)
    m = re.fullmatch(rf"Forall \(fun ({ID}) => (.+)\) {xs}", body)
    return (
        m
        and ts == ["list " + sort]
        and k == "Prop"
        and xs != m[1]
        and xs not in re.findall(ID, m[2])
    )


def _range_pairs(lib, fn, sort):
    (p, xs, l, h), ts, k, body = order._relation(lib, fn)
    m = re.fullmatch(
        rf"forall ({ID}) ({ID}), {l} <= \1 <= {h} -> {l} <= \2 <= {h} -> ({ID}) {p} \(Znth \1 {xs} ({ID})\) \(Znth \2 {xs} \4\)",
        body,
    )
    return (
        m
        and ts == [sort, "list " + sort, "Z", "Z"]
        and k == "Prop"
        and len({p, xs, l, h, m[1], m[2], m[3], m[4], "Znth"}) == 9
    )


def _comparison(lib, fn, sort, partition):
    """Extract R(a,b), and for partition S(b,a), on an inclusive interval."""
    ns, ts, k, body = order._relation(lib, fn)
    p, xs, *rest = ns
    require(
        k == "Prop" and ts == [sort, "list " + sort] + ["Z"] * len(rest),
        "comparison_signature",
    )
    if partition:
        l, h, v = rest
        a = rf"({ID}) {p} \1 \(Znth {v} {xs} ({ID})\)"
        b = rf"({ID}) {p} \(Znth {v} {xs} \3\) \5"
        m = re.fullmatch(
            rf"{l} <= {v} <= {h} /\\ Forall \(fun ({ID}) => {a}( <= 0)?\) \(sublist {l} {v} {xs}\) /\\ Forall \(fun ({ID}) => {b}( < 0)?\) \(sublist \({v} \+ 1\) \({h} \+ 1\) {xs}\)",
            body,
        )
        require(
            m
            and not {m[1], m[5]}
            & (set(ns) | lib.functions.keys() | {"Znth", "sublist", m[3]}),
            "open_split",
        )
        require(
            bool(m[4]) == bool(m[7]) and (not m[4] or m[2] == m[6]),
            "inconsistent_split",
        )
        return m[2], m[6], bool(m[4])
    l, h = rest if rest else ("0", "")
    test = rf"\2 <= {h}" if h else rf"\2 < Zlength {xs}"
    m = re.fullmatch(
        rf"forall ({ID}) ({ID}), {l} <= \1 -> \1 <= \2 -> {test} -> ({ID}) {p} \(Znth \1 {xs} ({ID})\) \(Znth \2 {xs} \4\)( <= 0)?",
        body,
    )
    require(
        m and len({*ns, m[1], m[2], m[3], m[4], "Znth", "Zlength"}) == len(ns) + 6,
        "open_sort",
    )
    return m[3], None, bool(m[5])


def _compare(laws, lib, sort, relation, guard):
    """Partition needs only a flip law. Sort additionally needs mixed transitivity."""
    le, lt, numeric = relation
    if numeric:
        require(guard, "missing_guard")
        prefix = f"{guard} #0 #1 -> In #2 #1 -> In #3 #1 -> "
        certificates = [laws[prefix + f"{le} #0 #2 #3 > 0 -> {le} #0 #3 #2 < 0"]]
        if not lt:
            certificates.append(
                laws[
                    prefix
                    + f"In #4 #1 -> {le} #0 #2 #3 <= 0 -> {le} #0 #3 #4 < 0 -> {le} #0 #2 #4 <= 0"
                ]
            )
        return certificates
    certificates = []
    if not lt:
        (lt,) = [
            m[1]
            for theorem in laws
            if (
                m := re.fullmatch(
                    rf"{le} #0 #1 #2 -> ({ID}) #0 #2 #3 -> {le} #0 #1 #3", theorem
                )
            )
        ]
        certificates.append(laws[f"{le} #0 #1 #2 -> {lt} #0 #2 #3 -> {le} #0 #1 #3"])
    cmp = order._Comparison(lib)
    env = {k: cmp.symbol(sort) for k in ("#k", "#a", "#b")}
    l = cmp.term(f"{le} #k #a #b", env)
    r = cmp.term(f"{lt} #k #b #a", env)
    refl = cmp.term(f"{le} #k #a #a", env)
    require(
        order._entailed(
            z3.simplify(z3.And(z3.Or(l, r), refl), som=True, sort_sums=True)
        ),
        "unproved_flip",
    )
    return certificates


def _row(pre, post):
    before = list(pre.calls())
    after = []
    for t in post.calls():
        if t in before:
            before.remove(t)
        else:
            after.append(t)
    ((_, op, (ptr, n, x)),) = before
    ((_, name, (base, m, y)),) = after
    require((name, base, m) == (op, ptr, n) and op.endswith(".full"), "changed_frame")
    return op, n, x, y


def _view(laws, fn):
    return laws[f"{fn} #0 #1 -> {fn} #0 #2 -> #1 = #2"]


def _laws_of(rules, lib):
    lib, commands = order._scope(rules, lib)
    scopes = [
        checked_source(m, rules)
        for m in rules.context[0]
        if m not in order.defs.PRELUDE
    ]
    require(tuple(commands) in scopes, "untrusted_comparison_scope")
    return _laws(commands)


def _concrete(arm, post, rules, lib, laws, raw, op, out):
    """A permutation of records, lifted through a companion storage rewrite.

    No evaluation of the rewrite is needed: both results occur together in
    one universally quantified theorem, over the same two legal indices.
    """
    require(
        op.split(".")[0] in qcp.ARRAYS
        and arm.sorts[raw] == "Z"
        and not arm.result
        and len(post.facts) == 3,
        "not_flat_update",
    )
    update, (arg, i, j) = qcp.call(out)
    require(
        arg == raw and re.fullmatch(ID, update) and i in arm.env and j in arm.env,
        "open_update",
    )
    fs = [(f, tuple(a)) for f, a in map(qcp.call, post.facts)]
    ((fn, (_, seq)),) = [t for t in fs if t[1][0] == out]
    move, (xs, u, v) = qcp.call(seq)
    require(
        (i, j) == (u, v)
        and re.fullmatch(ID, move)
        and arm.entails(
            0 <= arm.env[i],
            arm.env[i] < arm.lengths[xs],
            0 <= arm.env[j],
            arm.env[j] < arm.lengths[xs],
        ),
        "unproved_indices",
    )
    sort = arm.sorts[xs]
    require((fn, (raw, xs)) in order._calls(arm.pre.facts), "missing_encoding")
    fs.remove((fn, (out, seq)))
    (bag, _), (guard, _) = sorted(fs, key=lambda t: -len(t[1]))
    require(
        set(fs) == {(bag, (xs, seq)), (guard, (seq,))}
        and (guard, (xs,)) in order._calls(arm.pre.facts)
        and _each(lib, guard, sort),
        "open_updates",
    )
    require(
        "" in lib.permutation_scopes
        and lib.functions[bag][:3]
        == ("", f"list {sort} -> list {sort} -> Prop", "@Permutation " + sort),
        "not_a_bag",
    )
    transfer = laws[
        f"{fn} #0 #1 -> 0 <= #2 < Zlength #1 -> 0 <= #3 < Zlength #1 -> {fn} ({update} #0 #2 #3) ({move} #1 #2 #3)"
    ]
    perm = laws[
        f"0 <= #1 < Zlength #0 -> 0 <= #2 < Zlength #0 -> {bag} #0 ({move} #0 #1 #2)"
    ]
    return {
        "permutation": {
            "source": xs,
            "target": seq,
            "strategy": "lift",
            "encoding": fn,
            "width": _encoded(lib, fn, sort),
            "lemmas": [transfer, perm],
        }
    }, rules.context[-1]["definitions"]


def _decode(arm, lib, laws, before, remaining, raw, target, sort):
    """Eliminate a universal post view by decoding the same input column.

    Strengthen the precondition with its existential witness. The pinned
    functionality theorem forces every value in the quantified conclusion
    to equal that witness.
    """
    xs = "internal_decoded_sequence"
    require(
        xs not in str(arm.contract) and xs not in lib.functions, "ambiguous_decoding"
    )
    ((intro, (p, _, n)),) = [t for t in before if len(t[1]) == 3 and t[1][1] == raw]
    (k, f, length), types, kind, body = order._relation(lib, intro)
    require(
        types == [sort, "list Z", "Z"] and kind == "Prop" and n in arm.env,
        "untyped_view",
    )
    m = re.fullmatch(
        rf"exists ({ID}), Zlength \1 = {length} /\\ ({ID}) {f} \1 /\\ ({ID}) \(cons {k} \1\)",
        body,
    )
    require(
        m and len({*m.groups(), k, f, length, "Zlength", "cons"}) == 8, "open_encoding"
    )
    _, fn, guard = m.groups()
    ((goal, (pivot, flat, seq, lo, hi)),) = [
        t for t in order._calls(remaining) if len(t[1]) == 5 and t[1][1] == raw
    ]
    require((pivot, flat, seq) == (p, raw, target), "unmatched_source")
    (a, b, y, l, h), types, kind, body = order._relation(lib, goal)
    require(
        types == [sort, "list Z", "list " + sort, "Z", "Z"] and kind == "Prop",
        "untyped_result",
    )
    m = re.fullmatch(
        rf"forall ({ID}), {fn} {b} \1 -> {guard} \(cons {a} \1\) -> ({ID}) \1 {y} /\\ ({ID}) \1 {y} {l} {h} /\\ ({ID}) {a} {y} {l} {h}",
        body,
    )
    require(
        m and len({*m.groups(), a, b, y, l, h, fn, guard, "cons"}) == 12,
        "ambiguous_universal",
    )
    _, bag, frame, sorted_ = m.groups()
    require(not (set(re.findall(ID, p)) & {target, xs}), "open_key")
    before.extend([(fn, (raw, xs)), (guard, (f"cons{{{sort}}}({p}, {xs})",))])
    arm.sorts[xs] = sort
    arm.lengths[xs] = arm.env[n]
    remaining.remove(f"{goal}({p}, {raw}, {target}, {lo}, {hi})")
    remaining.extend(
        [
            f"{bag}({xs}, {target})",
            f"{frame}({xs}, {target}, {lo}, {hi})",
            f"{sorted_}({p}, {target}, {lo}, {hi})",
        ]
    )
    return _view(laws, fn)


def observable(contract, rules):
    """Infer the visible key through a checked projection or functional view."""
    from .contract_observable import _array, determine
    from .contract_products import _load
    from .core import BindCase

    try:
        require(not contract["type_parameters"] and rules.context[0], "open_scope")
        require(rules.layout["architecture_bits"] == 32, "unsupported_width")
        (arm,) = contract["require"]
        pre = checked_branch(arm)
        require(not pre.names, "hidden_key")
        rules = Terms(rules.layout, *rules.context[:3], {})
        _, source, config, record = rules.context
        case = BindCase("observable", {}, {}, {}, None)
        if not any(op.endswith(".full") for _, op, _ in pre.calls()):
            sliced = project(contract, rules)
            scoped = Terms(rules.layout, sliced, source, config, {})
            if (result := determine(contract, case, scoped)) and result[
                "decision"
            ] == "visible_key":
                return {
                    "decision": "injective_view",
                    "roots": sliced,
                    "context": record.get("definitions", {}),
                    "key": result,
                }
            return
        available = {
            v["symbol"] for v in contract["args"] + contract.get("globals", [])
        }
        hidden = {v["symbol"]: v["name"] for v in contract["with"]}
        ((atom, op, args),) = [
            t
            for t in pre.calls()
            if t[1].endswith(".full") and t[1].split(".")[0] in qcp.ARRAYS
        ]
        require(
            len(set(hidden.values())) == len(contract["with"])
            and len(hidden) == len(contract["with"])
            and not hidden.keys() & available,
            "ambiguous_key",
        )
        require(_array(contract, rules, op, args, pre, available), "open_input")
        raw = args[-1]
        ((fn, (_, xs)),) = [
            t
            for t in order._calls(pre.facts)
            if len(t[1]) == 2 and t[1][0] == raw and t[1][1] in hidden
        ]
        require(
            fn not in available | hidden.keys() and raw in hidden and raw != xs,
            "shadowed_view",
        )
        lib = _load(contract, *rules.context[:3], rules.layout, record)
        lemma = _view(_laws_of(rules, lib), fn)
        # The closure records known logical coordinates under "fixed".
        # Here their premise is derived from a load, not a supplied value.
        key = determine(contract, replace(case, values={hidden[xs]: None}), rules)
        require(
            key and key["decision"] in {"visible_key", "fixed_projection"},
            "unknown_key",
        )
        return {
            "decision": "injective_view",
            "atom": atom,
            "lemma": lemma,
            "determines": xs,
            "key": key,
            "definitions": record["definitions"],
        }
    except _MISS:
        return None


def _arrays(c, rules, pre, post):
    from .contract_synthesis import Arm

    op, n, raw, out = _row(pre, post)
    arm = Arm(c, rules, pre)
    require(raw in arm.sorts, "unknown_source")
    lib = arm.product()
    laws = _laws_of(rules, lib)
    require(
        all(
            re.fullmatch(rf"list\(({ID})\)", "".join(d["type"].split()))
            for d in c["ensure"][0]["exists"]
        ),
        "non_sequence_slots",
    )
    names = {
        d["symbol"]: re.fullmatch(rf"list\(({ID})\)", "".join(d["type"].split()))[1]
        for d in c["ensure"][0]["exists"]
    }
    require(
        not (arm.shared | set(names) | {arm.result})
        & (
            lib.functions.keys()
            | lib.selectors.keys()
            | {"Permutation", "Zlength", "Znth", "cons", "Forall", "_"}
        ),
        "ambiguous_name",
    )
    if not post.names:
        return _concrete(arm, post, rules, lib, laws, raw, op, out)
    (target,) = [k for k, t in names.items() if t != "Z"]
    sort = names[target]
    arm.sequence_scope(sort)
    before = list(order._calls(pre.facts))
    remaining = list(post.facts)
    decode = None
    if list(arm.sorts.values()) == ["Z"]:
        decode = _decode(arm, lib, laws, before, remaining, raw, target, sort)
    ((bag, (xs, ys)),) = [
        t
        for t in order._calls(remaining)
        if t[0] in lib.functions
        and lib.functions[t[0]][:3]
        == ("", f"list {sort} -> list {sort} -> Prop", "@Permutation " + sort)
    ]
    require(
        "" in lib.permutation_scopes and ys == target and arm.sorts[xs] == sort,
        "unknown_permutation",
    )
    remaining.remove(f"{bag}({xs}, {ys})")
    proof = {"source": xs, "target": ys}
    if decode:
        proof["decode"] = decode
    if raw == xs:
        require(
            out == ys
            and len(names) == 1
            and lib.arrays[op].sort == lib.aliases.get(sort, sort),
            "wrong_row",
        )
    else:
        require(
            op.split(".")[0] in qcp.ARRAYS
            and arm.sorts[raw] == names[out] == "Z"
            and len(names) == 2,
            "wrong_encoding",
        )
        (fn,) = [f for f, a in before if a == (raw, xs)]
        proof.update(width=_encoded(lib, fn, sort), encoding=fn)
        remaining.remove(f"{fn}({out}, {ys})")
    length = f"Zlength{{{sort}}}({ys}) == {n}"
    if length in remaining and f"Zlength{{{sort}}}({xs}) == {n}" in pre.facts:
        remaining.remove(length)
    pivot = arm.result
    if pivot:
        require(c["return_layout"]["kind"] == "basic", "pointer_pivot")
        (lo,) = [
            m[1] for t in remaining if (m := re.fullmatch(rf"({ID}) <= {pivot}", t))
        ]
        (hi,) = [
            m[1] for t in remaining if (m := re.fullmatch(rf"{pivot} <= ({ID})", t))
        ]
        remaining.remove(f"{lo} <= {pivot}")
        remaining.remove(f"{pivot} <= {hi}")
    calls = [(fn, tuple(args)) for fn, args in map(qcp.call, remaining)]
    # Separate the unique new order test from facts carried by permutation.
    carried = []
    frame = None
    orders = []
    for f, a in calls:
        if len(a) == 4 and a[:2] == (xs, ys) and order._frame(lib, f):
            require(not frame, "multiple_frames")
            frame = a[2:]
        elif (f, tuple(re.sub(rf"\b{ys}\b", xs, t) for t in a)) in before:
            carried.append((f, a))
        else:
            orders.append((f, a))
    ((order_fn, (param, seq, *span)),) = orders
    require(
        seq == ys and not set(re.findall(ID, param)) & (names.keys() | {pivot}),
        "dependent_key",
    )
    if pivot:
        require(span == [lo, hi, pivot], "pivot_interval")
        span.pop()
    if span:
        l, h = span
        low, high = arm.env[l], arm.env[h]
        require(arm.entails(low >= 0, high < arm.lengths[xs]), "interval_bounds")
        if pivot:
            require(
                arm.entails(low <= high)
                and arm.representable(low)
                and arm.representable(high),
                "pivot_bounds",
            )
    require(not frame or frame == tuple(span), "different_frame")
    evidence = []
    guard = None
    for f, a in carried:
        if (
            len(a) == 1
            and a[0] in {ys, f"cons{{{sort}}}({param}, {ys})"}
            and _each(lib, f, sort)
        ):
            continue
        if a == (param, ys, *span) and len(a) == 4 and _range_pairs(lib, f, sort):
            continue
        require(a == (param, ys), "unsupported_frame_guard")
        evidence.append(laws[f"Permutation #1 #2 -> {f} #0 #1 -> {f} #0 #2"])
        guard = f
    comparison = _comparison(lib, order_fn, sort, pivot)
    evidence.extend(_compare(laws, lib, sort, comparison, guard))
    proof.update(
        order=order_fn,
        interval=span,
        strategy="partition" if pivot else "insert",
        lemmas=evidence,
    )
    return {"permutation": proof}, rules.context[-1]["definitions"]


def cover(contract, rules):
    """A single original arm. A failed side condition leaves projection open."""
    from .contract_query import _checked_symbol, _validate_names

    try:
        rules = Terms(rules.layout, *rules.context[:3], {})
        _validate_names(contract)
        (a,), (b,) = contract["require"], contract["ensure"]
        pre, post = checked_branch(a), checked_branch(b)
        ret = contract["result"]
        declarations = (
            contract["args"]
            + contract["with"]
            + contract.get("globals", [])
            + b["exists"]
        )
        all_names = [_checked_symbol(d["symbol"]) for d in declarations]
        require((contract["return_type"] == "void") == (ret is None), "result_type")
        if ret:
            all_names.append(_checked_symbol(ret))
            require(
                contract["return_binder"]["symbol"] == ret
                and contract["return_binder"]["type"] == "Z",
                "result_binding",
            )
        require(
            len(all_names) == len(set(all_names))
            and not pre.names
            and not contract["type_parameters"]
            and rules.layout["architecture_bits"] == 32
            and rules.context[0],
            "unsupported_scope",
        )
        require(
            not (set(post.names) | {ret}).intersection(re.findall(ID, a["text"])),
            "name_capture",
        )
        if any(op.endswith(".full") for _, op, _ in pre.calls()):
            proof, digests = _arrays(contract, rules, pre, post)
        else:
            proof, digests = _ordered_fold(contract, rules, pre, post)
        return [
            {
                "require_branch": 0,
                "alternatives": [{"ensure_branch": 0, **proof}],
                "definitions": digests,
            }
        ]
    except _MISS:
        return None
