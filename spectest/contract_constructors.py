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
from . import qcp_import as qcp
from .auto_definitions import ID, require
from .auto_projection import _CELL
from .contract_inductive import environment
from .contract_library import checked_layout
from .finite_qcp_terms import numeral, prelude_terms, reduce_term
from .heap_encoding import Unsupported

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


def _patterns(d, types):
    """Check coverage once, before opening any constructor or projecting a guard."""
    m = re.fullmatch(rf"match ({ID}) with\s*\|?\s*(.*) end", d.body)
    if not m:
        return None
    sort = dict(d.args).get(m[1])
    require(sort in types, "unknown_pattern_sort")
    choices = {}
    for alt in re.split(r"\s*\|\s*(?!->)", m[2].replace("|->", "⇢")):
        pat, sep, body = alt.partition("=>")
        fields = pat.split()
        require(
            sep and fields and fields[0] not in choices, "ambiguous_constructor_match"
        )
        variables = fields[1:]
        bound = [x for x in variables if x != "_"]
        require(
            fields[0] in types[sort]
            and len(variables) == len(types[sort][fields[0]])
            and len(bound) == len(set(bound))
            and all(
                re.fullmatch(ID, x)
                and x not in dict(d.args)
                and x not in defs.RESERVED | d.visible | {"NULL", "addr"}
                for x in bound
            ),
            "shadowed_constructor_pattern",
        )
        choices[fields[0]] = variables, body.strip().replace("⇢", "|->")
    require(choices.keys() == types[sort].keys(), "partial_constructor_match")
    return m[1], sort, choices


def _normalize(d):
    """Alpha-rename primed locals before using the common assertion reducer."""
    body = d.body
    require("tespec_prime_" not in body and "⇢" not in body, "pattern_name_collision")
    body = re.sub(
        r"\b([a-zA-Z_]\w*)('+)", lambda m: f"tespec_prime_{len(m[2])}_{m[1]}", body
    )
    # Untyped EX binders are checked again at each use as scalar addresses.
    body = re.sub(r"\bEX\s+([\w ]+?)\s*,", r"EX \1: Z,", body)
    body = re.sub(r"(?<=:)\s*addr\b", " Z", body)
    return replace(d, body=body)


class _Reducer(defs.Reduction):
    def __init__(self, modules, source, config, layout, record):
        context = environment(modules, source, config, record)
        self.types = context.types
        self.selectors = context.selectors
        self.aliases = context.aliases
        self.context = context
        self.config = config
        self.record = record
        self._folds = None
        self.observe_call = None
        definitions = {n: _normalize(d) for n, d in context.definitions.items()}
        if any("&(" in d.body for d in definitions.values()):
            checked_layout(layout, record)
        super().__init__(definitions, layout, set(definitions) & context.exported)

    @property
    def folds(self):
        if self._folds is None:
            from .contract_folds import Folds, comparison_evidence

            env = self.context
            self._folds = Folds(
                env.pure,
                env.signatures,
                sections=env.sections,
                comparisons=comparison_evidence(env.commands, self.config),
            )
        return self._folds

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
        if parts and parts[0] in self.context.pure and self.folds.has(parts[0]):
            value = self.folds.apply(
                parts[0], [self.term(x, env, depth + 1) for x in parts[1:]]
            )
            return str(value) if type(value) is int else value
        return super().term(text, env, depth)

    def prop(self, t, env, depth):
        between = re.fullmatch(
            r"([^<>]+)\s*<=\s*([^<>]+)\s*<=\s*([^<>]+)", defs.unparen(t)
        )
        if between:
            a, b, c = between.groups()
            return super().prop(f"({a} <= {b}) /\\ ({b} <= {c})", env, depth)
        return super().prop(t, env, depth)

    def _apply(self, name, values, spatial, depth):
        self.budget(depth)
        d = self.defs[name]
        require(spatial and len(values) == len(d.args), "invalid_predicate_application")
        if self.observe_call:
            call = self.observe_call(name, values)
            if call is not None:
                return [defs.Branch([], [call], [], True)]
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
        pattern = _patterns(d, self.types)
        if pattern:
            var, _, choices = pattern
            value = env[var]
            variables, body = choices[value["ctor"]]
            env.update(
                (k, v)
                for k, v in zip(variables, value["args"], strict=True)
                if k != "_"
            )
        return self.formula(body, env, depth + 1)

    def formula(self, text, env, depth, lists=frozenset()):
        t = defs.unparen(text)
        if t.startswith("store_") and not any(
            defs.split_operator(t, op) for op in ("**", "&&", "||")
        ):
            parts = defs._application_parts(t)
            if len(parts) == 3 and parts[0].removeprefix("store_") in _CELL:
                p, v = (self.term(x, env, depth + 1) for x in parts[1:])
                typ = _CELL[parts[0].removeprefix("store_")]
                require(
                    isinstance(p, str) and isinstance(v, str),
                    "nonscalar_constructor_cell",
                )
                return [defs.Branch([], [f"store({p}, {v}, {typ})"], [], True)]
        return super().formula(text, env, depth, lists)


def _skeletons(types, root, info):
    """Least finite approximants of a regular tree grammar.

    Tags are scheduled by height, then round-robin across constructors.
    Saturation is required for completeness. Integer slots are instantiated
    only after choosing a whole tree, so identical subtrees do not alias.
    """
    seen = set()
    work = [root]
    while work:
        sort = work.pop()
        if sort in seen or sort == "Z":
            continue
        require(sort in types, "unsupported_binding_type:" + sort)
        seen.add(sort)
        work.extend(t for fields in types[sort].values() for t in fields)
    current = {s: [] for s in seen}
    current["Z"] = [None]
    for level in range(1 + max(3, len(seen) + 1)):
        following = {"Z": [None]}
        for sort in sorted(seen):
            result = following[sort] = current[sort].copy()
            choices = [
                itertools.product(*(current[t] for t in fields))
                for fields in types[sort].values()
            ]
            if len(result) == _LIMIT:
                info["complete"] = False
                continue
            for row in itertools.zip_longest(*choices):
                for tag, fields in zip(types[sort], row, strict=True):
                    if fields is None or (tag, fields) in result:
                        continue
                    if len(result) == _LIMIT:
                        info["complete"] = False
                        break
                    result.append((tag, fields))
                if len(result) == _LIMIT:
                    # Exhaustion exactly at the budget may still be complete.
                    if any(next(it, None) is not None for it in choices):
                        info["complete"] = False
                    break
        if following == current:
            return current[root]
        if len(current[root]) >= _LIMIT or (
            level >= max(3, len(seen)) and current[root]
        ):
            break
        current = following
    info["complete"] = False
    return current[root]


def _cases(ty, given, red, leaves, info):
    """Materialize a typed value, checking every supplied field recursively."""
    count = 0

    def instantiate(sort, term, depth):
        nonlocal count
        count += 1
        require(depth <= 32 and count <= 2048, "constructor_depth_budget")
        if sort == "Z":
            if given is None:
                return _new_leaf(leaves)
            require(type(term) is int, "invalid_constructor_integer")
            return term
        if given is None:
            name, values = term
        else:
            require(
                isinstance(term, dict)
                and term.keys() == {"ctor", "args"}
                and isinstance(term["ctor"], str)
                and isinstance(term["args"], list),
                "invalid_constructor_binding",
            )
            name, values = term["ctor"], term["args"]
        require(name in red.types.get(sort, {}), "constructor_sort_mismatch")
        fields = red.types[sort][name]
        require(len(values) == len(fields), "invalid_constructor_arity")
        return {
            "ctor": name,
            "args": [
                instantiate(t, x, depth + 1)
                for t, x in zip(fields, values, strict=True)
            ],
        }

    if given is not None:
        return [instantiate(ty, given, 0)]
    return [instantiate(ty, x, 0) for x in _skeletons(red.types, ty, info)]


def _compute(text, values, red):
    """Evaluate source-defined applications, preserving scalar expressions."""
    t = defs.unparen(text.strip())
    if t in values:
        return values[t]
    if re.fullmatch(r"-?\d+", t):
        return int(t)
    call = re.fullmatch(rf"({ID}'*)\s*\((.*)\)", t)
    if (
        call
        and call[1] in red.context.exported
        and call[1] in red.context.pure
        and red.folds.has(call[1])
    ):
        return red.folds.apply(
            call[1], [_compute(a, values, red) for a in qcp.split_top(call[2])]
        )
    return qcp.scalar(t)


def _predicate(fact, values, red):
    if not red.context.pure:
        return fact
    pair = defs.split_operator(fact, "==")
    if pair and any(re.match(rf"{ID}'*\s*\(", t.strip()) for t in pair):
        a, b = [_compute(t, values, red) for t in pair]
        require(all(type(v) in (str, int) for v in [a, b]), "nonscalar_fold_equality")
        return f"({a}) == ({b})"
    m = re.fullmatch(rf"({ID}'*)\s*\((.*)\)", fact)
    if m and m[1] in red.context.pure:
        value = _compute(fact, values, red)
        require(type(value) in (bool, str), "nonpropositional_fold")
        if isinstance(value, bool):
            return "0 == 0" if value else "0 == 1"
        return str(value)
    return fact


def _arm(item, tag, values, red, numbers, fixed):
    if red.types and any(d["type"] != "Z" for d in item["exists"]):
        from .contract_locals import simplify

        red.record["constructor_cover"]["complete"] = False
        item, values = simplify(item, values, red, fixed)
    part = _part(item)
    names = qcp.existential_names(part)
    require(
        names == [v["symbol"] for v in item["exists"]]
        and not part["local"].strip()
        and not set(names) & (values.keys() | numbers.keys() | fixed.keys()),
        "shadowed_constructor_witness",
    )
    subst = {k: _literal(v) for k, v in values.items() if isinstance(v, list)}
    pure = [f"{_TAG} == {tag}"]
    inputs = values | fixed
    for fact in qcp.split_top(part["pure"], ";"):
        pure.extend(
            _forall(fact, numbers | subst)
            if fact.startswith("forall ")
            else [_rewrite(_predicate(fact, inputs, red), subst)]
        )
    products = [defs.Branch(pure, [], names, True)]
    for atom in qcp.split_top(part["spatial"], ";"):
        fn, args = qcp.call(atom)
        if fn not in red.defs:
            for b in products:
                b.cells.append(_rewrite(atom, subst))
            continue
        args = [_compute(a, inputs, red) for a in args]
        args = [str(v) if type(v) is int else v for v in args]
        products = defs.product(products, red.apply(fn, args, True, 1), "**")
    for b in products:
        text = defs.write_branch(b)
        require(
            all(not re.search(r"\b" + re.escape(k) + r"\b", text) for k in values),
            "unreduced_constructor",
        )
        extra = [_z(k) for k in b.exists if k not in names]
        yield {
            **item,
            "text": text,
            "entry_shape": tag,
            "exists": item["exists"] + extra,
        }


def build_instances(
    contract, case, modules, source, config, layout, record, *, invariants=None
):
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
    for d in decls:
        require("->" not in d["type"], "higher_order_binding:" + d["type"])
    info = {"complete": True}
    red = _Reducer(modules, source, config, layout, record)
    if invariants is not None:
        invariants.interpret(red, record)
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
        require(ty not in red.context.function_sorts, "function_valued_alias:" + ty)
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
    fixed = {
        d["symbol"]: given[d["name"]]
        for declarations, given in [(contract["args"], args), (contract["with"], logic)]
        for d in declarations
        if d["name"] in given
    }
    # A demanded sequence used by a constructor fold may have a statically
    # known length. A zero vector is one restriction, never a complete type.
    for decl in contract["with"]:
        if "".join(decl["type"].split()) != "list(Z)" or decl["name"] in logic:
            continue
        for item in contract["require"]:
            for text in qcp.split_top(_part(item)["spatial"], ";"):
                op, xs = qcp.call(text)
                if (
                    op.endswith(".full")
                    and op.split(".")[0] in qcp.ARRAYS
                    and len(xs) == 3
                    and xs[2] == decl["symbol"]
                    and xs[1].isdigit()
                    and int(xs[1]) <= 128
                ):
                    logic[decl["name"]] = fixed[decl["symbol"]] = [0] * int(xs[1])
                    info["complete"] = False
    numbers = {
        d["symbol"]: f"({args[d['name']]})"
        for d in contract["args"]
        if type(args.get(d["name"])) is int
    }
    origins = {"require": [], "ensure": []}
    output = {"require": [], "ensure": []}
    record["constructor_cover"] = info
    templates = {}
    for tag, chosen in enumerate(itertools.product(*choices)):
        if tag >= _LIMIT:
            info["complete"] = False
            break
        assigned = {d["symbol"]: v for d, v in zip(decls, chosen, strict=True)}

        def compile_clauses(inputs, bindings, tag=tag):
            new = {"require": [], "ensure": []}
            for side, branches in new.items():
                for i, item in enumerate(contract[side]):
                    branches.extend(
                        (i, v) for v in _arm(item, tag, inputs, red, numbers, bindings)
                    )
            return new

        try:
            new = compile_clauses(assigned, fixed)
        except Unsupported as error:
            info["complete"] = False
            info.setdefault("unresolved", []).append(str(error))
            # Specialize only the primitive inputs of an open comparison.
            # Equations on the Require arm ensure the displayed witness
            # and the evaluated fold describe the very same input.
            if str(error) != "open_comparison":
                continue
            anchors = {
                d["symbol"]: 1
                for d in contract["args"]
                if d["symbol"] not in fixed and d["layout"]["kind"] == "basic"
            }
            anchors.update({d["symbol"]: 0 for d in leaves})
            try:
                concrete = {k: _value(v, anchors) for k, v in assigned.items()}
                new = compile_clauses(concrete, fixed | anchors)
                for _, entry in new["require"]:
                    entry["text"] = entry["text"].replace(
                        "PROP[",
                        "PROP[" + "".join(f"{k} == {v}; " for k, v in anchors.items()),
                        1,
                    )
            except Unsupported as err:
                info["unresolved"].append(str(err))
                continue
        templates[tag] = {d["name"]: v for d, v in zip(decls, chosen, strict=True)}
        for side, branches in new.items():
            for i, branch in branches:
                origins[side].append(i)
                output[side].append(branch)
    require(templates, (info.get("unresolved") or ["no_constructor_instance"])[0])
    info["shapes"] = len(templates)
    info["leaves"] = len(leaves)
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
