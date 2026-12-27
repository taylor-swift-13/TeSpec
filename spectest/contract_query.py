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
from .contract_footprint import ABSENT, compile_state, snapshot_bytes
from .contract_quotient import Quotient
from .contract_terms import Terms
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


def _range(value, layout, bits):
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
    ty = type_info(kind, bits)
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


def _solve(formula, output, name, budget):
    solver = z3.Solver()
    solver.set(timeout=budget)
    solver.add(formula)
    (output / (name + ".smt2")).write_text(solver.to_smt2())
    result = solver.check()
    if result == z3.unknown:
        raise Unsupported("solver_unknown:" + solver.reason_unknown())
    return solver.model() if result == z3.sat else None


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


def _validate_names(contract):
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
    for item in (*contract["require"], *contract["ensure"]):
        if re.search(r"\b_Bool\b", item["text"]):
            raise Unsupported("unsupported_boolean_storage")
        used = unsupported.intersection(re.findall(r"\b[A-Za-z_]\w*\b", item["text"]))
        if used:
            raise Unsupported("ambiguous_symbol:" + min(used))
        for local in item["exists"]:
            _checked_symbol(local["symbol"])
        for name in re.findall(r"\b(?:forall|exists) \((\w+) :", item["text"]):
            _checked_symbol(name)
    if contract["result"] and unsupported.intersection(
        re.findall(r"\w+", contract["result"])
    ):
        raise Unsupported("unverified_result_constant")


def _branch(terms, item, numbers, lists, *, entry):
    original = qcp_import.assertion_parts(item["text"])
    if len(original) != 1 or original[0]["local"].strip():
        raise Unsupported("nonclosed_contract_assertion")
    if qcp_import.existential_names(original[0]) != [
        d["symbol"] for d in item["exists"]
    ]:
        raise Unsupported("unmatched_existential_symbols")
    text = terms.lower(item, numbers, lists)
    parts = qcp_import.assertion_parts(text)
    if len(parts) != 1 or parts[0]["local"].strip():
        raise Unsupported("nonclosed_contract_assertion")
    local = {v["symbol"]: _type(v) for v in item["exists"]}
    if any(t not in ("Z", "list Z") for t in local.values()):
        raise Unsupported("unsupported_existential_type")
    shapes = qcp_import.symbolic_array_lists(parts, text)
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
    (branch,) = qcp_import.assertions(text, free_lists=finite, reduce_pure=terms.pure)
    if any(name in branch["exists"] and t != "Z" for name, t in local.items()):
        raise Unsupported("nonfinite_local_list")
    return branch, bound


def _symbols(bound):
    return {x for seq in bound.values() if seq for x in seq if x.isidentifier()}


def _variation(paths, vary, rhs):
    """Self-compose the exit. Share one entry and choose exits independently.

    A fresh observation links the disjunctions without enumerating pairs
    of exit branches. One existential address suffices to distinguish heaps.
    """
    branch, address, byte, returned = z3.Ints(
        "probe::branch probe::address probe::byte probe::return"
    )
    # The domain is a projection of the byte graph. A difference there
    # already separates outcomes, without decoding any stored value.
    domain_only = z3.Bool("probe::domain_only")
    scalar_only = z3.Bool("probe::scalar_only")
    left, right = [], []
    for condition, initial, final, bound, i, j, result in paths:
        variables = [*final.witnesses, *map(_var, rhs)]
        pairs = [(x, z3.Const("other::" + str(x), x.sort())) for x in variables]

        def copy(term, pairs=pairs):
            return z3.substitute(term, *pairs) if pairs else term

        observed = []
        if vary != "memory" and result is not None:
            observed.append(returned == result)
        if vary != "return":
            present = z3.Or([address == a for a in final.addresses])
            observed.append(
                byte
                == z3.If(domain_only, z3.If(present, 0, ABSENT), final.observe(address))
            )
        # Every coordinate of a product observation is itself an
        # observation. Existentially selecting one preserves disequality.
        same = (
            z3.If(scalar_only, *observed) if len(observed) == 2 else z3.And(*observed)
        )
        first = z3.And(branch == i[0], condition, same)
        second = z3.And(branch == i[0], copy(condition), z3.Not(copy(same)))
        other = final.renamed(copy)
        left.append((first, initial, final, bound, i, j, result))
        right.append(
            (
                second,
                initial,
                other,
                bound,
                i,
                j,
                None if result is None else copy(result),
            )
        )
    return left, right, domain_only, scalar_only


def _witness(model, args, logic, paths):
    def value(t):
        return model.eval(t, model_completion=True).as_long()

    for condition, initial, final, bound, i, j, result in paths:
        if z3.is_true(model.eval(condition, model_completion=True)):
            values = {}
            for name, decl in logic.items():
                sym = decl["symbol"]
                if sym not in bound:
                    values[name] = value(_var(sym))
                elif bound[sym] is not None:
                    values[name] = [value(Expressions().parse(x)) for x in bound[sym]]
            return {
                "args": {n: value(_var(d["symbol"])) for n, d in args.items()},
                "values": values,
                "require_branch": i[1],
                "ensure_branch": j,
                "initial_bytes": initial.read(model),
                "final_bytes": final.read(model),
                "return_value": value(result) if result is not None else None,
            }
    raise Unsupported("missing_model_branch")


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
                if not isinstance(seq, list) or not all(type(x) is int for x in seq):
                    raise JobError("integer list expected for " + name)
                if len(seq) > 128:
                    raise Unsupported("list_budget")
                lists[symbol] = list(map(str, seq))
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
    covering.budget = max(1, covering.budget - int(1000 * (time.monotonic() - started)))
    if not covering.gaps:
        report["decision"] = "exact"
        return _solve(lower, output, name, covering.budget)
    model = _solve(lower, output, name + ".lower", covering.budget)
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
        if _solve(upper, output, name + ".upper", covering.budget) is not None:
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
            starts.append((pre, state, Slice(ctx.numbers, bound), i))
    return starts


def _exits(contract, query, rules, layout, after, shared, rhs, starts, outcome):
    paths = []
    for identity, (pre, initial, context, i) in enumerate(starts):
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

            def compile_one(ctx, item=item, bound=bound, allowed=allowed, pre=pre):
                branch, _ = _compile(rules, item, ctx, entry=False)
                if branch is None:
                    return None
                post, final = compile_state(
                    layout,
                    branch,
                    after,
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
                    if "return" in outcome:
                        terms.append(result == outcome["return"])
                return z3.And(*terms), final, result

            for _, (condition, final, result) in query.expand(
                compile_one, item, shared, context, pre, allow_lists=False
            ):
                # A disjunct may have multiple specializations. Pair only
                # witnesses with the very same specialized entry heap.
                paths.append(
                    (condition, initial, final, bound, (identity, i), j, result)
                )
    return paths


def decide(contract, layout, case, outcome, record, output, budget, rules):
    try:
        _decide(contract, layout, case, outcome, record, output, budget, rules)
    except Unsupported:
        if not _retry(contract, layout, case, outcome, record, output, budget, rules):
            raise


def _decide(
    contract, layout, case, outcome, record, output, budget, rules, *, envelope=None
):
    """Two existential questions. Output constraints never choose the entry verdict."""
    _validate_names(contract)
    bits = layout["architecture_bits"]
    if bits != 32:
        raise Unsupported("contract_layout_requires_32_bits")
    if any(
        _type(d) in ("fp32", "fp64")
        for d in contract["args"]
        + contract["with"]
        + [contract["return_binder"] or {"type": "Z"}]
    ):
        from .contract_float import decide_float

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
            _validate_names(contract)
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
    if not contract["require"] or not contract["ensure"]:
        raise Unsupported("missing_assertion")
    if len(contract["require"]) * len(contract["ensure"]) > 64:
        raise Unsupported("branch_pair_budget")
    # Share identical entries of one frontend export. Exit witnesses,
    # additional observations and solver states remain query-local.
    memo = getattr(rules, "entries", None)
    templates = {}
    key = None
    if memo is not None and decode is None:
        key = (
            case.spec,
            json.dumps(
                [case.arguments, case.values, case.types, case.memory], sort_keys=True
            ),
        )
    if key is not None and key in memo:
        starts, domain, entry, proof, metadata, templates = memo[key]
        record.update(copy.deepcopy(metadata))
        (output / "entry.smt2").write_bytes(proof)
        record["bounds"]["entry"]["reused"] = True
    else:
        previous = set(record)
        domain = Bounds(budget)
        complete = record.get("constructor_cover", {}).get("complete", True)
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
        starts.sort(key=lambda s: len(s[1].addresses))
        entry = _bounded(
            z3.Or([s[0] for s in starts]),
            domain,
            record,
            output,
            "entry",
            seeds=[s[0] for s in starts[:2]] if len(starts) > 1 else (),
        )
        if key is not None and entry is not None and len(memo) < 8:
            metadata = {
                k: copy.deepcopy(v) for k, v in record.items() if k not in previous
            }
            memo[key] = (
                starts,
                domain,
                entry,
                (output / "entry.smt2").read_bytes(),
                metadata,
                templates,
            )
    complete = record.get("constructor_cover", {}).get("complete", True)
    record["entry"] = "SAT" if entry is not None else "UNSAT"
    if entry is None:
        record.update(status="INVALID_INPUT", reason="unsatisfiable_require")
        return

    record["stage"] = "relation"
    rhs = set()
    if not void:
        binder = contract["return_binder"]
        if binder:
            symbol = _checked_symbol(binder["symbol"])
            if binder["type"] != "Z" or symbol in shared or symbol in lists:
                raise Unsupported("unsupported_return_binder")
            rhs.add(symbol)
    relation = Bounds(budget, gaps=list(domain.gaps), reasons=list(domain.reasons))
    if templates:
        # Cache the existential formula, never its witnesses or a verdict.
        # Intersect with this observation only after reusing the template.
        base, paths0, evidence = templates["exits"]
        record.update(copy.deepcopy(evidence))
        relation = copy.copy(base)
        paths = []
        for path in paths0:
            condition, _, final, *_ = path
            tests = []
            if after is not None:
                tests.append(z3.simplify(final.match(after)))
            if not void and "return" in outcome:
                tests.append(path[-1] == outcome["return"])
            if not any(z3.is_false(t) for t in tests):
                paths.append(
                    (z3.And(condition, *tests) if tests else condition, *path[1:])
                )
    else:
        paths = _exits(
            contract, relation, rules, layout, after, shared, rhs, starts, outcome
        )
        if not outcome and key is not None and key in memo:
            evidence = {
                k: copy.deepcopy(v)
                for k, v in record.items()
                if k
                in {
                    "definitions",
                    "definition_context",
                    "expanded",
                    "integer_definitions",
                    "functional_dependencies",
                    "address_interpretation",
                    "pure_context_error",
                    "dependency_error",
                    "ordered_dependencies",
                    "predicate_invariants",
                }
            }
            templates["exits"] = copy.copy(relation), tuple(paths), evidence
    vary = record.get("vary")
    # Rank the search using the entry model we already paid for. Keep the
    # full disjunction: a later shape may be the only one admitting a pair.
    preferred = next(
        (
            i
            for i, (pre, *_) in enumerate(starts)
            if z3.is_true(entry.eval(pre, model_completion=True))
        ),
        None,
    )
    paths.sort(
        key=lambda p: (p[4][0] != preferred, len(p[1].addresses) + len(p[2].addresses))
    )
    if vary:
        paths, alternatives, domain_only, scalar_only = _variation(paths, vary, rhs)
    formula = z3.Or([p[0] for p in paths])
    if vary:
        formula = z3.And(formula, z3.Or([p[0] for p in alternatives]))
    seeds = []
    if vary and vary != "return" and any(p[2].addresses for p in paths):
        if vary == "outcome" and not void:
            # Lower-bound query on the return projection. Specializing
            # the selector drops byte reads but keeps both exit formulas.
            def scalar(paths):
                return z3.simplify(
                    z3.substitute(
                        z3.Or([p[0] for p in paths[:4]]),
                        (scalar_only, z3.BoolVal(True)),
                    )
                )

            seeds.append(z3.And(scalar_only, scalar(paths), scalar(alternatives)))
        # Choose one observable coordinate inside the same shape before
        # asking for arbitrary witness pairs. A failed probe proves nothing.
        for left, right in zip(paths, alternatives, strict=True):
            a, b = left[2], right[2]
            if not a.addresses or not a.witnesses:
                continue
            seeds.append(
                z3.And(
                    left[0],
                    right[0],
                    z3.Not(domain_only),
                    z3.Int("probe::address") == a.addresses[-1],
                    *[v == 0 for v in a.witnesses],
                    *[v == 1 for v in b.witnesses],
                )
            )
            # Domain variation within one shape avoids the disjunction
            # over unrelated choices of the shared entry.
            break
        seen = set()
        for left, right in zip(paths, alternatives, strict=True):
            if not left[2].addresses or len(left[2].addresses) in seen:
                continue
            seen.add(len(left[2].addresses))
            seeds.append(z3.And(left[0], right[0], domain_only))
            if len(seen) == 3:
                break
        seeds.append(z3.And(domain_only, formula))
    if len(paths) > 1:
        for k in (1, 3, 8):
            if k >= len(paths):
                break
            piece = z3.Or([p[0] for p in paths[:k]])
            if vary:
                piece = z3.And(piece, z3.Or([p[0] for p in alternatives[:k]]))
            seeds.append(piece)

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

    model = _bounded(
        formula,
        relation,
        record,
        output,
        "relation",
        seeds=seeds,
        necessary=necessary,
    )
    admitted = model is not None
    record["relation"] = "ADMITTED" if admitted else "REJECTED"
    record["status"] = "PASS" if admitted == (record["expect"] == "admit") else "FAIL"
    record["reason"] = (
        "expectation_matched" if record["status"] == "PASS" else "unexpected_transition"
    )
    if admitted:
        record["witness"] = _witness(model, args, logic, paths)
        if vary:
            record["alternative"] = _witness(model, args, logic, alternatives)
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


def run(job, base, output, smt_timeout_ms, rocq_timeout_ms):
    from .auto_route import (
        DEFAULT_ROCQ_TIMEOUT_MS,
        DEFAULT_SMT_TIMEOUT_MS,
        _solver_lock,
        scoped_prelude,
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
    bindings = core._job_bind_cases(
        {
            **job,
            "binds": [
                {k: v for k, v in r.items() if k not in ("outcome", "expect", "vary")}
                for r in rows
            ],
        }
    )
    output.mkdir(parents=True, exist_ok=True)
    text = core.source_with_local_includes(
        source, config.include_dirs, primary_source=text
    )
    cache = {}
    entries = {}
    results = []
    start = time.monotonic()
    for raw, case in zip(rows, bindings, strict=True):
        out = output / "contracts" / case.case_id
        out.mkdir(parents=True, exist_ok=True)
        for name in (
            "entry.smt2",
            "relation.smt2",
            "frontend.json",
            "entry.lower.smt2",
            "entry.upper.smt2",
            "relation.lower.smt2",
            "relation.upper.smt2",
        ):
            (out / name).unlink(missing_ok=True)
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
        if "vary" in raw:
            if raw["vary"] not in ("memory", "return", "outcome") or "outcome" in raw:
                raise JobError("use vary (memory, return or outcome) without outcome")
            rec["vary"] = raw["vary"]
        try:
            if case.spec not in cache:
                cache[case.spec] = _export(config, source, function, case.spec)
            data = cache[case.spec]
            (out / "frontend.json").write_text(json.dumps(data, indent=2) + "\n")
            layout = {
                k: data["target_layout"][k]
                for k in ("architecture_bits", "byte_order", "memory_rules")
            }
            deps = {
                "qcip_root": str(config.qcip_root),
                "opaque_imports": core._source_coq_imports(text),
            }
            rec["stage"] = "entry"
            with (
                _solver_lock,
                scoped_prelude(
                    {"vc": deps}, set(), [{"path": str(data["contract"]), "goal": ""}]
                ),
            ):
                rules = Terms(
                    data["target_layout"], deps["opaque_imports"], source, config, rec
                )
                rules.entries = entries
                decide(data["contract"], layout, case, outcome, rec, out, budget, rules)
        except (Unsupported, z3.Z3Exception, RecursionError) as e:
            rec.update(
                status="UNKNOWN", relation="UNKNOWN", reason=str(e) or type(e).__name__
            )
        results.append(rec)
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
