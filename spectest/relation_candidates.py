"""Typed positional joins for pure call obligations. Every result is a conjecture.

The joins and joint permutations are independent of the front end. Diagnostics
only propose literals. Unsupported dependent clauses block this projection.
"""

import itertools
import re
from dataclasses import asdict, dataclass

from spectest import core, qcp_import
from spectest.contract_branch import parse_branch
from spectest.ground_reduction import argument
from spectest.heap_encoding import Unsupported

_NAME = r"[A-Za-z_][A-Za-z_0-9]*"


MAX_ROWS = 32
MAX_COLUMNS = 16
MAX_DEPTH = 8


class _Exhausted(Exception):
    pass


def _bounded(search, max_candidates, max_attempts):
    """Bound successful results and speculative nodes independently."""
    if max_candidates <= 0 or max_attempts <= 0:
        return

    def tick():
        nonlocal max_attempts
        if max_attempts == 0:
            raise _Exhausted
        max_attempts -= 1

    try:
        yield from itertools.islice(search(tick), max_candidates)
    except _Exhausted:
        return


def _orders(rows, tick):
    """Visit one index per distinct row at each depth, retaining multiplicity."""

    def visit(left, path):
        if not left:
            yield path
            return
        used = set()
        for pos, i in enumerate(left):
            if rows[i] not in used:
                used.add(rows[i])
                tick()
                yield from visit(left[:pos] + left[pos + 1 :], path + (i,))

    yield from visit(tuple(range(len(rows))), ())


def _join(reference, sorts, filled, tick, *, exits=True):
    if (
        not filled
        or not 0 < len(sorts) <= len(reference) <= MAX_COLUMNS
        or not set(filled) <= set(range(len(sorts)))
        or len({len(xs) for xs in filled.values()}) != 1
    ):
        return
    size = len(next(iter(filled.values())))
    if size > MAX_ROWS:
        return
    options = [
        [i for i, (kind, _) in enumerate(reference) if kind == typ] for typ in sorts
    ]
    seen = set()
    for slots in itertools.product(*options):
        tick()
        if len(set(slots)) != len(slots):
            continue
        columns = [reference[i][1] for i in slots]
        if len({len(xs) for xs in columns}) != 1 or len(columns[0]) > MAX_ROWS:
            continue
        buckets = {}
        for row in zip(*columns):
            key = tuple(row[i] for i in filled)
            buckets.setdefault(key, {})[row] = None
        choices = [buckets.get(key, ()) for key in zip(*filled.values())]
        if any(not c for c in choices):
            continue
        for rows in itertools.product(*choices):
            tick()
            if rows in seen:
                continue
            seen.add(rows)
            before = tuple(tuple(row[j] for row in rows) for j in range(len(sorts)))
            if not exits:
                yield before, (), ()
                continue
            for order in _orders(rows, tick):
                after = tuple(tuple(xs[i] for i in order) for xs in before)
                yield before, after, order


def joined_columns(reference, sorts, filled, *, max_candidates=256, max_attempts=4096):
    """Align positions across distinct reference columns, then reorder whole rows."""
    return _bounded(
        lambda tick: _join(tuple(reference), sorts, filled, tick),
        max_candidates,
        max_attempts,
    )


def _sort(typ):
    for depth in range(MAX_DEPTH + 1):
        if typ == "Z":
            return depth
        typ = core._list_element_type(typ)
        if not typ:
            break
    raise Unsupported("unsupported_column_sort")


def freeze(x, typ):
    depth = _sort(typ)

    def visit(value, remaining):
        if remaining == 0 and type(value) is int and -(2**63) <= value < 2**64:
            return value
        if remaining == 0 or not isinstance(value, (list, tuple)) or len(value) > 128:
            raise Unsupported("untyped_column")
        return tuple(visit(item, remaining - 1) for item in value)

    return visit(x, depth)


def literal(x, typ):
    if typ == "Z":
        return f"({x})%Z"
    elem = core._list_element_type(typ)
    t = f"({elem})"
    return (
        "".join(f"(@cons {t} {literal(y, elem)} " for y in x)
        + f"(@nil {t})"
        + ")" * len(x)
    )


def project(text, values, declarations, expected="Prop"):
    """Render only typed first-order applications, equalities and ground values."""
    text = core._strip_outer_parentheses(text)
    pair = core._split_top_level(text, "==")
    if len(pair) == 2 and expected == "Prop":
        a, b = (project(t, values, declarations, "Z") for t in pair)
        return f"({a} = {b})"
    if text in values:
        kind, value = values[text]
        if kind != expected:
            raise Unsupported("incompatible_argument_sort")
        return literal(value, kind)
    if expected == "Z" and re.fullmatch(r"-?[0-9]+", text):
        return literal(int(text), "Z")
    name, args = qcp_import.call(text.replace("::", "."))
    signature = declarations.get((name, expected))
    if not signature or len(args) != len(signature):
        raise Unsupported("undeclared_application")
    terms = [project(t, values, declarations, typ) for t, typ in zip(args, signature)]
    return "(" + " ".join([name, *terms]) + ")"


def projections(pre, post, changed, declarations):
    def spatial(t):
        try:
            name, _ = qcp_import.call(t.replace("::", "."))
        except Unsupported:
            return False
        return (name, "Assertion") in declarations and (
            name,
            "Prop",
        ) not in declarations

    for clauses in pre, post:
        chosen, other = [], []
        for text in clauses:
            parts = core._split_top_level(text, "*")
            target = (
                chosen
                if changed.intersection(re.findall(_NAME, text))
                and not all(map(spatial, parts))
                else other
            )
            target.append(text)
        yield chosen, other


@dataclass(frozen=True)
class Transition:
    name: str
    args: tuple
    next_args: tuple
    signature: tuple


def transitions(pre, post, declarations, fresh):
    def atoms(conjuncts):
        for text in conjuncts:
            try:
                name, args = qcp_import.call(text.replace("::", "."))
            except Unsupported:
                continue
            signature = declarations.get((name, "Prop"))
            if (
                signature
                and len(args) == len(signature)
                and all(re.fullmatch(_NAME, x) for x in args)
            ):
                yield name, tuple(args), signature

    for (name, args, sig), (other, dst, _) in itertools.product(
        atoms(pre), atoms(post)
    ):
        if name != other or args == dst:
            continue
        if len(set(args)) != len(args) or len(set(dst)) != len(dst):
            continue
        if all((x == y) != (y in fresh) for x, y in zip(args, dst)):
            yield Transition(name, args, dst, sig)


def _diagnostic(error):
    m = re.fullmatch(
        r"(?:fatal error: )?Cannot execute function ("
        + _NAME
        + r") for spec ("
        + _NAME
        + r")",
        error["Main Error Message"],
    )
    if not m:
        raise Unsupported("no_failed_declaration")
    sections = error["additional_info"]
    (pre,) = [
        s.split("\n", 1)[1] for s in sections if s.startswith("Callee precondition ")
    ]
    (actual,) = [
        s for s in sections if s.startswith("Function call argument bindings:")
    ]
    numbers = dict(
        re.findall(r"(?m)^\s*argument \d+: (" + _NAME + r") <- (-?[0-9]+)\s*$", actual)
    )
    return m[1], m[2], parse_branch(pre), {k: ("Z", int(v)) for k, v in numbers.items()}


@dataclass(frozen=True)
class Projection:
    rel: Transition
    fixed: tuple
    moves: tuple
    pre: list
    post: list
    other: dict
    params: dict
    declarations: dict
    filled: dict

    def snapshot(self):
        """Keep just the typed plan needed to replay the finite search."""
        record = asdict(self)
        clauses = " ".join(self.pre + self.post).replace("::", ".")
        record["declarations"] = [
            (f, t, args)
            for (f, t), args in sorted(self.declarations.items())
            if f in clauses
        ]
        return record

    @classmethod
    def restore(cls, record):
        relation = Transition(**record["rel"])
        return cls(
            **{
                **record,
                "rel": relation,
                "declarations": {(f, t): args for f, t, args in record["declarations"]},
                "filled": {
                    int(j): freeze(xs, relation.signature[record["moves"][int(j)]])
                    for j, xs in record["filled"].items()
                },
            }
        )

    def render(self, with_values, exists_values):
        old, new, sig = self.rel.args, self.rel.next_args, self.rel.signature
        vals = {x: (t, freeze(with_values[x], t)) for x, t in zip(old, sig)}
        result = {
            new[i]: (sig[i], freeze(exists_values[new[i]], sig[i])) for i in self.moves
        }
        return {
            "pre": [
                project(t, self.params | vals, self.declarations) for t in self.pre
            ],
            "post": [
                project(t, self.params | vals | result, self.declarations)
                for t in self.post
            ],
        }


def plans(source, executor_error):
    function, spec, branch, params = _diagnostic(executor_error)
    (decl,) = [
        s
        for s in core._function_specs(source, function)
        if (s.name or "default") == spec
    ]
    signatures = core._extern_logic_signatures(source)
    declarations = {}
    for result, entries in signatures.producers.items():
        for name, types in entries:
            key = name.replace("::", "."), result
            if key in declarations and declarations[key] != types:
                raise Unsupported("ambiguous_relation")
            declarations[key] = types
    start, end = core._require_span(decl.body)
    body = decl.body[end + len("Ensure") :].strip()
    fresh = set()
    while m := re.match(
        r"exists\s+(" + _NAME + r"(?:\s+" + _NAME + r")*)\s*,\s*", body
    ):
        names = m[1].split()
        if fresh.intersection(names) or len(set(names)) != len(names):
            raise Unsupported("duplicate_output_variable")
        fresh.update(names)
        body = body[m.end() :]
    pre, post = (core._split_top_level(s, "&&") for s in (decl.body[start:end], body))
    if len(pre) + len(post) > 128:
        raise Unsupported("projection_width")
    logical = core._with_analysis(decl.body, signatures).values
    if set(logical) & fresh or (set(logical) | fresh) & params.keys():
        raise Unsupported("shadowed_column_variable")
    for rel in transitions(pre, post, declarations, fresh):
        old, new = rel.args, rel.next_args
        fixed = tuple(i for i in range(len(old)) if old[i] == new[i])
        moves = tuple(i for i in range(len(old)) if old[i] != new[i])
        if not fixed or not set(old) <= logical.keys() or len(old) > MAX_COLUMNS:
            continue
        types = tuple(rel.signature[i] for i in moves)
        if not all(_sort(t) for t in rel.signature) or any(
            types.count(t) > sum(rel.signature[i] == t for i in fixed) for t in types
        ):
            continue
        changed = {x for i in moves for x in (old[i], new[i])}
        (lhs, skip_a), (rhs, skip_b) = projections(pre, post, changed, declarations)
        for fact in branch.facts:
            try:
                name, args = qcp_import.call(fact)
            except Unsupported:
                continue
            if (
                name != rel.name
                or len(args) != len(old)
                or any(args[i] != old[i] for i in fixed)
            ):
                continue
            filled = {}
            for j, i in enumerate(moves):
                if args[i] != old[i]:
                    filled[j] = freeze(argument(args[i], types[j]), types[j])
            if filled:
                yield Projection(
                    rel,
                    fixed,
                    moves,
                    lhs,
                    rhs,
                    {"require": skip_a, "ensure": skip_b},
                    params,
                    declarations,
                    filled,
                )


def render(source, executor_error, with_values, exists_values):
    """Render alternate witness values, without assuming their correctness."""
    (plan,) = plans(source, executor_error)
    return plan.render(with_values, exists_values)


def _anchors(plan, bindings, tick):
    """Use names only to prioritize type-compatible, injective assignments."""
    if len(bindings) > 128:
        raise Unsupported("too_many_anchor_choices")
    old, sig = plan.rel.args, plan.rel.signature
    options = []
    for i in plan.fixed:
        compatible = []
        for name in sorted(bindings, key=lambda k: k != old[i]):
            tick()
            try:
                data = freeze(bindings[name], sig[i])
            except Unsupported:
                continue
            if len(data) <= MAX_ROWS:
                compatible.append((name, data))
        options.append(compatible)
    seen = set()
    for choice in itertools.product(*options):
        tick()
        if len({k for k, _ in choice}) != len(choice):
            continue
        values = tuple(v for _, v in choice)
        if values not in seen:
            seen.add(values)
            yield {old[i]: v for i, v in zip(plan.fixed, values)}


def candidates(
    source, bindings, executor_error, *, max_candidates=256, max_attempts=4096
):
    """Yield candidate closures of the changed-column projection only."""
    return propose(
        plans(source, executor_error), bindings, max_candidates, max_attempts
    )


def propose(transitions, bindings, max_candidates=256, max_attempts=4096, *, exits=True):

    def search(tick):
        for plan in transitions:
            tick()
            old, new, sig = plan.rel.args, plan.rel.next_args, plan.rel.signature
            sorts = tuple(sig[i] for i in plan.moves)
            for anchors in _anchors(plan, bindings, tick):
                reference = [(sig[i], anchors[old[i]]) for i in plan.fixed]
                for before, after, order in _join(reference, sorts, plan.filled, tick, exits=exits):
                    inputs = anchors | {old[i]: v for i, v in zip(plan.moves, before)}
                    outputs = {new[i]: v for i, v in zip(plan.moves, after)}
                    yield {
                        **(plan.render(inputs, outputs) if exits else {}),
                        "with": inputs,
                        "exists": outputs,
                        "order": order,
                        "relation": plan.rel.name,
                        "unprojected": plan.other,
                    }

    return _bounded(search, max_candidates, max_attempts)
