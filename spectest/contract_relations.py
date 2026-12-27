"""One-step relational analysis of mutually dependent spatial folds.

The concrete interpreter opens each constructor. Symbolic fields suspend
a child transition. The same clauses support least approximants of resource
minima and greatest closed families of observation keys.
"""

import re
from dataclasses import dataclass

import z3

from . import qcp_import as qcp
from .auto_definitions import require
from .heap_encoding import Expressions, Unsupported, boolean, type_info


@dataclass(frozen=True)
class Field:
    sort: str
    index: int


@dataclass(frozen=True)
class Call:
    target: str
    field: Field
    arguments: tuple


@dataclass
class Arm:
    guard: tuple
    width: int
    children: tuple
    local_key: bool
    child_lower: int = 0


@dataclass
class Relation:
    sort: str
    parameter: int
    arity: int
    branches: dict
    nonleaf: frozenset
    rigid: bool = False
    lower: int = 0
    affine: tuple | None = None

    def arms(self):
        return (arm for rows in self.branches.values() for arm in rows)

    def describe(self):
        return {
            "sort": self.sort,
            "structural_parameter": self.parameter,
            "functional": self.rigid,
            "owned_lower": self.lower,
            "owned_affine": self.affine,
            "constructors": {
                tag: [
                    {
                        "guard": row.guard,
                        "bytes": row.width,
                        "children_lower": row.child_lower,
                        "calls": [[c.target, c.field.index] for c in row.children],
                        "local_key": row.local_key,
                    }
                    for row in rows
                ]
                for tag, rows in self.branches.items()
            },
        }

    def project(self, quotient, name, args, constraints):
        """Keep the shape of a shared input but keep local footprints fresh."""
        require(len(args) == self.arity, "wrong_inductive_arity")
        value = args[self.parameter]
        tag = quotient.apply(("constructor", self.sort), value)
        rank = quotient.apply(("rank", self.sort), value)
        size = (
            quotient.apply(("bytes", name), *args)
            if self.rigid
            else z3.FreshInt("footprint")
        )
        constraints.extend([size >= self.lower, rank >= 0])
        if self.affine:
            b, k = self.affine
            constraints.append(size == b + k * rank)
        env = {f"arg{i}": v for i, v in enumerate(args) if i != self.parameter}
        alternatives = []
        for index, (ctor, rows) in enumerate(self.branches.items()):
            for row in rows:
                facts = [
                    tag == index,
                    rank > 0 if ctor in self.nonleaf else rank == 0,
                    size >= row.width + row.child_lower
                    if row.children
                    else size == row.width,
                ]
                for fact in row.guard:
                    parser = Expressions()
                    try:
                        guard = boolean(parser.parse(fact, env))
                    except Unsupported:
                        continue
                    if not parser.variables:
                        facts.append(guard)
                alternatives.append(z3.And(facts))
        constraints.append(z3.Or(alternatives))
        key = quotient.apply(("definition", name), *args) if self.rigid else None
        # All terminal spatial atoms were initialized typed stores.
        return key, size, size, size


def _parameter(d, types):
    positions = [i for i, (_, s) in enumerate(d.args) if s in types]
    require(
        len(positions) == 1 and all(t == "Z" or t in types for _, t in d.args),
        "nonstructural_telescope",
    )
    index = positions[0]
    return index, d.args[index][1]


def _interpret(red, name):
    d = red.defs[name]
    index, sort = _parameter(d, red.types)
    branches = {}

    def suspend(target, values):
        if not any(isinstance(v, Field) for v in values):
            return None
        j, child_sort = _parameter(red.defs[target], red.types)
        child = values[j]
        require(
            isinstance(child, Field)
            and child.sort == child_sort
            and all(i == j or isinstance(v, str) for i, v in enumerate(values)),
            "nonstructural_child",
        )
        return Call(target, child, tuple(v for i, v in enumerate(values) if i != j))

    red.observe_call = suspend
    for ctor, fields in red.types[sort].items():
        args = [f"arg{i}" for i in range(len(d.args))]
        args[index] = {
            "ctor": ctor,
            "args": [
                f"field{i}" if ty == "Z" else Field(ty, i)
                for i, ty in enumerate(fields)
            ],
        }
        rows = branches[ctor] = []
        for branch in red.apply(name, args, True, 1):
            require(branch.exact, "partial_clause")
            width = 0
            calls = []
            rigid = True
            for atom in branch.cells:
                if isinstance(atom, Call):
                    calls.append(atom)
                    operands = atom.arguments
                else:
                    op, parts = qcp.call(atom)
                    require(op == "store" and len(parts) == 3, "unknown_inductive_cell")
                    width += type_info(qcp.scalar_type(parts[-1]), 32).size
                    operands = parts[:-1]
                for operand in operands:
                    if set(re.findall(r"\b[A-Za-z_]\w*", operand)).intersection(
                        branch.exists
                    ):
                        rigid = False
            rows.append(Arm(tuple(branch.pure), width, tuple(calls), rigid))
        require(rows, "empty_constructor")
    nonleaf = frozenset(
        t for t, fields in red.types[sort].items() if any(f != "Z" for f in fields)
    )
    return Relation(sort, index, len(d.args), branches, nonleaf)


def _closed(candidates, edges):
    """Greatest subset of candidates closed under every outgoing call."""
    current = set(candidates)
    for _ in range(len(current)):
        kept = {p for p in current if edges[p] <= current}
        if kept == current:
            break
        current = kept
    return current


def _affine(types, table, edges):
    """One unit of rank per non-leaf. Each composite field is used once."""
    pending = set(table)
    while pending:
        component = {min(pending)}
        while True:
            linked = {p for p in pending if p in component or edges[p] & component}
            linked.update(c for p in component for c in edges[p])
            if linked == component:
                break
            component = linked
        pending -= component
        base = {p: z3.Int("intercept::" + p) for p in sorted(component)}
        rate = z3.Int("rate")
        solver = z3.Solver()
        solver.set(timeout=50)
        solver.add(rate >= 0, *[v >= 0 for v in base.values()])
        for p in sorted(component):
            rel = table[p]
            for ctor, rows in rel.branches.items():
                fields = [i for i, t in enumerate(types[rel.sort][ctor]) if t != "Z"]
                for arm in rows:
                    if sorted(c.field.index for c in arm.children) != fields:
                        solver.add(False)
                    solver.add(
                        base[p] + (rate if fields else 0)
                        == arm.width + sum(base[c.target] for c in arm.children)
                    )
        if solver.check() == z3.sat:
            model = solver.model()
            for p in component:
                table[p].affine = (
                    model.eval(base[p]).as_long(),
                    model.eval(rate).as_long(),
                )


def analyze(red, record):
    """Compute the product of shape, resource and functional information."""
    table = {}
    old = (red.observe_call, red.serial, red.used, red.count)
    red.used = set()
    exported = red.visible
    red.visible = set(red.defs)
    try:
        for name in red.defs:
            try:
                table[name] = _interpret(red, name)
            except (
                Unsupported,
                ValueError,
                TypeError,
                KeyError,
                RecursionError,
            ) as exc:
                record.setdefault("inductive_gaps", {})[name] = str(exc)
    finally:
        red.visible = exported
        red.observe_call, red.serial, red.used, red.count = old
    edges = {
        p: {c.target for a in r.arms() for c in a.children} for p, r in table.items()
    }
    closed = _closed(table, edges)
    table = {p: r for p, r in table.items() if p in closed}
    keys = _closed(
        {
            p
            for p, r in table.items()
            if all(len(rows) == 1 and rows[0].local_key for rows in r.branches.values())
        },
        edges,
    )
    for p in keys:
        table[p].rigid = True
    for _ in range(len(table)):
        minima = {
            p: min(
                a.width + sum(table[c.target].lower for c in a.children)
                for a in r.arms()
            )
            for p, r in table.items()
        }
        for p, n in minima.items():
            table[p].lower = n
    for rel in table.values():
        for row in rel.arms():
            row.child_lower = sum(table[c.target].lower for c in row.children)
    _affine(red.types, table, edges)
    if table:
        record["inductive_relations"] = {p: r.describe() for p, r in table.items()}
    return {n: r for n, r in table.items() if n in red.visible}
