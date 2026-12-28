"""A compact countermodel for contracts requiring unbounded resource growth.

Construct one legal, maximally packed input, then bound the size of
*every* possible exit from below. No finite unfolding depth enters either
argument. All addresses below are mathematical integers in the imported
32-bit QCP memory model, including addresses of fields.
"""

import itertools
import re
from collections import defaultdict

import z3

from . import qcp_import as qcp
from .auto_definitions import require, unparen
from .contract_branch import checked_branch
from .contract_folds import Folds
from .contract_library import checked_layout
from .contract_rethread import _bag, _context, _Open, _plan, _Rows, _slot, _Use
from .contract_terms import Terms
from .heap_encoding import Expressions, memory_profile, type_info

_BITS = 32
_WORD = 4


def _holds(facts, values):
    """Check closed scalar guards at the proposed payload or input."""
    parser = Expressions()
    env = {k: z3.IntVal(v) for k, v in values.items()}
    for fact in facts:
        if not re.fullmatch(r"[\w <>!=()+*\-]+", fact):
            return False
        goal = parser.parse(fact, env)
        if parser.variables or not z3.is_true(z3.simplify(goal)):
            return False
    return True


def _block(fields):
    """A contiguous interval of aligned words, based at a nonzero root."""
    width = 0
    for offset, kind, _ in sorted(fields):
        ty = type_info(kind, _BITS)
        require(
            ty.size == ty.alignment == _WORD and offset == width,
            "noncontiguous_resource",
        )
        width += ty.size
    require(width, "missing_resource")
    return width


def _pack(width, frame, increment):
    # Choose 4 as the first base. Zero is legal for some stores, so each
    # output block must separately be shown to exclude the first word.
    usable = (1 << _BITS) - _WORD
    n = (usable - frame) // width
    used = frame + n * width
    demand = frame + (n + increment) * width
    require(n > 0 and used <= usable < demand, "insufficient_growth")
    return {
        "capacity_bytes": usable,
        "initial_bytes": used,
        "exit_bytes_at_least": demand,
        "first": _WORD + frame,
        "stride": width,
        "count": n,
        "growth": increment,
    }


def _branch(item, ptr, symbols):
    """Expose at most one pointer indirection, under an exact local binder."""
    from .contract_query import _checked_symbol

    branch = checked_branch(item)
    require(
        all(d["type"] == "Z" for d in item["exists"])
        and not symbols.intersection(branch.names)
        and not {"app", "rev", "cons", "nil", "Z_1", "Z"}.intersection(branch.names),
        "unresolved_local",
    )
    calls = list(branch.calls())
    stores = [x for x in calls if x[1] == "store"]
    if stores:
        (hidden,) = branch.names
        require(
            len(stores) == 1 and stores[0][2] == (ptr, _checked_symbol(hidden), "PTR"),
            "unknown_header",
        )
        calls.remove(stores[0])
    else:
        require(not branch.names, "extraneous_local")
        hidden = ptr
    ((_, name, params),) = calls
    require(name not in symbols | {hidden}, "operator_shadowing")
    return branch.facts, name, params, hidden, bool(stores)


def _frame(lib, name, step, indirect):
    """Open a nonrecursive separating context, retaining its exact stores.

    _context established that the structural parts partition the input.
    Fresh output attributes are independent; set all other unforced
    existential variables to zero. A nonzero guard on a frame variable
    must correspond to a whole packed block rooted at that variable.
    """
    d = lib.defs[name]
    if d.recursive:
        require(step.outputs == (0,), "open_attributes")
        return (
            [{"base": _WORD, "fields": [[0, "ptr", "arg0"]]}] if indirect else []
        ), []
    require(not indirect, "double_header")
    red = _Open(lib.defs, lib.layout, d.visible)
    red.field_notation = d.field_notation
    red.list_scope = name in lib.list_scope
    (row,) = red.formula(d.body, {d.args[0][0]: "arg0", d.args[1][0]: ("input",)}, 0)
    require(row.exact, "open_context")
    blocks = defaultdict(list)
    calls = []
    outputs = set()
    for atom in row.cells:
        if isinstance(atom, _Use):
            args = [unparen(a) if isinstance(a, str) else list(a) for a in atom.values]
            outputs.update(args[i] for i in step.outputs)
            calls.append(args)
            continue
        op, (address, value, ctype) = qcp.call(atom)
        m = re.fullmatch(r"\((\w+)\) \+ (\d+)", unparen(address))
        require(op == "store" and m, "unresolved_slot")
        base, offset = m.groups()
        kind, value = qcp.scalar_type(ctype), unparen(value)
        require(value == "0" or value in row.exists, "unresolved_frame_payload")
        blocks[base].append([int(offset), kind, value])
    guards = [g for g in row.pure if isinstance(g, str)]
    require(
        "arg0" in blocks
        and blocks.keys() - {"arg0"} <= set(row.exists) - outputs
        and sorted(guards) == sorted(f"({x}) != 0" for x in blocks if x != "arg0"),
        "unverified_frame_guard",
    )
    frame = []
    addr = _WORD
    for root in ["arg0", *sorted(blocks.keys() - {"arg0"})]:
        fields = blocks[root]
        for _, kind, value in fields:
            if value in blocks or value in outputs:
                require(kind == "ptr", "narrow_attribute")
        frame.append({"base": addr, "root": root, "fields": fields})
        addr += _block(fields)
    return frame, calls


def _linear(rules, predicate, ptr, args, hidden, indirect, data, exits, scalars):
    lib = rules.library()
    require(
        lib.list_notation
        and predicate in lib.visible
        and [ty for _, ty in lib.defs[predicate].args] == ["Z", "list Z"]
        and args == (hidden, data)
        and not ({"app", "rev", "nil", "cons"} & set(lib.defs)),
        "ambiguous_sequence_context",
    )
    context = _context(lib, predicate)
    step = _plan(lib, context.constructor)
    # _plan checks the nil equations and the attribute flow through the
    # unique recursive call. Require a nonzero guard (not merely a store).
    rows = _Rows(lib, context.constructor).infer()
    (root,) = {
        _slot(qcp.call(atom)[1][0])[0]
        for atom in rows.step.cells
        if isinstance(atom, str)
    }
    require(rows.step.pure == [f"({root}) != 0"], "nullable_step")
    frame, calls = _frame(lib, predicate, step, indirect)
    increments = []
    for _, name, params, base, cell in exits:
        require(
            name == predicate
            and cell == indirect
            and len(params) == 2
            and params[0] == base,
            "changed_frame",
        )
        counts = _bag(params[1], {data}, scalars)
        require(counts[data] >= 1, "missing_input")
        increments.append(counts.total() - 1)
    size = _block(step.fields)
    packed = _pack(size, sum(_block(b["fields"]) for b in frame), min(increments))
    return {
        **packed,
        "predicate": predicate,
        "constructor": step.constructor,
        "args": {ptr: _WORD, **dict.fromkeys(sorted(scalars), 0)},
        "values": {data: {"repeat": 0, "length": packed["count"]}},
        "blocks": frame,
        "calls": calls,
        "active_part": 0,
        "fields": [list(t) for t in step.fields],
        "outputs": list(step.outputs),
        "base": rows.base.pure,
        "step": rows.step.pure,
        "child": [
            unparen(t) if isinstance(t, str) else "tail"
            for call in rows.step.cells
            if not isinstance(call, str)
            for t in call.values
        ],
    }


class _Growth(Folds):
    """Suspend only the original fold on the opaque active subterm.

    Other children are closed nullary values. If evaluation asks to
    inspect either opaque term, the ordinary fold interpreter declines.
    """

    def _call(self, name, args, depth):
        if name == self.name and args == self.prefix + [self.tail]:
            return self.ih
        return super()._call(name, args, depth)

    def rank(self, v, depth=0):
        # Shared subterms can denote exponentially many output occurrences.
        # Bound inspection of the one-step transfer, never the input depth.
        self._budget(depth)
        if v is self.ih:
            return 0, 1
        require(isinstance(v, dict), "open_fold_result")
        if v["ctor"] == self.empty:
            return 0, 0
        require(v["ctor"] == self.node, "unexpected_fold_result")
        units, holes = 1, 0
        for i in self.children:
            n, h = self.rank(v["args"][i], depth + 1)
            units += n
            holes += h
        return units, holes

    def derive(self, fn, prefix, empty, node, children, step, active):
        self.name, self.prefix, self.tail, self.ih = fn, prefix, object(), object()
        self.empty, self.node, self.children = empty, node, children
        self.steps = 0
        leaf = {"ctor": empty, "args": []}
        base, n = self.rank(self._call(fn, prefix + [leaf], 0))
        require(n == 0 and base > 0, "no_base_growth")
        fields = [
            self.tail if i == active else leaf if i in children else 0
            for i in range(len(step))
        ]
        local, holes = self.rank(
            self._call(fn, prefix + [{"ctor": node, "args": fields}], 0)
        )
        require(holes >= 1 and local >= 1, "no_step_growth")
        return {
            "operation": fn,
            "base": base,
            "local": local,
            "recursive_results": holes,
        }


def _inductive(
    rules, name, ptr, args, hidden, indirect, data, sort, exits, scalars, result, facts
):
    """Search for a rank-increasing fold on a repeated constructor.

    Choose one recursive field to continue at each depth and fill every
    other field with zero or the nullary constructor. The physical clause
    must store exactly one complete block per non-nullary constructor,
    including all children once. The exit fold may redistribute children.
    """
    from .contract_constructors import _Reducer
    from .contract_relations import Field

    lib = _Reducer(*rules.context[:3], rules.layout, rules.context[-1])
    require(name in lib.visible and lib.defs[name].recursive, "invisible_fold")
    typ = [t for _, t in lib.defs[name].args]
    require(
        typ == ["Z"] * (len(typ) - 1) + [sort]
        and len(typ) >= 2
        and args == (hidden, *["0"] * (len(typ) - 2), data),
        "unresolved_attributes",
    )
    kinds = lib.types[sort]
    (empty,) = [k for k, v in kinds.items() if not v]
    (node,) = [k for k in kinds if k != empty]
    step = kinds[node]
    children = [i for i, t in enumerate(step) if t == sort]
    require(children and set(step) <= {sort, "Z"}, "unresolved_constructor")

    def suspend(fn, actual):
        if any(isinstance(a, Field) for a in actual):
            require(fn == name and len(actual) == len(typ), "unrelated_child")
            return _Use(name, tuple(actual))

    lib.observe_call = suspend
    params = [f"arg{i}" for i in range(len(typ) - 1)]

    def open_row(tag):
        fields = [
            Field(t, i) if t == sort else f"field{i}" for i, t in enumerate(kinds[tag])
        ]
        (row,) = lib.apply(name, params + [{"ctor": tag, "args": fields}], True, 1)
        require(row.exact, "partial_predicate_row")
        return row

    base = open_row(empty)
    require(
        not base.cells and not base.exists and base.pure == ["(arg0) == 0"],
        "nonempty_leaf",
    )
    row = open_row(node)
    numbers = {f"field{i}" for i, t in enumerate(step) if t == "Z"}
    require(
        "(arg0) != 0" in row.pure
        and _holds(
            [g for g in row.pure if g != "(arg0) != 0"], dict.fromkeys(numbers, 0)
        ),
        "unproved_guard",
    )
    links = {}
    inherited = {}
    cells = []
    for a in row.cells:
        if isinstance(a, _Use):
            link, *rest, child = a.values
            require(
                all(isinstance(x, str) for x in (link, *rest)), "nonscalar_attribute"
            )
            key = unparen(link)
            require(
                isinstance(child, Field)
                and child.sort == sort
                and child.index not in links
                and key in row.exists
                and key not in links.values()
                and all(unparen(x) in set(params) | {"0"} for x in rest),
                "shared_link",
            )
            inherited[str(child.index)] = [unparen(x) for x in rest]
            links[child.index] = key
            continue
        op, (addr, value, ctype) = qcp.call(a)
        root, offset = _slot(addr)
        kind, value = qcp.scalar_type(ctype), unparen(value)
        require(
            op == "store"
            and root == "arg0"
            and (
                value in numbers | {"0"}
                or kind == "ptr"
                and value in set(row.exists) | set(params)
            ),
            "unverified_store",
        )
        cells.append([offset, kind, value])
    require(set(children) == links.keys(), "missing_child")
    width = _block(cells)
    transforms = []
    for _, pred, terms, base_ptr, cell in exits:
        require(
            pred == name
            and cell == indirect
            and terms[:-1] == (base_ptr if indirect else result, *args[1:-1]),
            "frame_mismatch",
        )
        fn, operands = qcp.call(terms[-1])
        require(
            fn in lib.context.exported
            and fn in lib.context.pure
            and fn not in scalars | {data, ptr, result, base_ptr}
            and lib.context.pure[fn].startswith("Fixpoint ")
            and operands[-1] == data
            and set(operands[:-1]) <= scalars,
            "unsupported_fold",
        )
        transforms.append((fn, operands[:-1]))
    require(len(scalars) <= 4, "scalar_budget")
    f = lib.folds
    growth = _Growth(f.commands, lib.context.signatures, f.sections, f.comparisons)
    for bits in itertools.product((0, 1), repeat=len(scalars)):
        values = dict(zip(sorted(scalars), bits, strict=True))
        if not _holds(facts, values):
            continue
        for active in children:
            try:
                proof = [
                    growth.derive(
                        fn,
                        [values[k] for k in inputs],
                        empty,
                        node,
                        children,
                        step,
                        active,
                    )
                    for fn, inputs in transforms
                ]
            except (ValueError, TypeError, IndexError, KeyError):
                continue
            packed = _pack(
                width, _WORD if indirect else 0, min(p["base"] for p in proof)
            )
            return {
                **packed,
                "predicate": name,
                "constructor": node,
                "args": {ptr: _WORD, **values},
                "values": {
                    data: {
                        "repeat": node,
                        "length": packed["count"],
                        "active": active,
                        "leaf": empty,
                        "scalar": 0,
                    }
                },
                "fields": cells,
                "links": {str(k): v for k, v in links.items()},
                "inherited": inherited,
                "exit_folds": proof,
                "base": base.pure,
                "step": row.pure,
            }
    raise ValueError("no_rank_increase")


def _refute(contract, rules):
    from .contract_query import _checked_symbol, _type, _validate_names

    require(
        not contract.get("globals")
        and not contract["type_parameters"]
        and contract.get("heap_mode", "exact") == "exact"
        and contract["ensure"]
        and rules.context[0]
        and rules.layout["architecture_bits"] == _BITS,
        "unsupported_capacity_scope",
    )
    (item,), (ghost,) = contract["require"], contract["with"]
    (pointer,) = [d for d in contract["args"] if d["layout"]["kind"] == "pointer"]
    ptr = pointer["symbol"]
    scalars = {
        d["symbol"]
        for d in contract["args"]
        if d["layout"] == {"kind": "basic", "name": "int"}
    }
    require(
        len(scalars) + 1 == len(contract["args"])
        and all(d["type"] == "Z" for d in contract["args"]),
        "unsupported_parameter",
    )
    symbols = {_checked_symbol(d["symbol"]) for d in contract["args"] + [ghost]}
    require(
        len(symbols) == len(contract["args"]) + 1
        and not symbols.intersection({"nil", "app", "cons", "rev"}),
        "shadowed_parameter",
    )
    _validate_names(contract)
    layout = rules.layout
    memory_profile(
        {k: layout[k] for k in ("architecture_bits", "memory_rules", "byte_order")}
    )
    record = {}
    checked_layout(layout, record)
    rules = Terms(layout, *rules.context[:3], record)
    result = contract["result"]
    if result:
        require(
            result not in symbols
            and _checked_symbol(result) == contract["return_binder"]["symbol"]
            and contract["return_layout"]["kind"] == "pointer",
            "result_shadow",
        )
        symbols.add(result)
    facts, name, args, hidden, indirect = _branch(item, ptr, symbols)
    exits = [_branch(x, ptr, symbols) for x in contract["ensure"]]
    ty = _type(ghost)
    if ty == "list Z":
        require(
            _holds(facts, dict.fromkeys(scalars, 0))
            and contract["return_type"] == "void"
            and not result,
            "unsupported_domain",
        )
        witness = _linear(
            rules, name, ptr, args, hidden, indirect, ghost["symbol"], exits, scalars
        )
    else:
        require(indirect or result, "unresolved_exit_root")
        witness = _inductive(
            rules,
            name,
            ptr,
            args,
            hidden,
            indirect,
            ghost["symbol"],
            ty,
            exits,
            scalars,
            result,
            facts,
        )
    return {
        "rule": "capacity",
        "input": witness,
        "layout": record["address_interpretation"]["generated_layout_sha256"],
        "definitions": record["definitions"],
    }


def refute(contract, rules):
    """Unbound declarations only. A failed construction entails nothing."""
    try:
        return _refute(contract, rules)
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        StopIteration,
        OSError,
        RecursionError,
        z3.Z3Exception,
    ):
        return None
