"""Prove a visible input fixes its hidden parameters before grounding imports."""

from dataclasses import replace

import z3

from .contract_branch import checked_branch
from .contract_terms import Terms
from .heap_encoding import Expressions, Unsupported


def _resources(item):
    """Erase the pure tests only. Every real entry satisfies the remaining arm."""
    arm = checked_branch(item)
    lo, hi = arm.match.span("pure")
    source = item["text"]
    stripped = item | {"text": source[:lo] + source[hi:]}
    if checked_branch(stripped).atoms != arm.atoms:
        raise Unsupported("readback_resource_changed")
    return stripped


def readback(data, source, config, imports, case, folder, budget):
    from .auto_route import _solver_lock, scoped_prelude
    from .contract_bounds import Bounds, Slice
    from .contract_domain import any_of, solve
    from .contract_ir import entry_witness
    from .contract_query import (
        _bind,
        _entries,
        _memory_layout,
        _snapshot,
        _validate_names,
        _var,
    )

    c = data["contract"]
    if not c["with"]:
        return case
    if c.get("globals") or c["type_parameters"] or case.memory is None:
        raise Unsupported("open_execution_context")
    layout = data["target_layout"]
    if layout["architecture_bits"] != 32:
        raise Unsupported("execution_layout")
    arms = list(map(_resources, c["require"]))
    _validate_names(c | {"require": arms}, entry_only=True)
    deps = {"qcip_root": str(config.qcip_root), "opaque_imports": imports}
    with (
        _solver_lock,
        scoped_prelude({"vc": deps}, set(), [{"path": str(arms), "goal": ""}]),
    ):
        args, logic, limits, shared, numbers, lists = _bind(c, case, 32)
        heap = _snapshot(case.memory, layout)
        bounds = Bounds(budget)
        entries = _entries(
            arms,
            bounds,
            Terms(layout, imports, source, config, {}),
            _memory_layout(data),
            heap,
            shared,
            limits,
            Slice(numbers, lists),
        )
        if bounds.gaps or not entries:
            raise Unsupported(
                bounds.reasons[0] if bounds.reasons else "incomplete_readback"
            )
        # A model proposes values only. Reopen every branch with fresh
        # locals and rule out a different scalar, list length or element.
        model = solve(any_of([e.guard for e in entries]), folder, "readback", budget)
        if model is None:
            raise Unsupported("no_readback")
        start = next(
            e for e in entries if z3.is_true(model.eval(e.guard, model_completion=True))
        )
        values = entry_witness(model, args, logic, start)["values"]
        if values.keys() != logic.keys():
            raise Unsupported("open_readback")
        alternatives = []
        for e in entries:
            differs = []
            for name, decl in logic.items():
                sym = decl["symbol"]
                v = values[name]
                if sym not in lists:
                    differs.append(_var(sym) != v)
                    continue
                xs = e.context.lists.get(sym)
                if xs is None or len(xs) != len(v):
                    differs.append(z3.BoolVal(True))
                else:
                    differs.extend(
                        Expressions().parse(x) != y for x, y in zip(xs, v, strict=True)
                    )
            alternatives.append(z3.And(e.guard, any_of(differs)))
        if solve(any_of(alternatives), folder, "alternate_binding", budget) is not None:
            raise Unsupported("nonfunctional_readback")
        return replace(case, values=values)
