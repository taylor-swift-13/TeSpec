"""Lower witnesses for local free algebras. Never use for exclusion.

Choose a direct child of an input or a nullary shape per local. A universal equation is reduced
with an opaque variable, never sampled at one element of its domain.
"""

import re
from dataclasses import dataclass

from . import auto_definitions as defs
from . import qcp_import as qcp
from .auto_definitions import ID, require
from .contract_folds import Folds, _match
from .contract_inductive import parse_signature


@dataclass(frozen=True)
class _Rigid:
    sort: str


@dataclass
class _Record:
    fields: dict


class _LocalFolds(Folds):
    def __init__(self, red):
        e = red.context
        super().__init__(e.pure, e.signatures, e.sections, red.folds.comparisons)
        self.projections = {}
        self.records = {}
        # Only a transparent, unparameterized module with one record and
        # explicit projection notations can supply qualified field names.
        for i, cmd in enumerate(e.commands[:-2]):
            m = re.fullmatch(rf"Module ({ID})", cmd)
            record, end = e.commands[i + 1 : i + 3]
            if not m or end != "End " + m[1] or not record.startswith("Record "):
                continue
            types, fields = parse_signature(record)
            (name,) = types
            qualified = m[1] + "." + name
            require(qualified not in self.records, "ambiguous_local_record")
            names = []
            for field in fields:
                projection = m[1] + "." + field
                names.append(projection)
                notation = (
                    f"Notation \"x '.({field})'\" := ({projection} x) (at level 1)"
                )
                if e.commands.count(notation) == 1 and field not in e.names:
                    require(field not in self.projections, "ambiguous_local_projection")
                    self.projections[field] = projection
            self.records[qualified] = names

    def _input(self, value, depth=0):
        if isinstance(value, (_Rigid, _Record)):
            return value
        return super()._input(value, depth)

    def _fits(self, text, value, variables, env):
        require(not isinstance(value, _Rigid), "destructed_universal")
        return super()._fits(text, value, variables, env)

    def _term(self, text, env, owner, depth, extra=()):
        t = defs.unparen(text)
        if t.startswith("{|") and t.endswith("|}"):
            self._budget(depth)
            header = self.commands[owner].partition(":=")[0]
            sort = header.rsplit(":", 1)[-1].strip()
            require(not extra and sort in self.records, "unknown_local_record")
            fields = {}
            for field in t[2:-2].strip().rstrip(";").split(";"):
                key, sep, value = field.strip().partition(":=")
                key = key.strip()
                require(sep and key not in fields, "ambiguous_local_record")
                fields[key] = self._term(value, env, owner, depth + 1)
            require(list(fields) == self.records[sort], "incomplete_local_record")
            return _Record(fields)
        return super()._term(text, env, owner, depth, extra)


def _witness(sort, red, values):
    if sort in red.types:
        require(sort in red.context.exported, "invisible_local_sort")
        # Reuse a subterm including its scalar coordinates. This preserves
        # correlations between the input and a local of the same sort.
        roots = [
            v
            for v in values.values()
            if isinstance(v, dict) and v["ctor"] in red.types[sort]
        ]
        if len(roots) == 1:
            root = roots[0]
            for ty, child in zip(
                red.types[sort][root["ctor"]], root["args"], strict=True
            ):
                if ty == sort:
                    return child
        tag = next((k for k, args in red.types[sort].items() if not args), None)
        require(tag and sort in red.context.exported, "missing_local_constructor")
        return {"ctor": tag, "args": []}
    command = red.context.pure.get(sort, "")
    m = re.fullmatch(
        rf"Definition {re.escape(sort)}\s*(?::\s*Type\s*)?:=\s*list ({ID})", command
    )
    require(
        m and sort in red.context.exported and m[1] in red.types, "unknown_local_list"
    )
    return []


def _evaluate(t, env, red, folds, depth=0):
    require(depth < 32, "local_fold_depth")
    t = defs.unparen(t)
    if t in env:
        return env[t]
    if re.fullmatch(ID, t):
        require(t not in red.context.names | defs.RESERVED, "ambiguous_local_scalar")
        return t
    if re.fullmatch("-?[0-9]+", t):
        return int(t)
    fn, args = qcp.call(t)
    args = [_evaluate(a, env, red, folds, depth + 1) for a in args]
    if fn in folds.projections:
        key = folds.projections[fn]
        require(
            len(args) == 1 and isinstance(args[0], _Record) and key in args[0].fields,
            "invalid_local_projection",
        )
        return args[0].fields[key]
    require(
        fn in folds.arities or (fn in red.context.exported and folds.has(fn)),
        "unknown_local_function",
    )
    return folds.apply(fn, args)


def _equal(a, b):
    if isinstance(a, _Rigid) or isinstance(b, _Rigid):
        require(a == b, "unequal_universal_terms")
        return []
    if isinstance(a, dict) and isinstance(b, dict):
        require(a["ctor"] == b["ctor"], "different_local_tags")
        return _equal(a["args"], b["args"])
    if isinstance(a, list) and isinstance(b, list):
        require(len(a) == len(b), "different_local_lengths")
        return [e for x, y in zip(a, b, strict=True) for e in _equal(x, y)]
    require(
        type(a) in (int, str) and type(b) in (int, str), "incompatible_local_equality"
    )
    return [f"({a}) == ({b})"]


def _nil_predicate(fn, args, empty, red):
    d = red.defs[fn]
    require(
        fn in red.context.exported and len(args) == len(d.args),
        "unknown_local_predicate",
    )
    subject, arms = _match(d.body.replace("|->", "⇢"))
    require(arms[0][0] == "nil", "missing_first_nil_rule")
    env = {}
    for (name, kind), arg in zip(d.args, args, strict=True):
        if name == subject:
            require(empty.get(arg) == kind, "wrong_local_list_argument")
        else:
            require(
                kind == "Z" and re.fullmatch(ID, arg) and arg not in empty,
                "invalid_local_argument",
            )
            env[name] = arg
    require(
        subject in dict(d.args)
        and not re.search(rf"\b{re.escape(subject)}\b", arms[0][1]),
        "open_nil_rule",
    )
    bs = red.formula(arms[0][1], env, 1)
    require(
        len(bs) == 1 and bs[0].exact and not bs[0].cells and not bs[0].exists,
        "nonempty_nil_rule",
    )
    red.used.add(fn)
    return bs[0].pure


def simplify(item, values, red, fixed):
    parts = qcp.assertion_parts(item["text"])
    require(
        len(parts) == 1 and not parts[0]["local"].strip(), "unsupported_local_clause"
    )
    part = parts[0]
    names = qcp.existential_names(part)
    require(
        names == [d["symbol"] for d in item["exists"]]
        and len(set(names)) == len(names)
        and not set(names)
        & (values.keys() | fixed.keys() | red.context.names | defs.RESERVED),
        "shadowed_local",
    )
    decls = [d for d in item["exists"] if d["type"] == "Z"]
    local = {d["symbol"]: d["type"] for d in item["exists"] if d["type"] != "Z"}
    values = values | {x: _witness(t, red, values) for x, t in local.items()}
    empty = {x: t for x, t in local.items() if values[x] == []}
    folds = _LocalFolds(red)
    pure, spatial = [], []
    for fact in qcp.split_top(part["pure"], ";"):
        env = values | fixed
        m = re.fullmatch(rf"forall \(({ID}) : ({ID})\),\s*(.+)", fact)
        if m:
            require(
                m[2] in red.types
                and m[2] in red.context.exported
                and m[1] not in env.keys() | set(names) | red.context.names,
                "unsupported_local_universal",
            )
            env = env | {m[1]: _Rigid(m[2])}
            fact = m[3]
        pair = defs.split_operator(fact, "==")
        if m or pair and any(re.match(rf"{ID}\s*\(", x) for x in pair):
            require(pair, "unsupported_local_equation")
            pure.extend(_equal(*[_evaluate(x, env, red, folds) for x in pair]))
        else:
            pure.append(fact)
    for text in qcp.split_top(part["spatial"], ";"):
        fn, args = qcp.call(text)
        if fn in red.defs and any(a in empty for a in args):
            pure.extend(_nil_predicate(fn, args, empty, red))
        else:
            spatial.append(text)
    branch = defs.Branch(pure, spatial, [d["symbol"] for d in decls], True)
    text = defs.write_branch(branch)
    require(
        not any(re.search(rf"\b{re.escape(x)}\b", text) for x in empty),
        "unreduced_local_list",
    )
    return item | {"text": text, "exists": decls}, values
