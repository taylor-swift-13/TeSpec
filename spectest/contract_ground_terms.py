"""Closed observations of the diagnostic language.

Generate proof obligations, never proof verdicts. Only whole conjuncts
and whole spatial applications can be replaced. A spatial conversion
also pins the target predicate to its qualified library definition.
"""

import ast
import re

from . import auto_definitions as defs, qcp_import as qcp
from .contract_branch import checked_branch
from .contract_values import Value, environment
from .finite_qcp_terms import normalize_diagnostic_arithmetic
from .heap_encoding import CONSTANTS, Unsupported, type_info

_BINARY = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*"}
_TEST = {
    ast.Lt: "<",
    ast.LtE: "<=",
    ast.Gt: ">",
    ast.GtE: ">=",
    ast.Eq: "=",
    ast.NotEq: "<>",
}
# Diagnostic names of the signed and unsigned integer limits.
_LIMITS = {k: CONSTANTS[k] for k in ("INT_MIN", "INT_MAX", "UINT_MAX")}
for _integer, _encoding in (("INT64", "i64"), ("UINT64", "u64")):
    _layout = type_info(_encoding, 32)
    _LIMITS[_integer + "_MAX"] = _layout.upper
    if _layout.lower < 0:
        _LIMITS[_integer + "_MIN"] = _layout.lower
_ROOT = "SimpleC.SL.SeparationLogic.naive_C_Rules."


def expression(text, env, definitions):
    """Translate a closed arithmetic observation, refusing unknown operators."""

    def emit(n):
        if isinstance(n, ast.Name):
            if n.id in env:
                return env[n.id]
            if n.id in _LIMITS and n.id not in definitions:
                return Value.read(0, _LIMITS[n.id]).rocq()
            if n.id in definitions and n.id == text:
                return n.id
        if isinstance(n, ast.Constant) and type(n.value) is int:
            return str(n.value)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return f"(- {emit(n.operand)})"
        if isinstance(n, ast.BinOp) and type(n.op) in _BINARY:
            return f"({emit(n.left)} {_BINARY[type(n.op)]} {emit(n.right)})"
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in _TEST:
            return f"({emit(n.left)} {_TEST[type(n.ops[0])]} {emit(n.comparators[0])})"
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and not n.keywords:
            name = n.func.id
            if name in ("Zpow", "__fsm_qcp_rem"):
                if name in definitions or len(n.args) != 2:
                    raise ValueError("ambiguous diagnostic arithmetic")
                op = "Z.pow" if name == "Zpow" else "Z.rem"
                return f"({op} {emit(n.args[0])} {emit(n.args[1])})"
            if name in definitions or name in ("Zlength", "Znth"):
                return "(" + " ".join([name, *map(emit, n.args)]) + ")"
        raise ValueError("open or unsupported expression")

    text = defs.unparen(text)
    if m := re.fullmatch(r"forall \((\w+) : Z\), (.*)", text, re.S):
        name = m[1]
        if name in env or name in definitions or name in CONSTANTS:
            raise ValueError("captured index")
        body = expression(m[2], env | {name: name}, definitions)
        return f"(forall {name} : Z, {body})"
    for op, target in (("->", "->"), ("||", r"\/"), ("&&", "/\\")):
        if pair := defs.split_operator(text, op):
            l, r = [expression(t, env, definitions) for t in pair]
            return f"({l} {target} {r})"
    text = re.sub(r"\b(Zlength|Znth)\{(?:Z|list\(Z\s*\))\}", r"\1", text)
    if not re.fullmatch(r"[\w ,()=<>!+*%-]+", text, re.ASCII):
        raise ValueError("unsupported syntax")
    text = normalize_diagnostic_arithmetic(text)
    return emit(ast.parse(text, mode="eval").body)


def observations(contract, point, definitions):
    values = environment(contract, point)
    env = {k: v.rocq() for k, v in values.items()}
    for side in ("require", "ensure"):
        if side == "ensure":
            if (
                "expected" not in point
                or not contract["return_type"].startswith("int")
                or "*" in contract["return_type"]
            ):
                break
            env[contract["result"]] = Value.read(0, point["expected"]).rocq()
        arms = [checked_branch(br) for br in contract[side]]
        if not arms or any(env.keys() & set(b.names) for b in arms):
            continue
        # A fixed transition permits local rewrites in alternatives. A
        # fact mentioning a local of any arm cannot be floated out of it.
        exact = point.get("execution", False)
        combine = set.union if exact else set.intersection
        locals_ = {n for b in arms for n in b.names}
        scope = dict(env)
        if exact:
            for k in ("true", "false"):
                if k not in env and k not in definitions:
                    # Elaborate the short name under the very same imports.
                    # The proof fails if it is shadowed by another value.
                    scope[k] = (
                        f"(let _ : {k} = Coq.Init.Datatypes.{k} "
                        f":= eq_refl in {k})"
                    )
        for fact in sorted(combine(*(set(b.facts) for b in arms))):
            names = set(re.findall(r"\b\w+\b", fact))
            if names & locals_:
                continue
            if not exact and side == "ensure" and contract["result"] not in names:
                continue
            if (
                not names.intersection(definitions)
                and "Zpow" not in names
                and "%%" not in fact
                and ("->" not in fact or "forall" in names)
            ):
                continue
            try:
                prop = expression(fact, scope, definitions)
            except (ValueError, SyntaxError, Unsupported):
                continue
            yield dict(
                side=side, id=point["id"], fact=fact, prop=prop, relation="", hints=[]
            )


def _array(base, module, xs):
    return f"{module}.full ({base}, {len(xs)}, {defs.native_list(list(map(str, xs)))})"


def _conversion(name, args, values, definitions, memory):
    """The proposed contents may come from a snapshot. Conversion in Rocq
    must establish the exact array and extent independently of that snapshot.
    """
    module = name.removesuffix(".undef_full")
    if (
        name.endswith(".undef_full")
        and module in qcp.ARRAYS
        and len(args) == 2
        and args[0] in values
        and not values[args[0]].rank
        and definitions.keys() & set(re.findall(r"\b\w+\b", args[1]))
    ):
        # The observed extent is a proposal. In particular, contiguous
        # neighbouring allocations cannot extend the proved resource.
        base = values[args[0]].data
        width = type_info(qcp.ARRAYS[module], 32).size
        addresses = {c["address"] for c in memory if type(c.get("address")) is int}
        n = 0
        while base + n * width in addresses and n < 128:
            n += 1
        try:
            length = expression(
                args[1], {k: v.rocq() for k, v in values.items()}, definitions
            )
        except (ValueError, SyntaxError, Unsupported):
            return
        yield f"{name} {base} {length}", f"{_ROOT}{name} {base} {n}", f"{name} ({base}, {n})"
        return
    if not all(a in values for a in args):
        return
    vs = [values[a] for a in args]
    ranks = [v.rank for v in vs]
    terms = [v.rocq() for v in vs]
    call = " ".join([name, *terms])
    body = definitions.get(name, "")
    # A module alias is a hint, not authority to import a heap predicate.
    if (
        name.endswith(".full")
        and ranks == [0, 0, 1]
        and body.endswith(".full")
        and body[:-5] in qcp.ARRAYS
    ):
        target = " ".join([_ROOT + body, *terms])
        yield call, target, f"{body} ({', '.join(args)})"
    if name.endswith("PtrArray2.full") and ranks == [0, 0, 2]:
        if name.removesuffix("PtrArray2.full") + "Array" in qcp.ARRAYS:
            yield call, _ROOT + call, None
    if (
        ranks == [0, 1]
        and (m := re.match(r"(\w+)\.full\b", body))
        and m[1] in qcp.ARRAYS
    ):
        module = m[1]
        width = type_info(qcp.ARRAYS[module], 32).size
        cells = {
            c["address"]: c["value"]
            for c in memory
            if type(c.get("address")) is int and type(c.get("value")) is int
        }
        base = vs[0].data
        xs = []
        while base + len(xs) * width in cells and len(xs) < 128:
            xs.append(cells[base + len(xs) * width])
        literal = Value.read(1, xs).rocq()
        yield call, f"{_ROOT}{module}.full {base} {len(xs)} {literal}", _array(
            base, module, xs
        )
    if ranks == [0, 0, 2, 1] and (
        m := re.search(r"\b(\w+)PtrArray2\.row_blocks\b", body)
    ):
        module = m[1] + "Array"
        base, n, rows, pointers = [v.unpack() for v in vs]
        if module not in qcp.ARRAYS or len(rows) != n or len(pointers) != n:
            return
        # Keep the given pointer table, including aliasing and empty rows.
        # The two length equations are checked before dropping the pure guard.
        table = _array(base, "PtrArray", pointers)
        cells = [_array(p, module, row) for p, row in zip(pointers, rows, strict=True)]
        target = (
            f"(“ Zlength {terms[3]} = {n} /\\ Zlength {terms[2]} = {n} ” && "
            f"{_ROOT}PtrArray.full {base} {n} {terms[3]} ** "
            f"{_ROOT}{m[1]}PtrArray2.row_blocks {terms[3]} {terms[2]})%sac"
        )
        yield call, target, "; ".join([table, *cells])


def conversions(contract, point, definitions):
    values = environment(contract, point)
    for side in ("require", "ensure") if "expected" in point else ("require",):
        for arm in contract[side]:
            b = checked_branch(arm)
            if set(b.names) & values.keys():
                continue
            for fact, name, args in b.calls():
                for call, target, replacement in _conversion(
                    name, args, values, definitions, point.get("memory") or []
                ):
                    yield dict(
                        side=side,
                        id=point["id"],
                        fact=fact,
                        prop=f"({call}) = ({target})",
                        conversion=replacement or fact,
                        relation="",
                        hints=[],
                    )


def spatial_residual(contract, point, definitions, proofs):
    """Rebuild each rewrite at the use site. Only checked matrix names can
    enable the pinned matrix importer in a scope with local definitions.
    """
    claims = {
        (p["side"], p["fact"], p["claim"]) for p in proofs if p["status"] == "CONVERT"
    }
    rewrites = {}
    for a in conversions(contract, point, definitions):
        key = (a["side"], a["fact"], a["prop"])
        if key in claims:
            rewrites[key[:2]] = a["conversion"]
    if len(rewrites) != len(claims):
        raise ValueError("stale spatial conversion")
    matrix = any(v.rank > 1 for v in environment(contract, point).values())
    result = dict(contract)
    for side in ("require", "ensure") if "expected" in point else ("require",):
        result[side] = []
        for arm in contract[side]:
            b = checked_branch(arm)
            cells = []
            for atom, name, _ in b.calls():
                key = (side, atom)
                if name.endswith("Array2.full"):
                    if key not in rewrites:
                        raise ValueError("unverified matrix predicate")
                    matrix = True
                cells.append(rewrites.get(key, atom))
            lo, hi = b.match.span("spatial")
            text = b.match.string
            result[side].append(
                arm | {"text": text[:lo] + "; ".join(cells) + text[hi:]}
            )
    if matrix:
        # Admission after specialization is syntactic. No user call or
        # auxiliary constructor can inherit the primitive namespace.
        if {"Zlength", "Znth", "nil", "cons"} & definitions.keys():
            raise ValueError("shadowed sequence primitive")
        if "expected" not in point:
            result["ensure"] = []
        for arm in result["require"] + result["ensure"]:
            b = checked_branch(arm)
            if any(
                n not in {"Zlength", "Znth", "cons", "nil", "list", "forall"}
                for n in re.findall(r"\b(\w+)\s*(?:\{|\()", b.match["pure"])
            ):
                raise ValueError("open matrix relation")
            for atom, name, args in b.calls():
                if not (
                    name.endswith("Array2.full") or name.split(".")[0] in qcp.ARRAYS
                ):
                    raise ValueError("unresolved spatial predicate:" + name)
                if any(re.search(r"\b(?!cons\b|nil\b)\w+\s*\(", t) for t in args):
                    raise ValueError("open array argument")
    return result, matrix
