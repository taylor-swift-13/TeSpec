"""Finite constructor covers for shared logical inputs.

A constructor value is an immutable tag and recursively typed fields. Integer
leaves become shared variables; the whole constructor is selected once
per entry. A finite sum of products can be covered completely.
Every truncation of the constructor language leaves a residual.
"""

import ast
import itertools
import re
from dataclasses import replace

from . import auto_definitions as defs
from . import core
from . import qcp_import as qcp
from .auto_definitions import ID, require
from .auto_parent_evidence import _PARENT_RUNTIME
from .auto_projection import _CELL
from .contract_library import checked_layout
from .errors import JobError
from .finite_qcp_terms import numeral, prelude_terms, reduce_term
from .heap_encoding import Unsupported
from .predicate_imports import _commands, _provider

_PREFIX = "tespec_ctor_"
_TAG = _PREFIX + "tag"
_LIMIT = 8


def _part(item):
    arms = qcp.assertion_parts(item["text"])
    require(len(arms) == 1, "nonclosed_constructor_assertion")
    return arms[0]


def _rewrite(text, bindings):
    return re.sub(r"\b[A-Za-z_]\w*\b", lambda m: bindings.get(m[0], m[0]), text)


def _conjuncts(text):
    text = defs.unparen(text)
    pair = defs.split_operator(text, "&&")
    if pair is None:
        return [text]
    return _conjuncts(pair[0]) + _conjuncts(pair[1])


def _forall(prop, bindings):
    """Instantiate an entire dependent rectangular guard, including empty axes."""
    names = []
    while match := re.match(r"forall \((\w+) : Z\),\s*", prop):
        require(match[1] not in names and match[1] not in bindings, "shadowed_index")
        names.append(match[1])
        prop = prop[match.end() :]
    if not names:
        return [prop]
    rule = defs.split_operator(prop, "->")
    require(
        rule
        and "forall " not in prop
        and "exists " not in prop
        and "||" not in rule[0],
        "unexpected_quantifier",
    )
    atoms = _conjuncts(rule[0])
    envs = [bindings]
    for name in names:
        # Consume exactly the two inequalities for this index. Keeping an
        # extra condition or losing one changes the quantified domain.
        low = next((s for s in atoms if s.endswith(" <= " + name)), None)
        high = next((s for s in atoms if s.startswith(name + " < ")), None)
        require(low and high and low != high, "unbounded_index")
        atoms.remove(low)
        atoms.remove(high)
        expanded = []
        for env in envs:

            def bound(s, env=env):
                return numeral(ast.unparse(reduce_term(_rewrite(s, env))))

            lo = bound(low.removesuffix(" <= " + name))
            hi = bound(high.removeprefix(name + " < "))
            require(len(expanded) + hi - lo <= 128, "quantifier_expansion_budget")
            expanded.extend(env | {name: f"({i})"} for i in range(lo, hi))
        envs = expanded
        if not envs:
            return []
    require(not atoms, "unexpected_guard_conjunct")
    return [_rewrite(rule[1], env) for env in envs]


def _z(name):
    return {"name": name, "symbol": name, "type": "Z"}


def _new_leaf(leaves):
    name = _PREFIX + "leaf_" + str(len(leaves))
    require(len(leaves) < 512, "constructor_leaf_budget")
    leaves.append(_z(name))
    return name


def _value(value, env):
    if isinstance(value, dict):
        return {"ctor": value["ctor"], "args": [_value(v, env) for v in value["args"]]}
    if isinstance(value, list):
        return [_value(v, env) for v in value]
    return env[value] if isinstance(value, str) else value


def _product_shape(contract, name):
    """An exact direct array in every antecedent fixes the product shape."""
    shapes = set()
    for item in contract["require"]:
        part = _part(item)
        for cell in qcp.split_top(part["spatial"], ";"):
            fn, args = qcp.call(cell)
            if (
                fn.endswith("Array2.full")
                and not fn.endswith("PtrArray2.full")
                and fn.removesuffix("2.full") in qcp.ARRAYS
                and len(args) == 4
                and args[-1] == name
                and all(x.isdecimal() for x in args[1:3])
            ):
                shapes.add((int(args[1]), int(args[2])))
                break
        else:
            return None
    return next(iter(shapes)) if len(shapes) == 1 else None


def _sequence(ty, value, leaves, contract, name, info):
    """Expand nested finite products while keeping every element independent."""
    require(prelude_terms.get(), "unverified_sequence_prelude")
    depth = 0
    while ty.startswith("list(") and ty.endswith(")"):
        depth += 1
        ty = ty[5:-1]
    require(ty == "Z" and 1 <= depth <= 16, "unsupported_sequence_element")
    shape = _product_shape(contract, name) if depth == 2 else None
    if value is None and shape is None:
        info["complete"] = False
        return []

    def at(rank, item):
        if rank == depth:
            require(item is None or type(item) is int, "invalid_sequence_element")
            return _new_leaf(leaves) if item is None else item
        if item is None:
            n = shape[rank]
            require(n <= 128, "constructor_shape_budget")
            return [at(rank + 1, None) for _ in range(n)]
        require(
            isinstance(item, list) and len(item) <= 128 and None not in item,
            "invalid_nested_list",
        )
        return [at(rank + 1, v) for v in item]

    return at(0, value)


def _literal(xs):
    return defs.native_list(
        [_literal(x) if isinstance(x, list) else str(x) for x in xs]
    )


def _objects(commands):
    """Read a first-order sum-of-products signature in declaration order."""
    types, definitions, selectors = {}, {}, {}
    reserved = (
        set(defs.RESERVED)
        | {"NULL", "addr", "Assertion"}
        | {"store_" + x for x in _CELL}
    )
    visible = set()

    def claim(name):
        require(
            name not in reserved and name not in visible,
            "shadowed_constructor_name:" + name,
        )
        visible.add(name)

    for cmd in commands:
        if re.fullmatch(r"(?:From [\w.]+ )?Require Import [\w. ]+", cmd):
            required = set(core._coq_required_modules(cmd + "."))
            require(
                not visible
                and required
                and required <= defs.PRELUDE | {"Coq.Init.Datatypes"},
                "unknown_constructor_import",
            )
            continue
        if re.fullmatch(
            r"(?:Import|Export) (?:naive_C_Rules|ListNotations|SetsNotation)|Local Open Scope (?:Z_scope|sac|sets|string|list)",
            cmd,
        ):
            require(not visible, "late_constructor_import")
            continue
        if match := re.fullmatch(
            rf"Inductive ({ID})\s*:\s*(?:Type|Set)\s*:=\s*\|?\s*(.+)", cmd
        ):
            ty = match[1]
            claim(ty)
            types[ty] = {}
            for alternative in match[2].split("|"):
                ctor, sep, decl = alternative.strip().partition(":")
                ctor = ctor.strip()
                require(re.fullmatch(ID, ctor), "constructor_not_first_order")
                claim(ctor)
                fields = [t.strip() for t in decl.split("->")] if sep else [ty]
                require(
                    fields.pop() == ty and all(t == "Z" or t in types for t in fields),
                    "unsupported_constructor_field",
                )
                types[ty][ctor] = fields
            continue
        if match := re.fullmatch(
            rf"Record ({ID})\s*:\s*(?:Type|Set)\s*:=\s*({ID})\s*\{{(.+)\}}", cmd
        ):
            ty, ctor, fields = match.groups()
            claim(ty)
            claim(ctor)
            kinds = []
            for f in fields.rstrip(" ;").split(";"):
                key, _, kind = map(str.strip, f.partition(":"))
                require(
                    re.fullmatch(ID, key) and (kind == "Z" or kind in types),
                    "unsupported_record_projection",
                )
                claim(key)
                selectors[key] = (ctor, len(kinds))
                kinds.append(kind)
            types[ty] = {ctor: kinds}
            continue
        m = re.fullmatch(
            rf"(Definition|Fixpoint) ({ID})\s*((?:\([^()]*\)\s*)+):\s*Assertion\s*:=\s*(.+)",
            cmd,
        )
        require(m, "unsupported_constructor_context:" + cmd[:40])
        claim(m[2])
        args = []
        for header in re.findall(r"\(([^()]*)\)", m[3]):
            names, _, kind = header.partition(":")
            kind = kind.strip()
            require(
                kind in types or kind in {"Z", "addr"},
                "unsupported_constructor_parameter",
            )
            for name in names.split():
                require(
                    re.fullmatch(ID, name) and name not in visible | reserved,
                    "shadowed_constructor_parameter",
                )
                args.append((name, "Z" if kind == "addr" else kind))
        require(len(dict(args)) == len(args), "duplicate_constructor_parameter")
        definitions[m[2]] = defs.Definition(
            tuple(args), "Assertion", m[4], True, m[1] == "Fixpoint", frozenset(visible)
        )
    return types, definitions, selectors


class _Reducer(defs.Reduction):
    def __init__(self, modules, source, config, layout, record):
        self.types = {}
        self.selectors = {}
        definitions = {}
        if modules:
            require(len(modules) == 1, "ambiguous_constructor_context")
            try:
                provider = _provider(modules[0], source, config)
                require(provider and provider[1], "missing_constructor_module")
                name, path, _ = provider
                digest = core._sha256(path)
                commands = _commands(defs.frozen_bytes(path, digest))
            except JobError as e:
                raise Unsupported("constructor_context:" + str(e)) from e
            base = config.qcip_root / "SeparationLogic/SeparationLogic"
            for file, d in _PARENT_RUNTIME.items():
                defs.frozen_bytes(base / file, d)
            code = [" ".join(c.split()) for c in commands]
            for cmd in code:
                if cmd.startswith(("From ", "Require Import ")):
                    for dep in core._coq_required_modules(cmd + "."):
                        standard = core._runtime_coq_module(dep, config.qcip_root)
                        actual = core._resolve_source_coq_module(
                            dep, source, config.qcip_root
                        )
                        require(
                            not actual or actual == standard,
                            "shadowed_constructor_prelude",
                        )
                        if not standard:
                            require(
                                not any(
                                    directory.joinpath(*dep.split("."))
                                    .with_suffix(".v")
                                    .exists()
                                    for directory in config.include_dirs
                                ),
                                "shadowed_constructor_prelude",
                            )
            self.types, definitions, self.selectors = _objects(code)
            if any("&(" in d.body for d in definitions.values()):
                checked_layout(layout, record)
            record.setdefault("definitions", {})[name] = digest
        super().__init__(definitions, layout, set(definitions))

    def fresh(self):
        self.serial += 1
        return _PREFIX + "local_" + str(self.serial)

    def term(self, text, env, depth):
        t = defs.unparen(text)
        if t in env and type(env[t]) is int:
            return str(env[t])
        if t == "NULL":
            require(t not in env, "shadowed_constructor_constant")
            return "0"
        parts = defs._application_parts(t)
        if len(parts) == 2 and parts[0] in self.selectors:
            value = self.term(parts[1], env, depth + 1)
            name, index = self.selectors[parts[0]]
            require(
                isinstance(value, dict) and value["ctor"] == name,
                "invalid_record_projection",
            )
            arg = value["args"][index]
            return str(arg) if type(arg) is int else arg
        return super().term(text, env, depth)

    def _apply(self, name, values, spatial, depth):
        self.budget(depth)
        d = self.defs[name]
        require(spatial and len(values) == len(d.args), "invalid_predicate_application")
        env = {}
        for (arg, kind), v in zip(d.args, values, strict=True):
            require(
                (kind == "Z" and isinstance(v, str))
                or (isinstance(v, dict) and v["ctor"] in self.types.get(kind, {})),
                "constructor_argument_sort",
            )
            env[arg] = v
        body = d.body
        self.used.add(name)
        if m := re.fullmatch(rf"match ({ID}) with\s*\|?\s*(.*) end", body):
            v = env.get(m[1])
            require(isinstance(v, dict), "unmatched_constructor")
            choices = {}
            for alt in re.split(r"\s+\|\s+(?!->)", m[2]):
                pat, sep, arm = alt.partition("=>")
                fields = pat.split()
                require(
                    sep and fields and fields[0] not in choices,
                    "ambiguous_constructor_match",
                )
                choices[fields[0]] = (fields[1:], arm.strip())
            require(
                choices.keys() == self.types[dict(d.args)[m[1]]].keys(),
                "partial_constructor_match",
            )
            variables, body = choices[v["ctor"]]
            require(
                len(variables) == len(v["args"])
                and len(set(variables)) == len(variables)
                and all(
                    re.fullmatch(ID, x)
                    and x not in env
                    and x not in defs.RESERVED | d.visible | {"NULL", "addr", "_"}
                    for x in variables
                ),
                "shadowed_constructor_pattern",
            )
            env.update(zip(variables, v["args"], strict=True))
        return self.formula(re.sub(r"(?<=:)\s*addr\b", " Z", body), env, depth + 1)

    def formula(self, text, env, depth, lists=frozenset()):
        if text.strip().startswith("store_"):
            parts = defs._application_parts(text.strip())
            if len(parts) == 3 and parts[0].removeprefix("store_") in _CELL:
                p, v = (self.term(x, env, depth + 1) for x in parts[1:])
                typ = _CELL[parts[0].removeprefix("store_")]
                require(
                    isinstance(p, str) and isinstance(v, str),
                    "nonscalar_constructor_cell",
                )
                return [defs.Branch([], [f"store({p}, {v}, {typ})"], [], True)]
        return super().formula(text, env, depth, lists)


def _cases(ty, given, red, leaves, info, stack=()):
    """Choose tags recursively, retaining all scalar leaves symbolically."""
    require(len(stack) < 32, "constructor_depth_budget")
    if ty == "Z":
        if given is None:
            return [_new_leaf(leaves)]
        require(type(given) is int, "invalid_constructor_integer")
        return [given]
    require(ty in red.types, "unsupported_binding_type:" + ty)
    if given is not None:
        require(
            isinstance(given, dict)
            and given.keys() == {"ctor", "args"}
            and isinstance(given["ctor"], str)
            and given["ctor"] in red.types[ty]
            and isinstance(given["args"], list)
            and None not in given["args"],
            "invalid_constructor_binding",
        )
    result = []
    for name, kinds in red.types[ty].items():
        if given is not None and given["ctor"] != name:
            continue
        if given is None and ty in stack and ty in kinds:
            info["complete"] = False
            continue
        args = given["args"] if given is not None else [None] * len(kinds)
        require(len(args) == len(kinds), "invalid_constructor_arity")
        choices = [
            _cases(t, v, red, leaves, info, stack + (ty,))
            for t, v in zip(kinds, args, strict=True)
        ]
        for fields in itertools.product(*choices):
            if len(result) >= _LIMIT:
                info["complete"] = False
                return result
            result.append({"ctor": name, "args": list(fields)})
    return result


def _arm(item, tag, values, red, numbers):
    part = _part(item)
    names = qcp.existential_names(part)
    require(
        names == [v["symbol"] for v in item["exists"]]
        and not part["local"].strip()
        and not set(names) & (values.keys() | numbers.keys()),
        "shadowed_constructor_witness",
    )
    subst = {k: _literal(v) for k, v in values.items() if isinstance(v, list)}
    pure = [f"{_TAG} == {tag}"]
    for fact in qcp.split_top(part["pure"], ";"):
        pure.extend(
            _forall(fact, numbers | subst)
            if fact.startswith("forall ")
            else [_rewrite(fact, subst)]
        )
    products = [defs.Branch(pure, [], names, True)]
    for atom in qcp.split_top(part["spatial"], ";"):
        fn, args = qcp.call(atom)
        if fn not in red.defs:
            for b in products:
                b.cells.append(_rewrite(atom, subst))
            continue
        args = [values[a] if a in values else qcp.scalar(a) for a in args]
        products = defs.product(products, red.apply(fn, args, True, 1), "**")
    for b in products:
        text = defs.write_branch(b)
        require(
            all(not re.search(r"\b" + re.escape(k) + r"\b", text) for k in values),
            "unreduced_constructor",
        )
        extra = [_z(k) for k in b.exists if k not in names]
        yield {**item, "text": text, "exists": item["exists"] + extra}


def build_instances(contract, case, modules, source, config, layout, record):
    """Compile sum tags into shared bindings. Return at most one disjunction.

    The caller retains an unrestricted residual whenever complete is false.
    Branch indices in a decoded witness refer to the original declaration.
    """
    decls = [
        d
        for d in contract["with"]
        if "".join(d["type"].split()) not in {"Z", "list(Z)"}
    ]
    require(decls and not contract["type_parameters"], "no_constructor_binders")
    require(
        _PREFIX not in str(contract)
        and not any(k.startswith(_PREFIX) for k in case.values),
        "constructor_collision",
    )
    from .contract_query import _checked_symbol

    symbols = [
        _checked_symbol(d["symbol"]) for d in contract["args"] + contract["with"]
    ]
    require(
        len(symbols) == len(set(symbols))
        and len({d["name"] for d in contract["with"]}) == len(contract["with"]),
        "ambiguous_constructor_binding",
    )
    info = {"complete": True}
    red = _Reducer(modules, source, config, layout, record)
    choices = []
    leaves = []
    args = case.arguments.copy()
    logic = case.values.copy()
    for d in decls:
        name = d["name"]
        ty = "".join(d["type"].split())
        require(
            name not in logic or logic[name] is not None, "invalid_constructor_binding"
        )
        given = logic.pop(name, None)
        if ty.startswith("list("):
            xs = _sequence(ty, given, leaves, contract, d["symbol"], info)
            choices.append([xs])
            if not info["complete"]:
                # Restrict only length parameters demanded by the shape.
                # The required equality survives in the original formula.
                eq = rf"Zlength\{{[^{{}}]+\}}\({re.escape(d['symbol'])}\) == ({ID})"
                for item in contract["require"]:
                    part = _part(item)
                    for fact in qcp.split_top(part["pure"], ";"):
                        if match := re.fullmatch(eq, fact.strip()):
                            for arg in contract["args"]:
                                if arg["symbol"] == match[1] and arg["type"] == "Z":
                                    args.setdefault(arg["name"], len(xs))
        else:
            choices.append(_cases(ty, given, red, leaves, info))
    numbers = {
        d["symbol"]: f"({args[d['name']]})"
        for d in contract["args"]
        if type(args.get(d["name"])) is int
    }
    origins = {"require": [], "ensure": []}
    output = {"require": [], "ensure": []}
    templates = {}
    for tag, chosen in enumerate(itertools.product(*choices)):
        if tag >= _LIMIT:
            info["complete"] = False
            break
        assigned = {d["symbol"]: v for d, v in zip(decls, chosen, strict=True)}
        new = {"require": [], "ensure": []}
        try:
            for side, branches in new.items():
                for i, item in enumerate(contract[side]):
                    branches.extend(
                        (i, v) for v in _arm(item, tag, assigned, red, numbers)
                    )
        except Unsupported as error:
            info["complete"] = False
            info.setdefault("unresolved", []).append(str(error))
            continue
        templates[tag] = {d["name"]: v for d, v in zip(decls, chosen, strict=True)}
        for side, branches in new.items():
            for i, branch in branches:
                origins[side].append(i)
                output[side].append(branch)
    require(templates, (info.get("unresolved") or ["no_constructor_instance"])[0])
    info["shapes"] = len(templates)
    info["leaves"] = len(leaves)
    record["constructor_cover"] = info
    if red.used:
        record["expanded"] = sorted(red.used)
    output["with"] = (
        [d for d in contract["with"] if d not in decls] + [_z(_TAG)] + leaves
    )

    def decode(witness):
        values = witness["values"]
        original = {k: v for k, v in values.items() if not k.startswith(_PREFIX)}
        restored = {k: _value(v, values) for k, v in templates[values[_TAG]].items()}
        mapped = {
            f"{s}_branch": xs[witness[f"{s}_branch"]] for s, xs in origins.items()
        }
        return {**witness, **mapped, "values": original | restored}

    yield contract | output, replace(case, arguments=args, values=logic), decode
