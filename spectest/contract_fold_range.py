"""Synthesize scalar exit witnesses via an inductive interval obligation.

For a fold with base b, length n and step g, the n terms
b + n * (g(element, accumulator) - accumulator) average to the fold.
Checking the result interval for an arbitrary such term avoids enumerating
lengths and does not require a numeric bound on the accumulator.
"""

import re
from functools import lru_cache

import z3

from . import auto_definitions as defs
from . import qcp_import
from .auto_definitions import require
from .contract_dependencies import _PRIMITIVES as _DIGESTS
from .contract_folds import _match
from .contract_library import load_reduction
from .contract_pure import _PRIMITIVES, _Pure
from .finite_qcp_terms import prelude_terms
from .heap_encoding import Expressions, Unsupported, boolean, integer, type_info
from .predicate_imports import _commands


def _parse(text, env):
    # Quotients appear only in the typed Rocq lowering below. Do not
    # reinterpret remainder or division in diagnostic text as Python syntax.
    require(isinstance(text, str) and not re.search("[/%#]", text), "range_grammar")
    expr = Expressions()
    value = expr.parse(text, env)
    require(not expr.variables, "free_range_coordinate")
    return value


def _proved(guards, conclusion):
    solver = z3.Tactic("smt").solver()
    solver.set(timeout=150)
    solver.add(*guards, z3.Not(conclusion))
    return solver.check() == z3.unsat


class _Integers(_Pure):
    """Reuse the checked Z/let/if grammar, suspending a direct recursive call."""

    def __init__(self):
        super().__init__({}, {}, set())
        self.values = {}
        self.guards = []
        self.recursion = None

    def name(self, value):
        token = "__fsm_range_" + str(len(self.values))
        self.values[token] = value
        return token

    def _term(self, t, env, depth):
        parts = defs._application_parts(t)
        if self.recursion and len(parts) == 2:
            fn, tail, result = self.recursion
            if parts[0] == fn and defs.unparen(parts[1]) == tail:
                require(fn not in env and tail not in env, "shadowed_recursive_call")
                return result
        if len(parts) == 3 and parts[0] in ("Z.max", "Z.min"):
            # Only qualified calls in the checked integer namespace. Lower
            # both arguments first, including any nested range obligations.
            a, b = [
                integer(_parse(self.term(x, env, depth + 1), self.values))
                for x in parts[1:]
            ]
            return self.name(z3.If(a >= b if parts[0] == "Z.max" else a <= b, a, b))
        if len(parts) == 3 and parts[1] == "÷":
            # Z.quot is zero on a zero divisor. Otherwise its magnitude
            # cannot exceed the dividend. Losing the sign is safe here.
            a, b = [
                integer(_parse(self.term(x, env, depth + 1), self.values))
                for x in (parts[0], parts[2])
            ]
            q = z3.FreshInt("quot")
            self.guards.append(
                z3.And(z3.Abs(q) <= z3.Abs(a), z3.Implies(b == 0, q == 0))
            )
            return self.name(q)
        return super()._term(t, env, depth)

    def evaluate(self, body, env):
        require("__fsm_" not in body, "reserved_range_symbol")
        term = self.term(body, {k: self.name(v) for k, v in env.items()}, 0)
        return integer(_parse(term, self.values))


_ADDITIVE = re.compile(r"fold_right Z\.add (-?\d+) (" + defs.ID + r")")


@lru_cache(maxsize=4)
def _library(raw):
    # Use the actual pinned fold bodies. A type signature alone provides
    # no evidence for either an increment or a result bound.
    return {
        m[1]: int(fold[1])
        for cmd in _commands(raw)
        if (
            m := re.fullmatch(
                r"Definition (\w+)\s*\((\w+)\s*:\s*list Z\)\s*:\s*Z\s*:=\s*(.+)",
                cmd,
            )
        )
        and (fold := _ADDITIVE.fullmatch(m[3]))
        and fold[2] == m[2]
    }


def _fold(rules, name, definition, elem, acc, list_scope):
    if definition is None:
        if not prelude_terms.get():
            rules.dependencies([name + "(xs)"])
            deps = rules.context[-1].get("functional_dependencies", {})
            require(deps.get("integer_sum"), "unverified_fold")
        lib = rules.context[2].qcip_root / "SeparationLogic/auxlibs/ListLib.v"
        digest = _DIGESTS["AUXLib.ListLib"]
        initial = _library(defs.frozen_bytes(lib, digest))[name]
        return z3.IntVal(initial), elem + acc, [], {"AUXLib.ListLib": digest}
    require(
        len(definition.args) == 1 and definition.args[0][1] == "list Z",
        "unsupported_fold_domain",
    )
    source = definition.args[0][0]
    body = defs.unparen(definition.body)
    if not definition.recursive and name in list_scope:
        m = _ADDITIVE.fullmatch(body)
        require(m and m[2] == source and source != "fold_right", "unsupported_fold")
        return z3.IntVal(m[1]), elem + acc, [], {}
    if definition.recursive:
        target, arms = _match(body)
        require(
            target == source and len(arms) == 2 and arms[0][0] == "nil",
            "incomplete_fold_shape",
        )
        pattern = re.fullmatch(r"(\w+)\s*::\s*(\w+)", arms[1][0])
        require(
            pattern
            and len({*pattern.groups(), name, source}) == 4
            and not set(pattern.groups()) & (defs.RESERVED | {"_"}),
            "ambiguous_fold_names",
        )
        head, tail = pattern.groups()
        initial = _Integers()
        base = initial.evaluate(arms[0][1], {})
        step = _Integers()
        step.recursion = (name, tail, step.name(acc))
        shifted = step.evaluate(arms[1][1], {head: elem})
        return base, shifted, initial.guards + step.guards, {}
    raise Unsupported("unsupported_fold_definition")


def _pointwise(pre, seq, symbols, length, index, elem):
    """Instantiate only guarded facts about this very element."""
    for fact in pre.facts:
        m = re.fullmatch(r"forall \((\w+) : Z\), (.+) -> (.+)", fact)
        if not m or m[1] in symbols or m[1] == seq:
            continue
        bound = symbols | {m[1]: index, "__fsm_range_item": elem}
        operands = [
            re.sub(
                r"\b" + re.escape(seq) + r"\[\s*" + re.escape(m[1]) + r"\s*\]",
                "__fsm_range_item",
                v,
            )
            for v in m.groups()[1:]
        ]
        try:
            goal, claim = [boolean(_parse(t, bound)) for t in operands]
        except Unsupported:
            continue
        yield z3.Implies(goal, claim)
    for _, op, args in pre.calls():
        module, _, method = op.partition(".")
        if (
            module in qcp_import.ARRAYS
            and method == "full"
            and len(args) == 3
            and args[2] == seq
        ):
            yield length == integer(_parse(args[1], symbols))
            ty = type_info(qcp_import.ARRAYS[module], 32)
            yield z3.And(ty.lower <= elem, elem <= ty.upper)


def checked_scope(rules):
    """Resolve even primitive names before substituting a sequence length."""
    context = {"definitions": dict(rules.context[-1].get("definitions", {}))}
    lib = load_reduction(*rules.context[:3], context, {}, pure=True)
    reserved = set(lib.defs)
    for module in context["definition_context"].values():
        reserved.update(module["opaque_proofs"])
    require(not (_PRIMITIVES | {"Zlength"}) & reserved, "shadowed_pure_primitive")
    return lib, reserved, context["definitions"]


def derive(contract, rules, pre, post):
    """Discharge pure post and result representation only. SEP is separate."""
    try:
        return _derive(contract, rules, pre, post)
    except (Unsupported, ValueError, KeyError, OSError, RecursionError, z3.Z3Exception):
        return None


def _derive(contract, rules, pre, post):
    from .contract_query import _range, _type

    ret = contract["return_binder"]
    if (
        not ret
        or ret["type"] != "Z"
        or contract["result"] != ret["symbol"]
        or pre.names
        or len(post.facts) != 1
    ):
        return None
    m = re.fullmatch(re.escape(ret["symbol"]) + r" == (.+)", post.facts[0])
    if (
        not m
        or "__fsm_" in pre.match[0] + post.match[0]
        or set(post.names) & set(re.findall(r"\w+", post.facts[0]))
    ):
        return None
    term = re.sub(r"^Zlength\{Z\}\(", "Zlength(", m[1])
    name, args = qcp_import.call(term)
    params = contract["args"] + contract["with"]
    symbols = {d["symbol"]: z3.FreshInt("arg") for d in params if _type(d) == "Z"}
    lists = {d["symbol"] for d in params if _type(d) == "list Z"}
    bound = (
        symbols.keys()
        | lists
        | {ret["symbol"]}
        | {d["symbol"] for d in contract.get("globals", [])}
    )
    require(not {name, "Zlength"} & bound, "shadowed_call")
    require(
        len(params) == len(symbols.keys() | lists)
        and ret["symbol"] not in symbols.keys() | lists,
        "ambiguous_range_binders",
    )
    guards = [_range(symbols[d["symbol"]], d["layout"], 32) for d in contract["args"]]
    seq = args[0] if len(args) == 1 and args[0] in lists else None
    length = z3.FreshInt("length")
    if seq:
        guards.append(length >= 0)
    for fact in pre.facts:
        if seq:
            fact = re.sub(
                r"(?<![\w.])Zlength\{Z\}\(" + re.escape(seq) + r"\)",
                "__fsm_range_size",
                fact,
            )
        try:
            guards.append(boolean(_parse(fact, symbols | {"__fsm_range_size": length})))
        except Unsupported:
            continue

    def fits(x):
        return _range(x, contract["return_layout"], 32)

    lib, reserved, definitions = checked_scope(rules)
    summary = {"term": term}
    if definitions:
        summary["definitions"] = definitions
    if seq and name == "Zlength":
        require(m[1] != term, "untyped_length")
        result = length
    else:
        list_scope = lib.list_scope if "fold_right" not in reserved else ()
        require(name in lib.visible or name not in reserved, "hidden_fold")
        definition = lib.defs.get(name)
        if definition:
            require(definition.result in {"Z", "inferred"}, "unsupported_fold_result")
        if seq:
            index, elem, acc = [
                z3.FreshInt(s) for s in ("index", "element", "accumulator")
            ]
            base, step, extra, definitions = _fold(
                rules, name, definition, elem, acc, list_scope
            )
            if definitions:
                summary.setdefault("definitions", {}).update(definitions)
            common = [*guards, *extra]
            # Empty sequences carry no element constraints.
            point = list(_pointwise(pre, seq, symbols, length, index, elem))
            if not _proved([*common, length == 0], fits(base)):
                return None
            guards = common + point + [index >= 0, index < length]
            result = base + length * z3.simplify(step - acc)
            summary.update(induction="scaled_increment", sequence=seq)
        else:
            xs = [integer(_parse(t, symbols)) for t in args]
            if (
                not definition
                and prelude_terms.get()
                and name in ("Z.abs", "Zabs")
                and len(xs) == 1
            ):
                result = z3.Abs(xs[0])
            elif (
                not definition
                and prelude_terms.get()
                and name in ("Z.gcd", "Zgcd")
                and len(xs) == 2
            ):
                result = z3.FreshInt("divisor")
                guards.extend([result >= 0, z3.Or([result <= z3.Abs(x) for x in xs])])
            elif (
                definition
                and not definition.recursive
                and all(t == "Z" for _, t in definition.args)
            ):
                calc = _Integers()
                result = calc.evaluate(
                    definition.body,
                    dict(zip((k for k, _ in definition.args), xs, strict=True)),
                )
                guards.extend(calc.guards)
            else:
                return None
    return summary if _proved(guards, fits(result)) else None
