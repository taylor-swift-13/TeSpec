"""Partial evaluation of first-order functions and inductive propositions.

Data constructors are disjoint, with positionally bound fields. A function
selects one arm. A predicate is the disjunction of all matching introduction
rules, evaluated only when their variables are determined by the conclusion.
Any unsupported matching rule leaves the proposition open.
"""

import operator
import re
from functools import lru_cache

from . import auto_definitions as defs
from . import core
from .auto_definitions import require, unparen
from .errors import JobError
from .heap_encoding import CONSTANTS, Unsupported
from .predicate_imports import _commands
from .rocq_predicates import _application_parts

_ID = r"[A-Za-z_][A-Za-z_0-9']*"
_ORDER_DIGEST = "b4c212264b9610709303ccf7aa6427987181b03c8b2afddd8ec4acf2793e6357"
_COMPARE = {
    "=": operator.eq,
    "<>": operator.ne,
    "<": operator.lt,
    ">": operator.gt,
    "<=": operator.le,
    ">=": operator.ge,
}
_ARITH = {"+": operator.add, "-": operator.sub, "*": operator.mul}
_Z_TEST = {"Z.eqb": "=", "Z.ltb": "<", "Z.leb": "<=", "Z.gtb": ">", "Z.geb": ">="}


class _Nat(int):
    """Keep list lengths out of Z arithmetic until explicitly converted."""


@lru_cache(maxsize=16)
def _sum_notations(raw):
    pattern = rf'Notation "\'({_ID})\'" := \((.+)\) \(at level 1\)'
    return tuple(
        m.groups() for cmd in _commands(raw) if (m := re.fullmatch(pattern, cmd))
    )


def comparison_evidence(commands, config):
    """Resolve verified instances of the standard decidable order.

    Its three cases are sums of proofs. Their printed patterns are obtained
    from imported notation declarations, not from their spelling.
    """
    imports = set()
    for cmd in commands:
        if "Require Import " in cmd:
            imports.update(core._coq_required_modules(cmd + "."))
    runtime = "AUXLib.OrdersDecFact"
    if runtime not in imports:
        return {}
    path = core._runtime_coq_module(runtime, config.qcip_root)
    if not path:
        return {}
    defs.frozen_bytes(path, _ORDER_DIGEST)
    patterns = ("inleft (left _)", "inright _", "inleft (right _)")
    aliases = {}
    for module in sorted(imports):
        if not module.startswith("AUXLib."):
            continue
        source = core._runtime_coq_module(module, config.qcip_root)
        original = core._runtime_coq_module(module, core.bundled_qcip_root())
        if not source or not original:
            continue
        raw = defs.frozen_bytes(source, core._sha256(original))
        for name, expansion in _sum_notations(raw):
            if expansion in patterns and aliases.setdefault(expansion, name) != name:
                return {}
    if len(set(aliases.values())) != 3:
        return {}
    tags = tuple(aliases[p] for p in patterns)
    if any(
        any(re.search(rf"(?<![\w']){tag}(?![\w'])", cmd) for tag in tags)
        for cmd in commands
        if re.match(r"(?:Local |Global )?(?:Notation|Infix|Inductive) ", cmd)
    ):
        return {}
    answer = {}
    scopes = []
    seen = {"Z", "OrderedTypeFullDecFacts", "AUXLib"}
    required = {
        "Definition t := Z",
        "Definition eq := @eq Z",
        "Definition lt := Z.lt",
        "Definition compare := Z.compare",
        "Definition compare_spec := Z.compare_spec",
        "Include OrderedTypeFullDecFacts",
    }
    for i, cmd in enumerate(commands):
        if cmd.startswith("End "):
            if not scopes or scopes.pop() != cmd[4:]:
                return {}
            continue
        if cmd.startswith("Section "):
            scopes.append(cmd[8:])
            continue
        m = re.fullmatch(rf"Module ({_ID})(?: <: [\w. ]+)?", cmd)
        if not m:
            continue
        scopes.append(m[1])
        if m[1] in seen:
            return {}
        seen.add(m[1])
        if len(scopes) != 1 or f"End {m[1]}" not in commands[i + 1 :]:
            continue
        body = commands[i + 1 : commands.index(f"End {m[1]}", i + 1)]
        if (
            required <= set(body)
            and all(
                c.startswith("Definition ")
                or c
                in {
                    "Include LtIsTotal",
                    "Include OrderedTypeFullFacts",
                    "Include OrderedTypeFullDecFacts",
                }
                for c in body
            )
            and not any(re.match(r"Definition dec\b", c) for c in body)
        ):
            answer[m[1] + ".dec"] = tags
    return {} if scopes else answer


def _bounded(value):
    if isinstance(value, str):
        require(len(value) <= 16384, "constructor_fold_size")
    if type(value) is int:
        require(value.bit_length() <= 4096, "constructor_fold_size")
    return value


def _join(op, terms):
    """Boolean simplification preserving the sort of a symbolic guard."""
    neutral = op == "&&"
    rest = []
    for term in terms:
        if term is not neutral:
            if term is (not neutral):
                return not neutral
            require(isinstance(term, str), "fold_guard_not_scalar")
            rest.append("(" + term + ")")
    return _bounded((" " + op + " ").join(rest)) if rest else neutral


def _binary(op, x, y):
    require(type(x) in (str, int) and type(y) in (str, int), "noninteger_fold")
    if op in {"%", "÷"}:
        require(type(x) is int and type(y) is int and y != 0, "symbolic_quotient")
        q = abs(x) // abs(y) * (-1 if (x < 0) != (y < 0) else 1)
        return q if op == "÷" else x - y * q
    if type(x) is int and type(y) is int:
        return _bounded((_COMPARE | _ARITH)[op](x, y))
    printed = {"=": "==", "<>": "!="}.get(op, op)
    return _bounded(f"(({x}) {printed} ({y}))")


def _split(text, op):
    parts = []
    while pair := defs.split_operator(text, op):
        parts.append(pair[0])
        text = pair[1]
    return [*parts, text]


@lru_cache(maxsize=256)
def _check_infix(text):
    """Only split expressions whose operators are exposed at this level.

    Rocq lets a prefix form consume the rest of its operand, including
    operators that would otherwise have lower precedence. Such forms must
    be parsed at the start of a subterm or protected by parentheses.
    """
    depth = 0
    for m in re.finditer(
        r"[()]|(?<![\w'])(?:if|let|match|fun|fix|cofix|forall|exists)(?![\w'])", text
    ):
        if m[0] == "(":
            depth += 1
        elif m[0] == ")":
            depth -= 1
            require(depth >= 0, "unbalanced_fold_term")
        else:
            require(depth, "ambiguous_fold_precedence")
    require(depth == 0, "unbalanced_fold_term")


@lru_cache(maxsize=256)
def _match(body):
    """Split only the outer match. Unselected arms are left unevaluated."""
    m = re.fullmatch(r"match (.+?) with (.+) end", body)
    require(m, "invalid_fold_match")
    _check_infix(m[1])
    raw = m[2].removeprefix("|").strip()
    depth = 0
    start = 0
    branches = []
    for marker in re.finditer(
        r"(?<![\w'])(match|end)(?![\w'])|\{\||\|\}|(?<!\|)\|(?!\|)", raw
    ):
        token = marker[0]
        if token in ("match", "{|"):
            depth += 1
        elif token in ("end", "|}"):
            depth -= 1
            require(depth >= 0, "invalid_fold_arm")
        elif not depth:
            branches.append(raw[start : marker.start()].strip())
            start = marker.end()
    require(depth == 0, "unbalanced_fold_match")
    branches.append(raw[start:].strip())
    arms = []
    for arm in branches:
        pair = defs.split_operator(arm, "=>")
        require(pair, "missing_fold_pattern")
        arms.append(pair)
    return m[1], arms


@lru_cache(maxsize=256)
def _formals(text):
    require(not re.search(r"\b(?:nat|N|positive)\b", text), "noninteger_fold_domain")
    if "(" not in text:
        text = text.partition(":")[0]
    names = []
    for group in _application_parts(text.replace(")(", ") (")):
        if group.startswith("("):
            group, sep, _ = unparen(group).partition(":")
            require(sep and group.strip(), "invalid_fold_argument")
        names.extend(group.split())
    return tuple(names)


@lru_cache(maxsize=256)
def _header(name, cmd):
    header, sep, body = cmd.partition(":=")
    require(sep, "missing_fold_body")
    m = re.fullmatch(
        rf"(?:Fixpoint|Definition) {re.escape(name)}(?![\w'])\s*((?:\([^()]*\)\s*)*)"
        rf"(?:\{{struct ({_ID})\}}\s*)?(?::.*)?",
        header.strip(),
    )
    require(m, "invalid_fold_declaration")
    require(not re.search(r"\b(?:nat|N|positive)\b", header), "noninteger_fold_domain")
    params = _formals(m[1])
    require(not m[2] or m[2] in params, "invalid_structural_argument")
    return params, body.strip()


def _parts(expr):
    return _application_parts(unparen(expr))


class Folds:
    """Evaluate a finite constructor instance under a closed declaration map."""

    def __init__(self, commands, signatures, sections=None, comparisons=None):
        self.commands = commands
        self.sections = sections or {}
        self.comparisons = comparisons or {}
        self.arities = {}
        self.domains = {"nil": "list", "cons": "list"}
        for sort, constructors in signatures.items():
            for name, kinds in constructors:
                require(name not in self.domains, "ambiguous_fold_constructor")
                self.arities[name] = len(kinds)
                self.domains[name] = sort
        self.tags = {**self.arities, "nil": 0, "cons": 2}
        for tags in [("Lt", "Eq", "Gt"), *self.comparisons.values()]:
            require(len(tags) == len(set(tags)) == 3, "invalid_comparison_cases")
            for tag in tags:
                require(
                    self.domains.get(tag, tags) == tags, "ambiguous_comparison_case"
                )
                self.domains[tag] = tags
                self.tags[tag] = 0
        self.steps = 0

    def has(self, name):
        cmd = self.commands.get(name, "")
        if cmd.startswith("Inductive "):
            return bool(re.search(r"\bProp\s*:=", cmd))
        return cmd.startswith(("Definition ", "Fixpoint ")) and not re.search(
            r"\bAssertion\s*:=", cmd
        )

    def _bind(self, names, values):
        require(
            len(names) == len(values)
            and len(set(names)) == len(names)
            and all(
                re.fullmatch(_ID, n)
                and n != "_"
                and n not in self.tags
                and n not in {"True", "False"}
                and n not in CONSTANTS
                for n in names
            ),
            "ambiguous_fold_argument",
        )
        return dict(zip(names, values, strict=True))

    def _fits(self, text, value, variables, env):
        parts = _parts(text)
        require(parts, "empty_fold_pattern")
        tag, *fields = parts
        if "::" in parts:
            i = parts.index("::")
            tag, fields = "cons", [" ".join(parts[:i]), " ".join(parts[i + 1 :])]
        if tag in variables or tag == "_":
            require(not fields and tag not in env, "nonlinear_fold_pattern")
            if tag != "_":
                env[tag] = value
            return True
        require(self.tags.get(tag) == len(fields), "unknown_fold_pattern")
        if isinstance(value, list):
            actual, values = ("cons", [value[0], value[1:]]) if value else ("nil", [])
        else:
            require(isinstance(value, dict), "unresolved_fold_scrutinee")
            actual, values = value["ctor"], value["args"]
        require(self.domains[actual] == self.domains[tag], "fold_scrutinee_sort")
        if actual != tag:
            return False
        require(len(values) == len(fields), "fold_pattern_arity")
        return all(
            self._fits(p, v, variables, env)
            for p, v in zip(fields, values, strict=True)
        )

    def _inductive(self, name, cmd, args, depth):
        header, _, rules = cmd.partition(":=")
        require(
            re.fullmatch(
                rf"Inductive {re.escape(name)}\s*:\s*[\w >()-]*Prop", header.strip()
            ),
            "unsupported_inductive_relation",
        )
        arms = []
        for rule in rules.strip().removeprefix("|").split("|"):
            m = re.fullmatch(rf"{_ID}\s*:\s*(?:forall ([^,]+),\s*)?(.+)", rule.strip())
            require(m, "unsupported_introduction_rule")
            params = _formals(m[1] or "")
            require(name not in params, "shadowed_inductive_relation")
            self._bind(params, params)
            _check_infix(m[2])
            *conditions, conclusion = _split(m[2], "->")
            head, *fields = _parts(conclusion)
            require(
                head == name and len(fields) == len(args), "invalid_introduction_head"
            )
            env = {}
            if all(
                self._fits(p, v, params, env) for p, v in zip(fields, args, strict=True)
            ):
                require(
                    set(params) == env.keys(), "undetermined_introduction_parameter"
                )
                arms.append(
                    _join(
                        "&&", [self._term(t, env, name, depth + 1) for t in conditions]
                    )
                )
        return _join("||", arms)

    def _input(self, value, depth=0):
        self._budget(depth)
        if type(value) is int:
            return _bounded(value)
        if type(value) is str:
            literal = unparen(_bounded(value))
            return _bounded(int(literal)) if re.fullmatch(r"-?\d+", literal) else value
        if isinstance(value, list):
            return [self._input(a, depth + 1) for a in value]
        require(isinstance(value, dict), "invalid_fold_input")
        tag, fields = value["ctor"], value["args"]
        require(
            isinstance(fields, (list, tuple))
            and tag not in ("nil", "cons")
            and self.tags.get(tag) == len(fields),
            "invalid_fold_constructor",
        )
        return {"ctor": tag, "args": [self._input(a, depth + 1) for a in fields]}

    def apply(self, name, args):
        self.steps = 0
        try:
            result = self._call(name, [self._input(a) for a in args], 0)
            # An output may share subvalues exponentially often. Bound the
            # expanded result before callers convert it to ordinary syntax.
            if isinstance(result, (list, dict)):
                return self._input(result)
            return int(result) if type(result) is _Nat else result
        except Unsupported:
            raise
        except (
            RecursionError,
            KeyError,
            JobError,
            IndexError,
            TypeError,
            ValueError,
        ) as exc:
            raise Unsupported("malformed_constructor_fold") from exc

    def _call(self, name, args, depth):
        self._budget(depth)
        if name in self.arities:
            require(len(args) == self.arities[name], "fold_constructor_arity")
            return {"ctor": name, "args": args}
        if self.has(name):
            cmd = self.commands[name]
            if cmd.startswith("Inductive "):
                return self._inductive(name, cmd, args, depth)
            params, body = _header(name, cmd)
            params = (*self.sections.get(name, ()), *params)
            env = self._bind(params, args[: len(params)])
            return self._term(body, env, name, depth + 1, args[len(params) :])
        require(name not in self.commands, "opaque_fold_name:" + name)
        if name in _Z_TEST and len(args) == 2:
            return _binary(_Z_TEST[name], *args)
        if name in self.comparisons or name == "Z.compare":
            require(
                len(args) == 2
                and all(type(x) in (str, int) for x in args)
                and (all(type(x) is int for x in args) or args[0] == args[1]),
                "open_comparison",
            )
            a, b = args
            tags = self.comparisons.get(name, ("Lt", "Eq", "Gt"))
            return {"ctor": tags[0 if a < b else 1 if a == b else 2], "args": []}
        if name == "nil" and not args:
            return []
        if name == "cons" and len(args) == 2 and isinstance(args[1], list):
            return [args[0], *args[1]]
        if (
            name in {"length", "List.length", "Zlength"}
            and len(args) == 1
            and isinstance(args[0], list)
        ):
            return len(args[0]) if name == "Zlength" else _Nat(len(args[0]))
        if (
            name == "Z.of_nat"
            and len(args) == 1
            and type(args[0]) is _Nat
            and args[0] >= 0
        ):
            return int(args[0])
        if (
            name == "Znth"
            and len(args) == 3
            and type(args[0]) is int
            and isinstance(args[1], list)
        ):
            return (
                args[1][max(0, args[0])] if max(0, args[0]) < len(args[1]) else args[2]
            )
        if name in {"True", "False"} and not args:
            return name == "True"
        if name in {"INT_MIN", "INT_MAX", "UINT_MAX"} and not args:
            return CONSTANTS[name]
        raise Unsupported("unknown_fold_function:" + name)

    def _budget(self, depth):
        self.steps += 1
        require(self.steps < 8192 and depth < 192, "constructor_fold_budget")

    def _term(self, text, env, owner, depth, extra=()):
        self._budget(depth)
        t = unparen(text)

        def sub(expr):
            return self._term(expr, env, owner, depth + 1)

        if t.startswith("match "):
            subject, branches = _match(t)
            value = sub(subject)
            for pattern, body in branches:
                parts = _parts(pattern)
                require(
                    parts
                    and (parts[0] in self.tags or parts == ["_"] or "::" in parts),
                    "unresolved_fold_pattern",
                )
                names = [
                    n
                    for n in re.findall(_ID, pattern)
                    if n not in self.tags and n != "_"
                ]
                scope = self._bind(names, names)
                require(not env.keys() & scope.keys(), "shadowed_fold_pattern")
                bindings = {}
                if self._fits(pattern, value, scope, bindings):
                    return self._term(body, env | bindings, owner, depth + 1, extra)
            raise Unsupported("missing_fold_arm")
        if t.startswith("fun "):
            formals, sep, body = t[4:].partition("=>")
            require(sep, "malformed_fold_lambda")
            names = _formals(formals)
            require(not env.keys() & set(names), "shadowed_lambda")
            return self._term(
                body,
                env | self._bind(names, extra[: len(names)]),
                owner,
                depth + 1,
                extra[len(names) :],
            )
        if t.startswith("let "):
            binding = defs.split_operator(t[4:], " in ")
            pair = binding and defs.split_operator(binding[0], " := ")
            require(
                pair and pair[0] not in env,
                "unsupported_fold_let",
            )
            _check_infix(pair[1])
            return self._term(
                binding[1],
                env | self._bind([pair[0]], [sub(pair[1])]),
                owner,
                depth + 1,
                extra,
            )
        require(not extra, "excess_fold_arguments")
        if t in env:
            return env[t]
        if re.fullmatch(r"-?\d+", t):
            return _bounded(int(t))
        if t.startswith("if "):
            cond = defs.split_operator(t[3:], " then ")
            pair = cond and defs.split_operator(cond[1], " else ")
            require(pair, "ambiguous_fold_conditional")
            _check_infix(cond[0])
            _check_infix(pair[0])
            result = sub(cond[0].removesuffix("%Z"))
            require(type(result) is bool, "open_fold_conditional")
            return sub(pair[0] if result else pair[1])
        _check_infix(t)
        parts = _parts(t)
        require(parts, "empty_fold_term")
        for op, printed in (("\\/", "||"), ("/\\", "&&")):
            if op in parts:
                return _join(printed, [sub(s) for s in _split(t, " " + op + " ")])
        positions = [i for i, p in enumerate(parts) if p.removesuffix("?") in _COMPARE]
        if positions:
            values = [
                sub(" ".join(parts[i + 1 : j]))
                for i, j in zip([-1, *positions], [*positions, len(parts)], strict=True)
            ]
            return _join(
                "&&",
                [
                    _binary(parts[i].removesuffix("?"), a, b)
                    for i, a, b in zip(positions, values[:-1], values[1:], strict=True)
                ],
            )
        for i, op in enumerate(parts):
            if op in ("::", "++"):
                a = sub(" ".join(parts[:i]))
                b = sub(" ".join(parts[i + 1 :]))
                require(
                    isinstance(b, list) and (op == "::" or isinstance(a, list)),
                    "invalid_fold_list",
                )
                a = [a] if op == "::" else a
                require(len(a) + len(b) <= 8192, "constructor_fold_size")
                return a + b
        for ops in ({"+", "-"}, {"*", "÷", "%"}):
            for i in range(len(parts) - 1, 0, -1):
                if parts[i] in ops:
                    return _binary(
                        parts[i],
                        sub(" ".join(parts[:i])),
                        sub(" ".join(parts[i + 1 :])),
                    )
        if t.startswith("-"):
            return _binary("-", 0, sub(t[1:]))
        head, *args = parts
        require(
            re.fullmatch(rf"{_ID}(?:\.{_ID})*", head) and head not in env,
            "unsupported_fold_head",
        )
        implicit = (
            [env[v] for v in self.sections.get(head, ())] if head == owner else []
        )
        return self._call(head, implicit + [sub(a) for a in args], depth + 1)
