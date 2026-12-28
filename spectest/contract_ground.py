"""Evaluate typed pure clauses at a ground assignment.

Compile transparent definitions into expressions with lexical binder identities.
Every universal and every extremum requires a finite *cover* of its guard.
A generator may forget conjuncts, but the evaluator checks the original body
again at each point. An exhausted budget is never evidence for a negation.
"""

import itertools
import math
import operator
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from . import auto_definitions as defs
from . import core
from .auto_definitions import ID, require, unparen
from .contract_dependencies import _STANDARD, _declarations, _prelude
from .contract_library import check_prelude_scope
from .errors import JobError
from .heap_encoding import Unsupported
from .predicate_imports import _commands, _provider
from .rocq_predicates import _application_parts

_COMPARE = {
    "=": operator.eq,
    "<>": operator.ne,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}
_ARITH = {"+": operator.add, "-": operator.sub, "*": operator.mul}
_LIST = {"sum", "Zlength", "Znth", "sublist"}
_EXTREMA = {"max_value_of_subset": max, "min_value_of_subset": min}
_BUILTINS = (
    _LIST
    | _EXTREMA.keys()
    | {
        "In",
        "Permutation",
        "Forall",
        "map",
        "NoDup",
        "Z.abs",
        "nil",
        "concat",
        "True",
        "False",
        "Z.pow",
        "Z.quot",
        "Z",
        "list",
    }
)


@dataclass(frozen=True)
class Var:
    name: str


def _integer(x):
    require(type(x) is int and x.bit_length() <= 2048, "ground_integer_expected")
    return x


def _value(x):
    if type(x) is list:
        require(len(x) <= 128, "ground_list_budget")
        return tuple(map(_integer, x))
    return _integer(x)


def _truth(x):
    require(type(x) is bool, "ground_proposition_expected")
    return x


@lru_cache(maxsize=32)
def _stream(raw):
    # Validate *all* commands, including opaque proofs, using the same
    # restrictions as the dependency analysis.
    names = [v for k, v in _declarations(raw) if k == "name"]
    integer = False
    imports = set()
    declarations = {}
    for cmd in _commands(raw):
        c = " ".join(cmd.split())
        if re.fullmatch(r"(?:From [\w.]+ )?Require Import [\w. ]+", c):
            imports.update(core._coq_required_modules(c + "."))
        elif c == "Local Open Scope Z_scope":
            integer = True
        elif integer and (
            m := re.fullmatch(
                rf"(Definition|Inductive) ({ID})((?:\s*\((?:[^()]|\(list Z\))*\))*)\s*:\s*([^:=]+?)\s*:=\s*(.+)",
                c,
            )
        ):
            declarations[m[2]] = (m.groups(), frozenset(imports))
    return names, imports, declarations


def _parameters(groups):
    args = {}
    for group in _application_parts(groups.strip()):
        names, colon, ty = unparen(group).partition(":")
        require(colon, "untyped_ground_parameter")
        require(
            ty.strip() in {"list Z", "list (list Z)", "Z"}, "noninteger_ground_type"
        )
        for name in names.split():
            require(
                re.fullmatch(ID, name) and name not in args and name not in _BUILTINS,
                "invalid_ground_parameter",
            )
            args[name] = ty.strip()
    return args


def _parts(text):
    return _application_parts(unparen(text))


def _and(expr):
    if isinstance(expr, tuple) and expr[0] == "/\\":
        yield from _and(expr[1])
        yield from _and(expr[2])
    else:
        yield expr


def _guards(expr):
    while isinstance(expr, tuple) and expr[0] == "->":
        yield from _and(expr[1])
        expr = expr[2]


def _known(expr, env):
    if isinstance(expr, Var):
        return expr in env
    if not isinstance(expr, tuple):
        return True
    if expr[0] in ("exists", "forall"):
        return _known(expr[2], env | dict.fromkeys(expr[1]))
    if expr[0] in {"Forall", "map"}:
        return _known(expr[2], env | {expr[1]: None}) and _known(expr[3], env)
    if expr[0] in _EXTREMA:
        local = env | dict.fromkeys(_axes(expr[1]))
        return _known(expr[2], local) and _known(expr[3], local)
    return all(_known(e, env) for e in expr[1:])


def _axes(v):
    return v if isinstance(v, tuple) else (v,)


class Ground:
    extra_reserved = frozenset()

    def __init__(self, modules, source, config, record):
        self.used = record.setdefault("ground_reductions", [])
        self.declarations = {}
        self.compiled = {}
        self.models = {}
        self.count = itertools.count()
        self.imports = set()
        seen = set()
        receipts = record.setdefault("definitions", {})
        try:
            # Closed, unambiguous first-order definition contexts.
            # Only intramodule expansion is supported. Cross-provider
            # unqualified names cannot be resolved by load order.
            require(len(set(modules) - _STANDARD) <= 1, "ambiguous_ground_scope")
            for module in dict.fromkeys(modules):
                if module in _STANDARD:
                    _prelude(module, source, config, receipts)
                    self.imports.add(module)
                    continue
                provider = _provider(module, source, config)
                require(provider and provider[1], "missing_ground_provider")
                logical, path, _ = provider
                digest = core._sha256(path)
                raw = defs.frozen_bytes(path, receipts.setdefault(logical, digest))
                names, imports, decls = _stream(raw)
                for name in names:
                    require(
                        name not in _BUILTINS | seen, "shadowed_ground_name:" + name
                    )
                    seen.add(name)
                for dep in imports:
                    _prelude(dep, source, config, receipts)
                self.imports.update(imports)
                self.declarations.update(decls)
            check_prelude_scope(seen, set(modules) & _STANDARD, config)
            self.reserved = seen | _BUILTINS
        except (JobError, OSError, UnicodeError) as e:
            raise Unsupported("ground_context:" + str(e)) from e

    def _fresh(self):
        return Var(str(next(self.count)))

    def _operator(self, name, args, imports):
        if name == "NoDup":
            require("Coq.Lists.List" in imports, "unverified_ground_list")
        if name == "Z.abs":
            require("Coq.ZArith.ZArith" in imports, "unverified_ground_integer")
        if name in _LIST:
            require("AUXLib.ListLib" in imports, "unverified_ground_list")
        if name in _EXTREMA:
            require("MaxMinLib.MaxMin" in imports, "unverified_ground_order")
        if name == "Permutation":
            require(
                imports & {"Permutation", "Coq.Sorting.Permutation"},
                "unverified_ground_permutation",
            )
        if name in _BUILTINS:
            arity = {
                "sum": 1,
                "NoDup": 1,
                "Z.abs": 1,
                "Zlength": 1,
                "Znth": 3,
                "sublist": 3,
                "In": 2,
                "Permutation": 2,
                "nil": 0,
                "concat": 1,
                "True": 0,
                "False": 0,
                "Z.pow": 2,
                "Z.quot": 2,
            }
            require(
                len(args) == (3 if name in _EXTREMA else arity.get(name, -1)),
                "ground_primitive_arity",
            )
            return (name, *args)
        require(name in self.declarations, "unknown_ground_function:" + name)
        (kind, _, groups, result, body), scope = self.declarations[name]
        params = _parameters(groups)
        if name not in self.used:
            self.used.append(name)
        if (
            not params
            and body == "@Permutation Z"
            and result == "list Z -> list Z -> Prop"
        ):
            return self._operator("Permutation", args, scope)
        if kind == "Inductive":
            require(
                re.fullmatch(r"(?:Z -> )+Prop", result)
                and len(args) == len(params) + result.count("->"),
                "unsupported_ground_inductive",
            )
            return ("inductive", name, *args)
        require(
            result in {"Prop", "Z"} and len(params) == len(args),
            "ground_application_arity",
        )
        return self._parse(body, dict(zip(params, args, strict=True)), scope)

    def _parse(self, text, env, scope):
        self.budget -= 1
        require(self.budget >= 0, "ground_compile_budget")
        t = unparen(text)
        if t in env:
            return env[t]
        if re.fullmatch("-?[0-9]+", t):
            return _integer(int(t))
        if t == "[]":
            return ("nil",)
        if m := re.fullmatch(
            r"(forall|exists) ((?:[A-Za-z_][A-Za-z_0-9']* )*[A-Za-z_][A-Za-z_0-9']*), (.+)",
            t,
        ):
            names = m[2].split()
            require(
                len(set(names)) == len(names) <= 5
                and not set(names)
                & (_BUILTINS | self.extra_reserved | self.declarations.keys()),
                "invalid_ground_binder",
            )
            local = {x: self._fresh() for x in names}
            return (m[1], tuple(local.values()), self._parse(m[3], env | local, scope))
        parts = _parts(t)
        require(
            parts and not set(parts) & {"match", "let", "if", "fun"},
            "unsupported_ground_term",
        )

        def sub(ts):
            return self._parse(" ".join(ts), env, scope)

        stop = next(
            (i for i, p in enumerate(parts) if p in ("exists", "forall")), len(parts)
        )
        require(
            "<->" not in parts[:stop]
            or (parts[:stop].count("<->") == 1 and "->" not in parts[:stop]),
            "ambiguous_ground_implication",
        )
        for op in ("<->", "->", "\\/", "/\\"):
            if op in parts[:stop]:
                i = parts.index(op)
                return (op, sub(parts[:i]), sub(parts[i + 1 :]))
        if t.startswith("~ "):
            return ("~", sub(parts[1:]))
        tests = [i for i, p in enumerate(parts) if p in _COMPARE]
        if tests:
            require(
                len(tests) == 1
                or len(tests) == 2
                and all(parts[i] in {"<", "<="} for i in tests),
                "ground_comparison_chain",
            )
            terms = [
                sub(parts[i + 1 : j])
                for i, j in zip([-1, *tests], [*tests, len(parts)])
            ]
            atoms = [(parts[i], terms[j], terms[j + 1]) for j, i in enumerate(tests)]
            return atoms[0] if len(atoms) == 1 else ("/\\", *atoms)
        for ops in (("+", "-"), ("*",)):
            for i in reversed(range(1, len(parts))):
                if parts[i] in ops:
                    return (parts[i], sub(parts[:i]), sub(parts[i + 1 :]))
        name = parts[0]
        require(name not in env, "unresolved_ground_application")
        if name in {"map", "Forall"} or name in _EXTREMA:
            extremum = name in _EXTREMA
            require(
                len(parts) == (5 if extremum else 3)
                and (not extremum or parts[1] == "Z.le"),
                "unsupported_ground_order",
            )
            if name == "map":
                require("Coq.Lists.List" in scope, "unverified_ground_list")
            pair = extremum and "let '" in parts[2]
            binder = (self._fresh(), self._fresh()) if pair else self._fresh()
            reserved = _BUILTINS | self.extra_reserved

            def abstraction(arg):
                if pair:
                    m = re.fullmatch(
                        rf"\(fun ({ID}) : Z \* Z => let '\(({ID}), ({ID})\) := \1 in (.+)\)",
                        arg,
                    )
                    require(
                        m
                        and len(set(m.groups()[:3])) == 3
                        and not set(m.groups()[:3]) & (reserved | env.keys() | {"_"})
                        and m[1] not in re.findall(ID, m[4]),
                        "open_projection",
                    )
                    local = dict(zip(m.groups()[1:3], binder, strict=True))
                    return self._parse(m[4], env | local, scope)
                m = re.fullmatch(rf"\(fun ({ID}) => (.+)\)", arg)
                require(
                    m and m[1] not in reserved and (name != "map" or m[1] not in env),
                    "invalid_ground_abstraction",
                )
                return self._parse(m[2], env | {m[1]: binder}, scope)

            if not extremum:
                return (name, binder, abstraction(parts[1]), sub(parts[2:]))
            e = self._operator(
                name, [binder, abstraction(parts[2]), abstraction(parts[3])], scope
            )
            return ("=", e, sub(parts[4:]))
        return self._operator(name, [sub([p]) for p in parts[1:]], scope)

    def _compile(self, name, args):
        key = (name, len(args))
        if key not in self.compiled:
            params = tuple(self._fresh() for _ in args)
            self.compiled[key] = params, self._operator(name, params, self.imports)
        return self.compiled[key]

    def determine(self, name, args, *, bound=()):
        """Compute the unique integer in a finite fibre of a Prop relation.

        None marks an unbound Z argument. A finite support can overapproximate
        the accepted values, so check the full guard and finish the search.
        """
        require(name in self.declarations, "unknown_ground_relation")
        require(not self.reserved.intersection(bound), "shadowed_ground_operator")
        (kind, _, groups, result, _), _ = self.declarations[name]
        sorts = tuple(_parameters(groups).values())
        require(
            kind == "Definition"
            and result == "Prop"
            and len(sorts) == len(args)
            and sum(x is None for x in args) == 1
            and all(
                (t == "Z" and (x is None or type(x) is int))
                or (t == "list Z" and type(x) is list)
                for t, x in zip(sorts, args, strict=True)
            ),
            "ground_relation_signature",
        )
        self.budget = 20000
        params, expr = self._compile(name, args)
        out = params[args.index(None)]
        env = {p: _value(x) for p, x in zip(params, args, strict=True) if x is not None}
        # A defining equation is already the whole graph. In particular,
        # a nested extremum needs to be computed just once.
        if isinstance(expr, tuple) and expr[0] == "=":
            for lhs, rhs in (expr[1:], expr[1:][::-1]):
                if lhs == out and _known(rhs, env):
                    return _integer(self._eval(rhs, env))
        value = None
        for point in self._solutions(out, expr, env):
            v = _integer(point[out])
            require(value is None or value == v, "ambiguous_ground_result")
            value = v
        require(value is not None, "empty_ground_relation")
        return value

    def apply(self, name, args):
        """Return a closed Z or Prop, failing on an incomplete interpretation."""
        self.budget = 20000
        try:
            if name in self.declarations:
                (kind, _, groups, result, _), _ = self.declarations[name]
                sorts = tuple(_parameters(groups).values())
                if kind == "Inductive":
                    sorts += ("Z",) * result.count("->")
                elif result == "list Z -> list Z -> Prop" and not sorts:
                    sorts = ("list Z", "list Z")
                require(
                    len(args) == len(sorts)
                    and all(
                        type(x) is (int if t == "Z" else list) and t in {"Z", "list Z"}
                        for x, t in zip(args, sorts, strict=True)
                    ),
                    "ground_binder_sort",
                )
            params, expr = self._compile(name, args)
            vals = tuple(_value(x) for x in args)
            key = (name, len(args), *vals)
            if key not in self.models:
                result = self._eval(expr, dict(zip(params, vals, strict=True)))
                require(type(result) in (bool, int), "unsupported_ground_result")
                if len(self.models) < 16384:
                    self.models[key] = result
                return result
            return self.models[key]
        except Unsupported:
            raise
        except (
            ValueError,
            KeyError,
            TypeError,
            JobError,
            RecursionError,
            IndexError,
        ) as e:
            raise Unsupported("unsupported_ground_expression:" + name) from e

    def _eval(self, x, env):
        self.budget -= 1
        require(self.budget >= 0, "ground_budget")
        if isinstance(x, Var):
            return env[x]
        if type(x) is int:
            return x
        op, *args = x
        if op in {"forall", "exists"}:
            names, body = args
            atoms = tuple(_guards(body) if op == "forall" else _and(body))
            fold = all if op == "forall" else any
            return fold(
                _truth(self._eval(body, point))
                for point in self._points(names, atoms, env)
            )
        if op == "map":
            v, body, rows = args
            return tuple(
                _integer(self._eval(body, env | {v: _integer(item)}))
                for item in self._eval(rows, env)
            )
        if op == "Forall":
            v, body, rows = args
            return all(
                _truth(self._eval(body, env | {v: item}))
                for item in self._eval(rows, env)
            )
        if op in _EXTREMA:
            v, guard, projection = args
            values = [
                _integer(self._eval(projection, point))
                for point in self._solutions(v, guard, env)
            ]
            # Empty extrema denote the empty graph. Refuse rather than
            # introduce an arbitrary value in an equation.
            require(values, "empty_ground_extremum")
            return _EXTREMA[op](values)
        if op in {"->", "<->", "/\\", "\\/", "~"}:
            a = _truth(self._eval(args[0], env))
            if op == "~":
                return not a
            if op == "->" and not a or op == "\\/" and a:
                return True
            if op == "/\\" and not a:
                return False
            b = _truth(self._eval(args[1], env))
            return a == b if op == "<->" else b
        if op == "inductive":
            return self._derived(args[0], [self._eval(e, env) for e in args[1:]])
        vals = [self._eval(e, env) for e in args]
        if op == "True":
            return True
        if op == "False":
            return False
        if op == "nil":
            return ()
        if op in _COMPARE:
            a, b = vals
            require(
                type(a) is type(b)
                and (type(a) is int or type(a) is tuple and op in {"=", "<>"}),
                "invalid_ground_comparison",
            )
            return _COMPARE[op](a, b)
        if op in _ARITH:
            return _integer(_ARITH[op](*map(_integer, vals)))
        if op == "Z.abs":
            return abs(_integer(vals[0]))
        if op == "NoDup":
            xs = tuple(map(_integer, vals[0]))
            return len(set(xs)) == len(xs)
        if op == "Z.pow":
            a, b = map(_integer, vals)
            require(0 <= b <= 128, "ground_exponent_budget")
            return _integer(a**b)
        if op == "Z.quot":
            a, b = map(_integer, vals)
            require(b != 0, "ground_zero_divisor")
            return (-1 if a * b < 0 else 1) * (abs(a) // abs(b))
        if op == "Zlength":
            return len(vals[0])
        if op == "Znth":
            i, ls, default = vals
            i = max(0, _integer(i))
            return ls[i] if i < len(ls) else default
        if op == "sublist":
            lo, hi, ls = vals
            return ls[max(0, _integer(lo)) : max(0, _integer(hi))]
        if op == "sum":
            return sum(map(_integer, vals[0]))
        if op == "Permutation":
            return Counter(vals[0]) == Counter(vals[1])
        if op == "In":
            return vals[0] in vals[1]
        if op == "concat":
            return tuple(itertools.chain.from_iterable(vals[0]))
        raise Unsupported("unknown_ground_operator:" + op)

    def _solutions(self, var, guard, env):
        """Keep witnesses until all conjuncts have been checked.

        Projecting a witness first would force a second existential search
        for every candidate. All bound names are fresh lexical identities.
        """
        names = list(_axes(var))
        atoms = []

        def collect(expr):
            for atom in _and(expr):
                if atom[0] == "exists":
                    names.extend(atom[1])
                    collect(atom[2])
                else:
                    atoms.append(atom)

        collect(guard)
        for point in self._points(tuple(names), atoms, env):
            if all(_truth(self._eval(atom, point)) for atom in atoms):
                yield point

    def _points(self, names, atoms, env):
        """Join finite supports, picking an axis whose bounds are now ground."""
        for atom in atoms:
            if atom[0] == "exists":
                # Any satisfying tuple extends to these hidden coordinates.
                # Pull them up only for the purpose of determining support.
                atoms = tuple(x for x in atoms if x is not atom) + tuple(_and(atom[2]))
                for point in self._points(names + atom[1], atoms, env):
                    yield {k: v for k, v in point.items() if k not in atom[1]}
                return
        if not names:
            yield env
            return
        for v in names:
            support = self._support(v, atoms, env)
            if support is None:
                continue
            for item in support:
                self.budget -= 1
                require(self.budget >= 0, "ground_join_budget")
                yield from self._points(
                    tuple(n for n in names if n != v), atoms, env | {v: item}
                )
            return
        # Bounds may have to cross another as-yet unassigned variable.
        lower, upper = {}, {}
        for _ in names:
            for atom in atoms:
                if atom[0] not in ("<", "<=", ">", ">="):
                    continue
                a, b = atom[1:]
                if atom[0].startswith(">"):
                    a, b = b, a
                delta = int(len(atom[0]) == 1)
                if b in names:
                    lo = (
                        _integer(self._eval(a, env)) if _known(a, env) else lower.get(a)
                    )
                    if lo is not None:
                        lower[b] = lo + delta
                if a in names:
                    hi = (
                        _integer(self._eval(b, env)) if _known(b, env) else upper.get(b)
                    )
                    if hi is not None:
                        upper[a] = hi - delta
        for v in names:
            if v in lower and v in upper:
                require(upper[v] - lower[v] < 512, "ground_interval_budget")
                for item in range(lower[v], upper[v] + 1):
                    self.budget -= 1
                    require(self.budget >= 0, "ground_join_budget")
                    yield from self._points(
                        tuple(n for n in names if n != v), atoms, env | {v: item}
                    )
                return
        raise Unsupported("unbounded_ground_domain")

    def _support(self, var, atoms, env):
        lo = hi = None
        for atom in atoms:
            op = atom[0]
            if op == "inductive":
                name = atom[1]
                k = len(_parameters(self.declarations[name][0][2]))
                inputs = atom[2 : k + 2]
                outputs = atom[k + 2 :]
                if var in outputs and all(_known(x, env) for x in inputs):
                    index = outputs.index(var)
                    return {
                        row[index]
                        for row in self._closure(
                            name, tuple(self._eval(x, env) for x in inputs)
                        )
                    }
            if op == "In" and atom[1] == var and _known(atom[2], env):
                return self._eval(atom[2], env)
            if op == "Forall" and atom[3] == var:
                v, guard = atom[1:3]
                if ("<>", v, ("nil",)) in _and(guard):
                    pieces = {}
                    for fact in atoms:
                        if fact[0] != "=":
                            continue
                        for a, b in (fact[1:], fact[1:][::-1]):
                            if a in (("concat", var), ("Zlength", var)) and _known(
                                b, env
                            ):
                                pieces[a[0]] = self._eval(b, env)
                    if "concat" in pieces:
                        return _segments(pieces["concat"], pieces.get("Zlength"))
                alphabet = self._support(v, tuple(_and(guard)), env)
                if alphabet is not None and _distinct(var, atoms):
                    alphabet = tuple(set(alphabet))
                    require(len(alphabet) <= 6, "ground_alphabet_budget")
                    return itertools.chain.from_iterable(
                        itertools.permutations(alphabet, k)
                        for k in range(len(alphabet) + 1)
                    )
            if op not in _COMPARE:
                continue
            for left, right, cmp in (
                (atom[1], atom[2], op),
                (atom[2], atom[1], _REVERSE[op]),
            ):
                if not _known(right, env):
                    continue
                offset = 0
                if (
                    isinstance(left, tuple)
                    and left[0] in {"+", "-"}
                    and left[1] == var
                    and _known(left[2], env)
                ):
                    offset = _integer(self._eval(left[2], env)) * (
                        1 if left[0] == "+" else -1
                    )
                    left = var
                if left != var:
                    continue
                bound = self._eval(right, env)
                if cmp == "=":
                    return [bound if not offset else _integer(bound) - offset]
                if cmp in ("<", "<="):
                    hi = _integer(bound) - offset - int(cmp == "<")
                if cmp in (">", ">="):
                    lo = _integer(bound) - offset + int(cmp == ">")
        if lo is not None and hi is not None:
            require(hi - lo < 512, "ground_interval_budget")
            return range(lo, hi + 1)

    def _derived(self, name, args):
        k = len(_parameters(self.declarations[name][0][2]))
        return tuple(args[k:]) in self._closure(name, tuple(args[:k]))

    def _closure(self, name, params):
        """Saturate positive rules with at most one recursive premise.

        Rules may carry additional finite generators such as membership.
        Failure to reach a fixed point leaves the entire relation open.
        """
        key = ("closure", name, params)
        if key in self.models:
            return self.models[key]
        (_, _, groups, result, body), scope = self.declarations[name]
        formals = {n: self._fresh() for n in _parameters(groups)}
        known = dict(zip(formals.values(), params, strict=True))
        signature = ("inductive", name, *formals.values())
        count = result.count("->")
        rules = []
        for row in body.lstrip("| ").split(" | "):
            _, sep, rule = row.partition(":")
            require(sep, "missing_ground_rule")
            t = self._parse(rule.strip(), formals, scope)
            names = ()
            if t[0] == "forall":
                _, names, t = t
            conditions = []
            recursive = None
            while t[0] == "->":
                _, premise, t = t
                if premise[0] == "inductive":
                    require(
                        recursive is None and premise[:-count] == signature,
                        "unsupported_ground_recursion",
                    )
                    recursive = premise[-count:]
                    require(
                        set(recursive) <= set(names) and len(set(recursive)) == count,
                        "nonlinear_recursive_premise",
                    )
                else:
                    require(not _contains_call(premise), "nested_ground_recursion")
                    conditions.extend(_and(premise))
            require(
                t[:-count] == signature
                and not any(_contains_call(term) for term in t[-count:]),
                "invalid_ground_conclusion",
            )
            rules.append((names, recursive, conditions, t[-count:]))
        rows = set()
        frontier = set()
        for round_no in range(65):
            new = set()
            for names, recursive, conditions, out in rules:
                if recursive is None and round_no:
                    continue
                for row in frontier if recursive is not None else [()]:
                    given = known | dict(zip(recursive or (), row, strict=True))
                    remaining = tuple(n for n in names if n not in given)
                    for point in self._points(remaining, conditions, given):
                        if all(_truth(self._eval(c, point)) for c in conditions):
                            new.add(tuple(_integer(self._eval(x, point)) for x in out))
            frontier = new - rows
            if not frontier:
                self.models[key] = rows
                return rows
            rows.update(frontier)
            require(len(rows) <= 256, "ground_closure_budget")
        raise Unsupported("ground_closure_budget")


_REVERSE = {"<": ">", ">": "<", "<=": ">=", ">=": "<=", "=": "=", "<>": "<>"}


def _contains_call(expr):
    return isinstance(expr, tuple) and (
        expr[0] == "inductive" or any(_contains_call(arg) for arg in expr[1:])
    )


def _segments(seq, count=None):
    """A k-part factorization is exactly a choice of k-1 interior cuts."""
    n = len(seq)
    if count is not None:
        _integer(count)
    if not seq:
        if count in (None, 0):
            yield ()
        return
    if count is not None and not 1 <= count <= n:
        return
    ways = 1 << (n - 1) if count is None else math.comb(n - 1, count - 1)
    require(ways <= 512, "ground_segmentation_budget")
    for k in range(1, n + 1) if count is None else (count,):
        for interior in itertools.combinations(range(1, n), k - 1):
            yield tuple(seq[a:b] for a, b in itertools.pairwise((0, *interior, n)))


def _distinct(var, atoms):
    """An injective indexed sequence has length at most its alphabet."""
    if ("NoDup", var) in atoms:
        return True
    for atom in atoms:
        if atom[0] != "forall" or len(atom[1]) != 2:
            continue
        i, j = atom[1]
        test = atom[2]
        conditions = set(_guards(test))
        while test[0] == "->":
            test = test[2]
        if not conditions <= {("<=", 0, i), ("<", i, j), ("<", j, ("Zlength", var))}:
            continue
        if test[0] in {"<", ">", "<>"} and all(
            isinstance(t, tuple) and t[:3] == ("Znth", index, var)
            for index, t in zip((i, j), test[1:], strict=True)
        ):
            return True
    return False
