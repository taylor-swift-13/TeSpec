"""A hole in a constructor, represented by a stack of separating frames.

Follow one child position to its nullary end. Expose the final allocating
constructor, with the other fields unchanged. A caller may address the
focus by the block itself or by the slot containing its address. The latter
moves ownership of that slot from the parent frame to the focused node.
"""

import re
from collections import Counter

from . import qcp_import as qcp
from .auto_definitions import require, unparen
from .contract_branch import checked_branch
from .contract_constructors import _Reducer
from .contract_folds import _ID, _header, _match, _parts
from .contract_inductive_transport import _guards, _Measure, layout
from .contract_library import checked_layout
from .contract_rethread import _Use
from .contract_terms import _fields
from .heap_encoding import memory_profile


def _arms(text):
    """Read disjoint constructor patterns, keeping each binder telescope."""
    subject, arms = _match(text)
    table = {}
    for pattern, rhs in arms:
        tag, *names = _parts(pattern)
        require(tag not in table and tag != "_", "overlapping_path")
        table[tag] = (names, rhs)
    return subject, table


def _split(names, n):
    *fields, op, tail = names
    require(op == "::" and len(fields) == n, "bad_pattern")
    return fields, tail


def _context(lib, block, ctx, mode, tag, order):
    """Compare the selected context clause to a node with the hole removed."""
    shape = block["constructor"]
    fields = lib.types[block["sort"]][shape]
    axis = order.index(None)
    pred = block["predicate"]
    path = lib.defs[ctx]
    require(
        ctx in lib.visible
        and path.recursive
        and "⇢" not in path.body
        and [t for _, t in path.args[:2]] == ["Z", "Z"],
        "path_arguments",
    )
    (hole, _), (root, _), (frames, ty) = path.args
    stack = _Measure(lib).sort(ty)
    require(stack.startswith("list "), "not_frame_list")
    kinds = lib.types[stack[5:]]
    require(
        kinds[tag] == [fields[order.index(i)] for i in range(len(fields) - 1)],
        "different_frame",
    )
    target, arms = _arms(path.body.replace("|->", "⇢"))
    require(
        target == frames and arms.keys() == kinds.keys() | {"nil"}, "invalid_context"
    )
    env = {hole: "hole", root: "base", frames: "all_frames"}
    lib.observe_call = lambda n, x: _Use(n, tuple(x))
    lib.field_notation = path.field_notation

    def open_row(choice):
        names, body = arms[choice]
        actual = []
        if choice != "nil":
            _split(names, len(kinds[choice]))
            names = names[:-2] + names[-1:]
            actual = [f"component{i}" for i in range(len(kinds[choice]))] + ["rest"]
        locals_ = lib.folds._bind(names, actual)
        require(not set(locals_) & (env.keys() | lib.context.names), "shadowed_frame")
        (row,) = lib.formula(body.replace("⇢", "|->"), env | locals_, 0)
        require(row.exact, "inexact_context")
        return row

    base = open_row("nil")
    require(
        not base.cells and not base.exists and base.pure == ["(hole) == (base)"],
        "invalid_path_base",
    )
    row = open_row(tag)
    calls = [
        (a.name, *map(unparen, a.values)) for a in row.cells if isinstance(a, _Use)
    ]
    ((_, above, h, t),) = [a for a in calls if a[0] == ctx]
    require(above in row.exists and h == "base" and t == "rest", "invalid_path_call")
    stores = []
    for atom in row.cells:
        if isinstance(atom, str):
            op, (a, v, ty) = qcp.call(atom)
            require(op == "store", "unresolved_frame_atom")
            stores.append((unparen(a), unparen(v), qcp.scalar_type(ty)))
    owner = above
    if mode:
        ((_, owner, _),) = [s for s in stores if s[0] == above and s[2] == "ptr"]
        require(owner in row.exists and owner != above, "invalid_owner")
        stores.remove((above, owner, "ptr"))
    goals = list(row.pure)
    goals.remove(f"({owner}) != 0")
    expected = []
    children = []
    variables = []
    locals_ = {owner, above}
    by_link = {v: int(i) for i, v in block["links"].items()}
    for off, kind, x in block["fields"]:
        addr = f"({owner}) + {off}"
        if kind == "i32":
            i = int(x.removeprefix("field"))
            value = f"component{order[i]}"
            variables.append(value)
        elif by_link[x] == axis:
            if mode:
                goals.remove(f"({addr}) == (hole)")
                continue
            value = "hole"
        else:
            child = f"component{order[by_link[x]]}"
            ((_, value, _),) = [a for a in calls if a[0] == pred and a[-1] == child]
            require(value in row.exists and value not in locals_, "shared_hole")
            locals_.add(value)
            children.append((pred, value, child))
        expected.append((addr, value, kind))
    require(
        Counter(stores) == Counter(expected)
        and Counter(calls) == Counter([*children, (ctx, above, h, t)]),
        "changed_frame",
    )
    _guards(goals, variables)


def _signature(lib, name):
    require(
        name in lib.context.exported and name not in lib.folds.sections,
        "unknown_path_function",
    )
    cmd = lib.context.pure[name]
    require(cmd.startswith("Fixpoint "), "not_structural")
    params, body = _header(name, cmd)
    subject, arms = _arms(body)
    lib.folds._bind(params, params)
    for names, _ in arms.values():
        bound = lib.folds._bind(
            [n for n in names if n != "::"], [n for n in names if n != "::"]
        )
        require(not bound.keys() & set(params), "captured_argument")
    return params, subject, arms


def _plug(lib, block, axis, relation, data, partial, focus):
    """A universal extension is plugging a value into the same field."""

    def parse(text):
        m = re.fullmatch(rf"forall \(({_ID}) : ({_ID})\), (.+) == (.+)", text)
        require(m, "unsupported_extension")
        hole, sort, lhs, rhs = m.groups()
        require(
            sort == block["sort"]
            and hole not in {data, partial, *focus} | lib.context.names,
            "captured_hole",
        )
        op, args = qcp.call(lhs)
        fold, (p, value) = qcp.call(rhs)
        ctor, items = qcp.call(value)
        require(
            args == [data, hole]
            and p == partial
            and ctor == block["constructor"]
            and items == [x or hole for x in focus],
            "nonmatching_hole",
        )
        return op, fold

    op, fold = parse(relation)
    (param,), subject, arms = _signature(lib, op)
    tag, empty = block["constructor"], block["empty"]
    (names, leaf) = arms[empty]
    fields, step = arms[tag]
    require(
        subject == param
        and arms.keys() == {tag, empty}
        and not names
        and len(fields) == len(focus),
        "open_extension",
    )
    a, identity = leaf.removeprefix("fun ").split(" => ")
    b, expr = step.removeprefix("fun ").split(" => ")
    require(
        leaf.startswith("fun ")
        and step.startswith("fun ")
        and a == identity
        and re.fullmatch(_ID, a)
        and re.fullmatch(_ID, b)
        and b not in {param, *fields}
        and a != param,
        "shifted_hole",
    )
    contents = fields.copy()
    contents[axis] = f"({op} {fields[axis]} {b})"
    require(_parts(expr) == [tag, *contents], "not_extension")
    (stack, x), subject, arms = _signature(lib, fold)
    require(stack == subject and arms.pop("nil") == ([], x), "not_plug")
    for frame, (names, expr) in arms.items():
        args, tail = _split(names, len(focus) - 1)
        f, t, inner = _parts(expr)
        made, *vals = _parts(inner)
        if (
            f == fold
            and t == tail
            and made == tag
            and vals[axis] == x
            and Counter(vals) == Counter([x, *args])
        ):
            return frame, [None if v == x else args.index(v) for v in vals], [op, fold]
    raise ValueError("no_plug_rule")


def _selectors(lib, block, axis, relations, data, partial, focus):
    """A record returns exposed fields and a stack built by snoc."""
    fields = {}
    functions = set()
    for expr in relations:
        lhs, rhs = expr.split(" == ")
        selector, (call,) = qcp.call(lhs)
        op, args = qcp.call(call)
        require(args == data and rhs not in fields, "changed_input")
        fields[rhs] = selector
        functions.add(op)
    (op,) = functions
    params, subject, arms = _signature(lib, op)
    tag, empty = block["constructor"], block["empty"]
    require(
        params[axis] == subject
        and len(params) == len(data)
        and arms.keys() == {tag, empty}
        and fields.keys() == {partial, *[x for x in focus if x]},
        "wrong_projection",
    )
    record = lib.context.pure[op].partition(":=")[0].split(":")[-1].strip()
    product = _Measure(lib).sort(record)
    scope, _ = product.split(".")

    def components(body):
        require(body.startswith("{|") and body.endswith("|}"), "unknown_projection")
        items = [p.strip().split(" := ") for p in body[2:-2].strip(" ;").split(";")]
        require(
            len(items) == len(dict(items))
            and set(dict(items)) == {scope + "." + k for k in fields.values()}
            and len(set(fields.values())) == len(fields),
            "bad_record",
        )
        d = dict(items)
        return {x: d[scope + "." + sel] for x, sel in fields.items()}

    names, leaf = arms[empty]
    values = components(leaf)
    require(
        not names
        and values[partial] == "nil"
        and all(values[x] == params[i] for i, x in enumerate(focus) if x),
        "nonterminal_case",
    )
    args, step = arms[tag]
    binding, body = step.split(" in ", 1)
    tmp, call = binding.removeprefix("let ").split(" := ")
    vals = components(body)
    require(
        binding.startswith("let ")
        and re.fullmatch(_ID, tmp)
        and tmp not in {*params, *args}
        and _parts(call) == [op, *args]
        and len(args) == len(params)
        and all(vals[x] == f"{tmp}.({fields[x]})" for x in focus if x),
        "not_focus_step",
    )
    frames, plus, term = _parts(vals[partial])
    frame, *others, op_, nil = _parts(term)
    require(
        frames == f"{tmp}.({fields[partial]})"
        and plus == "++"
        and op_ == "::"
        and nil == "nil"
        and Counter(others) == Counter(params[:axis] + params[axis + 1 :]),
        "not_frame_push",
    )
    return frame, [None if x == subject else others.index(x) for x in params], [op]


def _node(branch, lib, block, slot, mode, ctx, types, pre=False):
    pred = block["predicate"]
    stores = []
    calls = []
    for atom, op, args in branch.calls():
        if op == "store":
            addr, v, ty = qcp.call(_fields(atom, lib.layout))[1]
            stores.append((addr, v, qcp.scalar_type(ty)))
        elif op != ctx:
            require(op == pred and len(args) == 2, "unexpected_call")
            calls.append(args)
    root = slot
    names = []
    if mode:
        ((_, root, _),) = [s for s in stores if s[0] == slot and s[2] == "ptr"]
        names.append((root, "Z"))
        stores.remove((slot, root, "ptr"))
    goals = list(branch.facts)
    goals.remove(root + " != 0")
    table = {}
    clear = []
    link = {v: int(i) for i, v in block["links"].items()}
    for off, kind, value in block["fields"]:
        key = f"({root} + {off})"
        ((_, local, _),) = [s for s in stores if s[0] == key and s[2] == kind]
        stores.remove((key, local, kind))
        names.append((local, "Z"))
        if kind == "i32":
            index = int(value.removeprefix("field"))
            table[index] = local
        else:
            index = link[value]
            if not pre and local + " == 0" in goals:
                goals.remove(local + " == 0")
                table[index] = None
                clear.append(index)
            else:
                ((_, child),) = [a for a in calls if a[0] == local]
                calls.remove((local, child))
                table[index] = child
                names.append((child, block["sort"]))
    require(
        not calls
        and not stores
        and len(clear) == int(not pre)
        and len(dict(names)) == len(names)
        and dict(names) == types,
        "ambiguous_focus",
    )
    values = [table[i] for i in range(len(table))]
    return values, goals, clear


def focus(c, rules):
    from .contract_query import _checked_symbol, _validate_names

    require(
        not c.get("globals")
        and not c["type_parameters"]
        and rules.context[0]
        and c.get("heap_mode", "exact") == "exact"
        and c["return_type"] != "void"
        and c["result"] == c["return_binder"]["symbol"]
        and c["return_binder"]["type"] == "Z"
        and c["return_layout"]["kind"] == "pointer"
        and memory_profile(
            {
                k: rules.layout[k]
                for k in ("architecture_bits", "memory_rules", "byte_order")
            }
        )
        == 32,
        "unresolved_focus_scope",
    )
    _validate_names(c)
    (arg,), (entry,), (out,) = c["args"], c["require"], c["ensure"]
    ptr, ret = arg["symbol"], c["result"]
    require(
        arg["layout"] == c["return_layout"] and arg["type"] == "Z", "changed_root_type"
    )
    pre, post = checked_branch(entry), checked_branch(out)
    binders = [arg, c["return_binder"], *entry["exists"], *c["with"], *out["exists"]]
    names = {_checked_symbol(x["symbol"]) for x in binders}
    require(
        len(names) == len(binders) and not re.search(rf"\b{ret}\b", entry["text"]),
        "conflicting_name",
    )
    receipt = {}
    checked_layout(rules.layout, receipt)
    lib = _Reducer(*rules.context[:3], rules.layout, receipt)
    (pred,) = {op for _, op, _ in pre.calls() if op != "store"}
    require(not names & lib.context.names, "operator_collision")
    info = layout(lib, pred)
    require(
        not info["attributes"]
        and len(info["fields"]) == len(lib.types[info["sort"]][info["constructor"]]),
        "inherited_or_repeated_field",
    )
    info["predicate"] = pred
    ((_, ctx, (slot, base, partial)),) = [
        a for a in post.calls() if a[1] not in {pred, "store"}
    ]
    require(slot == ret and base == ptr, "wrong_context_root")
    mode = any(op == "store" and args[0] == ret for _, op, args in post.calls())
    inp = {x["symbol"]: x["type"] for x in entry["exists"] + c["with"]}
    after = {x["symbol"]: x["type"] for x in out["exists"]}
    require(after.pop(partial) == lib.defs[ctx].args[-1][1], "incorrect_frame_type")
    focus, goals, (axis,) = _node(post, lib, info, ret, mode, ctx, after)
    if mode:
        data, _, _ = _node(pre, lib, info, ptr, True, None, inp, True)
        formulas = [x for x in goals if re.match(rf"{_ID}\(", x)]
        tag, order, ops = _selectors(lib, info, axis, formulas, data, partial, focus)
    else:
        ((_, _, (address, data)),) = pre.calls()
        require(
            address == ptr
            and inp == {data: info["sort"]}
            and ptr + " != 0" in pre.facts,
            "possibly_null_input",
        )
        (relation,) = formulas = [x for x in goals if x.startswith("forall ")]
        tag, order, ops = _plug(lib, info, axis, relation, data, partial, focus)
    for f in formulas:
        goals.remove(f)
    _guards(goals, {v for v in focus if v and after[v] == "Z"})
    _context(lib, info, ctx, mode, tag, order)
    return dict(
        info,
        rule="inductive_transport",
        focus={
            "axis": axis,
            "frame": tag,
            "context": ctx,
            "incoming_slot": mode,
            "operations": ops,
            "order": order,
        },
        layout=receipt["address_interpretation"]["generated_layout_sha256"],
        definitions=receipt["definitions"],
    )
