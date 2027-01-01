"""Small, local tables of proposed witnesses for observed entry relations.

An equation determines its left hand side once its dependencies are known.
One independent parameter per relation can range over observed positions.
Unsupported guards and sampled universals are filters only. No row discharges
a proof obligation or changes the original Require.
"""

import ast
import re

from .auto_definitions import ID, split_operator, unparen
from .contract_folds import Folds, _header, _split
from .errors import JobError
from .heap_encoding import Unsupported


class _Projection(Folds):
    def _call(self, name, args, depth):
        if name == "sublist" and name not in self.commands and len(args) == 3:
            start, end, seq = args
            if (
                isinstance(seq, list)
                and type(start) is type(end) is int
                and 0 <= start <= end <= len(seq)
            ):
                return seq[start:end]
        return super()._call(name, args, depth)

    def evaluate(self, term, env):
        try:
            return self._term(term, env, "", 0)
        except Unsupported:
            return None

    def rejects(self, clause, env, positions):
        universal = re.fullmatch(rf"forall ({ID})(?: : Z)?, (.+)", clause)
        if universal and universal[1] not in env:
            return any(
                self.rejects(universal[2], env | {universal[1]: i}, ())
                for i in positions
            )
        implication = split_operator(clause, " -> ")
        if implication:
            premise, clause = implication
            if self.evaluate(premise, env) is not True:
                return False
        return self.evaluate(clause, env) is False

    def rows(self, name, args, observed, missing, limit):
        formals, body = _header(name, self.commands[name])
        actual = dict(zip(formals, args, strict=True))
        inputs = {k: observed[v] for k, v in actual.items() if v in observed}
        outputs = {k: v for k, v in actual.items() if v in missing}
        size = max(len(v) for v in inputs.values() if isinstance(v, list))
        positions = range(min(size, limit) + 1)
        equations, guards = [], []
        for term in _split(body, " /\\ "):
            clause = unparen(term)
            eq = split_operator(clause, " = ")
            if eq and eq[0] in outputs:
                equations.append(eq)
            elif eq and eq[1] in outputs:
                equations.append(eq[::-1])
            else:
                guards.append(clause)
        free = outputs.keys() - {k for k, _ in equations}
        if len(free) > 1:
            return
        for i in positions if free else (0,):
            self._budget(0)
            env = inputs | dict.fromkeys(free, i)
            # Check cheap grounded guards before unfolding dependent equations.
            if any(self.rejects(g, env, ()) for g in guards):
                continue
            pending = equations
            while pending:
                rest = []
                for k, term in pending:
                    value = self.evaluate(term, env)
                    if type(value) is not int or (k in env and env[k] != value):
                        rest.append((k, term))
                    else:
                        env[k] = value
                if len(rest) == len(pending):
                    break
                pending = rest
            if pending or any(self.rejects(g, env, positions) for g in guards):
                continue
            row = {v: env[k] for k, v in outputs.items()}
            if all(row[v] == env[k] for k, v in outputs.items()):
                yield row


def _lookup_rows(test, observed, missing, limit):
    """Invert a ground read by following the observed paths, including ragged
    ones. Repeated names denote the same coordinate even at different depths.
    Omit out-of-bounds positions, since this is only a source of proposals.
    """

    def bind(node, value, row):
        if isinstance(node, ast.Name):
            name = node.id
            if name in missing and name not in row:
                return row | {name: value}
            fixed = row.get(name, observed.get(name))
        elif isinstance(node, ast.Constant):
            fixed = node.value
        elif (
            isinstance(node, ast.UnaryOp)
            and isinstance(node.op, ast.USub)
            and isinstance(node.operand, ast.Constant)
            and type(node.operand.value) is int
        ):
            fixed = -node.operand.value
        else:
            return None
        return row if type(fixed) is int and fixed == value else None

    def application(n, fn, arity):
        return (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id == fn
            and len(n.args) == arity
            and not n.keywords
        )

    left, right = test.left, test.comparators[0]
    for source, target in ((left, right), (right, left)):
        length = application(source, "Zlength", 1)
        if length:
            source = source.args[0]
        indices = []
        while True:
            if isinstance(source, ast.Subscript):
                indices.append(source.slice)
                source = source.value
            elif application(source, "Znth", 3):
                indices.append(source.args[0])
                source = source.args[1]
            else:
                break
        if not indices or not isinstance(source, ast.Name):
            continue
        todo = [(observed.get(source.id), len(indices), {})]
        rows = []
        for _ in range(limit):
            if not todo:
                break
            values, depth, row = todo.pop()
            if not depth:
                if length:
                    if not isinstance(values, list):
                        continue
                    values = len(values)
                if type(values) is int:
                    result = bind(target, values, row)
                    if result:
                        rows.append(result)
            elif isinstance(values, list):
                if len(values) + len(todo) > limit:
                    return
                for i, item in enumerate(values):
                    extended = bind(indices[depth - 1], i, row)
                    if extended is not None:
                        todo.append((item, depth - 1, extended))
        if rows and not todo:
            yield rows


def tables(libraries, calls, observed, missing, limit, *, lookups=()):
    """Load transparent definitions only for predicates joining observations to gaps."""
    for test in lookups:
        yield from _lookup_rows(test, observed, missing, limit * limit)
    sequences = {k for k, v in observed.items() if isinstance(v, list)}
    candidates = [
        (name, args)
        for name, args in calls
        if sequences.intersection(args)
        and missing.intersection(args)
        and set(args) <= observed.keys() | missing
    ]
    if not candidates:
        return
    commands = {}
    try:
        for exports, declarations in libraries:
            for cmd in declarations:
                m = re.match(rf"(?:Definition|Fixpoint) ({ID})\b", cmd)
                if m and m[1] in exports:
                    if m[1] in commands:
                        return
                    commands[m[1]] = cmd.replace("[]", "nil")
    except (JobError, OSError, UnicodeError):
        return
    projection = _Projection(commands, {})
    for name, args in candidates:
        if name not in commands:
            continue
        try:
            rows = list(projection.rows(name, args, observed, missing, limit))
        except (ValueError, TypeError, IndexError, KeyError, JobError, RecursionError):
            continue
        if rows:
            yield rows
