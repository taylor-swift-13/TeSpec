"""Witnesses from entry-local facts, dual guards, and integer linear ideals.

Each rule covers the original entry region. No sampled coordinate is fed
to these checks. A failed side condition leaves the relation open.
"""

import itertools
import re
from collections import Counter

import z3

from . import qcp_import as qcp
from .auto_definitions import ID, require
from .contract_branch import checked_branch
from .contract_fold_range import _parse, _proved
from .contract_ground import _parameters
from .contract_sequence_entry import _scope
from .contract_synthesis import Arm
from .contract_terms import Terms
from .finite_qcp_terms import prelude_terms
from .heap_encoding import type_info


def _reuse(arm, entry, post):
    """An existential input can itself provide the return value."""
    from .contract_query import _range

    pre = arm.pre
    require(
        not post.names
        and not set(pre.names).intersection(re.findall(ID, post.match.string))
        and Counter(post.atoms) <= Counter(pre.atoms),
        "changed_frame",
    )
    for d in entry["exists"]:
        w = d["symbol"]
        if d["type"] != "Z":
            continue
        if any(re.sub(rf"\b{arm.result}\b", w, f) not in pre.facts for f in post.facts):
            continue
        v = z3.FreshInt("local")
        tests = []
        for f in pre.facts:
            if set(re.findall(ID, f)) <= {w, "INT_MIN", "INT_MAX"}:
                b = _parse(f, {w: v})
                if z3.is_bool(b):
                    tests.append(b)
        if _proved(tests, _range(v, arm.contract["return_layout"], 32)):
            return {"rule": "local_witness", "source": w}


def _dual(arm, post, scope):
    # P = exists u, R u /\ u <= m and Q = forall u, R u -> m < u.
    # R may be opaque, recursive or empty. Its arguments must agree.
    guards = {}
    rest = []
    for f in post.facts:
        m = re.fullmatch(rf"\({arm.result} == (-?\d+)\) -> \((.+)\)", f)
        if not m:
            rest.append(f)
            continue
        op, args = qcp.call(m[2])
        require(
            op not in arm.shared | {arm.result} and set(args) <= arm.shared, "open_dual"
        )
        (kind, _, params, ty, body), deps = scope[op].declarations[op]
        require(
            kind == "Definition" and ty == "Prop" and "Coq.ZArith.ZArith" in deps,
            "opaque_dual",
        )
        variables = _parameters(params)
        require(len(variables) == len(args), "guard_arity")
        quantified, names = body.split(", ", 1)
        binder, *locals_ = quantified.split()
        require(
            locals_
            and not set(locals_) & variables.keys()
            and all(re.fullmatch(ID, x) for x in locals_),
            "capture",
        )
        lhs, limit = names.split(" /\\ " if binder == "exists" else " -> ")
        require(
            re.fullmatch(r"[\w ()]+", lhs)
            and binder in ("exists", "forall")
            and binder not in guards,
            "unknown_guard",
        )
        left, op_, right = limit.split()
        if binder == "forall":
            left, right = right, left
        require(
            op_ == ("<=" if binder == "exists" else "<")
            and left in locals_
            and right in variables,
            "nondual_test",
        )
        guards[binder] = (
            int(m[1]),
            (scope[op], params, args, locals_, lhs, left, right),
        )
    ((v, a), (w, b)) = guards["exists"], guards["forall"]
    require(a == b and v != w, "different_domains")
    for value in (v, w):
        require(arm.representable(z3.IntVal(value)), "nonrepresentable_choice")
        for f in rest:
            clause = arm.expression(re.sub(rf"\b{arm.result}\b", f"({value})", f))
            require(z3.is_bool(clause) and arm.entails(clause), "unchecked_guard")
    return {"rule": "dual_guards", "values": [v, w]}


def _transparent(arm, post):
    require(
        not post.names and Counter(post.atoms) <= Counter(arm.pre.atoms),
        "missing_frame",
    )
    scope = _scope(arm.rules)
    if len(post.facts) > 1:
        return _dual(arm, post, scope)
    (fact,) = post.facts
    left, term = fact.split(" == ")
    require(left == arm.result, "wrong_return")
    op, args = qcp.call(term)
    require(
        op not in arm.shared | {arm.result} and set(args) <= arm.scalar,
        "open_arguments",
    )
    (kind, _, groups, ty, body), deps = scope[op].declarations[op]
    params = _parameters(groups)
    require(
        kind == "Definition"
        and ty == "Z"
        and len(params) == len(args)
        and set(params.values()) == {"Z"}
        and "Coq.ZArith.ZArith" in deps,
        "open_scalar",
    )
    fn, *names = body.split()
    require(
        fn in ("Z.min", "Z.max") and len(names) == 2 and "Z" not in params,
        "nonselector",
    )
    actual = dict(zip(params, args, strict=True))
    require(
        all(arm.representable(arm.env[actual[x]]) for x in names), "unbounded_selector"
    )
    return {"rule": "integer_selector", "term": term, "operation": fn}


def _combination(arm, post, item, a, b, mode):
    """Try a joint pair of coefficients. The bounds follow by reducing the
    first coefficient modulo |b|/g after normalizing the signs of a and b.
    """
    from .contract_query import _range

    A, B = arm.env[a], arm.env[b]
    d, r = z3.FreshInt("gcd"), z3.FreshInt("rem")
    u, v = z3.FreshInt("quot"), z3.FreshInt("quot")
    x, y = z3.FreshInt("coeff"), z3.FreshInt("coeff")
    assumptions = [*arm.guards, d >= 0, z3.Or(d <= z3.Abs(A), d <= z3.Abs(B))]
    if mode == "zero":
        assumptions.extend([B == 0, d == z3.Abs(A), z3.Abs(x) <= 1, y == 0])
    elif mode == "divides":
        assumptions.extend([B != 0, r == 0, d == z3.Abs(B), x == 0, z3.Abs(y) <= 1])
    else:
        assumptions.extend(
            [
                B != 0,
                r != 0,
                d > 0,
                u <= z3.Abs(A),
                v <= z3.Abs(B),
                z3.Abs(x) <= v,
                z3.Abs(y) <= u,
            ]
        )
    require(
        len(post.names) == 2 and all(p["type"] == "Z" for p in item["exists"]),
        "not_two_coefficients",
    )
    for first, second in itertools.permutations(post.names):
        names = {first: x, second: y}
        goals = [_range(d, arm.contract["return_layout"], 32)]
        available = Counter(
            (args[0], args[-1])
            for _, op, args in arm.pre.calls()
            if op in ("store", "has_permission") and len(args) in (2, 3)
        )
        for _, op, (addr, value, ty) in post.calls():
            require(
                op == "store" and addr in arm.shared and available[addr, ty] > 0,
                "unknown_resource",
            )
            available[addr, ty] -= 1
            bound = type_info(qcp.scalar_type(ty), 32)
            goals.extend([names[value] >= bound.lower, names[value] <= bound.upper])
        env = (
            arm.env
            | names
            | {arm.result: d, "__fsm_d": d, "__fsm_r": r, "__fsm_u": u, "__fsm_v": v}
        )
        for var, z in names.items():
            env["__fsm_abs_" + var] = z3.Abs(z)
        ok = True
        for f in post.facts:
            if f"(({a} * {first}) + ({b} * {second})) == Zgcd({a}, {b})" == f:
                continue
            if ("%%" in f and mode == "zero") or ("/" in f and mode != "nondividing"):
                ok = False
                break
            text = re.sub(rf"\bZgcd\({a}, {b}\)", "__fsm_d", f)
            text = text.replace(f"({a} %% {b})", "__fsm_r")
            for var, key in ((a, "u"), (b, "v")):
                text = text.replace(f"(Zabs({var}) / __fsm_d)", f"__fsm_{key}")
            text = re.sub(rf"\bZabs\(({ID})\)", r"__fsm_abs_\1", text)
            if not re.fullmatch(r"[\w\s()=<>!\-+]+", text):
                ok = False
                break
            test = _parse(text, env)
            require(z3.is_bool(test), "untyped_guard")
            goals.append(test)
        if ok and _proved(assumptions, z3.And(*goals)):
            return [first, second]


def _ideal(arm):
    c = arm.contract
    require(
        not arm.pre.names and not arm.rules.context[0] and prelude_terms.get(),
        "opaque_integer_operation",
    )
    require(
        not {"Zgcd", "Zabs"} & (arm.shared | {arm.result}) and "__fsm_" not in str(c),
        "shadowed_operator",
    )
    ((a, b),) = set(re.findall(rf"\bZgcd\(({ID}), ({ID})\)", str(c["ensure"])))
    require(a in arm.scalar and b in arm.scalar, "unknown_operands")
    out = []
    for mode in ("zero", "divides", "nondividing"):
        for j, item in enumerate(c["ensure"]):
            post = checked_branch(item)
            if len(post.names) != len(set(post.names)) or set(post.names) & (
                arm.shared | {arm.result, "Zgcd", "Zabs"}
            ):
                continue
            if names := _combination(arm, post, item, a, b, mode):
                out.append(
                    {
                        "ensure_branch": j,
                        "range": {
                            "rule": "bounded_bezout",
                            "region": mode,
                            "operands": [a, b],
                            "coefficients": names,
                        },
                    }
                )
                break
        else:
            return
    return out


def choices(c, rules):
    from .contract_query import _checked_symbol

    try:
        (item,) = c["require"]
        raw = (
            c["args"]
            + c["with"]
            + c.get("globals", [])
            + item["exists"]
            + [c["return_binder"]]
        )
        symbols = {_checked_symbol(x["symbol"]) for x in raw if x}
        pre = checked_branch(item)
        require(
            rules.layout["architecture_bits"] == 32
            and not c["type_parameters"]
            and c["result"]
            and c["return_type"] != "void"
            and c["return_binder"]["symbol"] == c["result"]
            and c["return_binder"]["type"] == "Z"
            and c["return_layout"]["kind"] == "basic"
            and len(symbols) == len(raw)
            and c["result"] not in set(re.findall(ID, item["text"])),
            "ambiguous_scope",
        )
        rules = Terms(rules.layout, *rules.context[:3], {})
        arm = Arm(c, rules, pre)
        if not rules.context[0] and not pre.names:
            result = _ideal(arm)
        else:
            (target,) = c["ensure"]
            post = checked_branch(target)
            proof = _reuse(arm, item, post) if pre.names else _transparent(arm, post)
            result = [{"ensure_branch": 0, "range": proof}] if proof else None
        if result:
            return [
                {
                    "require_branch": 0,
                    "alternatives": result,
                    "definitions": rules.context[-1].get("definitions", {}),
                }
            ]
    except (
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        OSError,
        RecursionError,
        z3.Z3Exception,
    ):
        return None
