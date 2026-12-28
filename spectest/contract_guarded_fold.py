"""Simultaneous induction on a data fold, its domain and its physical encoding.

Split finite fields completely and leave recursive fields symbolic. Each
recursive *pair* (domain, fold) carries a conditional result bound. The
physical projection uses the same rows to check distinguishability.
"""

import itertools
import math
import re
from collections import Counter

import z3

from . import auto_definitions as defs
from . import qcp_import as qcp
from .auto_definitions import require, unparen
from .contract_branch import checked_branch
from .contract_constructors import _Reducer
from .contract_fold_range import _parse, _proved
from .contract_folds import Folds, _check_infix, _parts
from .contract_observable import _cells, _ground
from .contract_relations import Call, Field, _parameter


def _rows(red, sort):
    """A disjoint, exhaustive partition, independent of sample depth."""
    budget = 128
    for tag, fields in red.types[sort].items():
        choices = []
        for i, kind in enumerate(fields):
            if kind == "Z":
                choices.append([f"field{i}"])
            elif kind == sort:
                choices.append([Field(kind, i)])
            else:
                constructors = red.types[kind]
                require(not any(constructors.values()), "infinite_auxiliary_sort")
                choices.append([{"ctor": k, "args": []} for k in constructors])
        budget -= math.prod(map(len, choices))
        require(budget >= 0, "constructor_partition_budget")
        for args in itertools.product(*choices):
            yield {"ctor": tag, "args": list(args)}


class _Step(Folds):
    """Use the concrete equation interpreter, abstracting only open terms."""

    def __init__(self, env, sort, guard, fold, layout):
        super().__init__(env.pure, env.signatures)
        self.sort, self.guard, self.fold = sort, guard, fold
        self.layout = layout
        self.symbols, self.named, self.guards = {}, {}, []

    def named_value(self, key):
        if key not in self.named:
            name = f"coordinate{len(self.symbols)}"
            self.named[key] = name
            self.symbols[name] = z3.FreshInt("coordinate")
        return self.named[key]

    def scalar(self, v):
        if type(v) is int:
            return z3.IntVal(v)
        val = _parse(v, self.symbols)
        require(z3.is_int(val), "noninteger_fold")
        return val

    def _call(self, name, args, depth):
        from .contract_query import _range

        self._budget(depth)
        if args and isinstance(args[0], Field) and args[0].sort == self.sort:
            require(name in (self.guard, self.fold), "open_subfold")
            value = self.named_value((self.fold, *args))
            if name == self.guard:
                # Do not assume this hypothesis unless the guard actually holds.
                bit = self.named_value((name, *args))
                cond = self.symbols[bit] != 0
                self.guards.append(
                    z3.Implies(cond, _range(self.symbols[value], self.layout, 32))
                )
                return f"({bit} != 0)"
            return value
        if name in {"Znth", "List.length", "Zlength"} and name not in self.commands:
            # Equal applications share a value. No arithmetic law about
            # the list or its contents is needed for this rule.
            return self.named_value((name, *args))
        if name == "Z.of_nat" and len(args) == 1 and args[0] in self.symbols:
            return args[0]
        return super()._call(name, args, depth)

    def _term(self, text, env, owner, depth, extra=()):
        t = unparen(text)

        def scalar(v):
            return self.scalar(self._term(v, env, owner, depth + 1))

        if not extra and t.startswith("if "):
            self._budget(depth)
            test = defs.split_operator(t[3:], " then ")
            arms = test and defs.split_operator(test[1], " else ")
            require(arms, "invalid_fold_choice")
            _check_infix(test[0])
            _check_infix(arms[0])
            name = self.named_value(object())
            self.guards.append(z3.Or([self.symbols[name] == scalar(x) for x in arms]))
            return name
        if (
            not extra
            and not t.startswith(("let ", "match "))
            and ("÷" in t or "%" in t)
        ):
            parts = _parts(t)
            if len(parts) == 3 and parts[1] in ("÷", "%"):
                self._budget(depth)
                a, b = scalar(parts[0]), scalar(parts[2])
                name = self.named_value(object())
                z = self.symbols[name]
                if parts[1] == "÷":
                    constraint = z3.If(
                        b == 0,
                        z == 0,
                        z3.If(
                            b == 1,
                            z == a,
                            z3.If(b == -1, z == -a, 2 * z3.Abs(z) <= z3.Abs(a)),
                        ),
                    )
                else:
                    constraint = z3.If(b == 0, z == a, z3.Abs(z) < z3.Abs(b))
                self.guards.append(constraint)
                return name
        return super()._term(text, env, owner, depth, extra)

    def check(self, row, parameters):
        from .contract_query import _range

        self.symbols.update(
            {s: z3.FreshInt("payload") for s in row["args"] if isinstance(s, str)}
        )
        args = [row, *parameters]
        premise = self._call(self.guard, args, 0)
        condition = (
            z3.BoolVal(premise)
            if type(premise) is bool
            else _parse(premise, self.symbols)
        )
        require(z3.is_bool(condition), "nonlogical_domain")
        out = self.scalar(self._call(self.fold, args, 0))
        require(
            _proved([condition, *self.guards], _range(out, self.layout, 32)),
            "unbounded_fold_branch",
        )


def _read_row(red, pred, index, row):
    def suspend(op, values):
        if op == pred and isinstance(values[index], Field):
            return Call(
                op, values[index], tuple(v for i, v in enumerate(values) if i != index)
            )

    red.observe_call = suspend
    d = red.defs[pred]
    args = [f"root{i}" for i in range(len(d.args))]
    args[index] = row
    (branch,) = red.apply(pred, args, True, 1)
    require(branch.exact, "open_storage_clause")
    known = {n for n in args if isinstance(n, str)}
    roots = set(known)
    _cells(branch.cells, known)
    # Discriminators must have addresses fixed *before* selecting a row.
    tags = {}
    for atom in branch.cells:
        if isinstance(atom, Call):
            if all(_ground(unparen(v), known) for v in atom.arguments):
                known.add(atom.field)
        else:
            _, (addr, value, ty) = qcp.call(atom)
            if _ground(addr, roots) and re.fullmatch(r"-?\d+", unparen(value)):
                tags[addr, ty] = int(unparen(value))
    require(
        all(isinstance(x, dict) or x in known for x in row["args"]),
        "open_constructor_field",
    )
    return tags


def _derive(c, rules):
    from .contract_query import _type

    (p,), (q,) = c["require"], c["ensure"]
    pre, post = checked_branch(p), checked_branch(q)
    require(
        not pre.names
        and not post.names
        and Counter(pre.atoms) == Counter(post.atoms)
        and c["result"]
        and c["return_layout"]["kind"] == "basic",
        "not_preserving_fold",
    )
    (eq,) = post.facts
    left, rhs = eq.split(" == ")
    require(left == c["result"], "unrelated_result")
    fold, args = qcp.call(rhs)
    (guard,) = [op for f in pre.facts for op, a in [qcp.call(f)] if a == args]
    red = _Reducer(*rules.context[:3], rules.layout, rules.context[-1])
    env = red.context
    declarations = {d["symbol"]: _type(d) for d in c["with"]}
    sort = declarations[args[0]]
    require(
        set(args) == declarations.keys()
        and len(set(args)) == len(args)
        and all(declarations[k] == "list Z" for k in args[1:])
        and {guard, fold} <= env.exported
        and not env.sections
        and not ({"Znth", "Zlength", "Z", "List"} & env.names)
        and env.pure[guard].startswith("Inductive ")
        and env.pure[fold].startswith("Fixpoint ")
        and not env.names.intersection(
            d["symbol"] for d in c["args"] + c.get("globals", []) + c["with"]
        )
        and c["result"] not in env.names
        and not re.search(
            r"(?:^|\W)(?:fix|cofix|fun|as|return)(?:\W|$)", env.pure[fold]
        ),
        "open_fold_signature",
    )
    visible = {d["symbol"] for d in c["args"] + c.get("globals", [])}
    for k in args[1:]:
        require(
            any(
                op.partition(".")[0] in qcp.ARRAYS
                and op.endswith(".full")
                and len(a) == 3
                and a[-1] == k
                and all(_ground(v, visible) for v in a[:-1])
                for _, op, a in pre.calls()
            ),
            "unobserved_parameter",
        )
    ((_, pred, actual),) = [t for t in pre.calls() if args[0] in t[2]]
    index, ty = _parameter(red.defs[pred], red.types)
    require(
        ty == sort
        and pred in env.exported
        and len(actual) == len(red.defs[pred].args)
        and actual[index] == args[0]
        and all(_ground(x, visible) for i, x in enumerate(actual) if i != index),
        "open_input",
    )
    params = [Field("list Z", i) for i in range(1, len(args))]
    table = []
    for row in _rows(red, sort):
        _Step(env, sort, guard, fold, c["return_layout"]).check(row, params)
        tags = _read_row(red, pred, index, row)
        require(
            all(
                any(k in before and before[k] != v for k, v in tags.items())
                for before in table
            ),
            "indistinguishable_constructors",
        )
        table.append(tags)
    require(table, "empty_signature")
    return {
        "rule": "guarded_fold",
        "uniform": True,
        "fold": fold,
        "domain": guard,
        "representation": pred,
        "sort": sort,
        "partitions": [[list(k) + [v] for k, v in t.items()] for t in table],
    }


def derive(c, rules):
    try:
        return _derive(c, rules)
    except (
        ValueError,
        IndexError,
        KeyError,
        TypeError,
        OSError,
        RecursionError,
        z3.Z3Exception,
    ):
        return None
