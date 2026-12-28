"""Synthesize recursive outputs by reusing constructor footprints.

An accepted step owns a fixed collection of cells relative to a root,
carries one payload, and passes one suffix to a child. Pointer parameters
are partitioned into inherited and synthesized attributes. This gives a
construction for *any* payload order on the same available footprints.
"""

import itertools
import re
from collections import Counter
from dataclasses import dataclass

import z3

from . import auto_definitions as defs
from . import qcp_import as qcp
from .auto_definitions import require, unparen
from .contract_bounds import NeedsLength
from .contract_folds import _match, _parts
from .contract_invariants import _Call, _Fold
from .finite_qcp_terms import normalize_builtin_type_arguments
from .heap_encoding import Expressions, Unsupported, boolean, type_info


@dataclass(frozen=True)
class _Plan:
    parameter: int
    outputs: tuple
    payload: str
    fields: tuple
    constructor: str


class _Rows(_Fold):
    def clauses(self, text, env):
        (row,) = self.formula(text, env, 0)
        require(row.exact, "inexact_fold")
        return row


def _slot(text):
    """A field address is a formal parameter plus a layout constant."""
    text = unparen(text)
    m = re.fullmatch(r"\((arg\d+)\) \+ (\d+)", text)
    if m:
        return m[1], int(m[2])
    require(re.fullmatch(r"arg\d+", text), "computed_root")
    return text, 0


def _attributes(row, root, params, child, pointers):
    # Bound the number of partitions without bounding sequence length.
    require(len(params) <= 7, "attribute_budget")
    for bits in itertools.product((False, True), repeat=len(params)):
        out = {x for x, b in zip(params, bits, strict=True) if b}
        if root not in out:
            continue
        inherited = (set(params) - out) | {"0"}
        # Every equation of the empty constructor must have a distinct
        # synthesized left side and an available inherited value.
        assigned = set()
        for fact in row.pure:
            a, b = map(unparen, fact.split(" == "))
            if b in out:
                a, b = b, a
            if a not in out - assigned or b not in inherited:
                break
            assigned.add(a)
        else:
            # First choose the current root. Next compute child inputs from
            # it and the inherited values. Child outputs bind fresh variables
            # or determine synthesized parent slots by identity.
            if any(child[x] not in inherited | {root} for x in set(params) - out):
                continue
            if child[root] not in pointers or any(child[x] != x for x in out - {root}):
                continue
            return tuple(i for x, i in params.items() if x in out)
    raise Unsupported("no_attribute_partition")


def _plan(lib, name):
    d = lib.defs[name]
    require(
        d.recursive and [t for _, t in d.args if t != "Z"] == ["list Z"],
        "nonlinear_signature",
    )
    summary = _Rows(lib, name).infer()
    base, step = summary.base, summary.step
    require(not base.cells and not base.exists, "nonempty_base")
    (call,) = [c for c in step.cells if isinstance(c, _Call)]
    data = set()
    fields = []
    roots = set()
    for cell in step.cells:
        if cell is call:
            continue
        op, (address, value, ctype) = qcp.call(cell)
        require(op == "store", "inexact_step_cell")
        root, offset = _slot(address)
        roots.add(root)
        value = unparen(value)
        ty = qcp.scalar_type(ctype)
        type_info(ty, 32)
        fields.append((offset, ty, value))
        if value == "head":
            data.add(ty)
        else:
            require(
                ty == "ptr"
                and (
                    value in set(step.exists) | {"0"} or re.fullmatch(r"arg\d+", value)
                ),
                "dependent_store",
            )
    (payload,) = data
    (root,) = roots
    require(any(i == 0 for i, _, _ in fields), "unbounded_root")
    require(all(g == f"({root}) != 0" for g in step.pure), "dynamic_step_guard")
    params = {f"arg{i}": i for i, (_, t) in enumerate(d.args) if t == "Z"}
    child = {x: unparen(call.values[i]) for x, i in params.items()}
    outputs = _attributes(base, root, params, child, set(step.exists))
    return _Plan(summary.parameter, outputs, payload, tuple(fields), name)


@dataclass(frozen=True)
class _Use:
    name: str
    values: tuple


class _Open(defs.Reduction):
    """Inspect one nonrecursive context, suspending structural calls.

    Tuple elements here are sequence variables. Only concatenation and
    reversal may inspect them. A split equality is retained separately.
    """

    def formula(self, text, env, depth, lists=frozenset()):
        if lists:
            env = env | {n: (self.fresh(),) for n in sorted(lists)}
        return super().formula(text, env, depth)

    def term(self, text, env, depth):
        self.budget(depth)
        t = unparen(text)
        if t in env or t.startswith("&(") or t == "0":
            return super().term(t, env, depth)
        if self.list_scope:
            pair = defs.split_operator(t, "++")
            if pair:
                a, b = (self.term(x, env, depth + 1) for x in pair)
                require(isinstance(a, tuple) and isinstance(b, tuple), "non_sequence")
                return a + b
            if t.startswith("rev ") and "rev" not in env:
                xs = self.term(t[4:], env, depth + 1)
                require(isinstance(xs, tuple), "non_sequence")
                return xs[::-1]
        raise Unsupported("non_structural_term")

    def prop(self, text, env, depth):
        pair = defs.split_operator(unparen(text), "=")
        if pair:
            a, b = (self.term(x, env, depth + 1) for x in pair)
            require(isinstance(a, tuple) and isinstance(b, tuple), "non_sequence_split")
            return (a, b)
        # Sequence tokens denote arbitrary segments. In particular, comparing
        # the tokens as singleton lists cannot establish segment disequality.
        fixed = {k: v for k, v in env.items() if isinstance(v, str)}
        return super().prop(text, fixed, depth)

    def apply(self, name, values, spatial, depth):
        d = self.defs[name]
        require(
            name in self.visible
            and d.recursive
            and spatial
            and len(values) == len(d.args),
            "nonstructural_context",
        )
        return [defs.Branch([], [_Use(name, tuple(values))], [], True)]


def _context(lib, name):
    """Lift the construction through an existential separating context.

    Keep all header locations and all ordinary variables unchanged. Only
    independent fresh output parameters in pointer contents can change.
    """
    d = lib.defs[name]
    if d.recursive:
        return _plan(lib, name)
    require(
        d.result == "Assertion" and [t for _, t in d.args if t != "Z"] == ["list Z"],
        "nonstructural_context",
    )
    (index,) = [i for i, (_, t) in enumerate(d.args) if t == "list Z"]
    red = _Open(lib.defs, lib.layout, d.visible)
    red.field_notation = d.field_notation
    red.list_scope = name in lib.list_scope
    env = {
        x: ("input",) if i == index else f"arg{i}" for i, (x, _) in enumerate(d.args)
    }
    (row,) = red.formula(d.body, env, 0)
    require(row.exact, "inexact_context")
    calls = [c for c in row.cells if isinstance(c, _Use)]
    (inner,) = {c.name for c in calls}
    plan = _plan(lib, inner)
    outputs = set()
    inherited = set()
    parts = []
    for call in calls:
        for i, v in enumerate(call.values):
            if i == plan.parameter:
                require(isinstance(v, tuple) and len(v) == 1, "nonlinear_part")
                parts.append(v[0])
            elif not isinstance(v, str):
                raise Unsupported("non_scalar_attribute")
            elif i in plan.outputs:
                key = unparen(v)
                require(key in row.exists and key not in outputs, "shared_attribute")
                outputs.add(key)
            else:
                inherited.add(unparen(v))
    # The whole sequence, or one ordered partition with arbitrary empty
    # pieces. Choose the entire target in one part, reversing if necessary.
    guards = [f for f in row.pure if isinstance(f, tuple)]
    if guards:
        ((lhs, rhs),) = guards
        if rhs == ("input",):
            lhs, rhs = rhs, lhs
        require(
            lhs == ("input",)
            and "input" not in parts
            and len(set(parts)) == len(parts)
            and Counter(parts) == Counter(rhs),
            "incomplete_partition",
        )
    else:
        require(parts == ["input"], "unknown_split")
    typed = {"0"}
    for c in row.cells:
        if isinstance(c, _Use):
            continue
        op, (addr, value, kind) = qcp.call(c)
        require(
            op == "store" and not outputs.intersection(re.findall(defs.ID, addr)),
            "moving_frame",
        )
        if outputs.intersection(re.findall(defs.ID, value)):
            require(
                qcp.scalar_type(kind) == "ptr" and unparen(value) in outputs,
                "computed_output",
            )
        elif qcp.scalar_type(kind) == "ptr":
            typed.add(unparen(value))
    require(inherited <= typed - outputs, "unknown_inherited_range")
    require(
        all(
            not outputs.intersection(re.findall(defs.ID, g))
            for g in row.pure
            if isinstance(g, str)
        ),
        "moving_guard",
    )
    return _Plan(index, (), plan.payload, plan.fields, inner)


def _empty(lib, name, args, result):
    """A closed empty footprint can be added alongside any existing heap."""
    require(
        name in lib.visible and result in args and set(args) <= {result, "0"},
        "open_base",
    )
    depths = {}
    for _ in range(8):
        red = lib.branch(depths)
        try:
            branches = red.apply(name, ["0"] * len(args), True, 0)
        except NeedsLength as e:
            depths[e.key] = 0
            continue
        for b in branches:
            if not b.exact or b.cells:
                continue
            expr = Expressions()
            s = z3.Solver()
            s.set(timeout=100)
            s.add([boolean(expr.parse(g)) for g in b.pure])
            if expr.variables.keys() <= set(b.exists) and s.check() == z3.sat:
                return {"empty": name, "return": 0}
        break
    raise Unsupported("open_base")


def _bag(text, lists, scalars):
    """Linear sequence supports, keeping multiplicity even for aliases."""
    if text in lists:
        return Counter([text])
    op, (ty, *args) = qcp.call(normalize_builtin_type_arguments(text))
    require(ty == "Z_1", "sequence_type")
    if op == "nil" and not args:
        return Counter()
    if op == "cons" and len(args) == 2 and args[0] in scalars:
        return Counter([args[0]]) + _bag(args[1], lists, scalars)
    if op == "rev" and len(args) == 1:
        return _bag(args[0], lists, scalars)
    if op == "app" and len(args) == 2:
        return _bag(args[0], lists, scalars) + _bag(args[1], lists, scalars)
    raise Unsupported("unknown_sequence_transformation")


def _fold_demand(lib, expr, lists, scalars):
    """Prove bag(F(xs, k)) = bag(xs) + bag(F([], k)) by induction.

    The nil arm determines the resource demand of the scalar parameters.
    Every conditional alternative must establish the same transfer.
    """
    name, actual = qcp.call(expr)
    require(name in lib.list_scope and name in lib.visible, "opaque_transform")
    d = lib.defs[name]
    formal = [x for x, _ in d.args]
    require(
        d.recursive
        and d.result == "list Z"
        and name not in formal
        and [t for _, t in d.args if t != "Z"] == ["list Z"],
        "nonstructural_transform",
    )
    key, ((nil, base), (pattern, step)) = _match(d.body)
    head, tail = pattern.split(" :: ")
    require(
        dict(d.args)[key] == "list Z"
        and nil == "nil"
        and all(re.fullmatch(r"[A-Za-z_]\w*'*", x) and x != "_" for x in (head, tail))
        and len(set(formal + [head, tail, name])) == len(formal) + 3,
        "ambiguous_transform",
    )
    args = dict(zip(formal, actual, strict=True))
    params = set(formal) - {key}
    require(
        args[key] in lists and all(args[x] in scalars for x in params), "open_transform"
    )
    units = Counter({head: 1, tail: 1})

    def infer(t, ih):
        t = unparen(t)
        variables = params if ih is None else params | {head}
        if t in ("[]", "nil"):
            return Counter()
        if t.startswith("[") and t.endswith("]"):
            vs = qcp.split_top(t[1:-1], ";")
            require(set(vs) <= variables, "computed_element")
            return Counter(vs)
        if t.startswith("if "):
            guard, arms = t[3:].split(" then ")
            left, right = arms.split(" else ")
            cmp = re.fullmatch(r"([\w']+) (?:<|>|<=|>=|=)\? ([\w']+)", guard)
            require(cmp and set(cmp.groups()) <= variables, "open_comparison")
            a, b = infer(left, ih), infer(right, ih)
            require(a == b, "varying_demand")
            return a
        if split := defs.split_operator(t, "::"):
            v, xs = split
            require(v in variables, "computed_element")
            return Counter([v]) + infer(xs, ih)
        if t == key:
            return Counter() if ih is None else units
        require(ih is not None, "unproved_base")
        if t == tail:
            return Counter([tail])
        require(
            _parts(t) == [name, *[tail if x == key else x for x in formal]],
            "unknown_transform",
        )
        return ih

    extra = infer(base, None)
    require(
        infer(step, extra + Counter([tail])) == extra + units, "nonlinear_transform"
    )
    return Counter(args[x] for x in extra.elements()) + Counter([args[key]])


def _loose_packets(plan, sources, layout, facts, pointers, scalars):
    """Collect disjoint full step footprints already separated at entry."""
    by_root = {}
    for _, op, args in sources:
        if op not in ("store", "has_permission"):
            continue
        address = re.fullmatch(r"&\((\w+)->(\w+)\)", args[0])
        if not address:
            continue
        root, field = address.groups()
        if root not in pointers or f"{root} != 0" not in facts:
            continue
        (offset,) = {
            f["offset"]
            for ag in layout["aggregates"]
            if ag["id"] == pointers[root]
            for f in ag["fields"]
            if f["computational"] and f["name"] == field
        }
        key = offset, qcp.scalar_type(args[-1])
        by_root.setdefault(root, {})[key] = args[1] if op == "store" else None
    for root, cells in by_root.items():
        data = set()
        for offset, ty, value in plan.fields:
            if (offset, ty) not in cells:
                break
            supplied = cells.pop((offset, ty))
            if value == "head":
                data.add(supplied)
        else:
            if len(data) == 1 and data <= scalars:
                yield root, data.pop()


def _subtract(pre, required, hidden, fresh):
    """Reserve the unchanged factors before pooling constructor footprints."""
    available = list(pre.calls())
    for call in required:
        text, op, args = call
        if not hidden.intersection(re.findall(defs.ID, text)) and call in available:
            available.remove(call)
            continue
        if op == "has_permission":
            addr, kind = args
        elif op == "store" and args[1] in fresh and args[2] == "PTR":
            addr, _, kind = args
        else:
            raise Unsupported("changed_factor")
        require(not hidden.intersection(re.findall(defs.ID, addr)), "moving_factor")
        src = next(
            (
                a
                for a in available
                if a[1] == "store" and a[2][0] == addr and a[2][2] == kind
            ),
            None,
        )
        require(src, "missing_store")
        available.remove(src)
    return available


def _transport(contract, rules, pre, post):
    from .contract_query import _range, _type

    require(
        rules.layout["architecture_bits"] == 32 and rules.context[0],
        "unsupported_layout",
    )
    ret = contract["result"]
    layout = contract["return_layout"]
    ptr = layout["kind"] == "pointer"
    declarations = contract["args"] + contract["with"]
    shared = [d["symbol"] for d in declarations + contract.get("globals", [])]
    names = shared + [*pre.names, *post.names, ret]
    require(len(set(names)) == len(names), "shadowing")
    hidden = set(pre.names) | set(post.names) | {ret}
    require(
        not ret or ret not in set(re.findall(defs.ID, pre.match.string)),
        "result_in_pre",
    )
    lib = rules.library()
    if re.search(r"\brev\s*[({]", pre.match.string + post.match.string):
        require(lib.list_notation, "ambiguous_reverse")
    remaining = Counter(post.atoms) - Counter(pre.atoms)
    if (
        ptr
        and not post.facts
        and not pre.names
        and not post.names
        and remaining.total() == 1
    ):
        (text,) = remaining
        name, args = qcp.call(text)
        if ret in args and set(args) <= {ret, "0"}:
            return _empty(lib, name, args, ret)

    (target,) = [atom for atom in post.calls() if atom[1] in lib.visible]
    _, name, args = target
    require(name in lib.defs and len(lib.defs[name].args) == len(args), "signature")
    plan = _context(lib, name)
    lists = {d["symbol"] for d in declarations if _type(d) == "list Z"}
    scalars = {d["symbol"] for d in declarations if _type(d) == "Z"}
    pointers = {
        d["symbol"]: d["layout"].get("target", {}).get("id")
        for d in contract["args"]
        if d["layout"]["kind"] == "pointer"
    }
    (item,) = [d for d in contract["ensure"] if d["text"] == post.match.string]
    generated = {d["symbol"] for d in item["exists"] if _type(d) == "Z"}
    sequences = {d["symbol"] for d in item["exists"] if _type(d) == "list Z"}
    require(generated | sequences == set(post.names), "unknown_post_binder")
    out = {args[i] for i in plan.outputs}
    require(
        len(out) == len(plan.outputs) and out == generated | ({ret} if ptr else set()),
        "fixed_output",
    )
    slot = plan.parameter
    external = args[:slot] + args[slot + 1 :]
    if plan.outputs:
        inherited = {
            x for i, x in enumerate(args) if i != slot and i not in plan.outputs
        }
        require(inherited <= pointers.keys() | {"0"}, "unbounded_inherited")
    else:
        require(set(external) <= scalars, "open_wrapper")
    frame = list(post.calls())
    frame.remove(target)
    sources = _subtract(pre, frame, hidden, out)
    stock = Counter()
    found = False
    for _, op, terms in sources:
        if op == name and len(terms) == len(args):
            if not plan.outputs and terms[:slot] + terms[slot + 1 :] != external:
                continue
            found = True
            stock.update(_bag(terms[slot], lists, scalars))
    require(found, "missing_source")
    text = args[slot]
    evidence = {
        "rethread": name,
        "plan": {
            "parameter": plan.parameter,
            "outputs": list(plan.outputs),
            "constructor": plan.constructor,
            "payload": plan.payload,
            "fields": [list(f) for f in plan.fields],
        },
    }
    need = None
    if sequences:
        require(sequences == {text} and ptr, "unbound_sequence")
        if len(post.facts) == 1 and " == " in post.facts[0]:
            lhs, rhs = post.facts[0].split(" == ")
            require(lhs == text, "open_transformation")
            need = _fold_demand(lib, rhs, lists, scalars)
            evidence["transform"] = rhs
        else:
            from .contract_synthesis import permutation

            sorting = permutation(rules, post, sequences, lists)
            require(sorting and sorting["target"] == text, "incomplete_permutation")
            text = sorting["source"]
            evidence["permutation"] = sorting
    elif contract["return_type"] != "void" and not ptr:
        (eq,) = post.facts
        lhs, rhs = eq.split(" == ")
        if rhs == ret:
            lhs, rhs = rhs, lhs
        require(lhs == ret and rhs in scalars and rhs in stock, "unbound_result")
        ty = type_info(plan.payload, 32)
        for limit in (ty.lower, ty.upper):
            require(
                z3.is_true(z3.simplify(_range(z3.IntVal(limit), layout, 32))),
                "return_range",
            )
        evidence["return"] = rhs
    else:
        require(not post.facts, "unproved_guard")
    if need is None:
        need = _bag(text, lists, scalars)
    if not need <= stock:
        packets = dict(
            _loose_packets(plan, sources, rules.layout, pre.facts, pointers, scalars)
        )
        stock.update(packets.values())
        evidence["supplement"] = packets
    require(need <= stock, "insufficient_footprints")
    return {**evidence, "available": dict(stock), "required": dict(need)}


def transport(contract, rules, pre, post):
    """Try one sufficient constructor certificate on unspecialized clauses."""
    try:
        return _transport(contract, rules, pre, post)
    except (
        Unsupported,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        StopIteration,
        RecursionError,
    ):
        return None
