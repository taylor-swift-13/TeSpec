"""Finite guarded paths shared by admission, solving and model decoding."""

from dataclasses import dataclass, replace
from typing import NamedTuple

import z3

from .contract_bounds import Bounds, Slice
from .contract_footprint import Footprint
from .heap_encoding import Expressions, Unsupported

_LINEAR = {
    z3.Z3_OP_ANUM,
    z3.Z3_OP_TRUE,
    z3.Z3_OP_FALSE,
    z3.Z3_OP_ADD,
    z3.Z3_OP_SUB,
    z3.Z3_OP_UMINUS,
    z3.Z3_OP_ITE,
    z3.Z3_OP_AND,
    z3.Z3_OP_OR,
    z3.Z3_OP_NOT,
    z3.Z3_OP_IMPLIES,
    z3.Z3_OP_EQ,
    z3.Z3_OP_DISTINCT,
    z3.Z3_OP_LE,
    z3.Z3_OP_LT,
    z3.Z3_OP_GE,
    z3.Z3_OP_GT,
}


def obstacle(roots, *, projection=False):
    """Decide membership by syntax. No satisfiability or model queries.

    At the projection boundary rigid function applications are allowed.
    At the exact boundary all applications must have been discharged.
    Integer div/mod by a positive constant abbreviate Euclidean division.
    """
    todo, seen = list(roots), set()
    while todo:
        term = todo.pop()
        if term.get_id() in seen:
            continue
        seen.add(term.get_id())
        if not z3.is_app(term) or not (z3.is_int(term) or z3.is_bool(term)):
            return "non_integer_or_quantified"
        kind = term.decl().kind()
        args = term.children()
        if kind == z3.Z3_OP_UNINTERPRETED:
            if args and not projection:
                return "uninterpreted_application"
        elif kind == z3.Z3_OP_MUL:
            if sum(not z3.is_int_value(x) for x in args) > 1:
                return "nonlinear_product"
        elif kind in (z3.Z3_OP_IDIV, z3.Z3_OP_MOD) and not projection:
            if not z3.is_int_value(args[1]) or args[1].as_long() <= 0:
                return "nonliteral_or_nonpositive_divisor"
        elif kind not in _LINEAR:
            return "non_affine_operator:" + str(term.decl())
        todo.extend(args)
    return None


class Entry(NamedTuple):
    guard: z3.BoolRef
    heap: Footprint
    context: Slice
    branch: int
    identity: int


@dataclass(frozen=True)
class Path:
    guard: z3.BoolRef
    entry: Entry
    heap: Footprint
    branch: int
    result: z3.ArithRef | None

    def observe(self, after, outcome):
        tests = []
        if after is not None:
            tests.append(z3.simplify(self.heap.match(after), blast_select_store=True))
        if self.result is not None and "return" in outcome:
            tests.append(self.result == outcome["return"])
        return replace(self, guard=z3.And(self.guard, *tests)) if tests else self


def union(paths):
    return z3.Or([p.guard for p in paths]) if paths else z3.BoolVal(False)


def compare(paths, vary, result_variable, *, truth=False):
    """Select one entry and two exits. Compare a return and/or one byte.

    A graph difference has a distinguishing address. The existential probe
    records the first observation and excludes it in the second copy.
    Only exit-local variables are renamed.
    """
    identity, address, byte, returned = z3.Ints(
        "probe::branch probe::address probe::byte probe::return"
    )
    scalar, domain = z3.Bools("probe::scalar probe::domain")
    left, right = [], []
    for p in paths:
        local = [*p.heap.witnesses, *result_variable]
        pairs = [(x, z3.Const("other::" + str(x), x.sort())) for x in local]

        def rename(term, pairs=pairs):
            return z3.substitute(term, *pairs) if pairs else term

        tests = []
        if vary != "memory" and p.result is not None:
            # Share an observation, but decode the two original integers.
            tests.append(
                (returned == 0) == (p.result == 0) if truth else returned == p.result
            )
        if vary != "return":
            present = (
                z3.Or([address == a for a in p.heap.addresses])
                if p.heap.addresses
                else z3.BoolVal(False)
            )
            tests.append(
                byte == z3.If(domain, z3.If(present, 1, 0), p.heap.observe(address))
            )
        same = (
            z3.If(scalar, *tests)
            if len(tests) == 2
            else (tests[0] if tests else z3.BoolVal(True))
        )
        base = z3.And(identity == p.entry.identity, p.guard)
        left.append(replace(p, guard=z3.And(base, same)))
        right.append(
            replace(
                p,
                guard=rename(z3.And(base, z3.Not(same))),
                heap=p.heap.renamed(rename),
                result=None if p.result is None else rename(p.result),
            )
        )

    def projections():
        if vary == "return" or not any(p.heap.addresses for p in paths):
            return

        # Restrict the same observation to returns or ownership. These
        # preserve differences even when byte arithmetic is expensive.
        def project(a, b, coordinate):
            q = z3.And(union(a), union(b))
            return z3.And(
                coordinate,
                z3.simplify(z3.substitute(q, (coordinate, z3.BoolVal(True)))),
            )

        if vary == "outcome" and paths[0].result is not None:
            yield project(left[:4], right[:4], scalar)
        for a, b in zip(left, right, strict=True):
            if a.heap.addresses and a.heap.witnesses:
                yield z3.And(a.guard, b.guard)
                break
        seen = set()
        for a, b in zip(left, right, strict=True):
            n = len(a.heap.addresses)
            if n and n not in seen:
                yield project([a], [b], domain)
                seen.add(n)
                if len(seen) == 3:
                    break
        yield project(left, right, domain)

    return left, right, projections()


def entry_witness(model, args, logic, entry):
    def value(t):
        return model.eval(t, model_completion=True).as_long()

    values = {}
    bound = entry.context.lists
    for name, decl in logic.items():
        sym = decl["symbol"]
        if sym not in bound:
            values[name] = value(z3.Int("var::" + sym))
        elif bound[sym] is not None:
            values[name] = [value(Expressions().parse(x)) for x in bound[sym]]
    return {
        "args": {n: value(z3.Int("var::" + d["symbol"])) for n, d in args.items()},
        "values": values,
        "require_branch": entry.branch,
        "initial_bytes": entry.heap.read(model),
    }


def witness(model, args, logic, paths):
    for p in paths:
        if z3.is_true(model.eval(p.guard, model_completion=True)):
            return {
                **entry_witness(model, args, logic, p.entry),
                "ensure_branch": p.branch,
                "final_bytes": p.heap.read(model),
                "return_value": model.eval(p.result, model_completion=True).as_long()
                if p.result is not None
                else None,
            }
    raise Unsupported("missing_model_branch")


@dataclass(frozen=True)
class Plan:
    entries: list[Entry]
    paths: list[Path]
    relation: Bounds
    admission: dict
    domain: Bounds
    exit_gaps: dict

    @classmethod
    def build(cls, entries, paths, relation, domain=None, exit_gaps=None):
        # The only additions made by observe and compare are equalities,
        # Boolean connectives, renaming and finite lookups (integer ITE).
        def terms():
            for p in (*entries, *paths):
                yield p.guard
                yield from p.heap.addresses
                yield from p.heap.values
                if isinstance(p, Path) and p.result is not None:
                    yield p.result

        reason = relation.reasons[0] if relation.gaps else obstacle(terms())
        return cls(
            entries,
            paths,
            relation,
            {
                "eligible": reason is None,
                "reason": reason,
                "entries": len(entries),
                "paths": len(paths),
            },
            domain or relation,
            exit_gaps or {},
        )
