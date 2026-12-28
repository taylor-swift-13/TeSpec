"""Pure QCP binary32/64 relations in the FloatLib round-to-nearest-even model.

Only predicates insensitive to NaN payloads are exposed. Logical equality
uses Bcompare (fp.eq), whereas a supplied C value selects one representation.
"""

import ast
import math
import operator
import re
import struct

import z3

from .errors import JobError
from .heap_encoding import CONSTANTS, Unsupported
from .qcp_import import assertion_parts, existential_names, split_top

_SORTS = {"fp32": z3.Float32, "fp64": z3.Float64}
_LIMITS = {
    "FLT_MAX": (32, 2139095039),
    "FLT_MIN": (32, 8388608),
    "DBL_MAX": (64, 9218868437227405311),
    "DBL_MIN": (64, 4503599627370496),
}
_OP = {
    ast.Add: "add",
    ast.Sub: "sub",
    ast.Mult: "mul",
    ast.Div: "div",
    ast.Eq: "eq",
    ast.NotEq: "ne",
    ast.Lt: "lt",
    ast.LtE: "le",
    ast.Gt: "gt",
    ast.GtE: "ge",
}
_CMP = {
    "eq": z3.fpEQ,
    "ne": lambda x, y: z3.Not(z3.fpEQ(x, y)),
    "lt": z3.fpLT,
    "le": z3.fpLEQ,
    "gt": z3.fpGT,
    "ge": z3.fpGEQ,
}
_ARITH = {"add": z3.fpAdd, "sub": z3.fpSub, "mul": z3.fpMul, "div": z3.fpDiv}


def _literal(text, sort):
    # fp*_of_real rounds the exact decimal, not an intermediate host double.
    if len(text) > 128 or not re.fullmatch(
        r"-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d{1,3})?", text
    ):
        raise Unsupported("invalid_float_literal")
    return z3.simplify(z3.fpRealToFP(z3.RNE(), z3.RealVal(text), sort))


def _operation(op, args):
    if len(args) == 1:
        x = args[0]
        if op == "neg" and z3.is_int(x):
            return -x
        if z3.is_fp(x):
            if op == "neg":
                return z3.fpNeg(x)
            if op == "isFinite":
                return z3.Not(z3.Or(z3.fpIsInf(x), z3.fpIsNaN(x)))
            if op == "isInf":
                return z3.fpIsInf(x)
            if op == "isNaN":
                return z3.fpIsNaN(x)
    if len(args) == 2 and args[0].sort() == args[1].sort():
        x, y = args
        if z3.is_fp(x):
            if op in _CMP:
                return _CMP[op](x, y)
            if op in _ARITH:
                return _ARITH[op](z3.RNE(), x, y)
        if z3.is_int(x) and op in (*_CMP, "add", "sub", "mul"):
            return getattr(operator, op)(x, y)
    raise Unsupported("unsupported_float_operation:" + str(op))


def _term(text, env):
    def visit(node):
        if isinstance(node, ast.Name):
            if node.id in env:
                return env[node.id]
            if node.id in CONSTANTS:
                return z3.IntVal(CONSTANTS[node.id])
            if node.id in _LIMITS:
                width, bits = _LIMITS[node.id]
                return z3.fpBVToFP(
                    z3.BitVecVal(bits, width), _SORTS["fp" + str(width)]()
                )
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return z3.IntVal(node.value)
        if isinstance(node, ast.UnaryOp):
            value = visit(node.operand)
            if isinstance(node.op, ast.USub):
                return _operation("neg", [value])
            if isinstance(node.op, ast.Not) and z3.is_bool(value):
                return z3.Not(value)
        if isinstance(node, ast.BinOp) and type(node.op) in _OP:
            return _operation(_OP[type(node.op)], [visit(node.left), visit(node.right)])
        if (
            isinstance(node, ast.Compare)
            and len(node.ops) == 1
            and type(node.ops[0]) in _OP
        ):
            return _operation(
                _OP[type(node.ops[0])], [visit(node.left), visit(node.comparators[0])]
            )
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and not node.keywords
        ):
            name = node.func.id
            if name in _SORTS and len(node.args) == 1:
                return _literal(
                    ast.get_source_segment(text, node.args[0]), _SORTS[name]()
                )
            if name.startswith("Z_to_") and name[5:] in _SORTS and len(node.args) == 1:
                arg = z3.simplify(visit(node.args[0]))
                if z3.is_int_value(arg):
                    return _literal(str(arg.as_long()), _SORTS[name[5:]]())
                if z3.is_int(arg):
                    return z3.fpRealToFP(z3.RNE(), z3.ToReal(arg), _SORTS[name[5:]]())
            ty, _, op = name.partition("_")
            if ty in _SORTS:
                terms = [visit(arg) for arg in node.args]
                if all(t.sort() == _SORTS[ty]() for t in terms):
                    return _operation(op, terms)
        raise Unsupported("unsupported_float_term:" + text[:120])

    text = re.sub(r"!(?!=)", " not ", text).strip()
    if len(text) > 16384 or "#" in text:
        raise Unsupported("invalid_float_expression")
    try:
        return visit(ast.parse(text, mode="eval").body)
    except (ValueError, SyntaxError) as e:
        if isinstance(e, Unsupported):
            raise
        raise Unsupported("float_expression_syntax") from e


def _bind(decl, given, env):
    ty = decl["type"]
    name = decl["symbol"]
    if name in env or name in _LIMITS or name in CONSTANTS:
        raise Unsupported("ambiguous_float_symbol:" + name)
    if ty == "Z":
        v = z3.Int("var::" + name)
        if given is not None:
            if type(given) is not int:
                raise JobError("integer expected for " + name)
            v = z3.IntVal(given)
    elif ty in _SORTS:
        v = z3.FP("var::" + name, _SORTS[ty]())
        if given in ("NaN", "inf", "-inf"):
            # Round-trip the semantic values printed by _value. These
            # strings carry no assertion about representation payloads.
            v = z3.FPVal(float(given), v.sort())
        elif isinstance(given, str):
            # The executor serializes observed C returns as exact bit strings.
            # SMT floats merge all NaN payloads, so never promise one here.
            width = v.sort().ebits() + v.sort().sbits()
            if not re.fullmatch(rf"{ty}:0x[0-9a-fA-F]{{{width // 4}}}", given):
                raise JobError("expected a matching floating-point bit pattern")
            raw = int(given.split(":")[1], 16)
            v = z3.simplify(z3.fpBVToFP(z3.BitVecVal(raw, width), v.sort()))
            if z3.is_true(z3.simplify(z3.fpIsNaN(v))):
                raise Unsupported("nan_payload_binding")
        elif given is not None:
            if type(given) not in (float, int) or (
                type(given) is float and not math.isfinite(given)
            ):
                raise JobError("finite number expected for " + name)
            if type(given) is int and given.bit_length() > 416:
                raise Unsupported("float_literal_budget")
            v = _literal(str(given), v.sort())
            if type(given) is float and given == 0 and math.copysign(1, given) < 0:
                v = z3.fpMinusZero(v.sort())
    else:
        raise Unsupported("unsupported_float_binder:" + ty)
    env[name] = v
    return v


def _branch(item, shared):
    parts = assertion_parts(item["text"])
    if len(parts) != 1 or parts[0]["local"].strip() or parts[0]["spatial"].strip():
        raise Unsupported("float_requires_pure_contract")
    part = parts[0]
    if existential_names(part) != [d["symbol"] for d in item["exists"]]:
        raise Unsupported("float_existential_mismatch")
    env = shared.copy()
    for d in item["exists"]:
        v = _bind(d, None, env)
        env[d["symbol"]] = z3.FreshConst(v.sort())
    terms = [_term(t, env) for t in split_top(part["pure"], ";")]
    if not all(z3.is_bool(t) for t in terms):
        raise Unsupported("expected_float_proposition")
    return z3.And(terms) if terms else z3.BoolVal(True)


def _value(model, v):
    if z3.is_int(v):
        return model.eval(v, model_completion=True).as_long()
    # SMT-LIB's default completion may invent NaN for a completely free
    # result. Pick zero only when the model left the constant uninterpreted.
    if z3.is_const(v) and not z3.is_fp_value(v) and model[v] is None:
        model.update_value(v, z3.fpPlusZero(v.sort()))
    if z3.is_true(model.eval(z3.fpIsNaN(v), model_completion=True)):
        return "NaN"
    bits = model.eval(z3.fpToIEEEBV(v), model_completion=True).as_long()
    size = 4 if v.sort() == z3.Float32() else 8
    f = struct.unpack(">f" if size == 4 else ">d", bits.to_bytes(size, "big"))[0]
    return f if math.isfinite(f) else str(f)


def decide_float(contract, layout, case, outcome, record, output, budget):
    from .contract_bounds import Bounds
    from .contract_query import _bounded, _range

    if case.externals:
        raise JobError("externals are not part of a contract query")
    if contract["type_parameters"] or case.types:
        raise Unsupported("nonmonomorphic_float_contract")
    if not isinstance(outcome, dict) or outcome.keys() - {"return", "memory"}:
        raise JobError("outcome accepts only return and memory")
    vary = record.get("vary")
    if vary not in (None, "outcome", "memory", "return") or (vary and outcome):
        raise JobError("vary requires a variation target and no fixed outcome")
    if case.memory not in (None, []) or outcome.get("memory") not in (None, []):
        raise Unsupported("float_requires_empty_memory")
    entry_only = "entry" in record.get("law", {})
    if (
        not contract["require"]
        or (not entry_only and not contract["ensure"])
        or len(contract["require"]) * (1 if entry_only else len(contract["ensure"]))
        > 64
    ):
        raise Unsupported("float_branch_budget")
    bits = layout["architecture_bits"]
    if bits != 32:
        raise Unsupported("contract_layout_requires_32_bits")
    env = {}
    guards = []

    def guard(v, ctype):
        if z3.is_int(v):
            guards.append(_range(v, ctype, bits))
        elif ctype != {
            "kind": "basic",
            "name": "float" if v.sort() == z3.Float32() else "double",
        }:
            raise Unsupported("float_signature_mismatch")

    for group, given in (("args", case.arguments), ("with", case.values)):
        names = {d["name"] for d in contract[group]}
        if len(names) != len(contract[group]) or None in names:
            raise Unsupported("ambiguous_float_binding")
        if given.keys() - names or None in given.values():
            raise JobError("invalid float binding")
        for d in contract[group]:
            v = _bind(d, given.get(d["name"]), env)
            if group == "args":
                guard(v, d["layout"])
    pre = [_branch(b, env) for b in contract["require"]]
    guards.append(z3.Or(pre))
    # A singleton input is a lower relation. It can certify existence, and
    # cannot establish non-existence or uniqueness in the whole domain.
    free = [
        v
        for v in env.values()
        if z3.is_const(v) and v.decl().kind() == z3.Z3_OP_UNINTERPRETED
    ]

    def solve(formula, name):
        seeds = []
        if free:
            # A one-coordinate perturbation can witness distinctions
            # invisible on the diagonal (including signed zero).
            basis = [[0] * len(free), [1] * len(free)]
            if len(free) > 1:
                basis.extend(
                    [int(i == j) for i in range(len(free))]
                    for j in range(min(len(free), 4))
                )
            for point in basis:
                restrictions = [
                    x == (z3.FPVal(v0, x.sort()) if z3.is_fp(x) else v0)
                    for x, v0 in zip(free, point, strict=True)
                ]
                seeds.append(z3.And(formula, *restrictions))
        return _bounded(formula, Bounds(budget), record, output, name, seeds=seeds)

    start = z3.And(guards)
    entry = solve(start, "entry")
    record["entry"] = "SAT" if entry is not None else "UNSAT"
    if entry is None:
        if "law" in record:
            from .contract_law import _excluded

            return _excluded(record)
        record.update(status="INVALID_INPUT", reason="unsatisfiable_require")
        return
    record["stage"] = "relation"

    def input_witness(model):
        def values(group):
            return {d["name"]: _value(model, env[d["symbol"]]) for d in contract[group]}

        return {
            "args": values("args"),
            "values": values("with"),
            "require_branch": next(
                i
                for i, x in enumerate(pre)
                if z3.is_true(model.eval(x, model_completion=True))
            ),
            "initial_bytes": [],
        }

    if "law" in record:
        from .contract_footprint import Footprint
        from .contract_law import Event, View, check

        params = {d["name"]: env[d["symbol"]] for d in contract["args"]}
        heap = Footprint([], [], [])
        origin = Event(start, View(params, heap), input_witness)

        if entry_only:
            return check(
                [],
                [(origin, free, [], z3.BoolVal(False))],
                Bounds(budget),
                Bounds(budget),
                record,
                output,
                budget,
            )

    binder = contract["return_binder"]
    result = None
    if binder and binder["symbol"] == contract["result"]:
        if "return" in outcome and outcome["return"] is None:
            raise JobError("missing return value")
        result = _bind(binder, None, env)
        guard(result, contract["return_layout"])
        if "return" in outcome:
            guards.append(result == _bind(binder, outcome["return"], {}))
    elif contract["return_type"] != "void" or binder or contract["result"] is not None:
        raise Unsupported("unsupported_float_return_expression")
    elif outcome.get("return") is not None:
        raise JobError("void function has no return value")
    post = [_branch(b, env) for b in contract["ensure"]]

    if "law" in record:

        def read(model):
            return {
                **input_witness(model),
                "ensure_branch": next(
                    i
                    for i, p in enumerate(post)
                    if z3.is_true(model.eval(p, model_completion=True))
                ),
                "final_bytes": [],
                "return_value": None if result is None else _value(model, result),
            }

        event = Event(
            z3.And(*guards, z3.Or(post)), View(params, heap, result, heap), read
        )
        regions = [(origin, free, [event], z3.BoolVal(False))]
        return check(
            [event], regions, Bounds(budget), Bounds(budget), record, output, budget
        )
    if record.get("check") == "total":
        from .contract_domain import Fiber, check_total

        fiber = Fiber(
            start,
            free,
            [z3.And(*guards, p) for p in post],
            z3.BoolVal(False),
            input_witness,
        )
        return check_total([fiber], z3.BoolVal(False), record, output, budget)
    guards.append(z3.Or(post))
    if vary:
        # Both runs share the same entry, including all With witnesses.
        # _branch freshens each existential separately on each traversal.
        if vary == "memory" or result is None:
            guards.append(z3.BoolVal(False))
        else:
            other = z3.FreshConst(result.sort())
            guard(other, contract["return_layout"])
            second = {**env, binder["symbol"]: other}
            alternative = [_branch(b, second) for b in contract["ensure"]]
            # SMT equality distinguishes the two zeros and merges NaN payloads.
            # QCP's own numeric equality remains fp.eq inside each postcondition.
            guards.extend((z3.Or(alternative), z3.Distinct(result, other)))
    model = solve(z3.And(guards), "relation")
    ok = model is not None
    matched = ok == (record["expect"] == "admit")
    record.update(
        stage="complete",
        relation="ADMITTED" if ok else "REJECTED",
        status="PASS" if matched else "FAIL",
        reason="expectation_matched" if matched else "unexpected_transition",
    )
    if ok:

        def branch(xs):
            for i, x in enumerate(xs):
                if z3.is_true(model.eval(x, model_completion=True)):
                    return i
            raise Unsupported("missing_float_model_branch")

        record["witness"] = {
            **input_witness(model),
            "ensure_branch": branch(post),
            "final_bytes": [],
            "return_value": None if result is None else _value(model, result),
        }
        if vary:
            record["alternative"] = {
                **record["witness"],
                "ensure_branch": branch(alternative),
                "return_value": _value(model, other),
            }
