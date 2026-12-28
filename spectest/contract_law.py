"""External observations on the finite declaration IR.

An input requirement, an upper bound on permitted behavior and a lower
bound on required behavior have different polarities. In particular we
must reopen every exit local before reporting a missing observation.
"""

import ast
import operator
from dataclasses import dataclass

import z3

from .contract_domain import Fiber, any_of, check_total, solve, variables
from .contract_footprint import Footprint
from .errors import JobError
from .heap_encoding import Unsupported


@dataclass(frozen=True)
class View:
    args: dict
    before: Footprint
    result: object = None
    after: Footprint | None = None

    def renamed(self, copy):
        return View(
            {k: copy(x) for k, x in self.args.items()},
            self.before.renamed(copy),
            copy(self.result) if self.result is not None else None,
            self.after.renamed(copy) if self.after is not None else None,
        )

    def unchanged(self, domain):
        a, b = self.before, self.after
        if len(a.addresses) != len(b.addresses):
            return z3.BoolVal(False)
        if all(x.eq(y) for x, y in zip(a.addresses, b.addresses)):
            if domain:
                return z3.BoolVal(True)
            return z3.And([x == y for x, y in zip(a.values, b.values)])
        # Exact separation gives distinct addresses. Equal cardinality
        # turns containment into graph equality.
        if len(a.addresses) > 96:
            raise Unsupported("law_graph_budget")
        return z3.And(
            [
                b.observe(p) != -2 if domain else b.observe(p) == v
                for p, v in zip(a.addresses, a.values)
            ]
        )


_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}


def _name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return _name(node.value) + "." + node.attr
    raise JobError("expected an observation name")


def _resolve(name, views):
    if name.startswith("other."):
        if len(views) != 2:
            raise JobError("second observation unavailable")
        return views[1], name[6:]
    return views[0], name


def _expression(node, views):
    def visit(t):
        return _expression(t, views)

    if isinstance(node, ast.Constant):
        if type(node.value) is int and node.value.bit_length() <= 128:
            return z3.IntVal(node.value)
        if type(node.value) is bool:
            return z3.BoolVal(node.value)
    if isinstance(node, (ast.Name, ast.Attribute)):
        view, key = _resolve(_name(node), views)
        if key.startswith("arg.") and key[4:] in view.args:
            return view.args[key[4:]]
        if view.after is not None:
            if key == "result" and view.result is not None:
                return view.result
            if key in {"same_domain", "unchanged"}:
                return view.unchanged(key == "same_domain")
        raise JobError(f"unknown or unavailable observation {_name(node)}")
    if isinstance(node, ast.Call) and not node.keywords and len(node.args) == 1:
        view, key = _resolve(_name(node.func), views)
        pos = visit(node.args[0])
        state = {"before": view.before, "after": view.after}.get(key)
        if state is not None and z3.is_int(pos):
            return state.observe(pos)
    if isinstance(node, ast.UnaryOp):
        x = visit(node.operand)
        if isinstance(node.op, ast.USub) and z3.is_int(x):
            return -x
        if isinstance(node.op, ast.Not) and z3.is_bool(x):
            return z3.Not(x)
    if isinstance(node, ast.BoolOp):
        xs = list(map(visit, node.values))
        if all(map(z3.is_bool, xs)):
            return (z3.And if isinstance(node.op, ast.And) else z3.Or)(xs)
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        x, y = visit(node.left), visit(node.right)
        if z3.is_int(x) and z3.is_int(y):
            return _OPS[type(node.op)](x, y)
    if isinstance(node, ast.Compare):
        x = visit(node.left)
        terms = []
        for op, rhs in zip(node.ops, node.comparators, strict=True):
            y = visit(rhs)
            if (
                type(op) not in _OPS
                or x.sort() != y.sort()
                or not z3.is_int(x)
                and not isinstance(op, (ast.Eq, ast.NotEq))
            ):
                raise JobError("incompatible law comparison")
            terms.append(_OPS[type(op)](x, y))
            x = y
        return z3.And(terms)
    raise JobError("unsupported expression in observation law")


def _parse(text):
    if not isinstance(text, str) or not text or len(text) > 4096:
        raise JobError("a law needs a nonempty expression of at most 4096 characters")
    try:
        tree = ast.parse(text, mode="eval").body
    except (ValueError, SyntaxError, RecursionError) as exc:
        raise JobError("invalid observation expression") from exc
    if sum(1 for _ in ast.walk(tree)) > 512:
        raise JobError("observation expression too large")
    return tree


def _predicate(tree, views):
    term = _expression(tree, views)
    if not z3.is_bool(term):
        raise JobError("expected a boolean observation law")
    return term


class Law:
    def __init__(self, raw):
        if not isinstance(raw, dict) or raw.keys() - {"entry", "all", "some", "when"}:
            raise JobError("law accepts entry, all, some and when")
        tests = raw.keys() - {"when"}
        if len(tests) != 1:
            raise JobError("select exactly one of entry, all or some")
        self.kind = next(iter(tests))
        if self.kind == "entry" and raw["entry"] is not True:
            raise JobError("use entry: true to require at least one legal input")
        self.when = _parse(raw.get("when", "True"))
        self.goal = _parse(raw[self.kind]) if self.kind != "entry" else None
        self.pair = any(
            isinstance(n, ast.Name) and n.id == "other"
            for t in (self.when, self.goal)
            if t is not None
            for n in ast.walk(t)
        )
        if self.pair and self.kind != "all":
            raise JobError("a paired law requires all")

    def validate(self, contract):
        # Typecheck even on empty inputs or paths skipped by the lower bound.
        def scalar(typ):
            if typ == "float":
                return z3.fpPlusZero(z3.Float32())
            if typ == "double":
                return z3.fpPlusZero(z3.Float64())
            return z3.IntVal(0)

        args = {a["name"]: scalar(a["ctype"]) for a in contract["args"]}
        ty = contract["return_type"]
        result = None if ty == "void" else scalar(ty)
        heap = Footprint([], [], [])
        view = View(args, heap, result, heap)
        views = [view] * (2 if self.pair else 1)
        self.active(*views)
        if self.goal:
            self.holds(*views)

    def active(self, *views):
        # Neither an exit nor its choice of locals may restrict the domain.
        return _predicate(self.when, [View(v.args, v.before) for v in views])

    def violation(self, *views):
        # Negating equality of graphs introduces one free address. Keep
        # the exact finite test in other polarities (notably in some).
        if isinstance(self.goal, ast.Name) and self.goal.id in {
            "same_domain",
            "unchanged",
        }:
            view = views[0]
            a, b = view.before, view.after
            if len(a.addresses) != len(b.addresses):
                return z3.BoolVal(True)
            if not all(x.eq(y) for x, y in zip(a.addresses, b.addresses)):
                addr = z3.FreshInt("observation")
                x, y = a.observe(addr), b.observe(addr)
                return (
                    (x == -2) != (y == -2) if self.goal.id == "same_domain" else x != y
                )
        return z3.Not(self.holds(*views))

    def holds(self, *views):
        return _predicate(self.goal, views)


@dataclass(frozen=True)
class Event:
    guard: object
    view: View
    read: object


class _Copy:
    """Alpha-rename all coordinates, including input arguments and byte values."""

    def __init__(self):
        self.names = {}

    def __call__(self, term):
        pairs = []
        for k, x in variables([term]).items():
            if k not in self.names:
                self.names[k] = (x, z3.FreshConst(x.sort(), "other"))
            pairs.append(self.names[k])
        return z3.substitute(term, *pairs) if pairs else term

    def model(self, source):
        m = z3.Model()
        for x, v in self.names.values():
            m.update_value(x, source.eval(v, model_completion=True))
        return m


def _result(record, bad, reason):
    record.update(
        status="FAIL" if bad else "PASS",
        reason=reason,
        stage="complete",
        relation="ADMITTED" if bad else "REJECTED",
    )


def _excluded(record):
    law = Law(record["law"])
    if law.kind == "entry":
        _result(record, True, "required_input_excluded")
    else:
        record.update(status="INVALID_INPUT", reason="unsatisfiable_require")


def check(events, cases, domain, relation, record, output, budget):
    """Events are legal transitions. Cases pair an entry with all its exits."""
    law = Law(record["law"])
    record["law_scope"] = "paired" if law.pair else "logical_entry"
    if law.kind == "all":
        return _safety(events, relation, law, record, output, budget)
    fibers = []
    for entry, shared, exits, missing in cases:
        guard = z3.And(entry.guard, law.active(entry.view))
        selected = (
            []
            if law.kind == "entry"
            else [z3.And(e.guard, law.holds(e.view)) for e in exits]
        )
        fibers.append(Fiber(guard, shared, selected, missing, entry.read))
    active = any_of([f.guard for f in fibers])
    candidate = solve(active, output, "active", budget)
    if candidate is None:
        if (
            domain.gaps
            and solve(domain.remainder(), output, "pending", budget) is not None
        ):
            raise Unsupported("incomplete_law_domain")
        if law.kind == "entry":
            return _result(record, True, "required_input_excluded")
        record.update(status="INVALID_INPUT", reason="empty_law_domain")
        return
    _recheck(active, candidate, output, "active", budget)
    if law.kind == "entry":
        hit = next(
            f
            for f in fibers
            if z3.is_true(candidate.eval(f.guard, model_completion=True))
        )
        record["witness"] = hit.decode(candidate)
        return _result(record, False, "required_input_admitted")
    record.setdefault("bounds", {})["relation"] = relation.describe()
    check_total(fibers, any_of(domain.gaps), record, output, budget)
    record["reason"] = (
        "required_observation_missing"
        if record["status"] == "FAIL"
        else "required_observation_covered"
    )


def _search(arms, output, name, budget):
    """Try short disjuncts before the union. Only a model may stop the search."""
    from .contract_bounds import Bounds
    from .contract_query import _bounded

    candidates = [f for a in arms if not z3.is_false(f := z3.simplify(a))]
    seeds = candidates[:3] if len(candidates) > 1 else ()
    return _bounded(any_of(candidates), Bounds(budget), {}, output, name, seeds=seeds)


def _recheck(formula, model, output, name, budget):
    pins = [
        v == model.eval(v, model_completion=True) for v in variables([formula]).values()
    ]
    if solve(z3.And(formula, *pins), output, name, budget) is None:
        raise Unsupported("law_witness_not_reproducible")


def _safety(events, relation, law, record, output, budget):
    if law.pair and len(events) ** 2 > 512:
        raise Unsupported("law_pair_budget")
    others = [None]
    if law.pair:
        copy = _Copy()
        others = [Event(copy(e.guard), e.view.renamed(copy), e.read) for e in events]
    probes = []
    for first in events:
        for second in others:
            vs = [first.view] + ([second.view] if second else [])
            active = z3.And(
                first.guard, second.guard if second else True, law.active(*vs)
            )
            bad = z3.And(active, law.violation(*vs))
            probes.append((first, second, active, bad))
    report = record.setdefault("bounds", {})["relation"] = relation.describe()
    model = _search([b for *_, b in probes], output, "relation", budget)
    if model is not None:
        a, b, _, formula = next(
            p for p in probes if z3.is_true(model.eval(p[-1], model_completion=True))
        )
        record["witness"] = a.read(model)
        if b:
            record["alternative"] = b.read(copy.model(model))
        # Close the selected path(s) and replay the violation in a fresh solver.
        _recheck(formula, model, output, "violation", budget)
        report["decision"] = "lower_sat"
        return _result(record, True, "forbidden_observation")
    if (
        relation.gaps
        and solve(relation.remainder(), output, "pending", budget) is not None
    ):
        raise Unsupported("incomplete_law_relation:" + relation.reasons[0])
    active = any_of([g for _, _, g, _ in probes])
    model = _search([g for _, _, g, _ in probes], output, "active", budget)
    if model is None:
        record.update(status="INVALID_INPUT", reason="no_active_transition")
        return
    _recheck(active, model, output, "active", budget)
    report["decision"] = "upper_unsat"
    _result(record, False, "all_observations_allowed")


def integer_events(regions, plan, params, decode, record, output, budget):
    def reader(read):
        return (lambda model: decode(read(model))) if decode else read

    events, cases = [], []
    for start, fiber, paths in regions:
        region = Event(start.guard, View(params, start.heap), reader(fiber.decode))
        exits = [
            Event(p.guard, View(params, start.heap, p.result, p.heap), reader(read))
            for p, read in paths
        ]
        cases.append((region, fiber.shared, exits, fiber.missing))
        events.extend(exits)
    check(events, cases, plan.domain, plan.relation, record, output, budget)
