"""One normal physical outcome per visible entry.

At fixed arguments, global locations and initial byte graph the quantifier
order is exists outcome, forall admissible bindings, exists exit witnesses.
The candidate output is shared across *all* arms, not a pair of bindings.
"""

from dataclasses import dataclass

import z3

from .contract_domain import any_of, project, solve, variables
from .contract_footprint import Footprint
from .contract_ir import entry_witness
from .heap_encoding import Unsupported


def _vector(heaps, visible):
    """Share address expressions only when fixed by the visible arguments."""
    addresses = heaps[0].addresses
    if variables(addresses).keys() <= {x.get_id() for x in visible} and all(
        all(a.eq(b) for a, b in zip(addresses, h.addresses, strict=True)) for h in heaps
    ):
        keys = []
    else:
        keys = [z3.FreshInt("location") for _ in addresses]
    values = [z3.FreshInt("value") for _ in addresses]
    return Footprint(keys or addresses, values, []), keys + values


def _same_bytes(values, copy):
    """An adjacent complete base-256 expansion is one congruence."""
    from .heap_encoding import byte_at

    tests = []
    end = len(values)
    while end:
        last = values[end - 1]
        if z3.is_mod(last):
            term = last.arg(0)
            for width in (8, 4, 2):
                if width <= end and all(
                    z3.simplify(byte_at(term, width, j)).eq(x)
                    for j, x in enumerate(values[end - width : end])
                ):
                    tests.append(term % (256**width) == copy(term) % (256**width))
                    end -= width
                    break
            else:
                tests.append(last == copy(last))
                end -= 1
        else:
            tests.append(last == copy(last))
            end -= 1
    return z3.And(tests)


def _graph(actual, candidate):
    # The source graph is separated. A candidate of equal size with
    # distinct keys must be exactly its permutation. Absent != undefined.
    if len(actual.addresses) != len(candidate.addresses):
        return z3.BoolVal(False)
    if all(a.eq(b) for a, b in zip(actual.addresses, candidate.addresses, strict=True)):
        return z3.And(
            [x == y for x, y in zip(actual.values, candidate.values, strict=True)]
        )
    return z3.And(
        z3.Distinct(*candidate.addresses),
        *[
            candidate.observe(a) == b
            for a, b in zip(actual.addresses, actual.values, strict=True)
        ],
    )


def _inputs(start, shared):
    from .contract_query import _symbols, _var

    keys = [_var(k) for k in sorted(shared | _symbols(start.context.lists))]
    return variables(
        [
            start.guard,
            *keys,
            *start.heap.witnesses,
            *start.heap.addresses,
            *start.heap.values,
        ]
    )


def _symbolic_key(c, plan, shared, folder, budget):
    """Check a functional dependency after expansion, modulo unused fields.

    Distinct footprint sizes distinguish alternatives. For each one, look
    for two entries with equal visible graphs that differ on a coordinate
    retained by an exit. This test uses no quantified output variables.
    """
    from .contract_query import _var

    if plan.relation.gaps or len({len(s.heap.addresses) for s in plan.entries}) != len(
        plan.entries
    ):
        return
    visible = {_var(d["symbol"]).get_id() for d in c["args"] + c.get("globals", [])}
    collisions = []
    for s in plan.entries:
        hidden = {k: x for k, x in _inputs(s, shared).items() if k not in visible}
        needed = set()
        for p in plan.paths:
            if p.entry.identity != s.identity:
                continue
            terms = [p.guard, *p.heap.addresses, *p.heap.values]
            if p.result is not None:
                terms.append(p.result)
            needed.update(variables(terms).keys() & hidden.keys())
        if not needed:
            continue
        subst = [(x, z3.FreshConst(x.sort(), "peer")) for x in hidden.values()]

        def copy(x, subst=subst):
            return z3.substitute(x, *subst)

        peer = s.heap.renamed(copy)
        if all(x.eq(y) for x, y in zip(s.heap.addresses, peer.addresses, strict=True)):
            same = _same_bytes(s.heap.values, copy)
        else:
            same = _graph(s.heap, peer)
        differs = any_of([hidden[k] != copy(hidden[k]) for k in sorted(needed)])
        collisions.append(z3.And(s.guard, copy(s.guard), same, differs))
    if solve(any_of(collisions), folder, "key", budget) is None:
        return {"decision": "symbolic_key", "regions": len(plan.entries)}


@dataclass
class Member:
    entry: object
    condition: z3.BoolRef
    inputs: list
    # Each formula quantifies its own post witnesses, retaining only the
    # input coordinates and the graph and result of this candidate.
    accepts: dict
    safe: z3.BoolRef


class Intersection:
    def __init__(self, c, plan, args, logic, shared, size):
        from .contract_query import _var

        self.c, self.args, self.logic = c, args, logic
        visible = [_var(d["symbol"]) for d in c["args"] + c.get("globals", [])]
        initial = [s.heap for s in plan.entries if len(s.heap.addresses) == size]
        self.initial, coords = _vector(initial, visible)
        self.visible = visible + coords
        self.outputs = {}
        ret = z3.FreshInt("returned")
        groups, cells = {}, {}
        for path in plan.paths:
            if len(path.entry.heap.addresses) == size:
                groups.setdefault(len(path.heap.addresses), []).append(path.heap)
        for n, heaps in groups.items():
            if n > 32:
                raise Unsupported("common_output_byte_budget")
            cells[n], coords = _vector(heaps, visible)
            self.outputs[n] = coords + [ret]
        self.members = []
        for start in plan.entries:
            if len(start.heap.addresses) != size:
                continue
            # Include even an unused With that occurs only in Ensure.
            fixed = _inputs(start, shared)
            regions = {n: [] for n in cells}
            for p in plan.paths:
                if p.entry.identity != start.identity:
                    continue
                n = len(p.heap.addresses)
                raw = [p.guard, *p.heap.addresses, *p.heap.values]
                tests = [p.guard, _graph(p.heap, cells[n])]
                if p.result is not None:
                    raw.append(p.result)
                    tests.append(p.result == ret)
                locals_ = [v for k, v in variables(raw).items() if k not in fixed]
                regions[n].append(project(z3.And(*tests), locals_))
            cond = z3.And(start.guard, _graph(start.heap, self.initial))
            safe = z3.Not(any_of(plan.exit_gaps.get(start.identity, [])))
            if variables([safe]).keys() - fixed.keys():
                safe = z3.BoolVal(False)
            self.members.append(
                Member(
                    start,
                    cond,
                    list(fixed.values()),
                    {n: any_of(xs) for n, xs in regions.items()},
                    safe,
                )
            )

    def _hidden(self, m):
        return [x for x in m.inputs if not any(x.eq(y) for y in self.visible)]

    def query(self, secure):
        # For a negative result use only entries with no omitted exits.
        # A positive proof may drop exits, but never legal inputs.
        domain = [
            z3.And(m.condition, m.safe) if secure else m.condition for m in self.members
        ]
        some = any_of(
            [
                project(g, self._hidden(m))
                for g, m in zip(domain, self.members, strict=True)
            ]
        )
        common = []
        for n, outputs in self.outputs.items():
            rejects = [
                project(z3.And(g, z3.Not(m.accepts[n])), self._hidden(m))
                for g, m in zip(domain, self.members, strict=True)
            ]
            common.append(project(z3.Not(any_of(rejects)), outputs))
        return z3.simplify(z3.And(some, z3.Not(any_of(common))))

    def replay(self, anchor, folder, budget):
        """Grow a single finite obstruction, reopening all exit choices each time."""
        from .contract_query import _var

        pins = [x == anchor.eval(x, model_completion=True) for x in self.visible]
        picked = []
        demands = {n: [] for n in self.outputs}
        required = []
        out = None
        for _ in range(12):
            for m in self.members:
                tests = [*pins, m.condition, m.safe]
                if out is not None:
                    n, candidate = out
                    subst = [
                        (x, candidate.eval(x, model_completion=True))
                        for x in self.outputs[n]
                    ]
                    tests.append(z3.Not(z3.substitute(m.accepts[n], *subst)))
                s = z3.Solver()
                s.set(timeout=budget)
                s.add(*tests)
                if s.check() != z3.sat:
                    continue
                model = s.model()
                w = entry_witness(model, self.args, self.logic, m.entry)
                for k in self.logic:
                    w["values"].setdefault(k, [])
                if self.c.get("globals"):
                    w["globals"] = {
                        d["name"]: model.eval(
                            _var(d["symbol"]), model_completion=True
                        ).as_long()
                        for d in self.c["globals"]
                    }
                picked.append(w)
                fixed = [(v, model.eval(v, model_completion=True)) for v in m.inputs]
                required.append(z3.substitute(z3.And(m.condition, m.safe), *fixed))
                for n, demand in demands.items():
                    demand.append(z3.substitute(m.accepts[n], *fixed))
                break
            else:
                raise Unsupported("common_family_replay_unknown")
            active = z3.And(*pins, *required)
            if solve(active, folder, "candidate", budget) is None:
                raise Unsupported("common_entry_mismatch")
            choices = {n: z3.And(*xs) for n, xs in demands.items()}
            answer = solve(
                z3.And(active, any_of(list(choices.values()))),
                folder,
                "extensions",
                budget,
            )
            if answer is None:
                return picked
            out = None
            for n, goal in choices.items():
                # Obtain a model with a known size even for quantified goals.
                solver = z3.Solver()
                solver.set(timeout=budget)
                solver.add(active, goal)
                if solver.check() == z3.sat:
                    out = n, solver.model()
                    break
            if out is None:
                raise Unsupported("common_output_size_unknown")
        raise Unsupported("common_family_budget")


def intersection(c, compiled, folder, budget, total):
    plan, args, logic, shared, complete, decode = compiled
    if not complete or len(plan.entries) > 24 or len(plan.paths) > 64:
        raise Unsupported("common_path_budget")
    sizes = sorted({len(x.heap.addresses) for x in plan.entries})
    if not sizes or max(sizes) > 32:
        raise Unsupported("common_input_byte_budget")
    if total and (key := _symbolic_key(c, plan, shared, folder, budget)):
        return key
    parts = [Intersection(c, plan, args, logic, shared, n) for n in sizes]
    index = z3.FreshInt("partition")

    def search(secure):
        tests = [z3.And(index == i, part.query(secure)) for i, part in enumerate(parts)]
        return solve(
            any_of(tests), folder, "relation" if secure else "coverage", budget
        )

    bad = search(True)
    if bad is not None:
        conflict = parts[bad.eval(index).as_long()].replay(bad, folder, budget)
        if decode:
            conflict = [decode(w) for w in conflict]
        return {"decision": "disjoint", "family": conflict}
    if plan.domain.gaps:
        raise Unsupported("common_incomplete_domain")
    if plan.exit_gaps and search(False) is not None:
        raise Unsupported("common_incomplete_exits")
    return {"decision": "intersection", "sizes": sizes}


def decide(c, layout, case, record, output, budget, rules):
    """Pointwise totality is necessary. Check whether the choices agree."""
    from .contract_extended_cover import observable
    from .contract_image import common
    from .contract_observable import determine
    from .contract_parametric_rethread import rethread
    from .contract_query import decide as run
    from .contract_terms import Terms

    total = dict(record, check="total")
    base = rules
    rules = Terms(rules.layout, *rules.context[:3], total)
    rules.entries = getattr(base, "entries", None)
    folder = output / "total"
    folder.mkdir(exist_ok=True)
    try:
        run(c, layout, case, {}, total, folder, budget, rules)
    except (Unsupported, z3.Z3Exception, RecursionError) as exc:
        total.update(reason=str(exc), status="UNKNOWN", relation="UNKNOWN")
    record.update(entry=total["entry"], pointwise=total, stage="relation")
    record["core"] = {"eligible": False, "reason": "common_exit_quantifiers"}
    if total["status"] == "INVALID_INPUT":
        record.update(status="INVALID_INPUT", reason=total["reason"], stage="entry")
        return
    if total["entry"] != "SAT":
        raise Unsupported("no_confirmed_entry:" + total["reason"])
    fresh = Terms(rules.layout, *rules.context[:3], {})
    if total["status"] == "FAIL":
        proof = {"decision": "pointwise_failure"}
    elif "conditional_conflict" in total:
        record["conditional_conflict"] = total["conditional_conflict"]
        raise Unsupported("common_load_semantics_unverified")
    elif total["status"] == "PASS" and (result := common(total)):
        proof = result
    elif total["status"] == "PASS" and (
        key := determine(c, case, fresh) or observable(c, fresh)
    ):
        proof = key
    elif total["status"] == "PASS" and (route := rethread(c, fresh)):
        proof = {"decision": "shared_route", "cover": route}
    elif getattr(rules, "uniform_plan", None):
        proof = intersection(
            c, rules.uniform_plan, output, budget, total["status"] == "PASS"
        )
    elif total["status"] == "PASS":
        raise Unsupported("unresolved_visible_dependencies")
    else:
        raise Unsupported("pointwise_open:" + total["reason"])
    ok = proof["decision"] not in ("disjoint", "pointwise_failure")
    record.update(
        status="PASS" if ok else "FAIL",
        relation="REJECTED" if ok else "ADMITTED",
        stage="complete",
        reason="realizable" if ok else proof["decision"],
        realizability=proof,
    )
