"""Transport arbitrary-depth inductive values using a finite set of blocks.

A separated representation gives one unit of capacity per allocating
constructor. Structural induction checks that every pure path preserves
scalar validity and spends at most its inputs' joint capacity. A new
representation can then reuse a subset of the old blocks. Its pointers
are wired after assigning the blocks, so their original order is immaterial.
"""

import re
from dataclasses import dataclass

import z3

from . import qcp_import as qcp
from .auto_definitions import require, unparen
from .contract_branch import checked_branch
from .contract_capacity import _block
from .contract_constructors import _Reducer
from .contract_fold_range import _parse, _proved
from .contract_folds import _ID, _header, _match, _parts
from .contract_library import checked_layout
from .contract_relations import Field
from .contract_rethread import _slot, _Use
from .heap_encoding import memory_profile


def _valid(v):
    return z3.And(v >= -(2**31), v < 2**31)


def _guards(facts, numbers):
    env = {x: z3.Int("payload::" + x) for x in sorted(numbers)}
    goals = [_parse(f, env) for f in facts]
    require(
        all(z3.is_bool(g) for g in goals)
        and _proved([_valid(x) for x in env.values()], z3.And(goals)),
        "payload_guard",
    )


def layout(lib, predicate):
    """Infer a constructive decoder/encoder, including inherited pointers."""
    d = lib.defs[predicate]
    sorts = [ty for _, ty in d.args]
    *attrs, sort = sorts
    require(
        predicate in lib.visible
        and d.recursive
        and d.result == "Assertion"
        and attrs
        and set(attrs) == {"Z"},
        "unknown_decoder",
    )
    kinds = lib.types[sort]
    (leaf,) = [name for name, row in kinds.items() if not row]
    (tag,) = kinds.keys() - {leaf}
    fields = kinds[tag]
    children = {i for i, t in enumerate(fields) if t == sort}
    require(children and set(fields) <= {sort, "Z"}, "nonhomogeneous_block")
    numbers = {f"field{i}" for i, t in enumerate(fields) if t == "Z"}
    params = [f"arg{i}" for i in range(len(attrs))]

    def suspend(name, actual):
        if any(isinstance(a, Field) for a in actual):
            require(
                name == predicate and len(actual) == len(sorts), "different_decoder"
            )
            return _Use(name, tuple(actual))

    def open_row(ctor):
        values = [
            Field(t, i) if t == sort else f"field{i}" for i, t in enumerate(kinds[ctor])
        ]
        (row,) = lib.apply(
            predicate, params + [{"ctor": ctor, "args": values}], True, 1
        )
        require(row.exact, "partial_block")
        return row

    old = lib.observe_call
    lib.observe_call = suspend
    try:
        base, row = open_row(leaf), open_row(tag)
    finally:
        lib.observe_call = old
    require(
        not base.cells
        and not base.exists
        and base.pure == ["(arg0) == 0"]
        and "(arg0) != 0" in row.pure,
        "ambiguous_discriminator",
    )
    _guards([f for f in row.pure if f != "(arg0) != 0"], numbers)
    links, inherited, cells = {}, {}, []
    for atom in row.cells:
        if isinstance(atom, _Use):
            ref, *rest, child = atom.values
            slot = unparen(ref)
            require(
                isinstance(child, Field)
                and child.sort == sort
                and str(child.index) not in links
                and slot in row.exists
                and slot not in links.values()
                and all(unparen(x) in set(params) | {"0"} for x in rest),
                "aliased_child",
            )
            links[str(child.index)] = slot
            inherited[str(child.index)] = [unparen(x) for x in rest]
        else:
            op, (a, v, ty) = qcp.call(atom)
            root, offset = _slot(a)
            kind, v = qcp.scalar_type(ty), unparen(v)
            require(
                op == "store"
                and root == "arg0"
                and (
                    kind == "i32"
                    and v in numbers | {"0"}
                    or kind == "ptr"
                    and v in set(row.exists) | set(params) | {"0"}
                ),
                "unrepresentable_field",
            )
            cells.append([offset, kind, v])
    require(
        set(links) == set(map(str, children))
        and set(row.exists) == set(links.values())
        and numbers | set(links.values()) <= {v for _, _, v in cells},
        "unreadable_field",
    )
    return {
        "sort": sort,
        "attributes": len(attrs) - 1,
        "empty": leaf,
        "constructor": tag,
        "width": _block(cells),
        "fields": cells,
        "links": links,
        "inherited": inherited,
        "uniform": True,
    }


@dataclass(frozen=True)
class _Value:
    sort: str
    cost: object = 0
    smaller: bool = False
    components: dict | None = None


def _weight(items):
    return sum(x.cost for x in items)


class _Measure:
    """Synthesize a nonexpansive summary for every demanded pure fold.

    Scalar arguments and results are bounded integers. Inline constructors
    contribute one unit unless nullary. Products and lists sum the costs
    of their components. This charges intermediate results even when they
    contain pieces of different inductive types.
    """

    def __init__(self, lib):
        self.lib = lib
        self.ctx = lib.context
        self.model = lib.folds
        self.tags = {
            k: (s, ts) for s, table in lib.types.items() for k, ts in table.items()
        }
        self.records = {}
        self.stack = set()
        self.proofs = {}
        self.budget = 2048

    def sort(self, ty):
        ty = self.ctx.aliases.get(ty, ty)
        if ty in self.ctx.pure:
            m = re.fullmatch(
                rf"Definition {ty}\s*:\s*Type\s*:= list ({_ID})", self.ctx.pure[ty]
            )
            require(m and m[1] in self.lib.types, "not_sequence")
            return "list " + m[1]
        if "." in ty and ty not in self.records:
            self.records[ty] = self.product(ty)
        require(
            ty == "Z" or ty in self.lib.types or ty in self.records, "unresolved_type"
        )
        return ty

    def product(self, ty):
        from .contract_inductive import parse_signature

        module, name = ty.split(".")
        src = self.ctx.commands
        first = src.index("Module " + module)
        require(
            src[first + 2] == "End " + module and src.count(src[first]) == 1,
            "open_product_module",
        )
        ctors, slots = parse_signature(src[first + 1])
        (types,) = ctors[name].values()
        product = {}
        for field, (_, i) in slots.items():
            key = "Notation \"x '.(" + field + ")'\""
            (notation,) = [s for s in src if s.startswith(key)]
            require(
                notation == f"{key} := ({module}.{field} x) (at level 1)"
                and "." not in types[i],
                "ambiguous_product_projection",
            )
            product[field] = self.sort(types[i])
        require(len(product) == len(types), "unknown_product")
        return product

    def fresh(self, ty, conditions, smaller=False):
        if ty == "Z":
            return _Value(ty)
        if ty in self.records:
            values = {n: self.fresh(t, conditions) for n, t in self.records[ty].items()}
            return _Value(ty, _weight(values.values()), components=values)
        x = z3.FreshInt("weight")
        conditions.append(x >= 0)
        return _Value(ty, x, smaller)

    def establish(self, name, types, allowance=0):
        require(type(allowance) is int and allowance >= 0, "negative_growth")
        if name in self.proofs:
            summary = self.proofs[name]
            require(
                summary["inputs"] == types and summary.get("allowance", 0) == allowance,
                "ambiguous_fold_type",
            )
            return summary["output"]
        require(name not in self.stack and name in self.ctx.exported, "cyclic_transfer")
        self.stack.add(name)
        declaration = self.ctx.pure[name]
        require(declaration.startswith("Fixpoint "), "opaque_transfer")
        args, body = _header(name, declaration)
        header = declaration.partition(":=")[0].strip()
        params = [*self.model.sections.get(name, ()), *args]
        if header.endswith(")"):
            # An unmodified argument in a nullary branch determines an
            # omitted result type. All cases must then have that type.
            _, arms = _match(body)
            (out,) = {
                types[params.index(rhs)]
                for pat, rhs in arms
                if rhs in params and len(_parts(pat)) == 1
            }
            extra = []
        else:
            signature = header.rsplit(":", 1)[1].strip()
            *extra, out = map(self.sort, signature.split(" -> "))
        require(
            types[len(params) :] == extra and len(params) <= len(types),
            "bad_transfer_arity",
        )
        subject, _ = _match(body)
        axis = params.index(subject)
        conditions = []
        inputs = [self.fresh(t, conditions) for t in types]
        env = self.model._bind(params, inputs[: len(params)])
        proof = {"inputs": types, "output": out, "axis": axis, "cases": 0}
        if allowance:
            proof["allowance"] = allowance
        analysis = _Cases(self, name, proof, inputs[axis], _weight(inputs) + allowance)
        analysis.visit(body, env, conditions, inputs[len(params) :])
        self.proofs[name] = proof
        self.stack.remove(name)
        return out


class _Cases:
    def __init__(self, summary, name, proof, axis, total):
        self.summary, self.name, self.proof = summary, name, proof
        self.axis, self.total = axis, total

    def term(self, text, env, conditions):
        a = self.summary
        a.budget -= 1
        require(a.budget > 0, "transfer_budget")
        t = unparen(text)
        if t in env:
            return env[t]
        if m := re.fullmatch(rf"({_ID}|\({_ID}\))\.\(({_ID})\)", t):
            return env[unparen(m[1])].components[m[2]]
        if t == "nil":
            return _Value("list")
        if re.fullmatch("-?[0-9]+", t):
            require(-(2**31) <= int(t) < 2**31, "large_literal")
            return _Value("Z")

        def sub(u):
            return self.term(u, env, conditions)

        if t.startswith("{|") and t.endswith("|}"):
            ty = self.proof["output"]
            module, _ = ty.split(".")
            values = {}
            for part in t[2:-2].strip(" ;").split(";"):
                label, expression = part.strip().split(" := ")
                scope, k = label.split(".")
                require(scope == module and k not in values, "duplicate_field")
                v = sub(expression)
                expected = a.records[ty][k]
                require(
                    v.sort == expected
                    or v.sort == "list"
                    and expected.startswith("list "),
                    "field_sort",
                )
                values[k] = v
            require(values.keys() == a.records[ty].keys(), "missing_field")
            return _Value(ty, _weight(values.values()), components=values)
        parts = _parts(t)
        if "::" in parts or "++" in parts:
            (i,) = [i for i, op in enumerate(parts) if op in ("::", "++")]
            x, y = sub(" ".join(parts[:i])), sub(" ".join(parts[i + 1 :]))
            ty = "list " + x.sort if parts[i] == "::" else x.sort
            require(
                ty.startswith("list ") and y.sort in ("list", ty),
                "different_list_elements",
            )
            return _Value(ty, x.cost + y.cost)
        head, *tail = parts
        require(head not in env, "shadowed_operation")
        args = [sub(x) for x in tail]
        if head in a.tags:
            ty, sig = a.tags[head]
            require([x.sort for x in args] == sig, "constructor_arguments")
            return _Value(ty, int(bool(sig)) + _weight(args))
        if head == self.name:
            args = [env[x] for x in a.model.sections.get(head, ())] + args
            require(
                [x.sort for x in args] == self.proof["inputs"]
                and args[self.proof["axis"]].smaller,
                "unguarded_induction",
            )
            ty = self.proof["output"]
        else:
            ty = a.establish(head, [x.sort for x in args])
        # One bound for the entire return, shared by every projection.
        v = a.fresh(ty, conditions)
        extra = self.proof.get("allowance", 0) if head == self.name else 0
        conditions.append(v.cost <= _weight(args) + extra)
        return v

    def alternatives(self, subject, env):
        a = self.summary
        if subject in env:
            v = env[subject]
            smaller = v is self.axis or v.smaller
            seq = v.sort.startswith("list ")
            table = a.lib.types[v.sort[5:] if seq else v.sort]
            if seq:
                yield "nil", [], [v.cost == 0]
            for tag, kinds in table.items():
                assumptions = []
                args = [a.fresh(ty, assumptions, smaller) for ty in kinds]
                if seq:
                    tag += " ::"
                    args.append(a.fresh(v.sort, assumptions, smaller))
                assumptions.append(v.cost == int(bool(kinds)) + _weight(args))
                yield tag, args, assumptions
        else:
            op, x, y = _parts(subject)
            require(
                op not in env and env[x].sort == env[y].sort == "Z",
                "unverified_compare",
            )
            for tag in a.model.comparisons[op]:
                yield tag, [], []

    def scope(self, env, names, values):
        bound = self.summary.model._bind(names, values)
        require(not set(bound) & env.keys(), "shadowed_fold")
        return env | bound

    def visit(self, text, env, conditions, extra=()):
        a = self.summary
        a.budget -= 1
        require(a.budget > 0, "transfer_budget")
        t = unparen(text)
        if t.startswith("match "):
            subject, arms = _match(t)
            expected = {
                tag: (values, checks)
                for tag, values, checks in self.alternatives(subject, env)
            }
            for pattern, body in arms:
                tag, *names = _parts(pattern)
                if "::" in names:
                    require(names[-2] == "::", "unsupported_cons")
                    names.pop(-2)
                    tag += " ::"
                values, checks = expected.pop(tag)
                bindings = [
                    (k, x) for k, x in zip(names, values, strict=True) if k != "_"
                ]
                branch = self.scope(
                    env, [k for k, _ in bindings], [x for _, x in bindings]
                )
                self.visit(body, branch, conditions + checks, extra)
            require(not expected, "missing_case")
        elif t.startswith("fun "):
            names, body = t[4:].split(" => ", 1)
            self.visit(body, self.scope(env, names.split(), extra), conditions)
        elif t.startswith("let "):
            require(not extra, "unsupported_curried_let")
            key, expr = t[4:].split(" := ", 1)
            rhs, body = expr.split(" in ", 1)
            self.visit(
                body,
                self.scope(env, [key], [self.term(rhs, env, conditions)]),
                conditions,
            )
        else:
            require(not extra, "open_transfer_body")
            result = self.term(t, env, conditions)
            require(
                result.sort == self.proof["output"]
                and _proved(conditions, result.cost <= self.total),
                "unbounded_transfer",
            )
            self.proof["cases"] += 1


def transport(lib, predicate, fn, arity, allowance=0):
    data = layout(lib, predicate)
    measure = _Measure(lib)
    ty = data["sort"]
    require(
        measure.establish(fn, ["Z"] * arity + [ty], allowance=allowance) == ty,
        "result_type",
    )
    return dict(data, folds=measure.proofs)


def _frame(branch, pointers):
    """Read and rewrite frame cells whose addresses cannot depend on ghosts."""
    roots = []
    frame = {}
    for _, op, args in branch.calls():
        if op != "store":
            roots.append((op, args))
            continue
        addr, v, ty = args
        field = re.fullmatch(r"&\((\w+)->\w+\)", addr)
        require(
            (field[1] if field else addr) in pointers and addr not in frame,
            "unknown_frame_address",
        )
        frame[addr] = v, qcp.scalar_type(ty)
    ((pred, args),) = roots
    root, *attrs, last = args
    require(all(x in pointers | {"0"} for x in attrs), "invalid_attribute")
    return pred, root, attrs, last, frame


def _derive(c, rules):
    from .contract_query import _checked_symbol, _validate_names

    if (c.get("return_layout") or {}).get("kind") == "pointer":
        from .contract_inductive_focus import focus

        return focus(c, rules)
    require(
        not c.get("globals")
        and not c.get("type_parameters")
        and c.get("heap_mode", "exact") == "exact"
        and c["return_type"] == "void"
        and c["result"] is None
        and not c.get("return_binder")
        and rules.context[0],
        "unresolved_scope",
    )
    (entry,), (exit_,) = c["require"], c["ensure"]
    pre, post = checked_branch(entry), checked_branch(exit_)
    ((data, ty),) = [(x["symbol"], x["type"]) for x in c["with"] if x["type"] != "Z"]
    _validate_names(c)
    others = (
        c["args"]
        + [x for x in c["with"] if x["type"] == "Z"]
        + entry["exists"]
        + exit_["exists"]
    )
    symbols = {_checked_symbol(x["symbol"]) for x in others} | {_checked_symbol(data)}
    require(
        all(x["type"] == "Z" for x in others) and len(symbols) == len(others) + 1,
        "ambiguous_names",
    )
    pointers = {d["symbol"] for d in c["args"] if d["layout"]["kind"] == "pointer"}
    scalar = {
        d["symbol"]
        for d in c["args"]
        if d["layout"] == {"kind": "basic", "name": "int"}
    }
    require(len(scalar) + len(pointers) == len(c["args"]), "unknown_argument_type")
    f, p, attrs, arg, before = _frame(pre, pointers)
    g, q, more, term, after = _frame(post, pointers)
    require(
        f == g
        and f not in symbols
        and attrs == more
        and arg == data
        and pre.names == (p,)
        and q in post.names
        and before.keys() == after.keys(),
        "changed_representation",
    )
    outputs = set(post.names) - {q}
    pointer_slots = 0
    for addr, (v, kind) in before.items():
        w, ty_ = after[addr]
        require(kind == ty_, "changed_slot")
        if kind == "ptr":
            require(v == p and w == q, "root_alias")
            pointer_slots += 1
        else:
            require(
                kind == "i32"
                and v in symbols - {data, p} - set(post.names)
                and w in outputs,
                "nonlocal_update",
            )
            scalar.add(v)
    require(
        pointer_slots == 1 and all(x["symbol"] in scalar | {data} for x in c["with"]),
        "unobserved_parameter",
    )
    require(
        memory_profile(
            {
                k: rules.layout[k]
                for k in ("architecture_bits", "memory_rules", "byte_order")
            }
        )
        == 32,
        "word_size",
    )
    receipt = {}
    checked_layout(rules.layout, receipt)
    lib = _Reducer(*rules.context[:3], rules.layout, receipt)
    info = layout(lib, f)
    require(
        ty == info["sort"] and len(attrs) == info["attributes"], "wrong_representation"
    )
    analysis = _Measure(lib)

    def operation(text, sort):
        m = re.fullmatch(rf"({_ID})\s*\(([^()]*)\)", text)
        require(m and m[1] not in symbols, "unresolved_transformation")
        *args, last = qcp.split_top(m[2])
        require(
            last == data
            and set(args) <= scalar
            and analysis.establish(m[1], ["Z"] * len(args) + [ty]) == sort,
            "transformation_domain",
        )

    operation(term, ty)
    bound = set()
    goals = []
    for fact in post.facts:
        x, eq, rhs = fact.partition(" == ")
        if eq and x in outputs:
            require(x not in bound, "multiple_definitions")
            operation(rhs, "Z")
            bound.add(x)
        else:
            goals.append(fact)
    require(bound == outputs, "open_output_local")
    _guards(goals, outputs)
    return dict(
        info,
        rule="inductive_transport",
        predicate=f,
        folds=analysis.proofs,
        layout=receipt["address_interpretation"]["generated_layout_sha256"],
        definitions=receipt["definitions"],
    )


def derive(c, rules):
    """Derive a uniform exit for every admissible input, independent of pins."""
    from .errors import JobError

    try:
        return _derive(c, rules)
    except (
        ValueError,
        TypeError,
        JobError,
        KeyError,
        IndexError,
        OSError,
        RecursionError,
        z3.Z3Exception,
    ):
        return None
