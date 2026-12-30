"""Existential membership in a QCP relation without a C implementation."""

import ast
import copy
import json
import re
import subprocess
import tempfile
import time
from collections import Counter
from pathlib import Path

import z3

from . import core, qcp_import
from .contract_bounds import Bounds, Slice, scalar_guard
from .contract_branch import checked_branch, parse_branch
from .contract_domain import Fiber, any_of, check_total, transfer
from .contract_domain import solve as _solve
from .contract_footprint import compile_state, snapshot_bytes
from .contract_ir import Entry, Plan, compare, entry_witness, union, witness
from .contract_ir import Path as ExitPath
from .contract_quotient import Quotient
from .contract_terms import Terms
from .contract_values import Value
from .errors import JobError
from .finite_qcp_terms import reduce_term
from .heap_encoding import (
    CONSTANTS,
    Expressions,
    Unsupported,
    integer,
    type_info,
)


def _var(name):
    return z3.Int("var::" + name)


def _scalar_kind(layout):
    if layout["kind"] == "pointer":
        kind = "ptr"
    elif layout["kind"] == "basic":
        kind = {
            "int": "i32",
            "unsigned_int": "u32",
            "char": "i8",
            "unsigned_char": "u8",
            "short": "i16",
            "unsigned_short": "u16",
            "int64": "i64",
            "uint64": "u64",
            "bool": "bool",
        }.get(layout["name"])
    else:
        raise Unsupported("unsupported_signature:" + layout["kind"])
    return kind


def _range(value, layout, bits):
    ty = type_info(_scalar_kind(layout), bits)
    return z3.And(value >= ty.lower, value <= ty.upper)


def _snapshot(cells, layout):
    """Fix an exact logical footprint. Omission and [] differ."""
    if cells is None:
        return None
    if not isinstance(cells, list):
        raise JobError("contract memory requires a list of typed cells")
    names = {"int": "i32", "char": "i8", "short": "i16", "long long": "i64"}
    names.update({"unsigned " + k: "u" + v[1:] for k, v in names.items()})
    names["void*"] = "ptr"
    atoms = []
    for cell in cells:
        if (
            not isinstance(cell, dict)
            or cell.keys() != {"address", "type", "value"}
            or not isinstance(cell["type"], str)
            or cell["type"] not in names
        ):
            raise JobError("expected memory cell with address, C type and value")
        atoms.append({**cell, "type": names[cell["type"]]})
    return snapshot_bytes(atoms, layout["architecture_bits"])


def _entry_cells(cells, contract, layout, constraints):
    """An lvalue on an input cell also fixes the address of its global."""
    if not isinstance(cells, list):
        return cells
    result = []
    objects = {obj["name"]: obj for obj in contract.get("globals", ())}
    records = {r["id"]: r for r in layout.get("aggregates", ())}
    for cell in cells:
        if not isinstance(cell, dict) or "lvalue" not in cell:
            result.append(cell)
            continue
        path = cell["lvalue"]
        if not isinstance(path, str) or type(cell.get("address")) is not int:
            raise JobError("invalid global lvalue binding")
        name, *fields = path.split(".")
        if name not in objects:
            raise Unsupported("unresolved_global_lvalue:" + name)
        obj = objects[name]
        typ = obj["layout"]
        offset = 0
        for field in fields:
            if typ["kind"] not in {"struct", "union"} or typ["id"] not in records:
                raise Unsupported("unresolved_global_path:" + path)
            matches = [
                f
                for f in records[typ["id"]]["fields"]
                if f["name"] == field and f["computational"]
            ]
            if len(matches) != 1:
                raise Unsupported("unresolved_global_field:" + path)
            offset += matches[0]["offset"]
            typ = matches[0]["type"]
        if typ["kind"] == "pointer":
            ctype = "void*"
        elif typ["kind"] == "basic":
            ctype = typ["name"].replace("int64", "long long").replace("_", " ")
        else:
            raise Unsupported("nonscalar_global_lvalue:" + path)
        if ctype != cell.get("type"):
            raise JobError("lvalue cell type differs from the declared type")
        constraints.append(_var(obj["symbol"]) + offset == cell["address"])
        result.append({k: v for k, v in cell.items() if k != "lvalue"})
    return result


def _specialize(text, numbers):
    return re.sub(
        r"\b[A-Za-z_]\w*\b",
        lambda m: f"({numbers[m[0]]})" if m[0] in numbers else m[0],
        text,
    )


def _type(decl):
    ty = "".join(decl["type"].split())
    return "list Z" if ty == "list(Z)" else ty


def _checked_symbol(symbol):
    """Ensure that the term parser sees a binder rather than a literal."""
    if (
        not isinstance(symbol, str)
        or not re.fullmatch(r"[a-zA-Z_]\w*", symbol, re.ASCII)
        or symbol in CONSTANTS
        or symbol in {"True", "False", "true", "false", "prop_true", "prop_false"}
        or symbol.startswith(
            (
                "__fsm_",
                "qcp_free_list_",
                "qcp_bound_list_",
                "qcp_shape_cell_",
                "qcp_row_ptr_",
                "tespec_auto_local_",
            )
        )
    ):
        raise Unsupported("ambiguous_symbol:" + str(symbol))
    return symbol


def _validate_names(contract, *, entry_only=False):
    # A C constant unsupported by the QCP integer prelude can denote a user
    # declaration. Validate before computing either bound.
    unsupported = (CONSTANTS.keys() - {"INT_MIN", "INT_MAX", "UINT_MAX"}) | {
        "true",
        "false",
        "prop_true",
        "prop_false",
        "True",
        "False",
    }
    # A domain query never evaluates the postcondition. Symbols that
    # occur exclusively there cannot affect legality of the input.
    items = (
        contract["require"]
        if entry_only
        else (*contract["require"], *contract["ensure"])
    )
    for item in items:
        if re.search(r"\b_Bool\b", item["text"]):
            raise Unsupported("unsupported_boolean_storage")
        used = unsupported.intersection(re.findall(r"\b[A-Za-z_]\w*\b", item["text"]))
        if used:
            raise Unsupported("ambiguous_symbol:" + min(used))
        for local in item["exists"]:
            _checked_symbol(local["symbol"])
        for name in re.findall(r"\b(?:forall|exists) \((\w+) :", item["text"]):
            _checked_symbol(name)
    if (
        not entry_only
        and contract["result"]
        and unsupported.intersection(re.findall(r"\w+", contract["result"]))
    ):
        raise Unsupported("unverified_result_constant")


def _branch(terms, item, numbers, lists, *, entry):
    checked_branch(item)
    text = terms.lower(item, numbers, lists)
    part = parse_branch(text)
    local = {v["symbol"]: _type(v) for v in item["exists"]}
    if any(t not in ("Z", "list Z") for t in local.values()):
        raise Unsupported("unsupported_existential_type")
    # Lowering a fold can mention a coordinate just generated by the
    # shape search. Only names absent from the original clause and already
    # assigned to that same list are internal occurrences.
    shapes = qcp_import.symbolic_array_lists(
        [part.match], text, materialized=lists, original=item["text"]
    )
    bound = dict(lists)
    for name, values in shapes.items():
        if name in local:
            continue
        if name not in bound:
            raise Unsupported("unknown_array_binder:" + name)
        if bound[name] is None:
            if not entry:
                raise Unsupported("list_shape_not_fixed_at_entry:" + name)
            bound[name] = values
        elif len(bound[name]) != len(values):
            return None, bound
    finite = {k: v for k, v in bound.items() if v is not None}
    (branch,) = qcp_import.assertions(
        text, free_lists=finite, reduce_pure=terms.pure, original=item["text"]
    )
    if any(name in branch["exists"] and t != "Z" for name, t in local.items()):
        raise Unsupported("nonfinite_local_list")
    return branch, bound


def _symbols(bound):
    return {x for seq in bound.values() if seq for x in seq if x.isidentifier()}


def _bind(contract, case, bits):
    args = {v["name"]: v for v in contract["args"]}
    logic = {v["name"]: v for v in contract["with"]}
    if len(args) != len(contract["args"]) or len(logic) != len(contract["with"]):
        raise Unsupported("ambiguous_binders")
    if contract["type_parameters"] or case.types:
        raise Unsupported("polymorphic_contract")
    if case.externals:
        raise JobError("externals are not part of a contract query")
    if case.arguments.keys() - args.keys() or case.values.keys() - logic.keys():
        raise JobError("unknown argument or With variable in binding")
    constraints = []
    lists = {}
    numbers = {}
    shared = set()
    for decl in [*args.values(), *logic.values()]:
        symbol = _checked_symbol(decl["symbol"])
        name = decl["name"]
        if symbol in shared or symbol in lists:
            raise Unsupported("ambiguous_symbol:" + symbol)
        param = args.get(name) is decl
        given = case.arguments if param else case.values
        if not param and _type(decl) == "list Z":
            lists[symbol] = None
            if name in given:
                seq = given[name]
                if isinstance(seq, list) and len(seq) > 128:
                    raise Unsupported("list_budget")
                try:
                    lists[symbol] = [str(x.data) for x in Value.read(1, seq).data]
                except ValueError as exc:
                    raise JobError("integer list expected for " + name) from exc
            continue
        if _type(decl) != "Z":
            raise Unsupported("unsupported_binding_type:" + decl["type"])
        shared.add(symbol)
        if param:
            constraints.append(_range(_var(symbol), decl["layout"], bits))
        if name in given:
            if type(given[name]) is not int:
                raise JobError("integer expected for " + name)
            numbers[symbol] = given[name]
            constraints.append(_var(symbol) == given[name])
    # A global address is a shared resource parameter, never a fresh
    # existential at each exit. Its provenance is the frontend object ID.
    objects = []
    for obj in contract.get("globals", ()):
        symbol = _checked_symbol(obj["symbol"])
        size, align = obj["size"], obj["alignment"]
        if (
            symbol in shared
            or symbol in lists
            or type(size) is not int
            or type(align) is not int
            or min(size, align) <= 0
        ):
            raise Unsupported("invalid_global_object")
        shared.add(symbol)
        p = _var(symbol)
        constraints.extend([p >= 0, p + size <= 2**bits, p % align == 0])
        constraints.extend(z3.Or(p + size <= q, q + m <= p) for q, m in objects)
        objects.append((p, size))
    return args, logic, constraints, shared, numbers, lists


def _bounded(lower, covering, record, output, name, *, necessary=None, seeds=()):
    """Solve only polarities justified by inclusion. Preserve both SMT queries."""
    report = record.setdefault("bounds", {})[name] = covering.describe()
    # The abstract transformer is necessary even for the retained cases.
    # Exclude the entire comparison before expanding costly byte arithmetic.
    upper_test = None
    if covering.gaps and necessary is not None:
        upper_test = necessary()
        solver = z3.Solver()
        solver.set(timeout=min(covering.budget, 100))
        solver.add(upper_test)
        if solver.check() == z3.unsat:
            report["decision"] = "upper_unsat"
            report["projection"] = "necessary"
            (output / (name + ".smt2")).write_text(solver.to_smt2())
            return None
    # Try small subrelations first. Only a model can terminate this phase.
    # Take its time out of the original SMT budget.
    started = time.monotonic()
    for seed in seeds:
        remaining = int(covering.budget / 4 - 1000 * (time.monotonic() - started))
        if remaining < 1:
            break
        solver = z3.Solver()
        solver.set(timeout=min(remaining, 90))
        solver.add(seed)
        if solver.check() == z3.sat:
            report["decision"] = "lower_sat"
            report["restricted"] = True
            (output / (name + ".smt2")).write_text(solver.to_smt2())
            return solver.model()
    budget = max(1, covering.budget - int(1000 * (time.monotonic() - started)))
    if not covering.gaps:
        report["decision"] = "exact"
        return _solve(
            lower,
            output,
            name,
            budget,
            core=record.get("core", {}).get("eligible", False),
        )
    model = _solve(lower, output, name + ".lower", budget)
    if model is not None:
        report["decision"] = "lower_sat"
        chosen = "lower"
    else:
        # Any actual witness either has a retained exact branch (a pair
        # of retained branches for vary) or visits an omitted region.
        missing = covering.remainder()
        if upper_test is not None:
            missing = z3.And(missing, upper_test)
        upper = z3.Or(lower, missing)
        if _solve(upper, output, name + ".upper", budget) is not None:
            report["decision"] = "gap"
            raise Unsupported(covering.reasons[0])
        report["decision"] = "upper_unsat"
        chosen = "upper"
    (output / (name + ".smt2")).write_bytes(
        (output / (name + "." + chosen + ".smt2")).read_bytes()
    )
    return model


def _fixed(context):
    return z3.And([_var(k) == v for k, v in context.numbers.items()])


def _compile(rules, item, context, *, entry):
    rules.lengths = context.lengths
    return _branch(rules, item, context.numbers, context.lists, entry=entry)


def _entries(items, query, rules, layout, before, shared, constraints, initial):
    starts = []
    for i, item in enumerate(items):
        shapes = rules.invariants.shape_from_observation(item, initial.lists, before)
        if shapes is None:
            continue
        start = Slice(initial.numbers, shapes)
        guard = z3.And(*constraints, scalar_guard(item, shared))

        def compile_one(ctx, item=item):
            branch, bound = _compile(rules, item, ctx, entry=True)
            if branch is None:
                return None
            pre, state = compile_state(
                layout,
                branch,
                before,
                shared | _symbols(bound),
                f"entry{query.attempts}",
                resolve=rules.integer,
            )
            if z3.is_false(pre):
                return None
            return z3.And(pre, *constraints, _fixed(ctx)), state, bound

        for ctx, (pre, state, bound) in query.expand(
            compile_one, item, shared, start, guard, allow_lists=True
        ):
            starts.append(Entry(pre, state, Slice(ctx.numbers, bound), i, len(starts)))
    return starts


def _exits(contract, query, rules, layout, shared, rhs, starts):
    paths, omitted = [], {}
    for start in starts:
        offset = len(query.gaps)
        context, i = start.context, start.branch
        bound = context.lists
        allowed = shared | _symbols(bound) | rhs
        for j, item in enumerate(contract["ensure"]):
            # Both sides already constrain the same immutable entry tag.
            # Never prune on an independently chosen postcondition witness.
            if (
                "entry_shape" in item
                and "entry_shape" in contract["require"][i]
                and item["entry_shape"] != contract["require"][i]["entry_shape"]
            ):
                continue

            def compile_one(
                ctx, item=item, bound=bound, allowed=allowed, pre=start.guard
            ):
                branch, _ = _compile(rules, item, ctx, entry=False)
                if branch is None:
                    return None
                post, final = compile_state(
                    layout,
                    branch,
                    None,
                    allowed,
                    f"exit{query.attempts}",
                    resolve=rules.integer,
                )
                if z3.is_false(post):
                    return None
                terms = [pre, post, _fixed(ctx)]
                result = None
                if contract["return_type"] != "void":
                    parser = Expressions()
                    text = _specialize(contract["result"], ctx.numbers)
                    term = reduce_term(
                        text, {k: v for k, v in bound.items() if v is not None}
                    )
                    result = integer(parser.parse(ast.unparse(term)))
                    if parser.variables.keys() - allowed:
                        raise Unsupported("unbound_return_symbol")
                    terms.append(
                        _range(
                            result,
                            contract["return_layout"],
                            layout["architecture_bits"],
                        )
                    )
                return z3.And(*terms), final, result

            for _, (condition, final, result) in query.expand(
                compile_one,
                item,
                shared,
                context,
                z3.And(start.guard, scalar_guard(item, shared)),
                allow_lists=False,
            ):
                # A disjunct may have multiple specializations. Pair only
                # witnesses with the very same specialized entry heap.
                paths.append(ExitPath(condition, start, final, j, result))
        if len(query.gaps) > offset:
            omitted[start.identity] = query.gaps[offset:]
    return paths, omitted


def _regions(plan, args, logic, shared, complete, contract, observation=None):
    """The same fixed coordinates, exit gaps and decoding for totality and laws."""

    def reader(start, path=None):
        def read(model):
            result = (
                entry_witness(model, args, logic, start)
                if path is None
                else witness(model, args, logic, [path])
            )
            if contract.get("globals"):
                result["globals"] = {
                    x["name"]: model.eval(
                        _var(x["symbol"]), model_completion=True
                    ).as_long()
                    for x in contract["globals"]
                }
            for name in logic:
                result["values"].setdefault(name, [])
            return result

        return read

    for start in plan.entries:
        fixed = shared | _symbols(start.context.lists)
        missing = (
            any_of(plan.exit_gaps.get(start.identity, []))
            if complete
            else z3.BoolVal(True)
        )
        paths = [p for p in plan.paths if p.entry.identity == start.identity]
        if observation is not None:
            paths = [p.observe(*observation) for p in paths]
        fiber = Fiber(
            start.guard,
            [*map(_var, sorted(fixed)), *start.heap.witnesses],
            [p.guard for p in paths],
            missing,
            reader(start),
        )
        yield start, fiber, [(p, reader(start, p)) for p in paths]


def _empty_input(
    plan, args, logic, shared, complete, record, output, budget, contract,
    observation=None,
):
    regions = _regions(plan, args, logic, shared, complete, contract, observation)
    fibers = (f for _, f, _ in regions)
    record["bounds"]["relation"] = plan.relation.describe()
    return check_total(fibers, any_of(plan.domain.gaps), record, output, budget)


def decide(contract, layout, case, outcome, record, output, budget, rules):
    if "law" in record or record.get("check") == "execution":
        # A membership witness cannot establish universal coverage.
        return _decide(contract, layout, case, outcome, record, output, budget, rules)
    if record.get("check") == "realizable":
        from .contract_realizability import decide as uniform

        return uniform(contract, layout, case, record, output, budget, rules)
    try:
        _decide(contract, layout, case, outcome, record, output, budget, rules)
    except Unsupported as exc:
        record.setdefault("core", {"eligible": False, "reason": str(exc)})
        if record.get("check") == "total":
            from .contract_image import exclude

            if exclude(contract, case, record, rules):
                return
            if _fixed_extension(contract, layout, case, record, output, budget, rules):
                return
        elif _retry(contract, layout, case, outcome, record, output, budget, rules):
            return
        if record.get("entry") == "UNKNOWN" and getattr(rules, "ground_models", False):
            from .contract_entry import recover

            if recover(contract, layout, case, record, output, budget, rules, str(exc)):
                return
        raise


def construct_exit(original, rules, *, allow_cover=True):
    """This rule never consumes a sampled entry or a specialized exit."""
    from .contract_synthesis import synthesize

    if not original["require"] or not original["ensure"]:
        return None
    try:
        _validate_names(original)
        if original["return_type"] != "void":
            _range(z3.IntVal(0), original["return_layout"], 32)
    except Unsupported:
        return None
    if match := transfer(original):
        return {"decision": "subheap", "transport": match}
    if allow_cover and (cover := synthesize(original, rules)):
        return {"decision": "synthesis", "cover": cover}


def _fixed_extension(contract, layout, case, record, output, budget, rules):
    """All coordinates shared with Ensure are fixed by this binding.

    In this declaration language the only links between entry and exit
    are parameters, With values and global locations. Entry-local
    existentials, including the initial heap, have no scope in Ensure.
    """
    # A validated lvalue/address pair fixes the complete object base
    # because field offsets are constants of the exported layout.
    pinned = {
        cell["lvalue"].split(".")[0]
        for cell in case.memory or ()
        if isinstance(cell, dict) and isinstance(cell.get("lvalue"), str)
    }
    if (
        {obj["name"] for obj in contract.get("globals", ())} - pinned
        or contract["type_parameters"]
        or {x["name"] for x in contract["args"]} != case.arguments.keys()
        or {x["name"] for x in contract["with"]} != case.values.keys()
    ):
        return False
    with tempfile.TemporaryDirectory(dir=output) as scratch:
        folder = Path(scratch)
        trial = {"entry": "UNKNOWN", "stage": "entry", "expect": "admit"}
        other = Terms(rules.layout, *rules.context[:3], trial)
        other.entries = getattr(rules, "entries", None)
        try:
            decide(contract, layout, case, {}, trial, folder, budget, other)
        except Unsupported:
            return False
        if trial.get("relation") != "ADMITTED":
            return False
        (folder / "entry.smt2").replace(output / "entry.smt2")
        (folder / "relation.smt2").replace(output / "extension.smt2")
        for name in (
            "relation",
            "candidate",
            "coverage",
            "extensions",
            "entry.lower",
            "entry.upper",
        ):
            (output / (name + ".smt2")).unlink(missing_ok=True)
        record.update(
            entry="SAT",
            status="PASS",
            reason="total",
            stage="complete",
            relation="REJECTED",
            bounds=trial["bounds"],
            extension=trial["witness"],
        )
        record["bounds"]["relation"]["decision"] = "fixed_extension"
        return True


def _decide(
    contract, layout, case, outcome, record, output, budget, rules, *, envelope=None
):
    """Test entry feasibility before any query about its outcomes."""
    observed = record.get("check") == "execution"
    if observed:
        if case.arguments.keys() != {d["name"] for d in contract["args"]}:
            raise JobError("execution requires exactly the visible arguments")
        if contract.get("globals"):
            raise Unsupported("execution_global_locations")
    entry_only = "entry" in record.get("law", {})
    _validate_names(contract, entry_only=entry_only)
    bits = layout["architecture_bits"]
    if bits != 32:
        raise Unsupported("contract_layout_requires_32_bits")
    if any(
        _type(d) in ("fp32", "fp64")
        for d in contract["args"]
        + contract["with"]
        + [contract["return_binder"] or {"type": "Z"}]
    ):
        if observed:
            raise Unsupported("execution_floating_point")
        from .contract_float import decide_float

        record["core"] = {"eligible": False, "reason": "floating_point"}
        return decide_float(contract, layout, case, outcome, record, output, budget)
    original = contract if envelope is None else envelope
    decode = None
    if envelope is None and not contract["type_parameters"]:
        from . import contract_constructors, contract_products

        ctx = (*rules.context[:3], rules.layout, record)
        structured = any(_type(d) not in {"Z", "list Z"} for d in contract["with"])
        # A product may appear as an intermediate term even with a
        # scalar signature. Only try it when the source imports definitions.
        nested = any(
            re.search(r"\w+\s*\(\s*\w+\s*\(", x["text"]) for x in contract["require"]
        )
        if structured:
            try:
                (specialized,) = contract_constructors.build_instances(
                    contract, case, *ctx, invariants=rules.invariants
                )
            except Unsupported as error:
                record["constructor_error"] = str(error)
            else:
                contract, case, decode = specialized
        if decode is None and (structured or (nested and ctx[0])):
            try:
                (specialized,) = contract_products.build_instances(contract, case, *ctx)
            except Unsupported as error:
                if structured:
                    record["product_error"] = str(error)
            else:
                contract, case, decode = specialized
                record.pop("constructor_error", None)
        if decode is not None:
            _validate_names(contract, entry_only=entry_only)
    args, logic, constraints, shared, numbers, lists = _bind(contract, case, bits)
    if not isinstance(outcome, dict) or outcome.keys() - {"return", "memory"}:
        raise JobError("outcome accepts only return and memory")
    void = contract["return_type"] == "void"
    if "return" in outcome and (
        (void and outcome["return"] is not None)
        or (not void and type(outcome["return"]) is not int)
    ):
        raise JobError("outcome.return must match the declared result type")
    before = _snapshot(
        _entry_cells(case.memory, contract, rules.layout, constraints), layout
    )
    after = _snapshot(outcome.get("memory"), layout)
    if not contract["require"] or (not entry_only and not contract["ensure"]):
        raise Unsupported("missing_assertion")
    if len(contract["require"]) * (1 if entry_only else len(contract["ensure"])) > 64:
        raise Unsupported("branch_pair_budget")
    rhs = set()
    if not entry_only and not void and (binder := contract["return_binder"]):
        symbol = _checked_symbol(binder["symbol"])
        if binder["type"] != "Z" or symbol in shared or symbol in lists:
            raise Unsupported("unsupported_return_binder")
        rhs.add(symbol)

    # Cache only immutable unobserved paths for one export and binding.
    # No output or expected verdict participates in admission.
    memo = getattr(rules, "entries", None)
    key = None
    if memo is not None and decode is None:
        key = (
            case.spec,
            entry_only,
            json.dumps(
                [case.arguments, case.values, case.types, case.memory], sort_keys=True
            ),
        )
    complete = record.get("constructor_cover", {}).get("complete", True)
    if key is not None and key in memo:
        plan, entry, proof, metadata = memo[key]
        record.update(copy.deepcopy(metadata))
        (output / "entry.smt2").write_bytes(proof)
        record["bounds"]["entry"]["reused"] = True
    else:
        previous = set(record)
        domain = Bounds(budget)
        if not complete:
            domain.omit(z3.BoolVal(True), "incomplete_constructor_cover")
        starts = _entries(
            contract["require"],
            domain,
            rules,
            layout,
            before,
            shared,
            constraints,
            Slice(numbers, lists),
        )
        starts.sort(key=lambda s: len(s.heap.addresses))
        relation = Bounds(budget, gaps=list(domain.gaps), reasons=list(domain.reasons))
        paths, omitted = (
            ([], {})
            if entry_only
            else _exits(contract, relation, rules, layout, shared, rhs, starts)
        )
        plan = Plan.build(starts, paths, relation, domain, omitted)
        record["core"] = plan.admission
        entry = _bounded(
            union(starts),
            domain,
            record,
            output,
            "entry",
            seeds=[s.guard for s in starts[:2]] if len(starts) > 1 else (),
        )
        if key is not None and entry is not None and len(memo) < 8:
            metadata = {
                k: copy.deepcopy(v) for k, v in record.items() if k not in previous
            }
            memo[key] = plan, entry, (output / "entry.smt2").read_bytes(), metadata
    record["entry"] = "SAT" if entry is not None else "UNSAT"
    if entry is None:
        if "law" in record:
            from .contract_law import _excluded

            return _excluded(record)
        record.update(status="INVALID_INPUT", reason="unsatisfiable_require")
        return

    record["stage"] = "relation"
    if "law" in record:
        from .contract_law import integer_events

        regions = _regions(plan, args, logic, shared, complete, contract)
        params = {name: _var(d["symbol"]) for name, d in args.items()}
        return integer_events(regions, plan, params, decode, record, output, budget)
    if observed:
        # Fix the observation *inside* each exit before hiding its locals.
        # Every legal With valuation for this same visible input must extend.
        _empty_input(
            plan, args, logic, shared, complete, record, output, budget, contract,
            observation=(after, outcome),
        )
        if decode is not None and "witness" in record:
            record["witness"] = decode(record["witness"])
        record["reason"] = (
            "execution_conforms" if record["status"] == "PASS"
            else "rejecting_entry_binding"
        )
        return
    if record.get("check") == "total":
        if envelope is None:
            rules.uniform_plan = (plan, args, logic, shared, complete, decode)
        # Reuse a subheap directly on the original, unspecialized assertion.
        # Entry feasibility has already been checked, even on this fast path.
        certificate = None
        if plan.relation.gaps:
            certificate = construct_exit(
                original, rules, allow_cover=bool(plan.domain.gaps or plan.exit_gaps)
            )
        if certificate:
            record["bounds"]["relation"] = plan.relation.describe() | certificate
            record.update(
                stage="complete", relation="REJECTED", status="PASS", reason="total"
            )
        else:
            _empty_input(
                plan, args, logic, shared, complete, record, output, budget, contract
            )
            if decode is not None and "witness" in record:
                record["witness"] = decode(record["witness"])
        return

    vary = record.get("vary")
    paths = [p.observe(after, outcome) for p in plan.paths]
    preferred = next(
        (
            s.identity
            for s in plan.entries
            if z3.is_true(entry.eval(s.guard, model_completion=True))
        ),
        None,
    )
    paths.sort(key=lambda p: (p.entry.identity != preferred, len(p.heap.addresses)))
    seeds = ()
    if vary:
        paths, alternatives, seeds = compare(
            paths, vary, list(map(_var, rhs)), truth=record.get("observe") == "truth"
        )
        formula = z3.And(union(paths), union(alternatives))
    else:
        formula = union(paths)

    def necessary():
        if complete:
            return Quotient(shared, lists, rules).necessary(
                contract, vary, outcome, after, before=before, assumptions=constraints
            )
        # Never constrain a missing constructor using a specialized postcondition.
        symbols = {x["symbol"] for x in original["args"] + original["with"]}
        symbols.update(x["symbol"] for x in original.get("globals", ()))
        return Quotient(symbols, {}, rules).necessary(
            original, vary, outcome, after, before=before
        )

    if not vary and len(paths) > 1:
        seeds = (p.guard for p in paths[:2])
    model = _bounded(
        formula,
        plan.relation,
        record,
        output,
        "relation",
        necessary=necessary,
        seeds=seeds,
    )
    admitted = model is not None
    record["relation"] = "ADMITTED" if admitted else "REJECTED"
    record["status"] = "PASS" if admitted == (record["expect"] == "admit") else "FAIL"
    record["reason"] = (
        "expectation_matched" if record["status"] == "PASS" else "unexpected_transition"
    )
    if admitted:
        record["witness"] = witness(model, args, logic, paths)
        if vary:
            record["alternative"] = witness(model, args, logic, alternatives)
        if contract.get("globals"):
            locations = {
                x["name"]: model.eval(
                    _var(x["symbol"]), model_completion=True
                ).as_long()
                for x in contract["globals"]
            }
            for key in ("witness", "alternative"):
                if key in record:
                    record[key]["globals"] = locations
        if decode is not None:
            for key in ("witness", "alternative"):
                if key in record:
                    record[key] = decode(record[key])
    record["stage"] = "complete"


def _retry(contract, layout, case, outcome, record, output, budget, rules):
    """Only a replayed lower model or exclusion on the original can decide."""
    if not any(v.get("decision") == "gap" for v in record.get("bounds", {}).values()):
        return False
    if contract.get("globals") or not rules.ground_models:
        return False
    from .contract_instances import images

    try:
        before = _snapshot(case.memory, layout)
        for image, sample in images(contract, case, rules, record, before, outcome):
            trial = {k: v for k, v in record.items() if k != "bounds"}
            trial.update(stage="entry", constructor_cover={"complete": False})
            new = type(rules)(rules.layout, *rules.context[:3], trial)
            # An unsuccessful refinement must not overwrite a previous
            # entry certificate or leave a stale lower query behind.
            with tempfile.TemporaryDirectory(dir=output) as scratch:
                folder = Path(scratch)
                try:
                    _decide(
                        image,
                        layout,
                        sample,
                        outcome,
                        trial,
                        folder,
                        budget,
                        new,
                        envelope=contract,
                    )
                except Unsupported as exc:
                    record["finite_models"]["gap"] = str(exc)
                    continue
                if trial.get("relation") not in {"ADMITTED", "REJECTED"}:
                    continue
                for name in ("entry", "relation"):
                    for suffix in ("lower", "upper"):
                        path = output / f"{name}.{suffix}.smt2"
                        if not (folder / path.name).exists():
                            path.unlink(missing_ok=True)
                for path in folder.glob("*.smt2"):
                    path.replace(output / path.name)
            for k in ("witness", "alternative"):
                if k in trial:
                    trial[k]["ensure_branch"] = 0
            trial["core"] = record["core"]
            record.update(trial)
            return True
    except (Unsupported, KeyError, IndexError, RecursionError) as exc:
        if "finite_models" in record:
            record["finite_models"]["limit"] = str(exc)
    return False


def _export(config, source, function, spec):
    cmd = [
        str(config.binary),
        "--spec-test-preflight",
        "--spec-test-contract",
        "--function",
        function,
        "--input-file=" + str(source),
        "--no-coq-gen",
        "--no-exec-info",
        "--Json-output",
        f"--arch={config.architecture_bits}",
        *["-I" + str(d) for d in config.include_dirs],
    ]
    if spec is not None:
        cmd.extend(["--spec", spec])
    try:
        proc = subprocess.run(
            cmd,
            cwd=config.binary.parent.parent,
            capture_output=True,
            check=False,
            timeout=config.timeout_seconds,
        )
    except subprocess.TimeoutExpired:
        raise Unsupported("contract_frontend_timeout") from None
    if proc.returncode:
        raise JobError(
            "contract extraction failed: "
            + (proc.stderr or proc.stdout).decode(errors="replace")[-560:]
        )
    try:
        data = json.loads(proc.stdout)
        contract = data["contract"]
        if (
            data["schema"] != "sac-spec-test-preflight/v1"
            or data["execution"] != "NOT_RUN"
            or data["status"] != "PARSED"
            or contract["schema"] != "sac-contract/v1"
            or contract["function"] != function
            or (spec and contract["name"] != spec)
            or contract["heap_mode"] != "exact"
            or data["target_layout"]["architecture_bits"] != config.architecture_bits
        ):
            raise JobError("unexpected QCP contract receipt")
        return data
    except (TypeError, KeyError, ValueError) as e:
        raise JobError("requires QCP contract preflight support") from e


def _properties(evaluate, rec, out):
    """Interpret relation as existence of a violation of the requested property."""
    combined = rec["check"] == "function"
    parts = {}
    for name in ("unique", "total") if combined else (rec["check"],):
        folder = out / name if combined else out
        folder.mkdir(exist_ok=True)
        row = dict(rec, check=name)
        if name == "unique":
            row["vary"] = "outcome"
        try:
            evaluate(row, folder)
        except (Unsupported, z3.Z3Exception, RecursionError) as e:
            row.update(
                status="UNKNOWN", relation="UNKNOWN", reason=str(e) or type(e).__name__
            )
        if row["status"] == "PASS":
            row["reason"] = name
        if row["status"] == "FAIL" and name != "realizable":
            row["reason"] = "empty_fiber" if name == "total" else "multiple_outputs"
        row.setdefault("core", {"eligible": False, "reason": row["reason"]})
        parts[name] = row
    if not combined:
        rec.update(parts[rec["check"]])
        return
    statuses = {r["status"] for r in parts.values()}
    status = next(
        s for s in ("FAIL", "INVALID_INPUT", "UNKNOWN", "PASS") if s in statuses
    )
    chosen = next(r for r in parts.values() if r["status"] == status)
    rec.update(
        status=status,
        checks=parts,
        entry=chosen["entry"],
        stage=chosen["stage"],
        reason="function" if status == "PASS" else chosen["reason"],
        relation=chosen["relation"],
        core=next(
            (p["core"] for p in parts.values() if not p["core"]["eligible"]),
            chosen["core"],
        ),
    )


def _memory_layout(data):
    return {
        k: data["target_layout"][k]
        for k in ("architecture_bits", "byte_order", "memory_rules")
    }


def _request(data, source, config, imports, entries, case, outcome, budget, rec, out):
    from .auto_route import _solver_lock, scoped_prelude

    layout = _memory_layout(data)
    deps = {"qcip_root": str(config.qcip_root), "opaque_imports": imports}

    def evaluate(target, folder):
        rules = Terms(data["target_layout"], imports, source, config, target)
        rules.entries = entries
        decide(data["contract"], layout, case, outcome, target, folder, budget, rules)

    with (
        _solver_lock,
        scoped_prelude(
            {"vc": deps}, set(), [{"path": str(data["contract"]), "goal": ""}]
        ),
    ):
        if "check" in rec and rec["check"] != "execution":
            _properties(evaluate, rec, out)
        else:
            evaluate(rec, out)


def run(job, base, output, smt_timeout_ms, rocq_timeout_ms):
    from .auto_route import (
        DEFAULT_ROCQ_TIMEOUT_MS,
        DEFAULT_SMT_TIMEOUT_MS,
        validate_timeouts,
    )

    budget = DEFAULT_SMT_TIMEOUT_MS if smt_timeout_ms is None else smt_timeout_ms
    validate_timeouts(
        budget, DEFAULT_ROCQ_TIMEOUT_MS if rocq_timeout_ms is None else rocq_timeout_ms
    )
    source = core._resolve(base, job.get("source"), "source")
    text, digest = core._read_source_snapshot(source)
    function = job.get("function")
    if not isinstance(function, str) or not core._NAME_RE.fullmatch(function):
        raise JobError("expected a target function")
    if job.keys() - {
        "query",
        "source",
        "function",
        "spec",
        "binds",
        "qcp",
        "output_dir",
    }:
        raise JobError("contract queries require an annotated source and binds")
    config = core._parse_qcp_config(job, base, source.parent)
    if job.get("qcp", {}).keys() - {
        "qcip_root",
        "binary",
        "include_dirs",
        "timeout_seconds",
        "architecture_bits",
    }:
        raise JobError("execution options do not apply to contract queries")
    rows = job.get("binds", [{}])
    if (
        not isinstance(rows, list)
        or not rows
        or not all(isinstance(x, dict) for x in rows)
    ):
        raise JobError("binds must be a nonempty array of objects")
    from . import contract_refinement as domain

    cache = {}
    interpretations = {}
    if any("statement" in r for r in rows):
        from .contract_intent import from_statement

        # Validate selectors before the export. Send only the signature to
        # the statement parser and use the ordinary model route thereafter.
        requests = list(rows)
        for i, raw in enumerate(rows):
            if "statement" not in raw:
                continue
            spec = raw.get("spec", job.get("spec"))
            if spec is not None and not isinstance(spec, str):
                raise JobError("spec must be a string")
            if spec not in cache:
                cache[spec] = _export(config, source, function, spec)
            args = cache[spec]["contract"]["args"]
            requests[i], interpretation = from_statement(raw, args)
            interpretations[i] = (raw, interpretation)
        job = job | {"binds": requests}
        rows = requests

    has_domains = any(map(domain.applies, rows))
    has_anchors = any(r.get("check") == "unique_return" and "outcome" in r for r in rows)
    if has_domains:
        rows = [domain.request(r) if domain.applies(r) else r for r in rows]
    if has_anchors:
        from .contract_return_image import anchor_request, decide_images

        rows = [anchor_request(r) for r in rows]
    bindings = core._job_bind_cases(
        {
            **job,
            "binds": [
                {
                    k: v
                    for k, v in r.items()
                    if k not in ("outcome", "expect", "vary", "check", "law")
                }
                for r in rows
            ],
        }
    )
    output.mkdir(parents=True, exist_ok=True)
    combined = core.source_with_local_includes(
        source, config.include_dirs, primary_source=text
    )
    imports = core._source_coq_imports(combined)
    entries = {}
    results = []
    start = time.monotonic()
    for original, raw, case in zip(job.get("binds", [{}]), rows, bindings, strict=True):
        out = output / "contracts" / case.case_id
        out.mkdir(parents=True, exist_ok=True)
        (out / "frontend.json").unlink(missing_ok=True)
        for folder in (out, out / "unique", out / "total"):
            for name in (
                "candidate",
                "readback",
                "alternate_binding",
                "extensions",
                "active",
                "violation",
                "pending",
                "extension",
                "coverage",
                "entry",
                "relation",
                "entry.lower",
                "entry.upper",
                "relation.lower",
                "relation.upper",
            ):
                (folder / (name + ".smt2")).unlink(missing_ok=True)
        expect = raw.get("expect", "admit")
        outcome = raw.get("outcome", {})
        if not isinstance(outcome, dict) or not isinstance(
            outcome.get("memory", []), list
        ):
            raise JobError("outcome must be an object with optional typed memory")
        if expect not in ("admit", "reject"):
            raise JobError("expect must be admit or reject")
        rec = {
            "id": case.case_id,
            "spec": case.spec,
            "scope": "contract",
            "execution": "NOT_RUN",
            "expect": expect,
            "stage": "frontend",
            "status": "UNKNOWN",
            "entry": "UNKNOWN",
            "relation": "UNKNOWN",
            "bind": raw,
        }
        if "law" in raw:
            from .contract_law import Law

            if raw.keys() & {"outcome", "expect", "vary", "check"}:
                raise JobError("law is a separate declaration query")
            law = Law(raw["law"])
            rec.update(
                law=raw["law"],
                expect="reject",
                law_scope="paired" if law.pair else "logical_entry",
            )
        if raw.get("check") == "execution":
            if (
                raw.keys() - {"id", "spec", "check", "args", "memory", "outcome"}
                or not isinstance(raw.get("memory"), list)
                or outcome.keys() != {"return", "memory"}
            ):
                raise JobError(
                    "execution requires args, exact memory, outcome.return and "
                    "outcome.memory, with no logical bindings"
                )
            rec.update(check="execution", expect="reject")
        elif "check" in raw:
            if raw["check"] not in (
                "total",
                "unique",
                "function",
                "realizable",
            ) or raw.keys() & {
                "outcome",
                "expect",
                "vary",
            }:
                raise JobError(
                    "use check (total, unique, function or realizable) without outcome, expect or vary"
                )
            rec.update(check=raw["check"], expect="reject")
        if "vary" in raw:
            if raw["vary"] not in ("memory", "return", "outcome") or "outcome" in raw:
                raise JobError("use vary (memory, return or outcome) without outcome")
            rec["vary"] = raw["vary"]
            if domain.applies(original):
                rec["observe"] = original.get("observe", "integer")
        try:
            if case.spec not in cache:
                cache[case.spec] = _export(config, source, function, case.spec)
            data = cache[case.spec]
            (out / "frontend.json").write_text(json.dumps(data, indent=2) + "\n")
            rec["stage"] = "entry"
            if "law" in raw:
                law.validate(data["contract"])
            _request(
                data, source, config, imports, entries, case, outcome, budget, rec, out
            )
        except (Unsupported, z3.Z3Exception, RecursionError) as e:
            rec.update(
                status="UNKNOWN", relation="UNKNOWN", reason=str(e) or type(e).__name__
            )
        if "law" in rec:
            rec["core"] = {"eligible": False, "reason": "external_observation"}
        if "core" not in rec:
            rec["core"] = {"eligible": False, "reason": rec["reason"]}
        results.append(rec)
    from .contract_ground_replay import replay

    proof_limit = DEFAULT_ROCQ_TIMEOUT_MS if rocq_timeout_ms is None else rocq_timeout_ms
    for name, data in cache.items():
        replay(
            data,
            source,
            text,
            config,
            imports,
            [(r, c) for r, c in zip(results, bindings, strict=True) if c.spec == name],
            output,
            budget,
            proof_limit,
        )
    if has_domains:
        domain.decide(
            job, source, text, imports, config, cache, results, output, proof_limit
        )
        domain.replay_candidates(job, base, output, cache, results, budget, proof_limit)
    if has_anchors:
        decide_images(
            job, base, output, source, text, config, imports, cache, results,
            budget, proof_limit,
        )
    for i, (raw, interpretation) in interpretations.items():
        row = results[i]
        if interpretation["formula"]:
            from .contract_intent import check_graph

            check_graph(
                row, interpretation["formula"], job["binds"][i],
                cache[row["spec"]]["contract"], job, base, source, text,
                imports, config, output, budget, proof_limit,
            )
        row.update(bind=raw, interpretation=interpretation)
    counts = Counter(r["status"] for r in results)
    summary = {k: counts[k] for k in ("PASS", "FAIL", "INVALID_INPUT", "UNKNOWN")}
    summary.update(total=len(results), duration_seconds=time.monotonic() - start)
    report = {
        "schema": "qcp-contract-report/v1",
        "scope": "contract",
        "backend": "auto",
        "function": function,
        "source_sha256": digest,
        "executor_sha256": core._sha256(config.binary),
        "results": results,
        "summary": summary,
        "smt_timeout_ms": budget,
        "report": str(output / "report.json"),
    }
    if core._sha256(source) != digest:
        raise JobError("source changed during contract query")
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report
